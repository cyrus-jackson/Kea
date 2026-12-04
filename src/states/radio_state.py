"""Radio deck. Pygame blits the exported Tripo loop and live player state."""

from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import pygame

from config import SCREEN_HEIGHT
from states.base_state import State
from ui import palette as pal


class Station(NamedTuple):
    name: str
    genre: str
    provider: str
    url: str
    accent: tuple


STATIONS = (
    Station("Beat Blender", "EDM / Deep house", "SomaFM",
            "https://ice5.somafm.com/beatblender-128-mp3", pal.LIME),
    Station("The Trip", "EDM / Trance", "SomaFM",
            "https://ice5.somafm.com/thetrip-128-mp3", pal.HOT),
    Station("Top 40", "Pop hits", "antenne 1",
            "https://streams.antenne1.de/top40/livestream2.mp3", pal.ICE),
    Station("Indie Pop Rocks!", "Indie pop & rock", "SomaFM",
            "https://ice5.somafm.com/indiepop-128-mp3", pal.CYAN),
    Station("Classic Rock", "Guitar rock", "antenne 1",
            "https://streams.antenne1.de/rock/livestream2.mp3", pal.GOLD),
    Station("Underground 80s", "Synthpop", "SomaFM",
            "https://ice5.somafm.com/u80s-128-mp3", pal.HOT),
)
SPRITE = Path(__file__).resolve().parents[2] / "assets" / "sprites" / "radio" / "playback.png"
FRAME_RATE = 8
VOLUME_STEP = 5


def s(value):
    return max(1, int(value * SCREEN_HEIGHT / 480.0))


@lru_cache(maxsize=112)
def label(font, text, colour=pal.INK):
    return font.render(text, True, colour)


class RadioState(State):
    def __init__(self, manager):
        super().__init__(manager)
        self.player = manager.radio
        self.selected = 0
        self.volume_dial = False
        self.t = 0.0
        self.font_title = pygame.font.Font(None, s(47))
        self.font_track = pygame.font.Font(None, s(37))
        self.font_station = pygame.font.Font(None, s(23))
        self.font_small = pygame.font.Font(None, s(18))
        self._background = None
        self._frames = self._load_frames()
        self._track = None
        self._track_since = 0.0

    def _load_frames(self):
        try:
            sheet = pygame.image.load(SPRITE).convert_alpha()
        except (OSError, pygame.error):
            return ()
        tile = sheet.get_width() // 4
        if not tile or sheet.get_size() != (tile * 4, tile * 4):
            return ()
        return tuple(pygame.transform.smoothscale(
            sheet.subsurface((col * tile, row * tile, tile, tile)), (s(103), s(103))
        ) for row in range(4) for col in range(4))

    def _change_volume(self, steps):
        self.player.set_volume(self.player.volume + steps * VOLUME_STEP)

    def move_cursor(self, direction):
        if self.volume_dial:
            self._change_volume(direction)
        else:
            self.selected = (self.selected + direction) % len(STATIONS)

    def on_toggle(self, on):
        self.volume_dial = on

    def toggle_label(self):
        return "DIAL VOLUME" if self.volume_dial else "DIAL STATION"

    def activate(self):
        if self.player.url == STATIONS[self.selected].url:
            return self.on_red_button()
        return self.on_green_button()

    def on_green_button(self):
        self.player.play(STATIONS[self.selected].url)
        return True

    def on_red_button(self):
        self.player.stop()
        return True

    def _tap(self, position):
        if self._home.collidepoint(position):
            self.manager.change_state("nexus")
            return True
        elif self._play.collidepoint(position):
            self.on_green_button()
        elif self._stop.collidepoint(position):
            self.on_red_button()
        elif self._minus.collidepoint(position):
            self._change_volume(-1)
        elif self._plus.collidepoint(position):
            self._change_volume(1)
        elif self._volume.collidepoint(position):
            self.player.set_volume(100 * (position[0] - self._meter.left)
                                   / max(1, self._meter.width - 1))
        else:
            for index, tile in enumerate(self._tiles):
                if tile.collidepoint(position):
                    self.selected = index
                    self.on_green_button()
                    break
        return False

    def handle_events(self, events):
        for event in events:
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_UP, pygame.K_DOWN):
                    self._change_volume(1 if event.key == pygame.K_UP else -1)
                elif event.key == pygame.K_SPACE:
                    self.activate()
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1 and self._background:
                if self._tap(event.pos):
                    return

    def update(self, dt):
        self.t += dt

    def _layout(self, size):
        width, _ = size
        content = min(width - s(24), s(420))
        x = (width - content) // 2

        self._hero = pygame.Rect(x, s(56), content, s(166))
        self._home = pygame.Rect(x + content - s(64), s(11), s(64), s(36))
        self._play = pygame.Rect(x, s(230), s(49), s(46))
        self._stop = pygame.Rect(self._play.right + s(5), s(230), s(43), s(46))
        self._minus = pygame.Rect(self._stop.right + s(10), s(230), s(36), s(46))
        self._plus = pygame.Rect(x + content - s(36), s(230), s(36), s(46))
        self._volume = pygame.Rect(self._minus.right + s(4), s(230),
                                  self._plus.left - self._minus.right - s(8), s(46))
        self._meter = pygame.Rect(self._volume.x + s(8), s(258),
                                 self._volume.w - s(16), s(5))
        gap = s(7)
        tile_width = (content - gap) // 2
        self._tiles = [
            pygame.Rect(x + col * (tile_width + gap), s(310 + row * 46),
                        tile_width, s(41))
            for row in range(3) for col in range(2)
        ]
        self._stage = pygame.Rect(self._hero.right - s(111), self._hero.y + s(43),
                                 s(100), s(110))
        self._text_width = (self._stage.left - self._hero.left - s(17) if self._frames
                            else self._hero.w - 2 * s(13))

        background = pygame.Surface(size)
        background.fill(pal.VOID)
        title = pal.glow_text(self.font_title, "RADIO", pal.GOLD, radius=2, core=pal.GOLD)
        background.blit(title, (x - s(4), s(4)))
        background.blit(label(self.font_small, "STATIONS", pal.INK_DIM), (x, s(287)))
        pygame.draw.line(background, pal.EDGE, (x, s(283)), (x + content, s(283)))
        self._button(background, self._home, "HOME")
        self._background = background

    def _button(self, surface, rect, text, fill=pal.PANEL, ink=pal.INK):
        pygame.draw.rect(surface, fill, rect, border_radius=s(4))
        pygame.draw.rect(surface, pal.EDGE, rect, 1, border_radius=s(4))
        if text:
            font = self.font_station if text in ("-", "+") else self.font_small
            text_surface = label(font, text, ink)
            surface.blit(text_surface, text_surface.get_rect(center=rect.center))

    def _marquee(self, surface, font, text, colour, x, y):
        text_surface = label(font, text, colour)
        if text_surface.get_width() <= self._text_width:
            surface.blit(text_surface, (x, y))
            return
        stride = text_surface.get_width() + s(24)
        elapsed = max(0, self.t - self._track_since - 1.4)
        offset = int(elapsed * s(29)) % stride
        area = surface.get_clip()
        surface.set_clip(pygame.Rect(x, y, self._text_width, text_surface.get_height()))
        surface.blit(text_surface, (x - offset, y))
        surface.blit(text_surface, (x - offset + stride, y))
        surface.set_clip(area)

    def _draw_now_playing(self, surface, station):
        panel = self._hero
        accent = station.accent
        status = self.player.status
        fill = pal.mix(pal.PANEL, accent, 0.08)
        outline = pal.mix(pal.EDGE, accent, 0.55)
        corners = pal.bevel(surface, panel, outline, s(9))
        pygame.draw.polygon(surface, fill, corners)
        pygame.draw.lines(surface, outline, True, corners, s(2))
        x = panel.left + s(13)
        surface.blit(label(self.font_small, station.name.upper(), accent), (x, panel.y + s(12)))
        bezel_y = panel.y + s(35)
        pygame.draw.line(surface, outline, (x, bezel_y), (panel.right - s(13), bezel_y))

        badge, colour = {
            "playing": ("LIVE", pal.OK),
            "connecting": ("TUNING", pal.WARN),
            "error": ("OFFLINE", pal.HOT),
        }.get(status, ("READY", pal.ICE))
        text = label(self.font_small, badge, colour)
        badge_rect = text.get_rect(topright=(panel.right - s(13), panel.y + s(12)))
        pygame.draw.rect(surface, pal.dim(colour, 0.83), badge_rect.inflate(s(13), s(7)),
                         border_radius=s(3))
        surface.blit(text, badge_rect)

        title = self.player.title if status == "playing" else ""
        if title:
            track = (title, self.player.artist)
        elif status == "playing":
            track = (station.genre, self.player.artist or "Track info unavailable")
        else:
            track = (station.genre, self.player.message or "Select a station to listen")
        if track != self._track:
            self._track, self._track_since = track, self.t
        self._marquee(surface, self.font_track, track[0], pal.INK, x, panel.y + s(48))
        self._marquee(surface, self.font_small, track[1], pal.ICE, x, panel.y + s(87))
        surface.blit(label(self.font_small, station.provider, pal.INK_DIM),
                     (x, panel.bottom - s(27)))

        if self._frames:
            stage = self._stage
            pygame.draw.rect(surface, pal.VOID_HI, stage, border_radius=s(6))
            for gap, length in ((8, 24), (12, 31), (16, 36)):
                y = stage.bottom - s(gap)
                pygame.draw.line(surface, pal.dim(pal.GOLD, 0.78),
                                 (stage.centerx - s(length), y),
                                 (stage.centerx + s(length), y))
            index = int(self.t * FRAME_RATE) % len(self._frames) if status == "playing" else 0
            sprite = self._frames[index]
            surface.blit(sprite, sprite.get_rect(midbottom=(stage.centerx, stage.bottom - s(5))))
        else:
            for segment in range(13):
                left = panel.right - s(13) - segment * s(5)
                pygame.draw.line(surface, outline, (left, panel.bottom - s(17)),
                                 (left - s(4), panel.bottom - s(12)), s(2))

    def _draw_transport(self, surface):
        self._button(surface, self._play, "", pal.LIME)
        self._button(surface, self._stop, "")
        cx, cy = self._play.center
        pygame.draw.polygon(surface, pal.VOID, [(cx - s(5), cy - s(8)),
                                               (cx + s(8), cy), (cx - s(5), cy + s(8))])
        pygame.draw.rect(surface, pal.INK, self._stop.inflate(-s(31), -s(34)))
        self._button(surface, self._minus, "-")
        self._button(surface, self._plus, "+")

        volume = self.player.volume
        edge = pal.LIME if self.volume_dial else pal.EDGE
        pygame.draw.rect(surface, pal.PANEL, self._volume, border_radius=s(4))
        pygame.draw.rect(surface, edge, self._volume, 1, border_radius=s(4))
        surface.blit(label(self.font_small, "VOL", pal.ICE),
                     (self._meter.left, self._volume.top + s(6)))
        percent = label(self.font_small, f"{volume}%", pal.INK)
        surface.blit(percent, percent.get_rect(topright=(self._meter.right, self._volume.top + s(6))))
        surface.fill(pal.EDGE, self._meter)
        if volume:
            filled = self._meter.copy()
            filled.width = max(1, round(filled.width * volume / 100))
            surface.fill(pal.LIME, filled)

    def draw(self, surface):
        if self._background is None or self._background.get_size() != surface.get_size():
            self._layout(surface.get_size())
        surface.blit(self._background, (0, 0))
        station = next((item for item in STATIONS if item.url == self.player.url),
                       STATIONS[self.selected])
        self._draw_now_playing(surface, station)
        self._draw_transport(surface)

        for index, (tile, item) in enumerate(zip(self._tiles, STATIONS)):
            selected = index == self.selected
            fill = pal.mix(pal.PANEL, item.accent, 0.15) if selected else pal.PANEL
            surface.fill(fill, tile)
            pal.bevel(surface, tile, item.accent if selected else pal.EDGE, s(4))
            x = tile.x + s(8)
            surface.blit(label(self.font_station, item.name), (x, tile.y + s(4)))
            surface.blit(label(self.font_small, item.genre, item.accent), (x, tile.y + s(22)))
            if item.url == self.player.url:
                colour = pal.OK if self.player.status == "playing" else pal.WARN
                pygame.draw.circle(surface, colour, (tile.right - s(9), tile.y + s(29)), s(3))

    def draw_pomodoro(self, surface, time_left, mode):
        minutes, seconds = divmod(max(0, int(time_left)), 60)
        colour = pal.WARN if mode == "work" else pal.OK
        text = label(self.font_small, f"{minutes:02d}:{seconds:02d}", colour)
        surface.blit(text, text.get_rect(bottomright=(surface.get_width() - s(9),
                                                     surface.get_height() - s(5))))
