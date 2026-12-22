"""Overworld scene: tile-grid movement with full-tile commitment and
tap-to-turn, collision, NPCs, signs, warps, tall-grass encounters,
step-on/auto triggers, trainer line-of-sight battles, and the event
script runner that glues them together."""
from __future__ import annotations

import pygame

from ..core.pokemon import PokemonState
from . import anim, battle_fx, daytime
from .battle_scene import BattleScene
from .config import (A, DIRS, DOWN, ENCOUNTER_CHANCE, LEFT,
                     LOGICAL_H, LOGICAL_W, RIGHT, START, TILE, TURN_FRAMES,
                     UP, WALK_SPEED, SCALE as S)
from .dialog import DialogScene
from .nav import Nav, Pos
from .scene import Scene
from .script import DONE, ScriptRunner, resolve_script
from .tilemap import TileMap, World

OPPOSITE = {"up": "down", "down": "up", "left": "right", "right": "left"}


class _LiveFlags:
    """The current GameState's flags, looked up on every check (loading a
    save replaces the state object)."""
    def __init__(self, game):
        self.game = game

    def __contains__(self, flag) -> bool:
        return flag in self.game.state.flags
# fishing: rod item id -> encounter method, best-first
ROD_METHOD = {"old-rod": "old_rod", "good-rod": "good_rod",
              "super-rod": "super_rod"}
ROD_ORDER = ("super-rod", "good-rod", "old-rod")
JUMP_H = int(TILE * 0.6)        # ledge-jump arc height in px
STAIRS_SPEED = 0.75             # walk speed on stairs and ladders (x walk/run)
STAIRS_BOB = S                  # tread bob mid-step on stairs: one art pixel
FADE_OUT = 12                   # frames the screen darkens before a warp
FADE_IN = 14                    # frames it takes to clear after a map load


def visible(spawn, flags) -> bool:
    """Whether a map object stands on the map given the current flags:
    `visible_if` must be set (when given) and `visible_unless` must not."""
    vi = getattr(spawn, "visible_if", "")
    vu = getattr(spawn, "visible_unless", "")
    return (not vi or vi in flags) and not (vu and vu in flags)


class Npc:
    def __init__(self, spawn):
        self.tile = spawn.tile
        self.name = spawn.name
        self.facing = spawn.facing
        self.dialog = getattr(spawn, "dialog", ["..."])
        self.heal = getattr(spawn, "heal", False)
        self.script = getattr(spawn, "script", "")
        self.sprite = getattr(spawn, "sprite", "")
        self.hidden = False
        # walking animation (cutscenes)
        self.path: list = []
        self.move_px = 0
        self.walk_t = 0.0


class Trainer(Npc):
    def __init__(self, spawn):
        super().__init__(spawn)
        self.sight = spawn.sight
        self.party = spawn.party
        self.prize = spawn.prize
        self.flag = spawn.flag
        self.before = spawn.before
        self.after = spawn.after
        self.music = getattr(spawn, "music", "")


class OverworldScene(Scene):
    def __init__(self, game):
        super().__init__(game)
        self._encounters = game.fs.read_json("encounters.json")
        self.scripts = game.fs.read_json("scripts.json")
        self.map: TileMap = None
        self.field_music: str | None = None   # track to resume on focus
        self.npcs: list[Npc] = []
        self.moving = False
        self.move_px = 0
        self.walk_t = 0.0
        self.turn_cool = 0
        self._running = False
        self.script: ScriptRunner | None = None
        self.cutscene: dict | None = None   # {'npc', 'pause', 'then'}
        self.world = World(game.game_dir)   # caches maps; stitches neighbours
        # movement rules (pkmn/game/nav.py); flags are read live from
        # whatever GameState the game holds, NPCs block on the current map
        self.nav = Nav(self.world, _LiveFlags(game),
                       lambda map_id, x, y: self._occupied(x, y))
        game.assets.use_player(game.state.player_sprite)
        self.surfing = False                # riding water (Surf)
        self.jump = False                   # mid ledge-hop
        # small motion (docs/ANIMATIONS.md 4.2-4.7, 4.11)
        self.fx_t = 0                       # frame counter for the below
        self.bump_t = None                  # frames since walking into a wall
        self.land_t = None                  # frames since a ledge landing
        self.rustles: dict = {}             # grass tile -> (frame, dir)
        self.dust: list = []                # [x, y, frame] puffs in map px
        self._run_steps = 0                 # every second running step puffs
        self.weather_fx = None              # weather_fx.Weather (rain, sand)
        self._screen_pos = None             # player's centre on screen
        self._stairs = None                 # style of the stairs mid-step on
        self._move_dist = TILE              # px for the current step (2x on a jump)
        self.fade_out = None                # {'t', 'warp'}: fading before a warp
        self.fade_in = 0                    # frames of fade-in left after a load
        self._booted = False                # first load_map defers entry events
        self._pending_entry = None          # (steps, event_key) to fire on boot
        self.load_map(game.state.map_id, game.state.tile)
        self._booted = True

    # ── world management ─────────────────────────────────────────────
    def load_map(self, map_id: str, tile=None) -> None:
        flags = self.game.state.flags
        self.map = self.world.get(map_id)
        self.game.state.map_id = map_id
        self.game.state.tile = tuple(tile if tile is not None else self.map.spawn)
        self.npcs = [Npc(s) for s in self.map.npcs if visible(s, flags)]
        self.npcs += [Trainer(s) for s in self.map.trainers if visible(s, flags)]
        self.moving = False
        self.move_px = 0
        self.jump = False
        self.bump_cool = 0          # throttles the wall-bump sound
        self.game.state.z = 0      # elevation resets on map load (warps land at ground)
        self.script = None
        self.parallel: list = []      # parallel-process event runners
        self.screen_fx = None
        self.cutscene = None
        self.backdrop = None
        self.surfing = self.map.is_surf(*self.game.state.tile)
        self.fade_out = None
        self.fade_in = FADE_IN
        self.game.state.visited_maps.add(map_id)
        self.field_music = self.map.props.get("music", "route")
        self.game.audio.play_music(self.field_music)
        self.game.battle_bg = self.map.props.get("battle_bg", "field")
        blocking_started = False
        self._pending_entry = None
        for trig in self.map.triggers:        # entry / autorun / parallel
            if (trig.unless_flag and trig.unless_flag in flags) \
                    or not self._time_ok(trig):
                continue
            ek = f"{map_id}:trig:{trig.script}:{trig.tile}"
            steps = self.scripts.get(trig.script, [])
            if trig.when == "parallel":
                self.start_script(steps, event_key=ek, parallel=True)
            elif trig.when in ("enter", "autorun") and not blocking_started:
                blocking_started = True
                if self._booted:
                    self.start_script(steps, event_key=ek)
                else:               # spawn-map event: fire once we're on top
                    self._pending_entry = (steps, ek)

    # ── hot reload (pkmn/game/hotreload.py) ──────────────────────────
    def reload_content(self, parts) -> list[str]:
        """Reload `parts` ({'map', 'scripts'}) from disk, keeping the
        player where they are. Returns messages for the log. A file that
        fails to load keeps the old version."""
        msgs = []
        if self.script is not None or self.parallel:
            msgs.append("cancelled the running script")
        self.script = None
        self.parallel = []
        self.cutscene = None
        root = self.game.game_dir
        if "scripts" in parts:
            try:
                scripts = self.game.fs.read_json("scripts.json")
                encounters = self.game.fs.read_json("encounters.json")
            except (OSError, ValueError) as e:
                msgs.append(f"scripts not reloaded: {e}")
            else:
                self.scripts, self._encounters = scripts, encounters
                msgs.append(f"scripts reloaded ({len(scripts)} scripts)")
        if "map" in parts:
            st = self.game.state
            world = World(root)
            try:
                tm = world.get(st.map_id)
            except Exception as e:           # a half-saved file, a typo
                msgs.append(f"map not reloaded: {e}")
                return msgs
            self.world = world
            self.nav = Nav(self.world, _LiveFlags(self.game),
                           lambda map_id, x, y: self._occupied(x, y))
            self.map = tm
            flags = st.flags
            self.npcs = [Npc(s) for s in tm.npcs if visible(s, flags)]
            self.npcs += [Trainer(s) for s in tm.trainers if visible(s, flags)]
            self.moving = False
            self.move_px = 0
            music = tm.props.get("music", "route")
            if music != self.field_music:
                self.field_music = music
                self.game.audio.play_music(music)
            self.game.battle_bg = tm.props.get("battle_bg", "field")
            msgs.append(f"map {st.map_id} reloaded")
        return msgs

    def find_npc(self, name: str):
        for n in self.npcs:
            if n.name == name and not n.hidden:
                return n
        return None

    def hide_npc(self, name: str) -> None:
        npc = self.find_npc(name)
        if npc:
            npc.hidden = True

    def _occupied(self, x, y) -> bool:
        return any(n.tile == (x, y) and not n.hidden for n in self.npcs)

    # tile queries: thin wrappers over self.nav, in the current map's frame
    def _pos(self, x, y) -> Pos:
        return Pos(self.map.id, x, y, self.game.state.z)

    def _blocked(self, x, y) -> bool:
        return self.nav.blocked(self._pos(x, y))

    def _is_surf(self, x, y) -> bool:
        return self.nav.is_surf(self._pos(x, y))

    def _has_ledge(self, x, y, facing) -> bool:
        return self.nav.has_ledge(self._pos(x, y), facing)

    def _can_cross(self, src, d, dst) -> bool:
        """Directional (partial) passability: you must be able to leave the
        source tile toward `d` and enter the destination from the reverse."""
        return self.nav.can_cross(self._pos(*src), d, self._pos(*dst))

    def _try_cut(self, x, y) -> bool:
        if not self.game.state.can_cut:
            return False
        z = self.game.state.z
        if self.map.is_seamless:
            r = self.world.resolve(self.map.id, x, y)
            return bool(r) and r[0].do_cut(r[1], r[2], z)
        return self.map.do_cut(x, y, z)

    def _try_rock_smash(self, x, y) -> bool:
        if not self.game.state.can_rock_smash:
            return False
        z = self.game.state.z
        if self.map.is_seamless:
            r = self.world.resolve(self.map.id, x, y)
            return bool(r) and r[0].do_rock_smash(r[1], r[2], z)
        return self.map.do_rock_smash(x, y, z)

    def _is_waterfall(self, x, y) -> bool:
        return self.nav.is_waterfall(self._pos(x, y))

    def _is_headbutt_tree(self, x, y) -> bool:
        z = self.game.state.z
        if self.map.is_seamless:
            r = self.world.resolve(self.map.id, x, y)
            return bool(r) and r[0].is_headbutt_tree(r[1], r[2], z)
        return self.map.is_headbutt_tree(x, y, z)

    def _is_counter(self, x, y) -> bool:
        """A `counter` tile: pressing A at it talks to whoever stands
        behind it (shopkeepers, nurses)."""
        z = self.game.state.z
        if self.map.is_seamless:
            r = self.world.resolve(self.map.id, x, y)
            return bool(r) and bool(r[0]._merged(r[1], r[2], z).get("counter"))
        return bool(self.map._merged(x, y, z).get("counter"))

    def _walkable(self, x, y) -> bool:
        return self.nav.can_enter(self._pos(x, y), "", self.surfing)

    def _walkable_dir(self, x, y, direction: str) -> bool:
        """Like _walkable but also blocks waterfall upward movement."""
        return self.nav.can_enter(self._pos(x, y), direction, self.surfing)

    def _cross_to(self, tm: TileMap, tile: tuple) -> None:
        """Seamless boundary crossing: make a neighbour the current map and
        rebase the player onto it -- no fade, no 'enter' triggers (that is a
        door's job). Rendering already drew the neighbour, so it's invisible.
        Objects (NPCs/trainers) activate as you cross, like the source game."""
        st = self.game.state
        flags = st.flags
        self.map = tm
        st.map_id = tm.id
        st.tile = tuple(tile)
        self.npcs = [Npc(s) for s in tm.npcs if visible(s, flags)]
        self.npcs += [Trainer(s) for s in tm.trainers if visible(s, flags)]
        self.surfing = tm.is_surf(*tile)

    # ── scripts & cutscenes ──────────────────────────────────────────
    def _time_ok(self, trig) -> bool:
        """A trigger with a `time` field only fires during those phases."""
        if not getattr(trig, "time", ""):
            return True
        return self.game.time_phase() in {p.strip() for p in trig.time.split(",")}

    def start_script(self, steps, npc=None, event_key="",
                     parallel=False) -> None:
        if npc is not None and not event_key:
            event_key = f"{self.map.id}:npc:{npc.name}"
        program = resolve_script(steps, self.game.state, event_key)
        if not program:
            return
        runner = ScriptRunner(self.game, self, program,
                              event_key=event_key, parallel=parallel)
        if parallel:
            self.parallel.append(runner)
            if runner.advance() == DONE:
                self.parallel.remove(runner)
            return
        self.script = runner
        if runner.advance() == DONE:
            self._script_done(runner)

    def _script_done(self, runner) -> None:
        """Forget a finished script, unless it warped and the new map
        already started its own entry event in its place."""
        if self.script is runner:
            self.script = None
            self.backdrop = None           # a held shot ends with its script

    def start_npc_route(self, npc, route) -> None:
        """Walk an NPC through a sequence of direction steps (a move route).
        Scripts are responsible for keeping the path clear."""
        x, y = npc.tile
        path = []
        for step in route:
            d = DIRS.get(step)
            if d:
                x, y = x + d[0], y + d[1]
                path.append((x, y))
        npc.path = path
        npc.move_px = 0

    def on_resume(self) -> None:
        st = self.game.state
        if self.map is not None and self.map.id != st.map_id:
            self.load_map(st.map_id, st.tile)   # whiteout teleported us
            return
        s = self.script
        if s is not None and s.resume() == DONE:
            self._script_done(s)

    def on_focus(self) -> None:
        # back on top after a battle or menu: resume the field track (the
        # map's, or one a `music` script step chose). A script that opened
        # another scene as it resumed (a battle right after its dialog)
        # keeps that scene on top, so this never runs over its music.
        if self.map is None:
            return
        if self.field_music:
            self.game.audio.play_music(self.field_music)
        else:
            self.game.audio.stop_music()

    def start_npc_walk(self, npc, dest: tuple) -> None:
        """Straight-line walk (scripts are responsible for clear paths)."""
        path = []
        x, y = npc.tile
        dx = (dest[0] > x) - (dest[0] < x)
        dy = (dest[1] > y) - (dest[1] < y)
        while x != dest[0]:
            x += dx
            path.append((x, y))
        while y != dest[1]:
            y += dy
            path.append((x, y))
        npc.path = path
        npc.move_px = 0

    def _trainer_spotted(self, trainer: Trainer) -> None:
        trainer_steps = []
        tx, ty = trainer.tile
        px, py = self.game.state.tile
        dx, dy = DIRS[trainer.facing]
        while (tx + dx, ty + dy) != (px, py):
            tx, ty = tx + dx, ty + dy
            trainer_steps.append((tx, ty))
        self.cutscene = {"npc": trainer, "pause": 30}
        self.game.audio.play_sfx("alert")
        trainer.path = trainer_steps
        self.game.state.facing = OPPOSITE[trainer.facing]

        def begin_battle():
            self.start_script([
                {"say": "|".join(trainer.before)},
                {"battle": {"trainer": trainer.name, "party": trainer.party,
                            "prize": trainer.prize, "flag": trainer.flag,
                            "music": trainer.music,
                            "sprite": trainer.sprite}},
            ])
        self.cutscene["then"] = begin_battle

    def _check_trainer_los(self) -> bool:
        ptile = self.game.state.tile
        for n in self.npcs:
            if not isinstance(n, Trainer) or n.hidden \
                    or n.flag in self.game.state.flags:
                continue
            x, y = n.tile
            dx, dy = DIRS[n.facing]
            for _ in range(n.sight):
                prev = self._pos(x, y)
                x, y = x + dx, y + dy
                if self.map.blocked(x, y):
                    break
                # a cliff hides you: sight follows the ground, up and down
                # staircases but not over a drop
                if not self.nav.level_ok(prev, n.facing, self._pos(x, y)):
                    break
                if (x, y) == ptile:
                    self._trainer_spotted(n)
                    return True
                if self._occupied(x, y):
                    break
        return False

    # ── input ────────────────────────────────────────────────────────
    def handle(self, inp) -> None:
        """Authentic grid movement: a step, once started, always
        completes the full tile; tapping a new direction turns in place
        first; holding walks tile by tile. Hold B to run."""
        from .config import B
        self._running = B in inp.held
        st = self.game.state
        if self.fade_out is not None:
            return  # mid-warp: the screen is going dark
        if self.cutscene is not None or self.script is not None:
            return  # events own the player during cutscenes
        if self.moving:
            return  # committed to the current grid step
        if START in inp.pressed:
            from .menus import PauseScene
            self.game.push(PauseScene(self.game))
            return
        if A in inp.pressed:
            self._interact()
            return
        d = next((n for n in (UP, DOWN, LEFT, RIGHT) if n in inp.held), None)
        if d is None:
            return
        if st.facing != d:
            st.facing = d
            self.turn_cool = TURN_FRAMES  # tap-to-turn, no step yet
            return
        if self.turn_cool > 0:
            return  # still pivoting; hold to start walking
        step = self.nav.step(self._pos(*st.tile), d, self.surfing)
        if step.ok:
            self.moving, self.move_px = True, 0
            self._dest = step.dest.tile
            self._step_fx(d, step)
            self._move_dist, self.jump = step.tiles * TILE, step.kind == "ledge"
            self._stairs = step.stairs
            if step.stairs in ("stairs", "ladder"):
                self.game.audio.play_sfx("stairs")
        elif step.kind == "bump" and self.bump_cool == 0:   # walked into something solid
            self.game.audio.play_sfx("bump")
            self.bump_cool = 12
            self.bump_t = 0                 # 4.4: nudge toward the wall

    def _is_grass(self, tile) -> bool:
        try:
            return self.map.is_grass(*tile, self.game.state.z)
        except (IndexError, KeyError, AttributeError):
            return False

    def _step_fx(self, d, step) -> None:
        """A step begins: rustle the grass it enters (4.7) and, running,
        kick up dust behind the feet every second step (4.2)."""
        if step.kind != "ledge" and self._is_grass(self._dest):
            self.rustles[tuple(self._dest)] = (self.fx_t, d)
        if self._running and self.game.feature("running") and not self.surfing:
            self._run_steps += 1
            if self._run_steps % 2 == 0:
                tx, ty = self.game.state.tile
                self.dust.append([tx * TILE + TILE // 2,
                                  ty * TILE + TILE - 2 * S, 0])
        else:
            self._run_steps = 0

    def _tick_fx(self) -> None:
        self.fx_t += 1
        if self.bump_t is not None:
            self.bump_t += 1
            if self.bump_t >= anim.BUMP_DUR:
                self.bump_t = None
        if self.land_t is not None:
            self.land_t += 1
            if self.land_t >= anim.LAND_SQUASH:
                self.land_t = None
        self.rustles = {k: v for k, v in self.rustles.items()
                        if self.fx_t - v[0] < anim.GRASS_RUSTLE}
        for p in self.dust:
            p[2] += 1
        self.dust = [p for p in self.dust if p[2] < self._dust_len()]
        kind = self.map.props.get("weather") if self.map else None
        if kind in ("rain", "sandstorm"):      # 4.11: particles at 60 %
            if self.weather_fx is None or self.weather_fx.kind != kind:
                from .weather_fx import Weather
                self.weather_fx = Weather(kind, (LOGICAL_W, LOGICAL_H),
                                          density=0.6)
            self.weather_fx.update()
        else:
            self.weather_fx = None

    @staticmethod
    def _dust_len() -> int:
        sh = battle_fx.sheets()
        return sh.length("dust_puff") if sh.has("dust_puff") else 12

    def player_screen_pos(self):
        """The player's centre on screen at the last draw (the trainer
        battle intro closes its iris there)."""
        return self._screen_pos

    def _interact(self) -> None:
        st = self.game.state
        dx, dy = DIRS[st.facing]
        front = (st.tile[0] + dx, st.tile[1] + dy)
        if self._is_counter(*front):                # talk across a counter
            beyond = (front[0] + dx, front[1] + dy)
            if any(n.tile == beyond and not n.hidden for n in self.npcs):
                front = beyond
        for npc in self.npcs:
            if npc.tile != front or npc.hidden:
                continue
            if not self.nav.same_level(self._pos(*st.tile), self._pos(*npc.tile)):
                continue                            # up or down a cliff
            npc.facing = OPPOSITE[st.facing]
            self.game.audio.play_sfx("confirm")   # begin speaking
            if isinstance(npc, Trainer):
                if not self.game.feature("trainers"):
                    self.game.push(DialogScene(self.game, npc.before))
                    return
                if npc.flag in st.flags:
                    self.start_script([{"say": "|".join(npc.after)}])
                else:
                    self.start_script([
                        {"say": "|".join(npc.before)},
                        {"battle": {"trainer": npc.name, "party": npc.party,
                                    "prize": npc.prize, "flag": npc.flag,
                                    "music": npc.music,
                                    "sprite": npc.sprite}}])
                return
            if npc.script and npc.script in self.scripts:
                self.start_script(self.scripts[npc.script], npc)
            else:
                def close(npc=npc):
                    if npc.heal:
                        self.game.state.heal_party()
                self.game.push(DialogScene(self.game, npc.dialog, on_close=close))
            return
        if self._try_cut(*front):
            return
        if self._try_rock_smash(*front):
            return
        if self._try_headbutt(*front):
            return
        if self._try_fish(front):
            return
        sign = self.map.signs.get(front)
        if sign:
            self.game.audio.play_sfx("confirm")   # begin reading the sign
            if sign.script and sign.script in self.scripts:
                self.start_script(self.scripts[sign.script])
            else:
                self.game.push(DialogScene(self.game, sign.dialog))

    # ── simulation ───────────────────────────────────────────────────
    def update(self) -> None:
        if self.fade_out is not None:               # screen going dark
            self.fade_out["t"] += 1
            if self.fade_out["t"] >= FADE_OUT:
                warp = self.fade_out["warp"]
                self.game.state.facing = warp.facing
                self.load_map(warp.to_map, warp.to_tile)
            return
        if self.game.pending_warp:                  # Escape Rope / item warp
            mid, tile, facing = self.game.pending_warp
            self.game.pending_warp = None
            self.load_map(mid, tile)
            if facing:
                self.game.state.facing = facing
            self.moving = False
            return
        if self.bump_cool > 0:
            self.bump_cool -= 1
        self._tick_fx()
        if self._pending_entry is not None and self.script is None:
            steps, ek = self._pending_entry
            self._pending_entry = None
            self.start_script(steps, event_key=ek)
        self._update_cutscene()
        self._update_npc_walks()
        self._tick_waits()
        if self.turn_cool > 0 and not self.moving:
            self.turn_cool -= 1
        if not self.moving:
            self.walk_t = 0.0
            return
        speed = WALK_SPEED
        if self._running and self.game.feature("running"):
            speed *= 2
        if self._stairs in ("stairs", "ladder"):     # careful on the treads
            speed *= float(self.game.setting("stairs_speed", STAIRS_SPEED))
        self.move_px += speed
        self.walk_t += speed
        if self.move_px >= self._move_dist:
            self.game.state.tile = self._dest
            self.moving = False
            self.move_px = 0
            if self.jump:
                self.game.audio.play_sfx("ledge_jump")
                self.land_t = 0             # 4.5: squash and a dust puff
                tx, ty = self.game.state.tile
                self.dust.append([tx * TILE + TILE // 2,
                                  ty * TILE + TILE - 2 * S, 0])
            self.jump = False
            self._stairs = None
            self._on_arrive()
            self.surfing = self._is_surf(*self.game.state.tile)

    def _update_cutscene(self) -> None:
        cs = self.cutscene
        if cs is None:
            return
        if cs["pause"] > 0:
            cs["pause"] -= 1
            return
        if cs["npc"].path:
            return  # still walking over (animated in _update_npc_walks)
        then = cs.get("then")
        self.cutscene = None
        if then:
            then()

    def _tick_waits(self) -> None:
        """Drive timed `wait`/`screen` commands for the blocking script and
        any parallel-process runners; resume them when the timer elapses."""
        s = self.script
        if s is not None and s.wait_frames > 0 and not self.moving:
            s.wait_frames -= 1
            if s.wait_frames == 0:
                self.screen_fx = None
                if s.resume() == DONE:
                    self._script_done(s)
        for r in list(self.parallel):
            if r.wait_frames > 0:
                r.wait_frames -= 1
                if r.wait_frames == 0 and r.resume() == DONE:
                    self.parallel.remove(r)

    def _update_npc_walks(self) -> None:
        for npc in self.npcs:
            if not npc.path:
                continue
            nxt = npc.path[0]
            npc.facing = ("left" if nxt[0] < npc.tile[0] else
                          "right" if nxt[0] > npc.tile[0] else
                          "up" if nxt[1] < npc.tile[1] else "down")
            speed = WALK_SPEED
            if self.nav.stairs_style(self._pos(*npc.tile), self._pos(*nxt)) \
                    in ("stairs", "ladder"):
                speed *= float(self.game.setting("stairs_speed", STAIRS_SPEED))
            npc.move_px += speed
            npc.walk_t += speed
            if npc.move_px >= TILE:
                npc.tile = npc.path.pop(0)
                npc.move_px = 0
                if not npc.path:
                    npc.walk_t = 0.0
                s = self.script
                if not npc.path and self.cutscene is None and s is not None:
                    if s.resume() == DONE:            # move_npc finished
                        self._script_done(s)

    def _on_arrive(self) -> None:
        st = self.game.state
        if self.map.is_seamless and not self.map.in_bounds(*st.tile):
            r = self.world.resolve(self.map.id, *st.tile)
            if r:
                self._cross_to(r[0], (r[1], r[2]))   # st.tile now in-bounds
        warp = self.map.warps.get(st.tile)
        if warp:                       # fade out, then load (see update)
            self.fade_out = {"t": 0, "warp": warp}
            self.game.audio.play_sfx("warp")
            return
        # Z-level transition (staircase tiles tagged z_up / z_down)
        target_z = (self.world.z_transition(self.map.id, st.tile[0], st.tile[1], st.z)
                    if self.map.is_seamless
                    else self.map.z_transition(st.tile[0], st.tile[1], st.z))
        if target_z is not None and target_z != st.z:
            st.z = max(0, target_z)
        for trig in self.map.triggers:
            if (trig.when == "step" and trig.tile == st.tile
                    and self._time_ok(trig) and not (
                    trig.unless_flag and trig.unless_flag in st.flags)):
                ek = f"{self.map.id}:trig:{trig.script}:{trig.tile}"
                self.start_script(self.scripts.get(trig.script, []),
                                  event_key=ek)
                return
        if self.game.feature("trainers") and self._check_trainer_los():
            return
        repel = st.repel_steps > 0                  # counts down every step
        if repel:
            st.repel_steps -= 1
        if self.game.feature("encounters") and st.first_able() and not repel:
            here = self.nav.cell(self._pos(*st.tile))
            on_stairs = here is not None and here.is_stairs
            method = (None if on_stairs           # no encounters on stairs
                      else "land" if self.map.is_grass(*st.tile, st.z)
                      else "surf" if self.surfing and self._is_surf(*st.tile)
                      else "cave" if self.map.props.get("cave_encounters")
                      else None)
            if method:
                chance = int(self.map.props.get(
                    "encounter_chance",
                    self.game.setting("encounter_chance", ENCOUNTER_CHANCE)))
                if st.can_flash:                     # Flash halves encounter rate
                    chance *= 2
                if st.rng.randint(1, max(1, chance)) == 1:
                    self._roll_encounter(method)

    def _enc_table(self, method: str):
        """Encounter slots for the current map and method. Back-compat: a
        bare list (legacy format) is treated as the `land` table."""
        t = self._encounters.get(self.map.id)
        if t is None:
            return None
        if isinstance(t, list):
            return t if method == "land" else None
        return t.get(method)

    def _wild_encounter(self) -> None:
        self._roll_encounter("land")             # legacy land-table entry point

    def _roll_encounter(self, method: str) -> bool:
        st = self.game.state
        table = self._enc_table(method)
        if not table:
            return False
        weights = [e.get("weight", 1) for e in table]
        entry = st.rng.choices(table, weights=weights, k=1)[0]
        level = st.rng.randint(entry["min"], entry["max"])
        wild = PokemonState.generate(st.data, entry["species"], level, rng=st.rng)
        self.game.push(BattleScene(self.game, [wild], wild=True,
                                   weather=self.map.props.get("weather")))
        return True

    def _try_headbutt(self, x, y) -> bool:
        if not self.game.feature("encounters"):
            return False
        if not self._is_headbutt_tree(x, y):
            return False
        if not self.game.state.can_headbutt:
            self.game.push(DialogScene(self.game, ["A sturdy tree. Use Headbutt?"]))
            return True
        if not self.game.state.first_able():
            return False
        table = self._enc_table("headbutt")
        if table and self.game.state.rng.random() < 0.5:
            self._roll_encounter("headbutt")
        else:
            self.game.push(DialogScene(self.game, ["Nothing fell from the tree."]))
        return True

    def _try_fish(self, front) -> bool:
        """Press A facing water with a rod: roll that rod's encounter table.
        Uses the best rod owned; a bite is not guaranteed."""
        st = self.game.state
        if not self.game.feature("encounters") or self.surfing:
            return False
        if not self._is_surf(*front):
            return False
        rod = next((r for r in ROD_ORDER if st.bag.get(r, 0) > 0), None)
        if rod is None or not self._enc_table(ROD_METHOD[rod]):
            return False
        self.game.audio.play_sfx("confirm")
        if st.first_able() and st.rng.random() < 0.5 \
                and self._roll_encounter(ROD_METHOD[rod]):
            return True
        self.game.push(DialogScene(self.game, ["Not even a nibble..."]))
        return True

    # ── render ───────────────────────────────────────────────────────
    @staticmethod
    def _frame_idx(walk_t, moving, n) -> int:
        if not moving or n <= 1:
            return 0
        return (int(walk_t) // (TILE // 2)) % n   # 0,1,2,3 walk cycle

    def _player_px(self) -> tuple:
        st = self.game.state
        x, y = st.tile[0] * TILE, st.tile[1] * TILE
        if self.moving:
            dx, dy = DIRS[st.facing]
            x += dx * self.move_px
            y += dy * self.move_px
            if self.jump:                        # parabolic hop
                prog = self.move_px / self._move_dist
                y -= int(4 * prog * (1 - prog) * JUMP_H)
            elif self._stairs in ("stairs", "ladder"):
                y -= self._tread_bob(self.move_px / self._move_dist)
        return self._snap(x), self._snap(y)

    def _sprite_facing(self) -> str:
        """Ladders are climbed facing away from the camera, either way."""
        st = self.game.state
        if self._stairs == "ladder":
            return "up"
        here = self.nav.cell(self._pos(*st.tile))
        if not self.moving and here is not None and here.style == "ladder" \
                and here.is_stairs:
            return "up"
        return st.facing

    @staticmethod
    def _snap(v) -> int:
        """Round a screen position down onto the art-pixel grid (stairs
        move a fractional number of pixels a frame)."""
        v = int(v)
        return v - v % S

    @staticmethod
    def _tread_bob(prog: float) -> int:
        """Lift for one stair tread: up through the middle of the step."""
        return STAIRS_BOB if 0.25 <= prog < 0.75 else 0

    def _npc_px(self, npc) -> tuple:
        x, y = npc.tile[0] * TILE, npc.tile[1] * TILE
        if npc.path and npc.move_px:
            nxt = npc.path[0]
            x += (nxt[0] - npc.tile[0]) * npc.move_px
            y += (nxt[1] - npc.tile[1]) * npc.move_px
            if self.nav.stairs_style(self._pos(*npc.tile), self._pos(*nxt)) \
                    in ("stairs", "ladder"):
                y -= self._tread_bob(npc.move_px / TILE)
        return self._snap(x), self._snap(y)

    def draw(self, surf) -> None:
        if self.backdrop is not None:      # a held cutscene shot (cutscene.py)
            self.backdrop.draw(surf)
            return
        px, py = self._player_px()
        cx = px - LOGICAL_W // 2 + TILE // 2
        cy = py - LOGICAL_H // 2 + TILE // 2
        player_z = self.game.state.z
        if self.map.is_seamless:
            # world scrolls under a centred player; neighbours fill the edges
            self.world.draw(surf, self.map.id, cx, cy, player_z=player_z)
            cam_x, cam_y = cx, cy
        else:
            mw, mh = self.map.px_size
            cam_x = max(0, min(cx, max(0, mw - LOGICAL_W)))
            cam_y = max(0, min(cy, max(0, mh - LOGICAL_H)))
            self.map.draw(surf, cam_x, cam_y, player_z=player_z)
        for npc in self.npcs:
            if npc.hidden:
                continue
            nx, ny = self._npc_px(npc)
            sheet, sheet_h = self.game.assets.character(npc.sprite)
            frames = sheet[npc.facing]
            img = frames[self._frame_idx(npc.walk_t, bool(npc.path),
                                         len(frames))]
            yoff = sheet_h - TILE
            xoff = (img.get_width() - TILE) // 2       # wide frames: centred
            surf.blit(img, (nx - cam_x - xoff, ny - cam_y - yoff))
            if self.cutscene and self.cutscene["npc"] is npc \
                    and self.cutscene["pause"] > 0:
                self._draw_alert(surf, nx - cam_x + TILE // 2,
                                 ny - cam_y - yoff - 2 * S,
                                 30 - self.cutscene["pause"])
        pframes = self.game.assets.player[self._sprite_facing()]
        pimg = pframes[self._frame_idx(self.walk_t, self.moving, len(pframes))]
        pyoff = self.game.assets.player_h - TILE
        st = self.game.state
        if self.jump:                                  # shadow on the ground
            dx, dy = DIRS[st.facing]
            gx, gy = st.tile[0] * TILE + dx * self.move_px, \
                st.tile[1] * TILE + dy * self.move_px
            sh = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
            pygame.draw.ellipse(sh, (0, 0, 0, 90),
                                (TILE // 4, TILE * 2 // 3, TILE // 2, TILE // 4))
            surf.blit(sh, (gx - cam_x, gy - cam_y))
        if self.surfing:                               # water mount under feet
            mt = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
            pygame.draw.ellipse(mt, (64, 150, 220),
                                (2, TILE // 2, TILE - 4, TILE // 2 - 2))
            pygame.draw.ellipse(mt, (150, 212, 246),
                                (6, TILE // 2 + 3, TILE - 12, TILE // 4))
            surf.blit(mt, (px - cam_x, py - cam_y))
        sx, sy = px - cam_x - (pimg.get_width() - TILE) // 2, py - cam_y - pyoff
        if self.bump_t is not None and not self.moving:   # 4.4 nudge
            dx, dy = DIRS[st.facing]
            sx += dx * anim.bump(self.bump_t) * S
            sy += dy * anim.bump(self.bump_t) * S
        if self.land_t is not None and anim.land_squash(self.land_t):
            w, h = pimg.get_size()                        # 4.5 squash
            pimg = pygame.transform.scale(pimg, (w, h - S))
            sy += S
        if not self.moving and not self.surfing and self._is_grass(st.tile):
            w, h = pimg.get_size()                        # 4.7 in the grass
            pimg = pimg.subsurface((0, 0, w, h - anim.GRASS_HIDE * S))
        self._draw_rustles(surf, cam_x, cam_y)
        self._draw_dust(surf, cam_x, cam_y)
        surf.blit(pimg, (sx, sy))
        self._screen_pos = (px - cam_x + TILE // 2, py - cam_y + TILE // 2)
        # second tile pass: tiles from higher Z layers and tiles flagged `over`
        # (canopies, roofs) draw above the player and NPCs.
        if self.map.is_seamless:
            self.world.draw(surf, self.map.id, cam_x, cam_y, over=True,
                            player_z=player_z)
        else:
            self.map.draw(surf, cam_x, cam_y, over=True, player_z=player_z)
        tint = {"rain": (40, 70, 130, 60), "sandstorm": (180, 150, 70, 60),
                "hail": (200, 220, 240, 55), "sun": (255, 220, 120, 35)}.get(
                    self.map.props.get("weather"))
        if tint:
            overlay = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
            overlay.fill(tint)
            surf.blit(overlay, (0, 0))
        if self.weather_fx is not None:
            self.weather_fx.draw(surf)
        day = daytime.tint(self.game.time_phase())
        if day[3]:
            dov = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
            dov.fill(day)
            surf.blit(dov, (0, 0))
        if self.map.props.get("dark_cave") and not self.game.state.can_flash:
            self._draw_dark_cave(surf, px - (cam_x if not self.map.is_seamless else cx),
                                 py - (cam_y if not self.map.is_seamless else cy))
        self._draw_screen_fx(surf)
        self._draw_fade(surf)

    def _draw_rustles(self, surf, cam_x, cam_y) -> None:
        """4.7: a grass tile the player walks into leans 1 px toward the
        direction of travel for a few frames, then springs back."""
        for (tx, ty), (t0, d) in self.rustles.items():
            lean = anim.rustle(self.fx_t - t0)
            if not lean:
                continue
            r = pygame.Rect(tx * TILE - cam_x, ty * TILE - cam_y, TILE, TILE)
            r = r.clip(surf.get_rect())
            if r.width <= S or r.height <= S:
                continue
            dx, dy = DIRS[d]
            patch = surf.subsurface(r).copy()
            surf.blit(patch, (r.x + dx * lean * S, r.y + dy * lean * S))

    def _draw_dust(self, surf, cam_x, cam_y) -> None:
        """Dust puffs (half size) from running and ledge landings."""
        sh = battle_fx.sheets()
        for x, y, t in self.dust:
            if not sh.has("dust_puff"):
                k = 1 - t / 12
                pygame.draw.circle(surf, (214, 206, 186),
                                   (x - cam_x, y - cam_y), max(1, int(3 * S * k)))
                continue
            a = sh.meta("dust_puff")
            i = t // a["rate"]
            if i >= a["frames"]:
                continue
            img, (ox, oy) = sh.frame("dust_puff", i)
            if img is None:
                continue
            w, h = img.get_size()
            img = pygame.transform.scale(img, (max(1, w // 2), max(1, h // 2)))
            surf.blit(img, (x - cam_x + ox // 2, y - cam_y + oy // 2))

    def _draw_screen_fx(self, surf) -> None:
        """The `screen` script command's overlay. kind "flash" starts at
        full colour and fades out (lightning, a bell striking), "fade"
        dims to the colour and back (time passing), "tint" holds it."""
        fx = self.screen_fx
        if not fx:
            return
        total = max(1, int(fx.get("frames", 12)))
        t = fx["_t"] = fx.get("_t", 0) + 1
        k = min(1.0, t / total)
        kind = fx.get("kind", "flash")
        peak = int(fx.get("alpha", 255))
        if kind == "fade":
            a = peak * (1 - abs(2 * k - 1))
        elif kind == "tint":
            a = peak
        else:
            a = peak * (1 - k)
        color = tuple(fx.get("color", (255, 255, 255)))[:3]
        overlay = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        overlay.fill((*color, max(0, min(255, int(a)))))
        surf.blit(overlay, (0, 0))

    def _draw_alert(self, surf, cx: int, bottom: int, t: int) -> None:
        """'!' speech bubble over a trainer who has spotted the player.
        It pops in over the first few frames (scale overshoot)."""
        pop = min(1.0, t / 4) * (1.15 if 4 <= t < 7 else 1.0)
        bw, bh = int(10 * S * pop), int(12 * S * pop)
        if bw < 2 or bh < 2:
            return
        box = pygame.Rect(0, 0, bw, bh)
        box.midbottom = (cx, bottom - 2 * S)
        tail = [(cx - 2 * S, box.bottom - S), (cx + 2 * S, box.bottom - S),
                (cx, box.bottom + 2 * S)]
        outline = (40, 40, 52)
        pygame.draw.polygon(surf, outline, [(x, y + S) for x, y in tail])
        pygame.draw.rect(surf, outline, box.inflate(2 * S, 2 * S),
                         border_radius=3 * S)
        pygame.draw.rect(surf, (255, 255, 255), box, border_radius=3 * S)
        pygame.draw.polygon(surf, (255, 255, 255), tail)
        bar = pygame.Rect(0, 0, max(1, int(2 * S * pop)), int(6 * S * pop))
        bar.midtop = (cx, box.top + int(2 * S * pop))
        pygame.draw.rect(surf, (214, 48, 48), bar)
        dot = pygame.Rect(0, 0, bar.width, bar.width)
        dot.midbottom = (cx, box.bottom - int(2 * S * pop))
        pygame.draw.rect(surf, (214, 48, 48), dot)

    def _draw_fade(self, surf) -> None:
        """Black wash: rising before a warp, falling after any map load."""
        if self.fade_out is not None:
            k = min(1.0, self.fade_out["t"] / FADE_OUT)
        elif self.fade_in > 0:
            # Counted down per drawn frame (not in update) so the map still
            # clears while a dialog from an entry/autorun event covers it.
            k = self.fade_in / FADE_IN
            self.fade_in -= 1
        else:
            return
        veil = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        veil.fill((0, 0, 0, int(255 * k)))
        surf.blit(veil, (0, 0))

    def _draw_dark_cave(self, surf, player_sx: int, player_sy: int) -> None:
        """Render a pitch-black overlay with a small lit circle around the player."""
        dark = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        dark.fill((0, 0, 0, 240))
        # punch a soft radial hole of radius ~2.5 tiles
        radius = TILE * 2 + TILE // 2
        cx = player_sx + TILE // 2
        cy = player_sy + TILE // 2
        for r in range(radius, 0, -1):
            alpha = max(0, int(240 * (r / radius) ** 2))
            pygame.draw.circle(dark, (0, 0, 0, alpha), (cx, cy), r)
        surf.blit(dark, (0, 0))
