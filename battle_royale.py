from __future__ import annotations

import random

import pygame

from account import MATCH_REWARD_TOKENS
from arena import ArenaScene
from bot_ai import AIBot
from camera import Camera
from entities import Player
from loot import Chest, Pickup
from maps import ArenaMap, make_br_arena
from objects import GameObject, Obstacle
from settings import VIRTUAL_W, VIRTUAL_H
from ui import BattleRoyaleEndScreen, BattleRoyaleHud
from weapons import Gun, make_knife, raycast, roll_weapon
from zone import StormZone


class BattleRoyaleScene(ArenaScene):
    """Battle Royale (singleplayer): 1 gracz + 99 botów na wielkiej mapie, start bez broni,
    losowy loot ze skrzyń (`Weapons Pool`), fioletowy storm i 1 życie."""

    PLAYER_COUNT = 100
    FLOOR_COLOR = (34, 42, 58)
    CELL_SIZE = 320  # rozmiar komórki siatki przestrzennej do kolizji (3x3 = ~960x960 px)
    SIGHT_CELL = 1150  # większa siatka do wykrywania wrogów i przeszkód wzrokiem
    RENDER_CHUNK = 1000  # rozmiar chunka renderowania (widoczna jest tylko mała część mapy)
    LOD_DISTANCE_SQ = 2600 ** 2  # powyżej tej odległości od gracza boty symulują rzadziej
    LOD_INTERVAL = 0.12  # s między krokami AI dalekich botów

    def __init__(self, app, options: dict[str, float] | None = None):
        super().__init__(app)
        self.options = options or {}
        self.setup_ground(str(self.options.get("map", "classic")))
        self.bot_difficulty = int(self.options.get("difficulty", 3))
        self.arena: ArenaMap
        self.arena, chest_spots = make_br_arena()

        obstacles = self.arena.build_obstacles()
        self.obstacles: list[GameObject] = list(obstacles)
        self.chests: list[Chest[Gun]] = [
            Chest(x, y, roll_weapon(pygame.Vector2(x, y))) for x, y in chest_spots
        ]
        self.objects = list(obstacles) + list(self.chests)

        # Statyczne przeszkody i skrzynie w siatkach kolizji oraz chunkach renderowania
        self.static_grid: dict[tuple[int, int], list[GameObject]] = {}
        self.sight_grid: dict[tuple[int, int], list[GameObject]] = {}
        self.render_chunks: dict[tuple[int, int], list[GameObject]] = {}
        for obs in obstacles[4:]:
            self._grid_add(self.static_grid, obs, self.CELL_SIZE)
            self._grid_add(self.sight_grid, obs, self.SIGHT_CELL)
            self._grid_add(self.render_chunks, obs, self.RENDER_CHUNK)
        for wall in obstacles[:4]:
            self._grid_add(self.render_chunks, wall, self.RENDER_CHUNK)
        for chest in self.chests:
            self._grid_add(self.static_grid, chest, self.CELL_SIZE)
            self._grid_add(self.render_chunks, chest, self.RENDER_CHUNK)
        self.border_walls: list[GameObject] = list(obstacles[:4])

        # Losowe pozycje startowe dla 100 uczestników
        spawns = list(self.arena.spawn_points)
        random.shuffle(spawns)
        px, py = spawns[0]
        self.player = self._make_player(px, py, guns=[make_knife(pygame.Vector2(px, py))])  # start z samym nożem!
        self.camera = Camera(self.player.pos)

        bounds = self.arena.bounds.inflate(-200, -200)
        self.bots: list[AIBot] = []
        self.bot_lod_dt: dict[AIBot, float] = {}
        for i in range(1, self.PLAYER_COUNT):
            bx, by = spawns[i % len(spawns)]
            bot = AIBot(f"Bot{i}", bx, by, bounds=bounds, difficulty=self.bot_difficulty, start_empty=True)
            self.bots.append(bot)
            self.bot_lod_dt[bot] = random.uniform(0, self.LOD_INTERVAL)
            self.objects.append(bot)

        self.zone = StormZone(self.arena.bounds)
        self.br_hud = BattleRoyaleHud(self.arena.bounds, obstacles[4:])
        self.end_screen = BattleRoyaleEndScreen()
        self.eliminations = 0
        self.match_over = False
        self.victory = False
        self.player_place = self.PLAYER_COUNT
        self.reward_tokens = 0

    # --- indeks przestrzenny (optymalizacja dla 100 graczy) ---
    @staticmethod
    def _cell(pos: pygame.Vector2, size: int) -> tuple[int, int]:
        return (int(pos.x // size), int(pos.y // size))

    def _grid_add(self, grid: dict[tuple[int, int], list], obj: GameObject, size: int) -> None:
        r = obj.rect
        c0 = (int(r.left // size), int(r.top // size))
        c1 = (int(r.right // size), int(r.bottom // size))
        for cx in range(c0[0], c1[0] + 1):
            for cy in range(c0[1], c1[1] + 1):
                grid.setdefault((cx, cy), []).append(obj)

    def _nearby(self, grid: dict[tuple[int, int], list], pos: pygame.Vector2, size: int,
                extra: list | None = None) -> list:
        cx, cy = self._cell(pos, size)
        out = list(extra) if extra else []
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                out.extend(grid.get((cx + dx, cy + dy), ()))
        return out

    # --- logika meczu ---
    @property
    def alive_count(self) -> int:
        return len(self.bots) + (1 if self.player_alive else 0)

    def _shows_crosshair(self) -> bool:
        return super()._shows_crosshair() and not self.match_over

    def handle_dead_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self._handle_end_click(self.app.mouse_virtual_pos())

    def handle_event(self, event: pygame.event.Event) -> None:
        if self.match_over and not self.esc_menu_open:
            if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                self.esc_menu_open = True
                return
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                self._handle_end_click(self.app.mouse_virtual_pos())
            return
        super().handle_event(event)

    def _handle_end_click(self, pos: pygame.Vector2) -> None:
        btn = self.end_screen.button_at(pos)
        if btn == "again":
            self.app.change_scene(BattleRoyaleScene(self.app, self.options))
        elif btn == "menu":
            self.app.go_to_menu()

    def _on_death(self, obj: GameObject, gun: Gun, killer: GameObject) -> None:
        self.kill_feed.add(killer.name, gun.name, obj.name)
        if killer is self.player and obj is not self.player:
            self.eliminations += 1
        self._remove_participant(obj)

    def _remove_participant(self, obj: GameObject) -> None:
        if obj is self.player:
            if self.player_alive:
                self.player_place = self.alive_count
                self.player_alive = False
                self.match_over = True
                self.reward_tokens = MATCH_REWARD_TOKENS
                self.app.account.add_tokens(MATCH_REWARD_TOKENS)
        else:
            if obj in self.bots:
                self.bots.remove(obj)
                self.bot_lod_dt.pop(obj, None)
            if obj in self.objects:
                self.objects.remove(obj)
            if self.player_alive and not self.bots:
                self.player_place = 1
                self.victory = True
                self.match_over = True
                self.reward_tokens = MATCH_REWARD_TOKENS
                self.app.account.add_tokens(MATCH_REWARD_TOKENS)

    def update_world(self, dt: float) -> None:
        if self.match_over:
            return
        self.zone.update(dt)

        # Siatki przestrzenne na bieżącą klatkę (boty + skrzynie + pickupy)
        bot_grid: dict[tuple[int, int], list[AIBot]] = {}
        bot_sight_grid: dict[tuple[int, int], list[AIBot]] = {}
        for bot in self.bots:
            bot_grid.setdefault(self._cell(bot.pos, self.CELL_SIZE), []).append(bot)
            bot_sight_grid.setdefault(self._cell(bot.pos, self.SIGHT_CELL), []).append(bot)
        chest_grid: dict[tuple[int, int], list[Chest]] = {}
        for chest in self.chests:
            if not chest.opened:
                chest_grid.setdefault(self._cell(chest.pos, self.CELL_SIZE), []).append(chest)
        pickup_grid: dict[tuple[int, int], list[Pickup]] = {}
        for pickup in self.pickups:
            pickup_grid.setdefault(self._cell(pickup.pos, self.CELL_SIZE), []).append(pickup)

        if self.player_alive:
            local_solids = self._nearby(self.static_grid, self.player.pos, self.CELL_SIZE, self.border_walls)
            local_solids.extend(self._nearby(bot_grid, self.player.pos, self.CELL_SIZE))
            self._update_player_local(dt, local_solids)

        self._update_bots(dt, bot_grid, bot_sight_grid, chest_grid, pickup_grid)
        self._apply_storm_damage(dt)

    def _update_player_local(self, dt: float, local_solids: list[GameObject]) -> None:
        keys = pygame.key.get_pressed()
        firing = pygame.mouse.get_pressed()[0]
        self.player.update(dt, keys, local_solids)
        self.player.aim_at(self.mouse_world_pos())
        if self.player.gun is not None:
            self.player.gun.update(dt)
            shoot_targets = self._nearby(self.sight_grid, self.player.pos, self.SIGHT_CELL, self.border_walls)
            shoot_targets.extend(b for b in self.bots if b.pos.distance_squared_to(self.player.pos) < 2200 ** 2)
            result = self.player.shoot(shoot_targets, firing, self.fire_pressed,
                                       alt_pressed=self.alt_fire_pressed)
            if result:
                self._handle_shot(result, self.player.gun, self.player)

    def _update_bots(self, dt: float, bot_grid, bot_sight_grid, chest_grid, pickup_grid) -> None:
        for bot in list(self.bots):
            if bot not in self.bots:
                continue
            # LOD: dalekie boty aktualizują się rzadziej, oszczędzając CPU na dużej mapie
            if bot.pos.distance_squared_to(self.player.pos) > self.LOD_DISTANCE_SQ:
                acc = self.bot_lod_dt.get(bot, 0.0) + dt
                if acc < self.LOD_INTERVAL:
                    self.bot_lod_dt[bot] = acc
                    continue
                self.bot_lod_dt[bot] = 0.0
                step_dt = acc
            else:
                self.bot_lod_dt[bot] = 0.0
                step_dt = dt

            local_obs = self._nearby(self.static_grid, bot.pos, self.CELL_SIZE, self.border_walls)
            local_bots = [b for b in self._nearby(bot_grid, bot.pos, self.CELL_SIZE) if b is not bot and b in self.bots]
            world = local_obs + local_bots
            if self.player_alive and bot.pos.distance_squared_to(self.player.pos) < self.CELL_SIZE ** 2:
                world.append(self.player)

            # Wzrok i cele sprawdzane tylko wtedy, gdy bot szuka celu lub ma aktywny cel
            enemies: list[GameObject] = []
            sight_obs = local_obs
            if bot.gun is not None and (bot.think_left - step_dt <= 0 or bot.target is not None):
                sight_obs = self._nearby(self.sight_grid, bot.pos, self.SIGHT_CELL, self.border_walls)
                enemies = [b for b in self._nearby(bot_sight_grid, bot.pos, self.SIGHT_CELL)
                           if b is not bot and b in self.bots]
                if self.player_alive and bot.pos.distance_squared_to(self.player.pos) < self.SIGHT_CELL ** 2:
                    enemies.append(self.player)

            loot_target = None
            opening_chest = False
            if bot.gun is None:
                local_pickups = [p for p in self._nearby(pickup_grid, bot.pos, self.CELL_SIZE) if p.can_pickup]
                if local_pickups:
                    nearest_p = min(local_pickups, key=lambda p: p.pos.distance_squared_to(bot.pos))
                    loot_target = nearest_p.pos
                else:
                    local_chests = self._nearby(chest_grid, bot.pos, self.CELL_SIZE)
                    if local_chests:
                        nearest_c = min(local_chests, key=lambda c: c.pos.distance_squared_to(bot.pos))
                        loot_target = nearest_c.pos
                        dist_c = bot.pos.distance_to(nearest_c.pos)
                        if dist_c <= nearest_c.interact_range:
                            # Nie otwieraj skrzyni przez ścianę
                            _, wall_hit = raycast(bot.pos, (nearest_c.pos - bot.pos) / max(1.0, dist_c),
                                                  dist_c, local_obs, ignore=nearest_c)
                            if wall_hit is None:
                                opening_chest = True
                                loot = nearest_c.update_interaction(step_dt, bot.pos, True, actor=bot)
                                if loot is not None:
                                    bot.inventory.add(loot)

            # Podnoszenie pickupów przez bota, jeśli nie ma broni
            if bot.gun is None:
                for p in list(self._nearby(pickup_grid, bot.pos, self.CELL_SIZE)):
                    if p in self.pickups and p.can_pickup and bot.rect.colliderect(p.rect):
                        if isinstance(p.item, Gun):
                            bot.inventory.add(p.item)
                        self.pickups.remove(p)
                        break

            result = bot.act(step_dt, enemies, sight_obs, world,
                             safe_center=self.zone.center, safe_radius=self.zone.radius,
                             loot_target=loot_target, opening_chest=opening_chest)
            if result:
                self._handle_shot(result, bot.gun, bot)

    def _apply_storm_damage(self, dt: float) -> None:
        dps = self.zone.dps
        if dps <= 0:
            return
        dmg = dps * dt
        if self.player_alive and not self.zone.is_inside(self.player.pos):
            self.player.health.take_damage(dmg)
            if self.player.health.is_dead:
                self.kill_feed.add("Storm", "Zone", self.player.name)
                self._remove_participant(self.player)
        for bot in list(self.bots):
            if not self.zone.is_inside(bot.pos):
                bot.health.take_damage(dmg)
                if bot.health.is_dead:
                    self.kill_feed.add("Storm", "Zone", bot.name)
                    self._remove_participant(bot)

    # --- rysowanie (tylko widoczne chunki mapy) ---
    def draw_floor(self, surface: pygame.Surface, offset: pygame.Vector2) -> None:
        if self.ground_texture is not None:
            self.draw_tiled_floor(surface, offset, self.ground_texture, bounds=self.arena.bounds)
        else:
            floor = self.arena.bounds.move(-round(offset.x), -round(offset.y))
            pygame.draw.rect(surface, self.FLOOR_COLOR, floor)

    def _visible_static_objects(self, view: pygame.Rect) -> list[GameObject]:
        c0x = int(view.left // self.RENDER_CHUNK)
        c1x = int(view.right // self.RENDER_CHUNK)
        c0y = int(view.top // self.RENDER_CHUNK)
        c1y = int(view.bottom // self.RENDER_CHUNK)
        seen: set[int] = set()
        visible: list[GameObject] = []
        for cx in range(c0x, c1x + 1):
            for cy in range(c0y, c1y + 1):
                for obj in self.render_chunks.get((cx, cy), ()):
                    oid = id(obj)
                    if oid not in seen:
                        seen.add(oid)
                        visible.append(obj)
        return visible

    def draw(self, surface: pygame.Surface) -> None:
        self.camera.zoom = self.zoom
        world_surf = self._world_surf if self._world_surf is not None else surface
        world_surf.fill((25, 30, 40))
        offset = self.camera.offset
        self.draw_floor(world_surf, offset)
        if self.show_grid:
            self._draw_grid(world_surf, offset)

        vw, vh = world_surf.get_size()
        view = pygame.Rect(offset.x - 150, offset.y - 150, vw + 300, vh + 300)
        for pickup in self.pickups:
            if view.colliderect(pickup.rect):
                pickup.draw(world_surf, offset)

        visible_static = self._visible_static_objects(view)
        for obj in visible_static:
            if view.colliderect(obj.rect):
                obj.draw(world_surf, offset)
        for bot in self.bots:
            if view.colliderect(bot.rect):
                bot.draw(world_surf, offset)

        if self.player_alive:
            self.player.draw(world_surf, offset)
            for obj in visible_static:
                if isinstance(obj, Chest) and not obj.opened:
                    obj.draw_prompt(world_surf, offset, self.player.pos)
        for tracer in self.tracers:
            tracer.draw(world_surf, offset)

        # Fioletowy Storm nad światem gry, pod HUD-em
        self.zone.draw(world_surf, offset)
        self._present_world(world_surf, surface)
        if self.snow_effect is not None:
            self.snow_effect.draw(surface)
        self.hud.draw(surface, self.player)
        self.br_hud.draw(surface, self.player.pos, self.zone, self.alive_count, self.eliminations)
        self.kill_feed.draw(surface)

        mouse = self.app.mouse_virtual_pos()
        if self.match_over:
            self.end_screen.draw(surface, mouse, self.victory, self.player_place,
                                 self.PLAYER_COUNT, self.eliminations, self.reward_tokens)
        if self._shows_crosshair():
            self.crosshair.draw(surface, mouse)
        if self.esc_menu_open:
            self.esc_menu.draw(surface, mouse)
