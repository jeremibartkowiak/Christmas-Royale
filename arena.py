from __future__ import annotations

import pygame

from assets import load_image
from camera import Camera
from effects import SnowEffect
from entities import Player
from loot import Chest, Pickup
from maps import GROUND_TEXTURES
from objects import GameObject
from scene import Scene
from settings import VIRTUAL_W, VIRTUAL_H, GRID_STEP, GRID_COLOR, BACKGROUND_COLOR
from ui import Crosshair, EscMenu, Hud, KillFeed
from weapons import Gun, Tracer


class ArenaScene(Scene):
    """Wspólna baza scen z walką (Debug, Deathmatch...): gracz, strzelanie, kamera, HUD, kill feed
    i menu ESC (wstrzymuje grę). Podklasa musi w `__init__` ustawić `self.player`, `self.camera`
    i `self.objects`, a także zaimplementować `update_world`."""

    def __init__(self, app):
        super().__init__(app)
        self.player: Player
        self.camera: Camera
        self.player_alive = True
        self.objects: list[GameObject] = []
        self.pickups: list[Pickup] = []
        self.tracers: list[Tracer] = []
        self.kill_feed = KillFeed()
        self.hud = Hud()
        self.crosshair = Crosshair()
        self.esc_menu = EscMenu()
        self.esc_menu_open = False
        self.show_grid = True
        self.ground_texture: pygame.Surface | None = None
        self.snow_effect: SnowEffect | None = None
        self.zoom = getattr(getattr(app, "account", None), "camera_zoom", 1.0)
        self._world_surf = (
            None if abs(self.zoom - 1.0) < 0.01
            else pygame.Surface((round(VIRTUAL_W / self.zoom), round(VIRTUAL_H / self.zoom)))
        )
        self.fire_pressed = False
        self.alt_fire_pressed = False

    def setup_ground(self, map_id: str, tile_size: tuple[int, int] = (256, 256)) -> None:
        """Konfiguruje teksturę ziemi i opcjonalny efekt padającego śniegu na podstawie `map_id`."""
        _, path, has_snow = GROUND_TEXTURES.get(map_id, GROUND_TEXTURES["classic"])
        self.ground_texture = load_image(path, max_size=tile_size, keep_aspect=True) if path else None
        self.show_grid = self.ground_texture is None
        self.snow_effect = SnowEffect() if has_snow else None

    def _apply_weapon_skin(self, gun: Gun) -> None:
        acc = getattr(self.app, "account", None)
        if acc is not None and gun.name in acc.equipped_weapon_skins:
            gun.set_color(acc.weapon_color(gun.name, (200, 200, 200)))

    def _make_player(self, x: float, y: float, guns: list[Gun] | None = None) -> Player:
        acc = getattr(self.app, "account", None)
        name = acc.name if acc is not None else "Player1"
        color = acc.player_color() if acc is not None else (40, 90, 255)
        player = Player(x, y, name=name, guns=guns, color=color)
        for gun in player.inventory.guns:
            self._apply_weapon_skin(gun)
        return player

    # --- zdarzenia ---
    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.esc_menu_open = not self.esc_menu_open
            self.fire_pressed = False
            self.alt_fire_pressed = False
            return
        if self.esc_menu_open:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                if self.esc_menu.button_at(self.app.mouse_virtual_pos()) == "leave":
                    self.app.go_to_menu()
            return
        if not self.player_alive:
            self.handle_dead_event(event)
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_r:
            if self.player.gun is not None:
                self.player.gun.start_reload()
        elif event.type == pygame.KEYDOWN and event.key == pygame.K_g:
            self._drop_active_weapon()
        elif event.type == pygame.KEYDOWN and pygame.K_1 <= event.key <= pygame.K_9:
            self.player.inventory.select_slot(event.key - pygame.K_1)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.fire_pressed = True  # kliknięcie w tej klatce (dla broni półautomatycznych)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 3:
            self.alt_fire_pressed = True  # PPM (atak specjalny, np. pchnięcie nożem)

    def handle_dead_event(self, event: pygame.event.Event) -> None:
        """Zdarzenia, gdy gracz nie żyje (np. przyciski ekranu eliminacji)."""

    def mouse_world_pos(self) -> pygame.Vector2:
        """Pozycja kursora w świecie: okno -> wirtualny ekran 1920x1080 -> świat (z zoomem i kamerą)."""
        self.camera.zoom = self.zoom
        return self.app.mouse_virtual_pos() / self.zoom + self.camera.offset

    # --- walka ---
    def _targets(self) -> list[GameObject]:
        """Obiekty, które mogą zostać trafione (świat + żywy gracz)."""
        return self.objects + [self.player] if self.player_alive else list(self.objects)

    def _handle_shot(self, result, gun: Gun, shooter: GameObject) -> None:
        tracer, hit = result
        self.tracers.append(tracer)
        if hit is None or hit.health is None or hit.health.is_dead:
            return
        if hit.protection is not None and hit.protection.active:
            return  # ochrona po spawnie pochłania strzał
        hit.health.take_damage(gun.damage)
        if hit.health.is_dead:
            self._on_death(hit, gun, shooter)

    def _on_death(self, obj: GameObject, gun: Gun, killer: GameObject) -> None:
        if obj.name:
            self.kill_feed.add(killer.name, gun.name, obj.name)
        if obj is self.player:
            self.player_alive = False
        elif obj in self.objects:
            self.objects.remove(obj)  # bot / niszczalny obiekt znika

    def _free_drop_pos(self, preferred: pygame.Vector2, fallback: pygame.Vector2) -> pygame.Vector2:
        """Unika upuszczania przedmiotu wewnątrz ściany/przeszkody."""
        probe = pygame.Rect(0, 0, Pickup.FRAME_SIZE, Pickup.FRAME_SIZE)
        probe.center = (round(preferred.x), round(preferred.y))
        if any(o.collidable and probe.colliderect(o.rect) for o in self.objects):
            return pygame.Vector2(fallback)
        return preferred

    def _chest_drop_pos(self, chest: Chest, toward: pygame.Vector2) -> pygame.Vector2:
        """Szuka wolnego miejsca w stronę gracza (bez nachodzenia na ściany/skrzynię)."""
        delta = toward - chest.pos
        base_dir = delta.normalize() if delta.length_squared() > 0 else pygame.Vector2(0, 1)
        probe = pygame.Rect(0, 0, Pickup.FRAME_SIZE, Pickup.FRAME_SIZE)
        for angle in (0, 45, -45, 90, -90, 135, -135, 180):
            cand = chest.pos + base_dir.rotate(angle) * 65
            probe.center = (round(cand.x), round(cand.y))
            if not any(o.collidable and probe.colliderect(o.rect) for o in self.objects):
                return cand
        return pygame.Vector2(toward)

    def _drop_active_weapon(self) -> None:
        if self.player.gun is None or not self.player.gun.droppable:
            return
        gun = self.player.inventory.drop_active()
        if gun is None:
            return
        drop_pos = self._free_drop_pos(self.player.pos + gun.direction * 45, fallback=self.player.pos)
        self.pickups.append(Pickup(drop_pos.x, drop_pos.y, gun, pickup_delay=0.6))

    def _update_player(self, dt: float) -> None:
        keys = pygame.key.get_pressed()
        firing = pygame.mouse.get_pressed()[0]
        moving = bool(keys[pygame.K_w] or keys[pygame.K_a] or keys[pygame.K_s] or keys[pygame.K_d])
        self.player.update(dt, keys, self.objects)
        self.player.aim_at(self.mouse_world_pos())
        if self.player.gun is not None:
            self.player.gun.update(dt)
            result = self.player.shoot(self._targets(), firing, self.fire_pressed,
                                       alt_pressed=self.alt_fire_pressed)
            if result:
                self._handle_shot(result, self.player.gun, self.player)
        if self.player.protection is not None:
            self.player.protection.update(dt, moving or firing or self.fire_pressed or self.alt_fire_pressed)

    # --- aktualizacja ---
    def update_world(self, dt: float) -> None:
        raise NotImplementedError

    def _shows_crosshair(self) -> bool:
        return self.player_alive and not self.esc_menu_open

    def update(self, dt: float) -> None:
        pygame.mouse.set_visible(not self._shows_crosshair())
        if self.esc_menu_open:
            return  # menu ESC wstrzymuje grę
        self.update_world(dt)
        self.fire_pressed = False
        self.alt_fire_pressed = False
        self._update_loot(dt)
        for tracer in self.tracers:
            tracer.update(dt)
        self.tracers = [t for t in self.tracers if t.alive]
        self.kill_feed.update(dt)
        spread = self.player.gun.current_spread(self.player.move_state) if self.player.gun is not None else 0.0
        self.crosshair.update(dt, spread)
        prev_cam = pygame.Vector2(self.camera.pos)
        self.camera.update(dt, self.player.pos)
        if self.snow_effect is not None:
            self.snow_effect.update(dt, self.camera.pos - prev_cam)

    def _update_loot(self, dt: float) -> None:
        holding_e = self.player_alive and pygame.key.get_pressed()[pygame.K_e]
        for obj in self.objects:
            if isinstance(obj, Chest):
                loot = obj.update_interaction(dt, self.player.pos, holding_e, actor=self.player)
                if loot is not None:
                    drop_pos = self._chest_drop_pos(obj, self.player.pos)
                    self.pickups.append(Pickup(drop_pos.x, drop_pos.y, loot, pickup_delay=0.25))
        for pickup in list(self.pickups):
            pickup.update(dt)
            if self.player_alive and pickup.can_pickup and self.player.rect.colliderect(pickup.rect):
                if isinstance(pickup.item, Gun):
                    if not self.player.inventory.add(pickup.item):
                        continue  # pełny ekwipunek (5 przedmiotów) - zostaw na ziemi
                    self._apply_weapon_skin(pickup.item)
                self.pickups.remove(pickup)

    # --- rysowanie ---
    def _draw_grid(self, surface: pygame.Surface, offset: pygame.Vector2) -> None:
        """Tymczasowa siatka (greybox), żeby było widać ruch kamery po nieograniczonym świecie."""
        sw, sh = surface.get_size()
        ox, oy = round(offset.x), round(offset.y)
        for x in range(-(ox % GRID_STEP), sw, GRID_STEP):
            pygame.draw.line(surface, GRID_COLOR, (x, 0), (x, sh))
        for y in range(-(oy % GRID_STEP), sh, GRID_STEP):
            pygame.draw.line(surface, GRID_COLOR, (0, y), (sw, y))

    def draw_tiled_floor(self, surface: pygame.Surface, offset: pygame.Vector2,
                         texture: pygame.Surface, bounds: pygame.Rect | None = None) -> None:
        """Kafelkuje teksturę podłoża w widocznym obszarze kamery (opcjonalnie w granicach `bounds`)."""
        sw, sh = surface.get_size()
        tw, th = texture.get_size()
        ox, oy = round(offset.x), round(offset.y)
        old_clip = None
        if bounds is not None:
            old_clip = surface.get_clip()
            surface.set_clip(bounds.move(-ox, -oy))
        for x in range(-(ox % tw), sw, tw):
            for y in range(-(oy % th), sh, th):
                surface.blit(texture, (x, y))
        if old_clip is not None:
            surface.set_clip(old_clip)

    def draw_floor(self, surface: pygame.Surface, offset: pygame.Vector2) -> None:
        """Hak dla podklas: rysowanie podłoża pod siatką."""

    def draw_overlay(self, surface: pygame.Surface, mouse: pygame.Vector2) -> None:
        """Hak dla podklas: elementy UI rysowane na wierzchu HUD-u (np. ekran eliminacji, czas meczu)."""

    def _present_world(self, world_surf: pygame.Surface, target: pygame.Surface) -> None:
        if world_surf is not target:
            pygame.transform.smoothscale(world_surf, (VIRTUAL_W, VIRTUAL_H), target)

    def draw(self, surface: pygame.Surface) -> None:
        self.camera.zoom = self.zoom
        world_surf = self._world_surf if self._world_surf is not None else surface
        world_surf.fill(BACKGROUND_COLOR)
        offset = self.camera.offset
        self.draw_floor(world_surf, offset)
        if self.show_grid:
            self._draw_grid(world_surf, offset)
        for pickup in self.pickups:
            pickup.draw(world_surf, offset)
        for obj in self.objects:
            obj.draw(world_surf, offset)
        if self.player_alive:
            self.player.draw(world_surf, offset)
            for obj in self.objects:
                if isinstance(obj, Chest):
                    obj.draw_prompt(world_surf, offset, self.player.pos)
        for tracer in self.tracers:
            tracer.draw(world_surf, offset)
        self._present_world(world_surf, surface)
        if self.snow_effect is not None:
            self.snow_effect.draw(surface)
        self.hud.draw(surface, self.player)
        self.kill_feed.draw(surface)
        mouse = self.app.mouse_virtual_pos()
        self.draw_overlay(surface, mouse)
        if self._shows_crosshair():
            self.crosshair.draw(surface, mouse)
        if self.esc_menu_open:
            self.esc_menu.draw(surface, mouse)
