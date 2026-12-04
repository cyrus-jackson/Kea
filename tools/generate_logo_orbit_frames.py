#!/usr/bin/env python3
"""Generate seamless PNG frames for the Kea K orbital logo."""

from __future__ import annotations

import argparse
import math
import os
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame


def make_orb(radius: int) -> pygame.Surface:
    """Draw a small period-printed reactor sphere with antialiased edges."""
    scale = 4
    size = (radius * 2 + 12) * scale
    center = size // 2
    orb = pygame.Surface((size, size), pygame.SRCALPHA)

    pygame.draw.circle(orb, (58, 10, 48, 215), (center + 4 * scale, center + 4 * scale), radius * scale)
    pygame.draw.circle(orb, (255, 239, 193, 255), (center, center), radius * scale)
    pygame.draw.circle(orb, (244, 73, 8, 255), (center, center), (radius - 3) * scale)
    pygame.draw.circle(
        orb,
        (210, 42, 12, 165),
        (center + 5 * scale, center + 7 * scale),
        max(1, radius - 10) * scale,
    )
    pygame.draw.circle(
        orb,
        (248, 83, 8, 255),
        (center - 3 * scale, center - 4 * scale),
        max(1, radius - 9) * scale,
    )
    pygame.draw.circle(
        orb,
        (255, 248, 210, 255),
        (center - radius // 3 * scale, center - radius // 3 * scale),
        max(3, radius // 5) * scale,
    )

    return pygame.transform.smoothscale(orb, (size // scale, size // scale))


def orbit_point(index: int, frame_count: int, width: int, height: int) -> tuple[int, int, int]:
    """Return a point on the logo ellipse; no duplicate closing frame."""
    angle = 2.0 * math.pi * index / frame_count
    ratio = width / 1254.0
    cx, cy = 620.0 * ratio, 576.0 * ratio
    major, minor = 550.0 * ratio, 255.0 * ratio
    rotation = -0.145

    x = cx + major * math.cos(angle) * math.cos(rotation) - minor * math.sin(angle) * math.sin(rotation)
    y = cy + major * math.cos(angle) * math.sin(rotation) + minor * math.sin(angle) * math.cos(rotation)

    # The front half is subtly larger, adding depth without changing the path.
    radius = round((42.0 + 7.0 * ((math.sin(angle) + 1.0) / 2.0)) * ratio)
    return round(x), round(y), radius


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("base", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--frames", type=int, default=24)
    args = parser.parse_args()

    if args.frames < 8:
        raise SystemExit("Use at least 8 frames for a smooth loop")

    pygame.init()
    pygame.display.set_mode((1, 1))
    base = pygame.image.load(args.base).convert_alpha()
    width, height = base.get_size()
    if width != height:
        raise SystemExit("Expected a square logo base")

    args.output.mkdir(parents=True, exist_ok=True)
    for index in range(args.frames):
        frame = base.copy()
        x, y, radius = orbit_point(index, args.frames, width, height)
        orb = make_orb(radius)
        frame.blit(orb, (x - orb.get_width() // 2, y - orb.get_height() // 2))
        pygame.image.save(frame, args.output / f"frame-{index:02d}.png")

    pygame.quit()


if __name__ == "__main__":
    main()
