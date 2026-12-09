import math

import pygame

from settings import VIRTUAL_W, VIRTUAL_H


class Camera:
    """Kamera z płynnym podążaniem (lerp niezależny od FPS). Pozycja = środek widoku w świecie."""

    FOLLOW_SPEED = 6.0  # im wyżej, tym ciaśniej kamera trzyma gracza

    def __init__(self, target_pos: pygame.Vector2, zoom: float = 1.0):
        self.pos = pygame.Vector2(target_pos)
        self.zoom = zoom

    @property
    def view_size(self) -> tuple[int, int]:
        return (round(VIRTUAL_W / self.zoom), round(VIRTUAL_H / self.zoom))

    @property
    def offset(self) -> pygame.Vector2:
        """Lewy górny róg widoku w współrzędnych świata."""
        vw, vh = self.view_size
        return self.pos - pygame.Vector2(vw / 2, vh / 2)

    def update(self, dt: float, target_pos: pygame.Vector2) -> None:
        t = 1 - math.exp(-self.FOLLOW_SPEED * dt)
        self.pos += (target_pos - self.pos) * t
