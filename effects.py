"""Efekty wizualne w przestrzeni ekranu (np. padający śnieg na mapach śnieżnych)."""
from __future__ import annotations

import math
import os
import random

import pygame

from assets import load_image
from settings import VIRTUAL_W, VIRTUAL_H


class SnowEffect:
    """Lekka warstwa padającego śniegu (stała pula płatków na ekranie 1920x1080)."""

    FLAKE_COUNT = 110  # tymczasowo do decyzji Użytkownika
    PARALLAX = 0.25  # lekka reakcja na ruch kamery
    SPRITE_SIZES = (12, 16, 22, 28)  # rozmiary przeskalowanego `snowing.png`

    def __init__(self):
        self.time = 0.0
        path = os.path.join("assets", "particles", "snowing.png")
        self.sprites: list[pygame.Surface] = [
            s for sz in self.SPRITE_SIZES
            if (s := load_image(path, max_size=(sz, sz), keep_aspect=True)) is not None
        ]
        self.flakes: list[list[float]] = []  # [x, y, speed_y, wind_x, size_idx, phase]
        for _ in range(self.FLAKE_COUNT):
            self.flakes.append([
                random.uniform(0, VIRTUAL_W),
                random.uniform(0, VIRTUAL_H),
                random.uniform(75, 165),
                random.uniform(-28, 18),
                random.randrange(len(self.SPRITE_SIZES)),
                random.uniform(0, math.tau),
            ])

    def update(self, dt: float, camera_delta: pygame.Vector2) -> None:
        self.time += dt
        px = camera_delta.x * self.PARALLAX
        py = camera_delta.y * self.PARALLAX
        for f in self.flakes:
            sway = math.sin(self.time * 2.0 + f[5]) * 18.0
            f[0] = (f[0] + (f[3] + sway) * dt - px) % VIRTUAL_W
            f[1] = (f[1] + f[2] * dt - py) % VIRTUAL_H

    def draw(self, surface: pygame.Surface) -> None:
        if self.sprites:
            for f in self.flakes:
                sprite = self.sprites[int(f[4])]
                surface.blit(sprite, (round(f[0]), round(f[1])))
        else:
            for f in self.flakes:
                radius = max(2, self.SPRITE_SIZES[int(f[4])] // 6)
                pygame.draw.circle(surface, (240, 248, 255), (round(f[0]), round(f[1])), radius)
