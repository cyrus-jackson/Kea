"""The Nexus music receiver, with live station presets and hardware controls."""

from pathlib import Path

import pygame

from config import SCREEN_HEIGHT
from states.base_state import State
from ui import palette as pal


STATIONS = (
    ("Top 40", "Pop hits", "antenne 1", "https://streams.antenne1.de/top40/livestream2.mp3"),
    ("Indie Pop Rocks!", "Indie pop and rock", "SomaFM", "https://ice5.somafm.com/indiepop-128-mp3"),
    ("Classic Rock", "Rock favourites", "antenne 1", "https://streams.antenne1.de/rock/livestream2.mp3"),
    ("Underground 80s", "Synthpop and new wave", "SomaFM", "https://ice5.somafm.com/u80s-128-mp3"),
)
SPRITE = Path(__file__).resolve().parents[2] / "assets" / "sprites" / "radio" / "receiver.png"


def s(value):
    return max(1, int(value * SCREEN_HEIGHT / 480.0))


class RadioState(State):
    def __init__(self, manager):
        super().__init__(manager)
        self.player = manager.radio
        self.selected = 0
        self.t = 0.0
        self.font_title = pygame.font.Font(None, s(43))
        self.font_station = pygame.font.Font(None, s(29))
        self.font_row = pygame.font.Font(None, s(22))
        self.font_small = pygame.font.Font(None, s(17))
        self._background = None
        self._frames = self._load_frames()
        self._rows = []
        self._controls = []
        self._back = pygame.Rect(0, 0, 0, 0)

    def _load_frames(self):
        try:
            sheet = pygame.image.load(SPRITE).convert_alpha()
        except (OSError, pygame.error):
            return []
        tile = sheet.get_width() // 4
        return [pygame.transform.smoothscale(
            sheet.subsurface((col * tile, row * tile, tile, tile)), (s(112), s(112))
        ) for row in range(4) for col in range(4)]

    def move_cursor(self, direction):
        self.selected = (self.selected + direction) % len(STATIONS)

    def activate(self):
        url = STATIONS[self.selected][3]
        if self.player.url == url:
            self.player.stop()
        else:
            self.player.play(url)
        return True

    def on_green_button(self):
        self.player.play(STATIONS[self.selected][3])
        return True

    def on_red_button(self):
        self.player.stop()
        return True

    def handle_events(self, events):
        for event in events:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
                self.activate()
            elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                if self._back.collidepoint(event.pos):
                    self.manager.change_state("nexus")
                    return
                for index, row in enumerate(self._rows):
                    if row.collidepoint(event.pos):
                        self.selected = index
                        self.on_green_button()
                        break
                for rect, _, _, action in self._controls:
                    if rect.collidepoint(event.pos):
                        action()
                        break

    def update(self, dt):
        self.t += dt

    def _text(self, surface, font, text, colour, pos):
        surface.blit(pal.glow_text(font, text, colour, radius=1, core=colour), pos)

    def _layout(self, size):
        width, _ = size
        content = min(width - s(24), s(520))
        x = (width - content) // 2
        self._panel = pygame.Rect(x, s(64), content, s(140))
        self._back = pygame.Rect(x + content - s(60), s(16), s(60), s(36))
        self._rows = [pygame.Rect(x, s(234 + i * 41), content, s(36))
                      for i in range(len(STATIONS))]
        gap = s(8)
        button_width = (content - gap) // 2
        self._controls = [
            (pygame.Rect(x, s(404), button_width, s(35)), "PLAY", pal.OK, self.on_green_button),
            (pygame.Rect(x + button_width + gap, s(404), content - button_width - gap, s(35)),
             "STOP", pal.DANGER, self.on_red_button),
        ]
        background = pygame.Surface(size)
        background.fill(pal.VOID)
        for gx in range(s(10), width, s(24)):
            pygame.draw.line(background, pal.VOID_HI, (gx, 0), (gx, size[1]))
        background.fill(pal.PANEL, self._panel)
        pal.bevel(background, self._panel, pal.EDGE, s(7))
        pal.bevel(background, self._back, pal.EDGE, s(5))
        self._text(background, self.font_title, "RADIO", pal.CYAN, (x, s(12)))
        self._text(background, self.font_small, "HOME", pal.INK, (self._back.left + s(9), s(25)))
        self._text(background, self.font_small, "STATIONS", pal.ICE, (x, s(209)))
        self._background = background

    def draw(self, surface):
        if self._background is None or self._background.get_size() != surface.get_size():
            self._layout(surface.get_size())
        surface.blit(self._background, (0, 0))

        panel = self._panel
        active = next((i for i, station in enumerate(STATIONS) if station[3] == self.player.url), None)
        name, _, provider, _ = STATIONS[self.selected if active is None else active]
        status = self.player.status
        status_colour = {"playing": pal.OK, "connecting": pal.WARN, "error": pal.DANGER}.get(status, pal.ICE)
        if self._frames:
            frame = int(self.t * 8) % len(self._frames) if status == "playing" else 0
            art = self._frames[frame]
            surface.blit(art, (panel.right - art.get_width() - s(4), panel.y + s(5)))
        self._text(surface, self.font_small, provider, pal.ICE, (panel.x + s(12), panel.y + s(15)))
        self._text(surface, self.font_station, name, pal.INK, (panel.x + s(12), panel.y + s(38)))
        pygame.draw.circle(surface, status_colour, (panel.left + s(18), panel.bottom - s(25)), s(3))
        self._text(surface, self.font_small, self.player.message, pal.INK,
                   (panel.x + s(26), panel.bottom - s(37)))

        for index, row in enumerate(self._rows):
            selected = index == self.selected
            edge = pal.CYAN if selected else pal.EDGE
            surface.fill(pal.PANEL_HI if selected else pal.PANEL, row)
            pal.bevel(surface, row, edge, s(4))
            if selected:
                surface.fill(pal.CYAN, (row.x + s(2), row.y + s(7), s(2), row.h - s(14)))
            name, genre, _, _ = STATIONS[index]
            self._text(surface, self.font_row, name, pal.INK, (row.x + s(9), row.y + s(7)))
            if index == active:
                genre = "ON AIR" if status == "playing" else "TUNING"
            colour = status_colour if index == active else pal.ICE
            label = pal.glow_text(self.font_small, genre, colour, radius=1, core=colour)
            if self.font_row.size(name)[0] + label.get_width() + s(25) <= row.width:
                surface.blit(label, (row.right - label.get_width() - s(7), row.y + s(10)))

        for rect, label, colour, _ in self._controls:
            surface.fill(pal.mix(pal.PANEL, colour, 0.12), rect)
            pal.bevel(surface, rect, colour, s(5))
            text = pal.glow_text(self.font_row, label, pal.INK, radius=1, core=pal.INK)
            surface.blit(text, text.get_rect(center=rect.center))

    def draw_pomodoro(self, surface, time_left, mode):
        minutes, seconds = divmod(max(0, int(time_left)), 60)
        colour = pal.WARN if mode == "work" else pal.OK
        text = pal.glow_text(self.font_small, f"{minutes:02d}:{seconds:02d}", colour, radius=1)
        surface.blit(text, text.get_rect(bottomright=(surface.get_width() - s(9), surface.get_height() - s(5))))
