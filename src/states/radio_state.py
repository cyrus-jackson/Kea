"""Radio deck with live player state and music-reactive city lighting."""

import math
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

import pygame

from config import SCREEN_HEIGHT
from states.base_state import State
from ui import palette as pal
from ui.radio_street import CITY_SIZE, RadioStreet


class Station(NamedTuple):
    name: str
    genre: str
    provider: str
    url: str
    accent: tuple
    has_tracks: bool = True
    loop: bool = False


ASSETS = Path(__file__).resolve().parents[2] / "assets"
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
    Station("Rainy Day", "Rain sounds", "myNoise",
            "https://rainyday-mynoise.radioca.st/stream", pal.ICE, has_tracks=False),
    Station("Coffee Shop", "Cafe chatter", "Kea Soundscapes",
            str(ASSETS / "audio" / "radio" / "coffee-shop.ogg"), pal.GOLD,
            has_tracks=False, loop=True),
)
ART = ASSETS / "sprites" / "radio"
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
        self._city = self._load_city()
        self._glows = self._load_glows()
        self._street = (RadioStreet(self._city.get_width(), ART / "night-walkers.png")
                        if self._city is not None else None)
        self._light = self._afterglow = self._pulse = 0.0
        self._track = None
        self._track_since = 0.0

    def _load_city(self):
        try:
            image = pygame.image.load(ART / "night-district.png").convert()
        except (OSError, pygame.error):
            return None
        return pygame.transform.smoothscale(image, (s(CITY_SIZE), s(CITY_SIZE)))

    def _load_glows(self):
        try:
            sheet = pygame.image.load(ART / "night-lights.png").convert_alpha()
        except (OSError, pygame.error):
            return ()
        tile = sheet.get_height()
        if not tile or sheet.get_width() != tile * 3:
            return ()
        return tuple(pygame.transform.smoothscale(
            sheet.subsurface((col * tile, 0, tile, tile)), (s(CITY_SIZE), s(CITY_SIZE))
        ) for col in range(3))

    def enter(self):
        self.player.meter_enabled = self._city is not None and bool(self._glows)

    def exit(self):
        self.player.meter_enabled = False
        self._light = self._afterglow = self._pulse = 0.0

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
        station = STATIONS[self.selected]
        self.player.play(station.url, loop=station.loop)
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
        level = self.player.audio_level
        response = 0.045 if level > self._light else 0.17
        self._light += (level - self._light) * -math.expm1(-dt / response)
        self._afterglow += (level - self._afterglow) * -math.expm1(-dt / 0.36)
        hit = min(1.0, 3.25 * max(0.0, self._light - self._afterglow))
        self._pulse = max(hit, self._pulse * math.exp(-dt / 0.17))

    def _layout(self, size):
        width, height = size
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
        station_top = s(308)
        column_gap, row_gap = s(7), s(4)
        rows = (len(STATIONS) + 1) // 2
        tile_width = (content - column_gap) // 2
        tile_height = min(s(41), (height - station_top - s(10) - row_gap * (rows - 1)) // rows)
        self._tiles = [
            pygame.Rect(x + (index % 2) * (tile_width + column_gap),
                        station_top + (index // 2) * (tile_height + row_gap),
                        content if index == len(STATIONS) - 1 and index % 2 == 0 else tile_width,
                        tile_height)
            for index in range(len(STATIONS))
        ]
        self._stage = pygame.Rect(self._hero.right - s(11) - s(CITY_SIZE), self._hero.y + s(41),
                                 s(CITY_SIZE), s(CITY_SIZE))
        self._text_width = (self._stage.left - self._hero.left - s(20) if self._city is not None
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
            "playing": ("LOOP" if station.loop else "LIVE", pal.OK),
            "connecting": ("TUNING", pal.WARN),
            "error": ("OFFLINE", pal.HOT),
        }.get(status, ("READY", pal.ICE))
        text = label(self.font_small, badge, colour)
        badge_rect = text.get_rect(topright=(panel.right - s(13), panel.y + s(12)))
        pygame.draw.rect(surface, pal.dim(colour, 0.83), badge_rect.inflate(s(13), s(7)),
                         border_radius=s(3))
        surface.blit(text, badge_rect)

        if status != "playing":
            track = (station.genre, self.player.message or "Select a station to listen")
        elif not station.has_tracks:
            track = (station.genre, "")
        elif self.player.title:
            track = (self.player.title, self.player.artist)
        else:
            track = (station.genre, self.player.artist or "Track info unavailable")
        if track != self._track:
            self._track, self._track_since = track, self.t
        self._marquee(surface, self.font_track, track[0], pal.INK, x, panel.y + s(48))
        if track[1]:
            self._marquee(surface, self.font_small, track[1], pal.ICE, x, panel.y + s(87))
        surface.blit(label(self.font_small, station.provider, pal.INK_DIM),
                     (x, panel.bottom - s(27)))

        if self._city is not None:
            stage = self._stage
            surface.blit(self._city, stage.topleft)
            # The warm lamps pick up transients, the cyan facade follows
            # loudness, and the wet ground keeps a longer afterglow.
            levels = (0.32 * self._light + 0.68 * self._pulse,
                      0.82 * self._light + 0.18 * self._afterglow,
                      0.24 * self._pulse + 0.76 * self._afterglow)
            for glow, level in zip(self._glows, levels):
                alpha = round(255 * level)
                if alpha:
                    glow.set_alpha(alpha)
                    surface.blit(glow, stage.topleft)
            self._street.draw(surface, stage, self.t)
            pygame.draw.rect(surface, outline, stage, 1)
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
            genre = label(self.font_small, item.genre, item.accent)
            surface.blit(genre, (x, tile.bottom - genre.get_height() - s(5)))
            if item.url == self.player.url:
                colour = pal.OK if self.player.status == "playing" else pal.WARN
                pygame.draw.circle(surface, colour, (tile.right - s(9), tile.bottom - s(11)), s(3))

    def draw_pomodoro(self, surface, time_left, mode):
        minutes, seconds = divmod(max(0, int(time_left)), 60)
        colour = pal.WARN if mode == "work" else pal.OK
        text = label(self.font_small, f"{minutes:02d}:{seconds:02d}", colour)
        surface.blit(text, text.get_rect(bottomright=(surface.get_width() - s(9),
                                                     surface.get_height() - s(5))))
