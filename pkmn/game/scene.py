"""Scene stack + input abstraction + the Game shell.

Scenes implement handle(inp) / update() / draw(surf). The stack draws
from the lowest opaque scene upward so dialogs can overlay the world.
Input is a plain object tests can poke directly — the pygame event pump
only feeds it, which keeps the whole client headless-testable.
"""
from __future__ import annotations

import json
import os

import pygame

from ..core.evolution import Surroundings
from ..data.repository import GameData
from .assets import Assets
from .audio import AudioManager
from . import keybinds
from . import daytime
from . import contract
import math
import time
from datetime import datetime

from .config import (A, B, DATA_DIR, DOWN, FPS, LEFT, LOGICAL_H, LOGICAL_W,
                     RIGHT, START, UP, WINDOW_H, WINDOW_W)
from . import save, text_boxes
from .regionmap import place_beyond
from .state import GameState
from .ui import opaque

# Physical key bindings are configurable per Game (see pkmn.game.keybinds);
# Game builds self.keymap = {keycode: action} from the loaded bindings.


class Input:
    """`pressed` is edge-triggered (this frame), `held` is level."""

    def __init__(self):
        self.pressed: set = set()
        self.held: set = set()
        self.raw: set = set()          # raw keycodes this frame (rebind menu)
        self.key_downs: list = []      # (keycode, unicode) pairs this frame

    def press(self, name: str) -> None:
        self.pressed.add(name)
        self.held.add(name)

    def press_raw(self, code: int) -> None:
        self.raw.add(code)

    def release(self, name: str) -> None:
        self.held.discard(name)

    def clear_frame(self) -> None:
        self.pressed.clear()
        self.raw.clear()
        self.key_downs.clear()


class Scene:
    translucent = False   # if True, the scene below is drawn beneath
    counts_playtime = True  # the title screen and its menus don't

    def __init__(self, game: "Game"):
        self.game = game

    def handle(self, inp: Input) -> None: ...
    def update(self) -> None: ...
    def draw(self, surf) -> None: ...
    def on_resume(self) -> None:
        """A scene above this one was popped. Run logic here (continue a
        script); the scene may push another scene straight away."""

    def on_focus(self) -> None:
        """This scene is on top once the frame's pushes and pops have
        settled. Start presentation here (music), so a scene that is
        only passed through on the way to another never touches it."""


class Game:
    """Owns the scene stack, game data, assets, and session state."""

    def __init__(self, *, headless: bool = False, seed: int | None = None,
                 data_dir: str | None = None, save_path: str | None = None,
                 game_dir: str = "game/assets", fullscreen: bool = False,
                 fill: bool = False, mute: bool = False,
                 controls_path: str | None = None, daynight=None,
                 cheat: bool = False, saves_dir: str | None = None,
                 legacy_saves: tuple = (), dev: bool | None = None):
        self.headless = headless
        if headless:
            os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
            os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
        pygame.init()
        self.fullscreen = False
        self.fill = fill                       # fill screen vs pixel-perfect
        if headless:
            self.window = pygame.display.set_mode((LOGICAL_W, LOGICAL_H))
        else:
            self._open_window(fullscreen)
        # a folder or a packed .pkmn.zip (pkmn/game/gamefs.py); game_dir
        # is always a real folder from here on
        from . import gamefs
        self.fs = gamefs.open_game(game_dir)
        game_dir = self.fs.root
        self.game_dir = game_dir
        self.manifest = self.fs.read_json("game.json")
        ev = self.manifest.get("engine_version", contract.ENGINE_VERSION)
        if not contract.compatible(ev):
            raise ValueError(
                f"region {self.manifest.get('name', game_dir)!r} targets "
                f"engine v{ev}, but this engine is v{contract.ENGINE_VERSION}. "
                f"This game requires a newer engine — update pokemon-python "
                f"or lower 'engine_version' in game.json.")
        pygame.display.set_caption(self.manifest.get("name", "pkmn"))
        self.canvas = opaque((LOGICAL_W, LOGICAL_H))
        # game.json "types" / "species" layer onto the dataset
        # (pkmn/data/typepack.py); a game without them gets plain Gen 5
        self.data = GameData.for_game(data_dir or self.manifest.get("data_dir")
                                      or DATA_DIR, self.manifest, game_dir)
        self.data.shiny_odds = int(self.setting("shiny_odds", 4096))
        from .dialog import register_type_colors
        register_type_colors(self.data.type_colors)
        if dev is None:
            dev = bool((self.manifest.get("settings") or {}).get("dev", False))
        self.dev = dev
        self.hotreload = None
        if dev:
            from .hotreload import HotReload
            self.hotreload = HotReload(self, watch=not headless
                                       and not self.fs.packed)
        self.assets = Assets(game_dir,
                             font=(self.manifest.get("settings") or {}).get("font"))
        self._seed = seed
        # saves (pkmn/game/save.py): `saves_dir` gives slots under
        # <saves_dir>/<game_id>/; `save_path` alone is one file (--save,
        # tools and tests). Either way a save from another game is
        # refused with a note for the title screen, never loaded.
        self.game_id = str(self.manifest.get("game_id") or self.fs.name)
        self.saves_dir = saves_dir
        self.save_path = save_path
        self.slot: int | None = None       # slot being played (slot mode)
        self.save_note = ""                # why a save was refused
        self.slots = []
        loaded = None
        if saves_dir:
            imported = save.import_legacy(saves_dir, self.game_id,
                                          legacy_saves, self._has_map)
            if imported:
                self.save_note = f"Moved your save from {imported} to slot 1."
            self.refresh_slots()
            self.has_save = any(not sl.empty for sl in self.slots)
        else:
            loaded = self._load_single(save_path) if save_path else None
            self.has_save = loaded is not None     # title offers CONTINUE
        self.state = loaded or GameState.new_game(
            self.data, manifest=self.manifest, seed=seed)
        text_boxes.install(self)        # window art and theme colours
        self.scenes: list[Scene] = []
        self.pending_warp = None        # (map, tile, facing) -> overworld warps
        self.input = Input()
        self.last_battle = None    # winner of the most recent battle
        self.running = True
        self.audio = AudioManager(game_dir, manifest=self.manifest, mute=mute)
        self.controls_path = controls_path
        self.bindings = keybinds.load(controls_path)
        self.keymap = keybinds.resolve(self.bindings)
        dn = daynight if daynight is not None else self.setting("daynight", "auto")
        self.clock_hour = None
        if isinstance(dn, str) and dn.isdigit():
            self.clock_hour, dn = int(dn) % 24, "auto"
        self.daynight = dn
        self.cheat = cheat                 # cheat console enabled
        self.battle_bg = "field"          # set per map; battles read it

    def feature(self, name: str, default: bool = True) -> bool:
        """Designer toggle: manifest["features"][name]; default ON."""
        return bool(self.manifest.get("features", {}).get(name, default))

    def setting(self, name: str, default):
        """A manifest setting; else its value in the game's `ruleset`
        (contract.RULESETS); else `default`."""
        own = self.manifest.get("settings", {})
        if name in own:
            return own[name]
        return contract.RULESETS.get(own.get("ruleset"), {}).get(name, default)

    def overworld(self):
        """The overworld scene, wherever it is in the stack, or None."""
        return next((s for s in self.scenes if hasattr(s, "world")), None)

    def current_map(self):
        """The map the player is on, or None outside the overworld."""
        for sc in reversed(self.scenes):
            tm = getattr(sc, "map", None)
            if tm is not None and getattr(tm, "props", None) is not None:
                return tm
        return None

    def surroundings(self) -> Surroundings:
        """The time, place and company an evolution can depend on."""
        tm = self.current_map()
        return Surroundings(
            time="night" if daytime.is_night(self.time_phase()) else "day",
            site=str(tm.props.get("evolution_site") or "") if tm else "",
            party=tuple(p.species_id for p in self.state.party
                        if not p.egg))

    def apply_bindings(self, bindings: dict) -> None:
        """Adopt a new key->action mapping and persist it to controls_path."""
        self.bindings = keybinds.normalize(bindings)
        self.keymap = keybinds.resolve(self.bindings)
        keybinds.save(self.bindings, self.controls_path)

    def now(self) -> float:
        """Hours on the console's clock, for things that grow over time."""
        return time.time() / 3600

    def today(self) -> int:
        """The day's number on the console's calendar."""
        return datetime.fromtimestamp(self.now() * 3600).toordinal()

    def time_phase(self) -> str:
        """Current day/night phase: 'morning' | 'day' | 'evening' | 'night'."""
        dn = self.daynight
        if dn in (False, "off", "none", None):
            return "day"
        if dn in daytime.PHASES:                 # pinned to one phase
            return dn
        return daytime.current_phase(self.clock_hour)

    # ── saves ────────────────────────────────────────────────────────
    def _load_single(self, path):
        """One-file mode: load `path`, or this game's own file beside it
        when `path` holds another game's save (that file is left alone)."""
        for p in (path, os.path.join(os.path.dirname(path),
                                     f"save-{self.game_id}.json")):
            try:
                env = save.read_save(p)
                if env is None:
                    return None
                save.check_game(env, self.game_id, self._has_map)
            except save.SaveError as e:
                self.save_note = self.save_note or str(e)
                if p == path:
                    self.save_path = os.path.join(os.path.dirname(path),
                                                  f"save-{self.game_id}.json")
                    continue
                return None
            self.save_path = p
            return save.state_from(self.data, env)
        return None

    def refresh_slots(self) -> None:
        if self.saves_dir:
            self.slots = save.list_slots(self.saves_dir, self.game_id,
                                         self._has_map)

    def load_slot(self, n: int) -> None:
        """Continue from slot n."""
        info = self.slots[n - 1]
        self.state = save.state_from(self.data, info.env)
        self.slot, self.save_path = n, info.path
        text_boxes.install(self)

    def new_game_in(self, n: int | None) -> None:
        """A fresh game that will save to slot n (None: the single file)."""
        self.state = GameState.new_game(self.data, manifest=self.manifest,
                                        seed=self._seed)
        text_boxes.install(self)
        if n is not None:
            self.slot = n
            self.save_path = save.slot_path(self.saves_dir, self.game_id, n)

    def save(self) -> None:
        """Save to the current slot or file."""
        path = self.save_path or save.DEFAULT_PATH
        save.write_save(path, self.state, game_id=self.game_id,
                        slot=self.slot, place=self.place_name())
        self.refresh_slots()

    def place_name(self) -> str:
        """Where the player is, for the slot picker and a Pokemon's "met at":
        the current map's place, fly_name or name. A room without any is in
        the place its door opens onto."""
        tm = self.current_map()
        if tm is None:
            return ""
        name = (tm.where(*self.state.tile)[1] or tm.props.get("fly_name")
                or tm.props.get("name"))
        ow = self.overworld()
        return str(name or (place_beyond(ow.world, tm.id) if ow else ""))

    def _has_map(self, map_id) -> bool:
        return self.fs.exists(f"maps/{map_id}.tmx")

    def whiteout_location(self):
        """Where the player reappears after whiting out: the manifest's
        'whiteout' location, else the start location. Tile None -> spawn."""
        w = self._map_heal_point() or self.manifest.get("whiteout") \
            or self.manifest.get("start", {})
        tile = tuple(w["tile"]) if w.get("tile") else None
        return w.get("map") or self.state.map_id, tile, w.get("facing", "down")

    def _map_heal_point(self):
        """The current map's `heal_point` property (JSON {map, tile}), so
        each area can send a beaten player to its nearest clinic."""
        for sc in self.scenes:
            tm = getattr(sc, "map", None)
            hp = tm.props.get("heal_point") if tm is not None else None
            if hp:
                try:
                    return json.loads(hp) if isinstance(hp, str) else dict(hp)
                except (ValueError, TypeError):
                    return None
        return None

    # ── scene stack ──────────────────────────────────────────────────
    def push(self, scene: Scene) -> None:
        self.scenes.append(scene)

    def pop(self) -> None:
        self.scenes.pop()
        if self.scenes:
            self.scenes[-1].on_resume()
        else:
            self.running = False

    def pop_quietly(self) -> None:
        """Take the top scene off to put another in its place: the scene
        below isn't told it has resumed, since it hasn't."""
        self.scenes.pop()

    def settle_focus(self) -> None:
        """Call on_focus on the top scene if it changed since last time.
        tick() does this once a frame, after input and update."""
        top = self.scenes[-1] if self.scenes else None
        if top is not None and top is not getattr(self, "_focused", None):
            self._focused = top
            top.on_focus()

    @property
    def top(self) -> Scene:
        return self.scenes[-1]

    # ── one frame (also the unit tests drive this directly) ─────────
    def tick(self) -> None:
        if not self.scenes:
            self.running = False
            return
        if self.hotreload is not None:
            self.hotreload.tick()
        if getattr(self.top, "counts_playtime", True):
            self.state.playtime += 1 / 60
        self.top.handle(self.input)
        if self.scenes:
            self.top.update()
        self.settle_focus()
        update_audio = getattr(self.audio, "update", None)
        if update_audio:
            update_audio()
        self.input.clear_frame()

    def _open_window(self, fullscreen: bool) -> None:
        """(Re)create the output window. Default (pixel-perfect) opens at
        the largest integer multiple of the 256x192 canvas that fits the
        desktop, so every pixel is uniform and crisp. Fill mode opens a
        1080p window (clamped to the desktop). Fullscreen uses the native
        resolution. Presentation adapts to the live window size (_fit)."""
        self.fullscreen = fullscreen
        if fullscreen:
            self.window = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            return
        info = pygame.display.Info()
        dw, dh = info.current_w or WINDOW_W, info.current_h or WINDOW_H
        if self.fill:
            size = (min(WINDOW_W, dw), min(WINDOW_H, dh))
        else:
            scale = max(1, min(dw // LOGICAL_W, (dh - 80) // LOGICAL_H))
            size = (LOGICAL_W * scale, LOGICAL_H * scale)
        self.window = pygame.display.set_mode(size, pygame.RESIZABLE)

    @staticmethod
    def _fit(win_w: int, win_h: int) -> tuple:
        """Largest *integer* aspect-correct (4:3) placement of the logical
        canvas in the window: (dst_w, dst_h, offset_x, offset_y). Integer
        scaling keeps pixels uniform and crisp; the remainder letterboxes."""
        scale = max(1, min(win_w // LOGICAL_W, win_h // LOGICAL_H))
        dst_w, dst_h = LOGICAL_W * scale, LOGICAL_H * scale
        return dst_w, dst_h, (win_w - dst_w) // 2, (win_h - dst_h) // 2

    def _present(self, win_w, win_h):
        """Scale the canvas to the window. Pixel-perfect by default
        (integer nearest); fill mode uses sharp-bilinear (integer
        pre-scale then a gentle high-quality fit) to fill the screen
        cleanly without the uneven pixels of raw non-integer nearest."""
        if not self.fill:
            dw, dh, ox, oy = self._fit(win_w, win_h)
            return pygame.transform.scale(self.canvas, (dw, dh)), ox, oy
        scale = min(win_w / LOGICAL_W, win_h / LOGICAL_H)
        dw, dh = round(LOGICAL_W * scale), round(LOGICAL_H * scale)
        factor = max(1, math.ceil(scale))
        pre = pygame.transform.scale(
            self.canvas, (LOGICAL_W * factor, LOGICAL_H * factor))
        return (pygame.transform.smoothscale(pre, (dw, dh)),
                (win_w - dw) // 2, (win_h - dh) // 2)

    def draw(self) -> None:
        self.canvas.fill((16, 16, 24))
        start = len(self.scenes) - 1
        while start > 0 and self.scenes[start].translucent:
            start -= 1
        for sc in self.scenes[start:]:
            sc.draw(self.canvas)
        win_w, win_h = self.window.get_size()
        scaled, ox, oy = self._present(win_w, win_h)
        self.window.fill((0, 0, 0))                  # letterbox bars
        self.window.blit(scaled, (ox, oy))
        pygame.display.flip()

    # ── interactive loop ─────────────────────────────────────────────
    def run(self) -> None:
        from .cheat import CheatConsoleScene
        clock = pygame.time.Clock()
        while self.running:
            for ev in pygame.event.get():
                if ev.type == pygame.QUIT:
                    self.running = False
                elif ev.type == pygame.KEYDOWN and ev.key == pygame.K_F11:
                    self._open_window(not self.fullscreen)
                elif (ev.type == pygame.KEYDOWN and ev.key == pygame.K_F5
                      and self.hotreload is not None):
                    self.hotreload.request(("map", "scripts", "songs"))
                elif (ev.type == pygame.KEYDOWN
                      and ev.key == pygame.K_BACKQUOTE
                      and self.cheat):
                    # Toggle cheat console with ~ (backquote)
                    if self.scenes and isinstance(self.scenes[-1], CheatConsoleScene):
                        self.pop()
                    else:
                        self.push(CheatConsoleScene(self))
                elif ev.type == pygame.KEYDOWN:
                    self.input.key_downs.append((ev.key, ev.unicode))
                    self.input.press_raw(ev.key)        # for the rebind menu
                    if ev.key in self.keymap:
                        self.input.press(self.keymap[ev.key])
                elif ev.type == pygame.KEYUP and ev.key in self.keymap:
                    self.input.release(self.keymap[ev.key])
                elif ev.type == pygame.VIDEORESIZE and not self.fullscreen:
                    self.window = pygame.display.set_mode(
                        (ev.w, ev.h), pygame.RESIZABLE)
            self.tick()
            self.draw()
            clock.tick(FPS)
        pygame.quit()
