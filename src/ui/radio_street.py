"""Ambient motion for the Radio screen's rainy city illustration."""

import random

import pygame


CITY_SIZE = 118
RAIN_FPS = 18
WALK_TILE = (19, 23)
WALK_FRAMES = 8


class RadioStreet:
    def __init__(self, size, walker_sheet):
        self.size = size
        self.scale = size / CITY_SIZE
        self.rain = self._rain_frames()
        self.walkers = self._load_walkers(walker_sheet)
        car = self._car_sprite()
        self.cars = (self._scale_sprite(car, 27, 11),
                     self._scale_sprite(pygame.transform.flip(car, True, False), 18, 8))

    def _px(self, value):
        return round(value * self.scale)

    def _scale_sprite(self, sprite, width, height):
        return pygame.transform.smoothscale(sprite, (max(1, self._px(width)),
                                                     max(1, self._px(height))))

    def _rain_frames(self):
        rng = random.Random(37)
        # Two rain depths share a one-second loop. Drops wrap in the vertical
        # tile and enter from the top while the next gust drifts sideways.
        drops = [(rng.randrange(CITY_SIZE), rng.randrange(CITY_SIZE), rng.randrange(3, 7),
                  rng.randrange(28, 62)) for _ in range(32)]
        near_drops = [(rng.randrange(CITY_SIZE), rng.randrange(CITY_SIZE), rng.randrange(6, 12),
                       rng.randrange(40, 100)) for _ in range(16)]
        splashes = [(rng.randrange(4, CITY_SIZE - 4), rng.randrange(108, 117), rng.random())
                    for _ in range(9)]
        frames = []
        for index in range(RAIN_FPS):
            frame = pygame.Surface((self.size, self.size), pygame.SRCALPHA)
            phase = index / RAIN_FPS
            for layer, tile in ((drops, CITY_SIZE), (near_drops, 2 * CITY_SIZE)):
                for x, y, length, alpha in layer:
                    y = (y + phase * tile) % tile
                    x = (x - 0.21 * y) % CITY_SIZE
                    tint = (164, 149, 122) if x < 42 else (113, 177, 192)
                    start = (self._px(x), self._px(y))
                    end = (self._px(x - length * 0.22), self._px(y + length))
                    pygame.draw.line(frame, (*tint, alpha), start, end)
            for x, y, offset in splashes:
                age = (phase + offset) % 1.0
                if age < 0.20:
                    spread = self._px(1 + 9 * age)
                    pygame.draw.line(frame, (133, 190, 186, round(72 * (1 - 5 * age))),
                                     (self._px(x) - spread, self._px(y)),
                                     (self._px(x) + spread, self._px(y)))
            frames.append(frame)
        return frames

    def _load_walkers(self, path):
        try:
            sheet = pygame.image.load(path).convert_alpha()
        except (OSError, pygame.error):
            return ()
        width, height = WALK_TILE
        if sheet.get_size() != (width * WALK_FRAMES, height * 2):
            return ()
        walkers = []
        for row, (sprite_width, sprite_height) in enumerate(((15, 18), (18, 21))):
            poses = []
            for index in range(WALK_FRAMES):
                tile = sheet.subsurface((index * width, row * height, width, height))
                if row == 1:
                    tile = pygame.transform.flip(tile, True, False)
                sprite = self._scale_sprite(tile, sprite_width, sprite_height)
                mirror = self._scale_sprite(pygame.transform.flip(tile, False, True),
                                            sprite_width, 7)
                mirror.set_alpha(66)
                poses.append((sprite, mirror))
            walkers.append(poses)
        return walkers

    @staticmethod
    def _car_sprite():
        sprite = pygame.Surface((32, 13), pygame.SRCALPHA)
        pygame.draw.ellipse(sprite, (9, 19, 27, 165), (2, 9, 24, 4))
        pygame.draw.polygon(sprite, (137, 220, 196, 39), ((24, 6), (31, 4), (31, 8), (24, 8)))
        pygame.draw.polygon(sprite, (14, 29, 38),
                            ((2, 6), (6, 5), (10, 2), (17, 2), (21, 5),
                             (25, 6), (26, 8), (23, 10), (4, 10), (2, 8)))
        pygame.draw.lines(sprite, (89, 130, 133), False,
                          ((5, 6), (10, 2), (17, 2), (21, 5), (25, 6)))
        pygame.draw.polygon(sprite, (44, 80, 93), ((10, 4), (16, 3), (19, 5), (9, 5)))
        pygame.draw.line(sprite, (63, 94, 103), (5, 8), (22, 8))
        pygame.draw.line(sprite, (220, 123, 75), (2, 7), (5, 7))
        pygame.draw.line(sprite, (217, 240, 203), (22, 7), (25, 7))
        pygame.draw.line(sprite, (56, 122, 132, 156), (7, 11), (22, 11))
        return sprite

    def draw(self, surface, stage, elapsed):
        left, top = stage.topleft
        previous_clip = surface.get_clip()
        surface.set_clip(previous_clip.clip(stage))

        # Cross traffic disappears behind the buildings on each side.
        for car, (period, duration, offset, start, end, height) in zip(
                self.cars, ((8.1, 2.5, 0.45, 28, 91, 83), (10.4, 2.0, 7.1, 86, 34, 72))):
            progress = ((elapsed + offset) % period) / duration
            if progress < 1:
                car.set_alpha(round(255 * min(1.0, 7 * progress, 7 * (1 - progress))))
                x = left + self._px(start + (end - start) * progress)
                surface.blit(car, (x - car.get_width() // 2, top + self._px(height) - car.get_height()))

        # Foot traffic is on the bridge in front of the railing.
        for poses, (speed, offset, direction, baseline, stride) in zip(
                self.walkers, ((7.0, 27, 1, 110, 1.375), (9.5, 20, -1, 116, 1.042))):
            x = (elapsed * speed + offset) % (CITY_SIZE + 26) - 13
            if direction < 0:
                x = CITY_SIZE - x
            sprite, mirror = poses[int(elapsed * WALK_FRAMES / stride) % WALK_FRAMES]
            x = left + self._px(x) - sprite.get_width() // 2
            feet = top + self._px(baseline)
            surface.blit(mirror, (x, feet))
            surface.blit(sprite, (x, feet - sprite.get_height()))

        surface.blit(self.rain[int(elapsed * RAIN_FPS) % RAIN_FPS], (left, top))
        surface.set_clip(previous_clip)
