"""Ładowanie i cache'owanie tekstur .png z automatycznym zachowaniem proporcji i fallbackiem."""
from __future__ import annotations

import os

import pygame

_IMAGE_CACHE: dict[tuple[str, tuple[int, int] | None, bool, int], pygame.Surface | None] = {}

# Ikony broni do KillFeedu i HUD-u (nazwa broni -> ścieżka do .png)
WEAPON_ICONS: dict[str, str] = {
    "AK-47": os.path.join("assets", "weapons", "icon_ak47.png"),
    "Glock-17": os.path.join("assets", "weapons", "icon_glock17.png"),
    "AWP": os.path.join("assets", "weapons", "icon_awp.png"),
    "Knife": os.path.join("assets", "weapons", "icon_knife.png"),
}


def load_image(path: str, max_size: tuple[int, int] | None = None,
               keep_aspect: bool = True, outline: int = 0) -> pygame.Surface | None:
    """Wczytuje plik .png z kanałem alfa. Jeśli plik nie istnieje, zwraca None (fallback na greybox)."""
    key = (path, max_size, keep_aspect, outline)
    if key in _IMAGE_CACHE:
        return _IMAGE_CACHE[key]
    if not path or not os.path.isfile(path):
        _IMAGE_CACHE[key] = None
        return None
    try:
        img = pygame.image.load(path).convert_alpha()
    except pygame.error:
        _IMAGE_CACHE[key] = None
        return None
    if max_size is not None:
        mw, mh = max_size
        if keep_aspect:
            iw, ih = img.get_size()
            scale = min(mw / max(1, iw), mh / max(1, ih))
            target = (max(1, round(iw * scale)), max(1, round(ih * scale)))
        else:
            target = (mw, mh)
        img = pygame.transform.smoothscale(img, target)
    if outline > 0:
        img = add_outline(img, thickness=outline)
    _IMAGE_CACHE[key] = img
    return img


def get_weapon_icon(weapon_name: str, max_size: tuple[int, int]) -> pygame.Surface | None:
    path = WEAPON_ICONS.get(weapon_name)
    return load_image(path, max_size=max_size, keep_aspect=True) if path else None


def add_outline(surface: pygame.Surface, thickness: int = 3,
                color: tuple[int, int, int] = (0, 0, 0)) -> pygame.Surface:
    """Dodaje obrys o grubości `thickness` px wokół nieprzezroczystych pikseli (w pamięci, bez zmiany .png)."""
    if thickness <= 0:
        return surface
    w, h = surface.get_size()
    out = pygame.Surface((w + 2 * thickness, h + 2 * thickness), pygame.SRCALPHA)
    mask_surf = pygame.mask.from_surface(surface).to_surface(
        setcolor=(*color, 255), unsetcolor=(0, 0, 0, 0)
    )
    t2 = thickness * thickness
    for dx in range(-thickness, thickness + 1):
        for dy in range(-thickness, thickness + 1):
            if dx * dx + dy * dy <= t2:
                out.blit(mask_surf, (thickness + dx, thickness + dy))
    out.blit(surface, (thickness, thickness))
    return out


_TEXT_CACHE: dict[tuple[int, str, tuple[int, int, int], int], pygame.Surface] = {}


def render_outlined_text(font: pygame.font.Font, text: str, color: tuple[int, int, int],
                         outline: int = 3,
                         outline_color: tuple[int, int, int] = (0, 0, 0)) -> pygame.Surface:
    """Renderuje tekst z czarnym obrysem o grubości `outline` px (z cache'em)."""
    key = (id(font), text, color, outline)
    if key in _TEXT_CACHE:
        return _TEXT_CACHE[key]
    if len(_TEXT_CACHE) > 256:
        _TEXT_CACHE.clear()
    fg = font.render(text, True, color)
    bg = font.render(text, True, outline_color)
    w, h = fg.get_size()
    out = pygame.Surface((w + 2 * outline, h + 2 * outline), pygame.SRCALPHA)
    o2 = outline * outline
    for dx in range(-outline, outline + 1):
        for dy in range(-outline, outline + 1):
            if dx * dx + dy * dy <= o2:
                out.blit(bg, (outline + dx, outline + dy))
    out.blit(fg, (outline, outline))
    _TEXT_CACHE[key] = out
    return out
