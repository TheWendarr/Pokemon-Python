"""Overworld scene: tile-grid movement with full-tile commitment and
tap-to-turn, collision, NPCs, signs, warps, tall-grass encounters,
step-on/auto triggers, trainer line-of-sight battles, and the event
script runner that glues them together."""
from __future__ import annotations

import random

import pygame

from ..battle import passives
from ..battle.tactics import parse_items
from ..core import friendship, pokerus
from . import (anim, battle_fx, daytime, field_abilities, poketch, raising, scenery,
               safari, trainer_class, weather)
from .config import (A, DIRS, DOWN, ENCOUNTER_CHANCE, LEFT,
                     LOGICAL_H, LOGICAL_W, RIGHT, START, TILE, TURN_FRAMES,
                     UP, WALK_SPEED, SCALE as S)
from .dialog import DialogScene
from .follower import Follower
from .keybinds import SELECT
from .contract import ENCLOSED_BGS, SPINS, battle_bg_base
from .nav import CROSSINGS, Nav, Pos
from .platforms import Fleet
from .people import THINGS, Boulder, HiddenItem, Npc, Thing, Trainer, visible
from .phone import Phone
from .placesign import PlaceSign
from .rematch import Rematches
from .scene import Scene
from .script import (DONE, ScriptRunner, party_entries, resolve_script,
                     trainer_id)
from .tilemap import TileMap, World
from .wild import ROCK_CHANCE, WildLife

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
IDEAS = (40, 160)               # frames between two ideas of a person who moves
POISON_STEPS = 4                # poison hurts every so many steps
WINCE = 16                      # frames the screen winces for
POISON_COLOR, SAND_COLOR, HAIL_COLOR = \
    (120, 40, 160), (190, 120, 40), (150, 190, 230)
SPIN = ("down", "left", "up", "right")
STAIRS_BOB = S                  # tread bob mid-step on stairs: one art pixel
FADE_OUT = 12                   # frames the screen darkens before a warp
FADE_IN = 14                    # frames it takes to clear after a map load


class OverworldScene(Scene):
    def __init__(self, game):
        super().__init__(game)
        self._encounters = game.fs.read_json("encounters.json")
        self.scripts = game.fs.read_json("scripts.json")
        self.map: TileMap = None
        self.field_music: str | None = None   # track to resume on focus
        self.people: dict[str, list[Npc]] = {}  # map id -> who stands there
        self.roam = True                    # people move about (`move`)
        self._ideas = random.Random(1)      # theirs: battles keep st.rng
        self._talk_next = None              # talk once they finish a step
        self.crossing = ""                  # the wall or whirlpool being crossed
        self.strength = False               # boulders give way on this map
        self.place = ("", "")               # (district, place) last arrived at
        self.place_sign = None              # a PlaceSign while it shows
        self.wild = WildLife(self)          # what lives here (wild.py)
        self.rematches = Rematches(self)    # who fights again (rematch.py)
        self.phone = Phone(self)            # numbers and calls (phone.py)
        self.follower = Follower(self)      # who walks behind (follower.py)
        self.fleet = Fleet(self)            # moving platforms (platforms.py)
        self.moving = False
        self.move_px = 0
        self.walk_t = 0.0
        self.turn_cool = 0
        self._running = False
        self.script: ScriptRunner | None = None
        self.cutscene: dict | None = None   # {'npc', 'pause', 'then'}
        self.healing = None                 # a nurse at work (healing.py)
        self.world = World(game.game_dir)   # caches maps; stitches neighbours
        # movement rules (pkmn/game/nav.py); flags are read live from
        # whatever GameState the game holds, NPCs block on the current map
        self.nav = self._make_nav()
        game.assets.use_player(game.state.player_sprite)
        self.surfing = False                # riding water (Surf)
        self.jump = False                   # mid ledge-hop
        self._glide = None                  # sliding or spinning: see _carry_on
        self.led = None                     # a script walks them: see lead_player
        self.view = None                    # a script holds the view: see look_at
        self.wince_t = None                 # frames since walking last hurt
        self.wince_color = POISON_COLOR
        self._rise = 0                      # -1 / 1: up / down sideways stairs
        # small motion (docs/ANIMATIONS.md 4.2-4.7, 4.11)
        self.fx_t = 0                       # frame counter for the below
        self.bump_t = None                  # frames since walking into a wall
        self.land_t = None                  # frames since a ledge landing
        self.rustles: dict = {}             # grass tile -> (frame, dir)
        self.dust: list = []                # [x, y, frame] puffs in map px
        self._run_steps = 0                 # every second running step puffs
        self.sky = weather.Sky((LOGICAL_W, LOGICAL_H))
        self._screen_pos = None             # player's centre on screen
        self._stairs = None                 # style of the stairs mid-step on
        self._move_dist = TILE              # px for the current step (2x on a jump)
        self.fade_out = None                # {'t', 'warp'}: fading before a warp
        self.fade_in = 0                    # frames of fade-in left after a load
        self._booted = False                # first load_map defers entry events
        self._pending_entry = None          # (steps, event_key) to fire on boot
        self._welcome = None                # the manifest's on_continue script
        at = game.state.tile
        self.load_map(game.state.map_id, at and self.world.get(game.state.map_id).standing_room(*at))
        self._booted = True

    # ── world management ─────────────────────────────────────────────
    def load_map(self, map_id: str, tile=None) -> None:
        flags = self.game.state.flags
        elsewhere = self.map is not None and self.map.id != map_id
        came_from, self.map = self.map, self.world.get(map_id)
        safari.left(self.game.state, came_from, self.map)
        self.game.state.map_id = map_id
        self.game.state.tile = tuple(tile if tile is not None else self.map.spawn)
        self.follower.tuck()
        self.people = {}
        self.fleet.reset()
        self._place_people(self.map)
        self.strength = False
        self._talk_next = None
        self.moving = False
        self.move_px = 0
        self.jump = False
        self._glide = None
        self.led = self.view = None
        self.bump_cool = 0          # throttles the wall-bump sound
        self.game.state.z = 0      # elevation resets on map load (warps land at ground)
        self.script = None
        self.parallel: list = []      # parallel-process event runners
        self.screen_fx = None
        self.cutscene = None
        self.healing = None
        self.backdrop = None
        self.surfing = self.map.is_surf(*self.game.state.tile)
        self.sky.at_once = True
        self.fade_out = None
        self.fade_in = FADE_IN
        self.place_sign = None      # the old place's stays behind
        self.game.state.visited_maps.add(map_id)
        self.wild.end_chain()
        if elsewhere:
            self.wild.move_roamers()
        if not self.can_bike():
            self.game.state.bike = ""
        self.field_music = self._map_music()
        self.game.audio.play_music(self.field_music)
        self.game.battle_bg = self.map.props.get("battle_bg", "field")
        self._arrive_at_place(show=self._booted)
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

    def welcome_back(self, script) -> None:
        """A saved game goes on: run `script` before the player can move,
        after whatever the map itself starts."""
        self._welcome = script or None

    # ── hot reload (pkmn/game/hotreload.py) ──────────────────────────
    def reload_content(self, parts) -> list[str]:
        """Reload `parts` ({'map', 'scripts'}) from disk, keeping the
        player where they are. Returns messages for the log. A file that
        fails to load keeps the old version."""
        msgs = []
        if self.script is not None or self.parallel:
            msgs.append("cancelled the running script")
        self.led = self.view = None
        self.script = None
        self.parallel = []
        self.cutscene = None
        self.healing = None
        root = self.game.game_dir
        if "scripts" in parts:
            try:
                scripts = self.game.fs.read_json("scripts.json")
                encounters = self.game.fs.read_json("encounters.json")
            except (OSError, ValueError) as e:
                msgs.append(f"scripts not reloaded: {e}")
            else:
                self.scripts, self._encounters = scripts, encounters
                self.phone = Phone(self)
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
            self.nav = self._make_nav()
            self.map = tm
            self.people = {}
            self.fleet.reset()
            self._place_people(tm)
            self.moving = False
            self.move_px = 0
            self.follower.tuck()
            music = self._map_music()
            if music != self.field_music:
                self.field_music = music
                self.game.audio.play_music(music)
            self.game.battle_bg = tm.props.get("battle_bg", "field")
            msgs.append(f"map {st.map_id} reloaded")
        return msgs

    # ── bicycle ──────────────────────────────────────────────────────
    def _make_nav(self) -> Nav:
        return Nav(self.world, _LiveFlags(self.game), self._someone_at,
                   bike=lambda: self.game.state.bike)

    def _map_music(self) -> str:
        if self.game.state.bike and self.game.setting("bike_music", ""):
            return self.game.setting("bike_music", "")
        return self.map.props.get("music", "route")

    def can_bike(self) -> bool:
        """Is cycling allowed here? A map's `bike` property says; without
        one, out of doors (seamless maps) yes and indoors no."""
        return bool(self.map.props.get("bike", self.map.is_seamless))

    def can_fast_travel(self) -> bool:
        """May the player fast travel from here? A map's `fast_travel`
        property says; without one, out of doors (seamless maps and Fly
        destinations) yes, in houses and caves no. Never on a Safari visit."""
        props = self.map.props
        return not self.game.state.safari and bool(props.get(
            "fast_travel", self.map.is_seamless or props.get("fly_name")))

    def get_off(self) -> None:
        if self.game.state.bike:
            self.game.state.bike = ""
            self.field_music = self._map_music()
            self.game.audio.play_music(self.field_music)

    def toggle_bike(self) -> str:
        """Use the bicycle: get on or off. Returns a note if it can't."""
        st = self.game.state
        if st.bike:
            if self.nav.tile_flags(self._pos(*st.tile)).get("bike_only"):
                return "You can't get off here!"
            self.get_off()
            return ""
        if self.surfing or not self.can_bike():
            return "You can't cycle here."
        st.bike = "low"
        self.game.audio.play_sfx("confirm")
        if self.field_music != self._map_music():
            self.field_music = self._map_music()
            self.game.audio.play_music(self.field_music)
        return ""

    def _use_registered(self) -> None:
        """SELECT: use the key item registered in the bag, else look at
        the Poketch."""
        from .menus import BagScene
        item = self.game.state.registered
        if not item or self.game.state.bag.get(item, 0) <= 0:
            if poketch.has(self.game.state):
                self.game.push(poketch.PoketchScene(self.game))
            return
        bag = BagScene(self.game)
        if bag._field_use(item, self.game.data.item(item)):
            if bag.note:
                self.game.push(DialogScene(self.game, [bag.note]))

    def weather(self) -> str | None:
        """The map's weather, as the player finds it: Defog lifts fog."""
        w = weather.on_map(self, self.map) if self.map else None
        return None if w == "fog" and self.game.state.can_defog else w

    @property
    def weather_fx(self):
        """The particles on show (weather_fx.Weather), if any."""
        return self.sky.fx

    def battle_ground(self) -> str:
        """The backdrop of a battle starting where the player stands:
        open water while surfing, else the tile's own, else the map's.
        Caves and rooms look the same all over."""
        own = self.map.props.get("battle_bg", "field")
        base = battle_bg_base(own)
        if base in ENCLOSED_BGS:
            return own
        if self.surfing:
            return own if base == "water" else "water"
        st = self.game.state
        return self.map.battle_bg(*st.tile, st.z) or own

    def battle_weather(self) -> str | None:
        """The same as a battle starting here has it."""
        return weather.BATTLE.get(self.weather())

    # ── people ───────────────────────────────────────────────────────
    @property
    def npcs(self) -> list[Npc]:
        """The people on the current map."""
        return self.people.setdefault(self.map.id, []) if self.map else []

    @npcs.setter
    def npcs(self, people) -> None:
        for n in people:
            n.map_id = self.map.id
        self.people[self.map.id] = people

    def _place_people(self, tm: TileMap) -> list[Npc]:
        """Bring a map's people in line with the flags: newcomers appear,
        those whose time is over leave, and the rest stay as they are."""
        flags = self.game.state.flags
        here = {id(n.spawn): n for n in self.people.get(tm.id, ())}
        self.people[tm.id] = out = []
        for cls, spawns in ((Npc, tm.npcs), (Trainer, tm.trainers)):
            out += [here.get(id(s)) or cls(s, tm.id)
                    for s in spawns if visible(s, flags)]
        classes = trainer_class.known(self.game.manifest)
        for n in out:
            if isinstance(n, Trainer) and not n.sprite:
                n.sprite = classes.get(n.trainer_class, {}).get("sprite", "")
            if n.move and id(n.spawn) not in here:   # or all set off at once
                n.think = self._ideas.randint(0, IDEAS[1])
        out += [here.get(id(s)) or THINGS[s.kind](s, tm.id)
                for s in tm.things if visible(s, flags)]
        return out

    def people_on(self, tm: TileMap) -> list[Npc]:
        """The people of a map in view, placed the first time it's asked."""
        got = self.people.get(tm.id)
        return self._place_people(tm) if got is None else got

    def _npc_pos(self, npc) -> Pos:
        return Pos(npc.map_id or self.map.id, *npc.tile, self.game.state.z)

    def _someone_at(self, map_id: str, x: int, y: int) -> bool:
        """Does anyone stand on a tile, in the frame of `map_id`? Looks
        across seamless edges."""
        r = self.world.resolve(map_id, x, y)
        if r is None:
            return False
        self.people_on(r[0])
        spot = (r[0].id, r[1], r[2])
        for people in self.people.values():
            for n in people:
                if n.hidden or not n.solid:
                    continue
                if self._spot(n) == spot or n.roaming and n.path \
                        and self._spot(n, n.path[0]) == spot:
                    return True             # there, or about to be
        return False

    def _spot(self, npc, tile=None) -> tuple | None:
        """(map id, x, y) of the tile under a person, on the map that owns
        it (someone may have walked over an edge)."""
        r = self.world.resolve(npc.map_id or self.map.id, *(tile or npc.tile))
        return (r[0].id, r[1], r[2]) if r else None

    def find_npc(self, name: str):
        """A visible person by name: on this map first, then next door."""
        for people in [self.npcs, *self.people.values()]:
            for n in people:
                if n.name == name and not n.hidden:
                    return n
        return None

    def hide_npc(self, name: str) -> None:
        npc = self.find_npc(name)
        if npc:
            npc.hidden = True

    def _occupied(self, x, y) -> bool:
        return self._someone_at(self.map.id, x, y)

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
        door's job). Rendering already drew the neighbour and its people,
        so only what belongs to the map as a whole changes: its music,
        battle background, place name and the Fly list."""
        st = self.game.state
        old, sx, sy = self.map, tile[0] - st.tile[0], tile[1] - st.tile[1]
        self.map = tm
        safari.left(st, old, tm)
        st.map_id = tm.id
        st.tile = tuple(tile)
        self.follower.tile = (self.follower.tile[0] + sx,
                              self.follower.tile[1] + sy)
        near = {tm.id, old.id} | {nb for nb, _ in tm.connections.values()}
        self.people = {k: v for k, v in self.people.items() if k in near}
        self._place_people(tm)
        self.surfing = tm.is_surf(*tile)
        # puffs and rustling grass are placed in map coordinates
        self.rustles = {(x + sx, y + sy): v
                        for (x, y), v in self.rustles.items()}
        for p in self.dust:
            p[0], p[1] = p[0] + sx * TILE, p[1] + sy * TILE
        if self.view is not None:
            (x, y), to = self.view["from"], self.view["to"]
            self.view["from"] = x + sx * TILE, y + sy * TILE
            self.view["to"] = to and (to[0] + sx, to[1] + sy)
        st.visited_maps.add(tm.id)
        self.wild.end_chain()
        self.wild.move_roamers()
        self.game.battle_bg = tm.props.get("battle_bg", "field")
        # maps that share a track keep whatever is playing, so a song a
        # script chose isn't cut off by a map edge
        cycling = bool(st.bike and self.game.setting("bike_music", ""))
        if not self.can_bike():
            self.get_off()
        elif not cycling and tm.props.get("music", "route") \
                != old.props.get("music", "route"):
            self.field_music = self._map_music()
            self.game.audio.play_music(self.field_music)
        self._arrive_at_place()

    def _arrive_at_place(self, show: bool = True) -> None:
        """Slide in the sign of a newly entered place (placesign.py). Maps
        without a `place` (houses, caves' side rooms) belong to the last
        one."""
        here = district, name = self.map.where(*self.game.state.tile)
        if not name or here == self.place:
            return
        self.place = here
        if show:
            sign = PlaceSign(name, district,
                             self.game.setting("place_sign", "box"))
            self.place_sign = (self.place_sign.then(sign) if self.place_sign
                               else sign)

    # ── scripts & cutscenes ──────────────────────────────────────────
    def _time_ok(self, trig) -> bool:
        """A trigger with a `time` field only fires during those phases."""
        if not getattr(trig, "time", ""):
            return True
        return self.game.time_phase() in {p.strip() for p in trig.time.split(",")}

    def start_script(self, steps, npc=None, event_key="",
                     parallel=False) -> None:
        if npc is not None and not event_key:
            event_key = f"{npc.map_id or self.map.id}:npc:{npc.name}"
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
            self.view = None               # ... and so does a held view

    def start_npc_route(self, npc, route) -> None:
        """Walk an NPC through a sequence of direction steps (a move route).
        Scripts are responsible for keeping the path clear."""
        npc.settle()
        x, y = npc.tile
        here = npc.map_id or self.map.id
        path = []
        for step in route:
            d = DIRS.get(step)
            if d:
                x, y = x + d[0], y + d[1] + self.nav.rise(Pos(here, x, y), step)
                path.append((x, y))
        self.follower.make_way([npc.tile, *path])
        npc.path = path
        npc.move_px = 0

    def on_resume(self) -> None:
        st = self.game.state
        self.wild.after_battle()
        if self.map is not None and self.map.id != st.map_id:
            self.load_map(st.map_id, st.tile)   # whiteout teleported us
            return
        s = self.script
        if s is not None and s.resume() == DONE:
            self._script_done(s)
        safari.after_battle(self)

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

    def start_npc_walk(self, npc, dest: tuple, around: bool = False) -> None:
        """Straight-line walk (scripts are responsible for clear paths), or
        with `around` the shortest way round people and walls, if there is
        one."""
        npc.settle()
        path = []
        x, y = npc.tile
        if around:
            at = self._npc_pos(npc)
            you = self.game.state.tile if at.map_id == self.map.id else None
            way = self.nav.way(at, Pos(at.map_id, *dest), False, hops=False,
                               avoid=(you,))
            path = [pos.tile for _d, pos in way or ()]
            x, y = path[-1] if path else (x, y)
        dx = (dest[0] > x) - (dest[0] < x)
        dy = (dest[1] > y) - (dest[1] < y)
        while x != dest[0]:
            x += dx
            path.append((x, y))
        while y != dest[1]:
            y += dy
            path.append((x, y))
        self.follower.make_way(path)
        npc.path = path
        npc.move_px = 0

    def lead_player(self, dest: tuple, facing: str = "") -> bool:
        """A script walks the player to a tile, round people and walls, and
        turns them to `facing`. Nothing happens to them on the way: no wild
        creature, trainer or trigger. With no way there they are simply put
        there. True: they have set off, and the script waits."""
        st = self.game.state
        self.get_off()
        way = self.nav.way(self._pos(*st.tile), self._pos(*dest), self.surfing)
        if not way:
            if way is None:
                st.tile = tuple(dest)
                self.follower.tuck()
            st.facing = facing or st.facing
            return False
        self.led = {"way": [d for d, _pos in way], "facing": facing}
        self._lead_on()
        return True

    def _lead_on(self) -> None:
        """The next step of a scripted walk, or its end."""
        st, led = self.game.state, self.led
        if led["way"]:
            st.facing = led["way"].pop(0)
            step = self.nav.step(self._pos(*st.tile), st.facing, self.surfing)
            if step.ok:
                self._set_off(st.facing, step)
                return
        self.led = None                     # there, or someone is in the way
        st.facing = led["facing"] or st.facing
        s = self.script
        if s is not None and s.resume() == DONE:
            self._script_done(s)

    def look_at(self, tile=None, frames: int = 30) -> None:
        """Slide the view to a tile (halves are fine: [11.5, 8]) and hold it
        there, until it slides back to the player (no tile), the script ends
        or the map changes."""
        self.view = {"from": self._camera(), "to": tile, "t": 0, "n": frames}
        if tile is None and not frames:
            self.view = None

    def _trainer_spotted(self, trainer: Trainer, dist: int) -> None:
        """`dist`: tiles between the trainer and the player, plus one."""
        tx, ty = trainer.tile
        dx, dy = DIRS[trainer.facing]
        trainer_steps = [(tx + dx * i, ty + dy * i) for i in range(1, dist)]
        self.follower.make_way(trainer_steps)
        self.cutscene = {"npc": trainer, "pause": 30}
        self.game.audio.play_sfx("alert")
        trainer.path = trainer_steps
        self.game.state.facing = OPPOSITE[trainer.facing]

        self.cutscene["then"] = lambda: self.start_script(
            self._trainer_script(trainer))

    def _partner_of(self, trainer: Trainer) -> Trainer | None:
        """Who fights alongside: `partner` on either of the two names the
        other."""
        def pair(a, b):
            return bool(a.partner) and a.partner == b.name
        for n in self.people.get(trainer.map_id or self.map.id, ()):
            if isinstance(n, Trainer) and n is not trainer and not n.hidden \
                    and self.rematches.open(n) \
                    and (pair(trainer, n) or pair(n, trainer)):
                return n
        return None

    def _is_double(self, trainer: Trainer) -> bool:
        return trainer.format == "double" or bool(self.game.state.partner) \
            or self._partner_of(trainer) is not None

    def _can_fight(self, trainer: Trainer) -> bool:
        """A two-on-two battle needs two creatures fit to fight, one if
        someone is along."""
        able = sum(m.current_hp > 0 for m in self.game.state.party)
        return able >= (1 if self.game.state.partner else 2) or not self._is_double(trainer)

    def _battle_of(self, trainer: Trainer) -> dict:
        """The `battle` step a trainer stands for, class and all."""
        return trainer_class.fill(self.game, {
            "trainer": trainer.name, "party": self.rematches.party(trainer),
            "trainer_class": trainer.trainer_class,
            "items": trainer.items, "ai": trainer.ai, "style": trainer.style,
            "prize": trainer.prize, "flag": trainer.flag,
            "music": trainer.music, "last_music": trainer.last_music,
            "sprite": trainer.sprite})

    def _trainer_script(self, trainer: Trainer) -> list:
        """What a trainer says, and the battle; two partners fight as one
        team, their creatures side by side."""
        mate = self._partner_of(trainer)
        again = [n.flag for n in (trainer, mate)
                 if n is not None and n.flag in self.game.state.flags]
        battle = {**self._battle_of(trainer), "again": again}
        if self._is_double(trainer):
            battle["format"] = "double"
            battle["partner"] = bool(self.game.state.partner)
        steps = [{"say": "|".join(trainer.before)}]
        if mate is not None and mate.flag != trainer.flag:
            other = self._battle_of(mate)
            a, b = party_entries(battle["party"]), party_entries(other["party"])
            styles = [s for s in (battle.get("style"), other.get("style")) if s]
            battle.update(
                trainer=f"{battle['trainer']} & {other['trainer']}",
                prize=battle["prize"] + other["prize"],
                party=a[:1] + b[:1] + a[1:] + b[1:],
                owners=[0, 1] + [0] * (len(a) - 1) + [1] * (len(b) - 1),
                ids=[trainer_id(battle), trainer_id(other)],
                items=parse_items(battle["items"]) + parse_items(other["items"]),
                style="|".join(styles),
                ai="smart" if "smart" in (battle["ai"], other["ai"])
                else battle["ai"])
            return [*steps, {"say": "|".join(mate.before)},
                    {"battle": battle}, {"set_flag": mate.flag}]
        return [*steps, {"battle": battle}]

    def _check_trainer_los(self) -> bool:
        me = self.nav.canonical(self._pos(*self.game.state.tile))
        everyone = [n for people in list(self.people.values()) for n in people]
        for n in everyone:
            if not isinstance(n, Trainer) or n.hidden \
                    or not self.rematches.open(n) or n.path \
                    or not self._can_fight(n):
                continue
            at = Pos(n.map_id or self.map.id, *n.tile)
            for dist in range(1, n.sight + 1):
                prev, at = at, at.moved(n.facing)
                if self.nav.blocked(at):
                    break
                # a cliff hides you: sight follows the ground, up and down
                # staircases but not over a drop
                if not self.nav.level_ok(prev, n.facing, at):
                    break
                spot = self.nav.canonical(at)
                if (spot.map_id, spot.tile) == (me.map_id, me.tile):
                    self._trainer_spotted(n, dist)
                    return True
                if self.nav.is_occupied(at):
                    break
        return False

    # ── input ────────────────────────────────────────────────────────
    def handle(self, inp) -> None:
        """Authentic grid movement: a step, once started, always
        completes the full tile; tapping a new direction turns in place
        first; holding walks tile by tile. Hold B to run."""
        from .config import B
        self._running = B in inp.held and self.led is None
        st = self.game.state
        if self.fade_out is not None:
            return  # mid-warp: the screen is going dark
        if self.cutscene is not None or self.script is not None \
                or self._welcome:
            return  # events own the player during cutscenes
        if self.moving or self.fleet.riding():
            return  # committed to the current grid step, or being carried
        if START in inp.pressed:
            from .menus import PauseScene
            self.game.push(PauseScene(self.game))
            return
        if A in inp.pressed:
            self._interact()
            return
        if SELECT in inp.pressed:
            self._use_registered()
            return
        if st.bike and B in inp.pressed:        # change gear
            st.bike = "low" if st.bike == "high" else "high"
            self.game.audio.play_sfx("menu_select")
        if self._talk_next is not None:
            return  # about to be spoken to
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
            self._set_off(d, step)
        elif step.kind == "bump" and (self._push_boulder(d)
                                      or self.fleet.call(d)):
            pass
        elif step.kind == "bump" and self.bump_cool == 0:   # walked into something solid
            self.game.audio.play_sfx("bump")
            self.bump_cool = 12
            self.bump_t = 0                 # 4.4: nudge toward the wall

    def _set_off(self, d: str, step) -> None:
        self.moving, self.move_px = True, 0
        self.follower.step()
        self._dest = step.dest.tile
        self._step_fx(d, step)
        self._move_dist, self.jump = step.tiles * TILE, step.kind == "ledge"
        self._stairs = step.stairs
        self._rise = 0 if d in (UP, DOWN) \
            else self._dest[1] - self.game.state.tile[1]
        if step.stairs in ("stairs", "ladder"):
            self.game.audio.play_sfx("stairs")

    def _carry_on(self) -> None:
        """Ice and spin tiles: go on without a key held, unless something
        has happened on the tile just reached. `_glide` remembers the way:
        a loop of spin tiles lets go after one round."""
        st, was = self.game.state, self._glide
        self._glide = None
        if self.moving or self.fade_out is not None or self.script is not None \
                or self.cutscene is not None or self.game.top is not self \
                or self.game.pending_warp:
            return
        on = self.nav.carry(self._pos(*st.tile), st.facing,
                            bool(was and was["spin"]), self.surfing)
        if on is None:
            return
        d, spinning, step = on
        seen = was["seen"] if was else set()
        if (self.map.id, st.tile, st.facing) in seen:
            return
        seen.add((self.map.id, st.tile, st.facing))
        self._glide = {"spin": spinning, "seen": seen}
        st.facing = d
        self._set_off(d, step)

    def _is_grass(self, tile) -> bool:
        try:
            return self.world.is_grass(self.map.id, *tile, self.game.state.z)
        except (IndexError, KeyError, AttributeError):
            return False

    def _step_fx(self, d, step) -> None:
        """A step begins: rustle the grass it enters (4.7) and, running,
        kick up dust behind the feet every second step (4.2)."""
        st = self.game.state
        if step.kind != "ledge" and self._is_grass(self._dest):
            self.rustles[tuple(self._dest)] = (self.fx_t, d)
        if (st.bike or self._running and self.game.feature("running")) \
                and not self.surfing:
            self._run_steps += 1
            if self._run_steps % 2 == 0:
                tx, ty = self.game.state.tile
                self.dust.append([tx * TILE + TILE // 2,
                                  ty * TILE + TILE - 2 * S, 0])
        else:
            self._run_steps = 0

    def _tick_fx(self) -> None:
        self.fx_t += 1
        if self.view is not None:
            self.view["t"] += 1
            if self.view["to"] is None and self.view["t"] >= self.view["n"]:
                self.view = None            # back with the player
        if self.wince_t is not None:
            self.wince_t += 1
            if self.wince_t >= WINCE:
                self.wince_t = None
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
        self.sky.update(self.weather())

    @staticmethod
    def _dust_len() -> int:
        sh = battle_fx.sheets()
        return sh.length("dust_puff") if sh.has("dust_puff") else 12

    def player_screen_pos(self):
        """The player's centre on screen at the last draw (the trainer
        battle intro closes its iris there)."""
        return self._screen_pos

    # ── boulders and items ───────────────────────────────────────────
    def _push_boulder(self, d: str) -> bool:
        """Lean on a boulder in front: it rolls one tile if there is room."""
        st = self.game.state
        if not self.strength or self.surfing:
            return False
        front = self._pos(*st.tile).moved(d)
        r = self.world.resolve(front.map_id, front.x, front.y)
        spot = (r[0].id, r[1], r[2]) if r else None
        rock = next((n for people in self.people.values() for n in people
                     if isinstance(n, Boulder) and not n.hidden
                     and not n.path and self._spot(n) == spot), None)
        if rock is None or not self.nav.level_ok(self._pos(*st.tile), d, front):
            return False
        if not self._free_step(rock, d, st.z):
            return False
        self._send(rock, d)
        self.game.audio.play_sfx("bump")
        return True

    def _free_step(self, n, d: str, z: int = 0) -> bool:
        """Could someone who isn't the player step this way? Only onto
        open ground of their own map, never a doorway or the player."""
        at = Pos(n.map_id or self.map.id, *n.tile, z)
        to = at.moved(d)
        tm = self.world.get(at.map_id)
        if not tm.in_bounds(*to.tile) or to.tile in tm.warps \
                or to.tile in tm.decks:
            return False
        here = self.nav.canonical(to)
        st = self.game.state
        tiles = [st.tile] + ([self._dest] if self.moving else [])
        if self.follower.seen():
            tiles.append(self.follower.tile)
        for t in tiles:
            me = self.nav.canonical(self._pos(*t))
            if me and here and (me.map_id, me.tile) == (here.map_id, here.tile):
                return False
        ground = self.nav.tile_flags(to)
        if any(ground.get(f) for f in ("bike_only", "mud_slope", "ice",
                                       *SPINS.values())):
            return False
        step = self.nav.step(at, d)
        return step.ok and step.kind == "walk" and not step.stairs

    @staticmethod
    def _send(n, d: str) -> None:
        dx, dy = DIRS[d]
        n.path, n.move_px = [(n.tile[0] + dx, n.tile[1] + dy)], 0
        n.roaming = True

    def boulder_talk(self) -> None:
        """A pressed at a boulder: offer Strength to those who have it."""
        def use(i):
            if i == 0:
                self.strength = True
                self.game.push(DialogScene(
                    self.game, ["Boulders can now be pushed around!"]))
        if self.strength:
            self.game.push(DialogScene(
                self.game, ["Boulders can be pushed around here."]))
        elif self.game.state.can_strength:
            from .menus.choice import ask
            ask(self.game, "It's a heavy boulder. Use Strength to move it?",
                ["YES", "NO"], use)
        else:
            self.game.push(DialogScene(self.game, [
                "It's a heavy boulder, but a strong POKEMON might be able "
                "to push it."]))

    CROSSING_TEXT = {
        "rock_climb": ("The wall is very rocky. Use Rock Climb?",
                       "The wall is very rocky. A POKEMON might be able to "
                       "climb it."),
        "whirlpool": ("A whirlpool blocks the way. Use Whirlpool?",
                      "It's a vicious whirlpool. A POKEMON might be able to "
                      "get across.")}

    def _try_crossing(self) -> bool:
        """A at a rock wall or a whirlpool: offer the move that gets over
        it, and carry the player across in one go."""
        st = self.game.state
        over = self.nav.crossing(self._pos(*st.tile), st.facing, self.surfing)
        if over is None:
            return False
        kind, step = over
        offer, hint = self.CROSSING_TEXT[kind]
        if CROSSINGS[kind] not in st.flags or not step.ok:
            self.game.push(DialogScene(self.game, [hint]))
            return True

        def go(i):
            if i == 0:
                self.get_off()
                self.moving, self.move_px = True, 0
                self._dest, self._move_dist = step.dest.tile, step.tiles * TILE
                self.jump, self._stairs, self._rise = False, None, 0
                self.crossing = kind
        from .menus.choice import ask
        ask(self.game, offer, ["YES", "NO"], go)
        return True

    def _boulder_landed(self, rock) -> None:
        for trig in self.world.get(rock.map_id).triggers:
            if trig.when == "boulder" and trig.tile == rock.tile \
                    and self._time_ok(trig) and not (
                    trig.unless_flag in self.game.state.flags):
                self.start_script(
                    self.scripts.get(trig.script, []),
                    event_key=f"{rock.map_id}:trig:{trig.script}:{trig.tile}")
                return

    def receive(self, item_id: str, qty: int = 1,
                found: str = "{player} found {what}!") -> None:
        """Put an item in the bag, and say so."""
        st = self.game.state
        st.bag[item_id] = st.bag.get(item_id, 0) + qty
        it = st.data.item(item_id)
        name = it.name if it else item_id
        what = name if qty == 1 else f"{qty} x {name}"
        self.game.audio.play_sfx("confirm")
        self.game.push(DialogScene(self.game, [found.replace("{what}", what)]))

    def dowse(self) -> str:
        """What a Dowsing Machine says about hidden items nearby."""
        x, y = self.game.state.tile
        near = [(abs(n.tile[0] - x) + abs(n.tile[1] - y), n.tile)
                for n in self.npcs if isinstance(n, HiddenItem)
                and not n.hidden and abs(n.tile[0] - x) <= 7
                and abs(n.tile[1] - y) <= 6]
        if not near:
            return "There's no response."
        dist, (tx, ty) = min(near)
        if dist == 0:
            return "It's responding right underfoot!"
        ways = [w for w, on in (("up", ty < y), ("down", ty > y),
                                ("left", tx < x), ("right", tx > x)) if on]
        return (f"It's responding! Something is {'very close' if dist <= 2 else 'buried'}"
                f", {' and '.join(ways)} from here.")

    def _interact(self) -> None:
        st = self.game.state
        dx, dy = DIRS[st.facing]
        front = (st.tile[0] + dx, st.tile[1] + dy)
        if self._is_counter(*front):                # talk across a counter
            beyond = (front[0] + dx, front[1] + dy)
            if self._occupied(*beyond):
                front = beyond
        faced = self.world.resolve(self.map.id, *front)
        spot = (faced[0].id, faced[1], faced[2]) if faced else None
        if faced:
            self.people_on(faced[0])
        for npc in [n for people in self.people.values() for n in people]:
            if npc.hidden or spot is None or self._spot(npc) != spot:
                continue
            if not self.nav.same_level(self._pos(*st.tile), self._npc_pos(npc)):
                continue                            # up or down a cliff
            if isinstance(npc, Thing):
                if npc.use(self):
                    return
                continue
            if npc.roaming:                     # mid-step: let them finish
                self._talk_next = npc
                return
            npc.facing = OPPOSITE[st.facing]
            self.game.audio.play_sfx("confirm")   # begin speaking
            if isinstance(npc, Trainer):
                if not self.game.feature("trainers"):
                    self.game.push(DialogScene(self.game, npc.before))
                    return
                if not self.rematches.open(npc):
                    self.start_script([{"say": "|".join(npc.after)},
                                       *self.phone.offer(npc.phone)])
                elif not self._can_fight(npc):
                    self.start_script([{"say":
                        "We only battle two on two! Come back with two "
                        "POKEMON that can fight."}])
                else:
                    self.start_script(self._trainer_script(npc))
                return
            if npc.script and npc.script in self.scripts:
                self.start_script(self.scripts[npc.script], npc)
            else:
                def close(npc=npc):
                    if npc.heal:
                        self.game.state.heal_party()
                self.game.push(DialogScene(self.game, npc.dialog, on_close=close))
            return
        if self.follower.seen() and self.follower.tile == front:
            self.follower.use(self)
            return
        if self._try_cut(*front):
            return
        if self._try_rock_smash(*front):
            if self._enc_table("rock_smash") and st.first_able() \
                    and self.game.feature("encounters") \
                    and st.rng.random() < ROCK_CHANCE:
                self._roll_encounter("rock_smash")
            return
        if self._try_crossing():
            return
        if self._try_headbutt(*front):
            return
        if self._try_fish(front):
            return
        sign = faced[0].signs.get(faced[1:]) if faced else None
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
        elif self._welcome and self.script is None and self.cutscene is None:
            name, self._welcome = self._welcome, None
            self.start_script(self.scripts.get(name, []), event_key=name)
        self._update_cutscene()
        self._roam()
        self._update_npc_walks()
        self._update_healing()
        self.fleet.update()
        if self._talk_next is not None and not self._talk_next.path:
            self._talk_next = None
            if self.script is None and self.cutscene is None \
                    and not self.moving:
                self._interact()
        self._tick_waits()
        if self.turn_cool > 0 and not self.moving:
            self.turn_cool -= 1
        if not self.moving:
            self.walk_t = 0.0
            if self.fx_t % 30 == 0 and self.script is None \
                    and self.cutscene is None and self.game.top is self:
                poketch.tick(self)
                self._new_day()
            return
        speed = WALK_SPEED
        gear = self.game.state.bike
        if self.crossing:
            pass
        elif self._glide:
            speed *= 2
        elif gear:
            speed *= 4 if gear == "high" else 2
        elif self._running and self.game.feature("running"):
            speed *= 2
        if self._stairs in ("stairs", "ladder"):     # careful on the treads
            speed *= float(self.game.setting("stairs_speed", STAIRS_SPEED))
        self.move_px += speed
        self.walk_t += speed
        if self.move_px >= self._move_dist:
            left, self.game.state.tile = self.game.state.tile, self._dest
            left = self.map.decks.get(left)
            self.follower.arrive()
            self.moving = False
            self.move_px = 0
            if self.jump:
                self.game.audio.play_sfx("ledge_jump")
                self.land_t = 0             # 4.5: squash and a dust puff
                tx, ty = self.game.state.tile
                self.dust.append([tx * TILE + TILE // 2,
                                  ty * TILE + TILE - 2 * S, 0])
            self.jump = False
            self.crossing = ""
            self._stairs = None
            self._on_arrive()
            self.surfing = self._is_surf(*self.game.state.tile)
            if self.surfing:
                self.get_off()
            self._carry_on()
            if self.led is not None:
                self._lead_on()
                return
            self.fleet.boarded(left)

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

    def _update_healing(self) -> None:
        if self.healing is None or self.healing.update():
            return
        runner, self.healing = self.healing.runner, None
        if runner is self.script and runner.resume() == DONE:
            self._script_done(runner)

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

    def _roam(self) -> None:
        """People with a `move` look about or take a step now and then,
        while nothing else is going on."""
        if not self.roam or self.script is not None \
                or self.cutscene is not None or self._talk_next is not None:
            return
        for n in [n for people in self.people.values() for n in people]:
            if not n.move or n.hidden or n.path:
                continue
            if n.think > 0:
                n.think -= 1
                continue
            n.think = self._ideas.randint(*IDEAS)
            ways = {"horizontal": (LEFT, RIGHT),
                    "vertical": (UP, DOWN)}.get(n.move, (UP, DOWN, LEFT, RIGHT))
            n.facing = d = self._ideas.choice(ways)
            home, (dx, dy) = n.spawn.tile, DIRS[d]
            if n.move != "look" \
                    and abs(n.tile[0] + dx - home[0]) <= n.range \
                    and abs(n.tile[1] + dy - home[1]) <= n.range \
                    and self._free_step(n, d):
                self._send(n, d)
            elif isinstance(n, Trainer) and not self.moving \
                    and self.game.top is self \
                    and self.game.feature("trainers") \
                    and self._check_trainer_los():      # turned and saw you
                return

    def _update_npc_walks(self) -> None:
        for npc in [n for people in self.people.values() for n in people]:
            if not npc.path:
                continue
            nxt = npc.path[0]
            npc.facing = ("left" if nxt[0] < npc.tile[0] else
                          "right" if nxt[0] > npc.tile[0] else
                          "up" if nxt[1] < npc.tile[1] else "down")
            speed = WALK_SPEED / 2 if npc.roaming else WALK_SPEED
            at = self._npc_pos(npc)
            if self.nav.stairs_style(at, Pos(at.map_id, *nxt, at.z)) \
                    in ("stairs", "ladder"):
                speed *= float(self.game.setting("stairs_speed", STAIRS_SPEED))
            npc.move_px += speed
            npc.walk_t += speed
            if npc.move_px >= TILE:
                npc.tile = npc.path.pop(0)
                npc.move_px = 0
                if not npc.path:
                    npc.walk_t = 0.0
                if npc.roaming:             # their own step: no script waits
                    npc.roaming = bool(npc.path)
                    if isinstance(npc, Boulder):
                        self._boulder_landed(npc)
                    elif isinstance(npc, Trainer) and self.script is None \
                            and self.cutscene is None and not self.moving \
                            and self.game.top is self \
                            and self.game.feature("trainers"):
                        self._check_trainer_los()
                    continue
                s = self.script
                if not npc.path and self.cutscene is None and s is not None \
                        and self.healing is None:
                    if s.resume() == DONE:            # move_npc finished
                        self._script_done(s)

    def _on_arrive(self) -> None:
        st = self.game.state
        if self.led is not None:        # a script's walk: only the ground counts
            self._cross_edge()
            self._change_level()
            return
        st.steps += 1
        if st.steps % friendship.STEPS == 0:
            for mon in st.party:
                if not mon.egg:
                    friendship.change(mon, "walk")
        raising.stepped(st)
        self._cross_edge()
        if self.map.areas:
            self._arrive_at_place()
        warp = self.map.warps.get(st.tile)
        if warp:                       # fade out, then load (see update)
            self.fade_out = {"t": 0, "warp": warp}
            self.game.audio.play_sfx("warp")
            return
        self._change_level()
        if safari.stepped(self):
            return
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
        self._harsh_step()
        if self._poison_step():
            return
        if raising.hatch_ready(self.game) or self.wild.stepped():
            return
        repel = st.repel_steps > 0                  # counts down every step
        if repel:
            st.repel_steps -= 1
        if self.game.feature("encounters") and st.first_able() and not repel:
            here = self._pos(*st.tile)
            on_stairs = self.nav.stairs_style(here, here) is not None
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
                chance = field_abilities.steps_per_encounter(
                    self.game, chance, self.weather())
                if st.rng.randint(1, max(1, chance)) == 1 \
                        and self._roll_encounter(method):
                    return
        self.phone.stepped()

    def _cross_edge(self) -> None:
        """Over a seamless edge: the map stepped onto is the current one."""
        st = self.game.state
        if self.map.is_seamless and not self.map.in_bounds(*st.tile):
            r = self.world.resolve(self.map.id, *st.tile)
            if r:
                self._cross_to(r[0], (r[1], r[2]))   # st.tile now in-bounds

    def _change_level(self) -> None:
        """Z-level transition (staircase tiles tagged z_up / z_down)."""
        st = self.game.state
        target_z = (self.world.z_transition(self.map.id, st.tile[0], st.tile[1], st.z)
                    if self.map.is_seamless
                    else self.map.z_transition(st.tile[0], st.tile[1], st.z))
        if target_z is not None and target_z != st.z:
            st.z = max(0, target_z)

    def _new_day(self) -> None:
        """Pokerus runs its course by the calendar."""
        st, today = self.game.state, self.game.today()
        if any(pokerus.contagious(m) for m in st.party):
            pokerus.days_passed(st.party, today - st.wild.get("day", today))
        st.wild["day"] = today

    def _harsh_step(self) -> None:
        """The map property `step_damage`: every so many steps the party
        loses 1/16 of its HP, down to the last one. Whoever a sandstorm
        leaves alone is spared; where it hails, whoever hail does. Owning
        the item `step_damage_item` puts an end to it."""
        st, props = self.game.state, self.map.props
        every = int(props.get("step_damage") or 0)
        if every <= 0 or st.steps % every \
                or st.bag.get(props.get("step_damage_item"), 0) > 0:
            return
        hail = self.battle_weather() == "hail"
        for m in st.party:
            if m.egg or m.current_hp <= 1 or passives.weathers(
                    "hail" if hail else "sandstorm", m.species.types, m.ability):
                continue
            m.current_hp = max(1, m.current_hp - max(1, m.max_hp // 16))
            self.wince_t = 0
            self.wince_color = HAIL_COLOR if hail else SAND_COLOR

    def _poison_step(self) -> bool:
        """The setting `field_poison`: every fourth step costs the poisoned
        1 HP. At its last HP a creature shakes the poison off. True: there
        is something to say about it."""
        st = self.game.state
        if st.steps % POISON_STEPS \
                or not self.game.setting("field_poison", False):
            return False
        sick = [m for m in st.party if not m.egg and m.current_hp > 0
                and m.status in ("poison", "toxic")]
        if not sick:
            return False
        self.wince_t, self.wince_color = 0, POISON_COLOR
        cured = []
        for m in sick:
            m.current_hp = max(1, m.current_hp - 1)
            if m.current_hp == 1:
                m.status = None
                cured.append({"say": f"{m.name} survived the poisoning!|"
                                     "The poison faded away!"})
        if cured:
            self.start_script(cured)
        return bool(cured)

    def _enc_table(self, method: str):
        """Encounter slots open right now for the current map and method."""
        return self.wild.table(method) or None

    def _wild_encounter(self) -> None:
        self._roll_encounter("land")             # legacy land-table entry point

    def _roll_encounter(self, method: str) -> bool:
        return self.wild.roll(method)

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
        if st.first_able() and st.rng.random() < field_abilities.bite_chance(
                self.game, 0.5) and self._roll_encounter(ROD_METHOD[rod]):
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
            y += (dy + self._rise) * self.move_px
            if self.jump:                        # parabolic hop
                prog = self.move_px / self._move_dist
                y -= int(4 * prog * (1 - prog) * JUMP_H)
            elif self._stairs in ("stairs", "ladder"):
                y -= self._tread_bob(self.move_px / self._move_dist)
        else:
            dx, dy = self.fleet.carried()
            x, y = x + dx, y + dy
        return self._snap(x), self._snap(y)

    def _sprite_facing(self) -> str:
        """Ladders and rock walls are climbed facing away from the camera,
        either way."""
        st = self.game.state
        if self.crossing == "rock_climb" and st.facing in (UP, DOWN):
            return "up"
        if self._stairs == "ladder":
            return "up"
        if self._glide and self._glide["spin"] and self.moving:
            return SPIN[int(self.walk_t) // (TILE // 2) % 4]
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
            at = self._npc_pos(npc)
            if self.nav.stairs_style(at, Pos(at.map_id, *nxt, at.z)) \
                    in ("stairs", "ladder"):
                y -= self._tread_bob(npc.move_px / TILE)
        return self._snap(x), self._snap(y)

    def _camera(self) -> tuple:
        """The map pixel at the screen's top left corner: the player in the
        middle, or what a script has the view on (look_at)."""
        v = self.view
        if v is None:
            return self._centred(*self._player_px())
        to = self._centred(*self._player_px()) if v["to"] is None \
            else self._centred(*(int(c * TILE) for c in v["to"]))
        k = v["t"] / v["n"] if v["t"] < v["n"] else 1
        k = k * k * (3 - 2 * k)                      # eases in and out
        return tuple(self._snap(a + (b - a) * k) for a, b in zip(v["from"], to))

    def _centred(self, px: int, py: int) -> tuple:
        """The top left corner with a tile in the middle of the screen; a
        map with edges fills the screen."""
        x = px - LOGICAL_W // 2 + TILE // 2
        y = py - LOGICAL_H // 2 + TILE // 2
        if self.map.is_seamless:
            return x, y
        mw, mh = self.map.px_size
        return (max(0, min(x, max(0, mw - LOGICAL_W))),
                max(0, min(y, max(0, mh - LOGICAL_H))))

    def draw(self, surf) -> None:
        if self.backdrop is not None:      # a held cutscene shot (cutscene.py)
            self.backdrop.draw(surf)
            return
        px, py = self._player_px()
        cam_x, cam_y = self._camera()
        player_z = self.game.state.z
        if self.map.is_seamless:
            # world scrolls under a centred player; neighbours fill the edges
            self.world.draw(surf, self.map.id, cam_x, cam_y,
                            player_z=player_z)
        else:
            self.map.draw(surf, cam_x, cam_y, player_z=player_z)
        phase = self.game.time_phase()
        stand = self._scenery_in_view(surf, cam_x, cam_y, phase)
        stand.draw_flat(surf)
        self.fleet.draw(surf, cam_x, cam_y)
        self._draw_rustles(surf, cam_x, cam_y)     # on the ground: the crown of
        self.wild.draw_patches(surf, cam_x, cam_y)    # a tree hides them too
        self._draw_dust(surf, cam_x, cam_y)
        crowd = self._people_in_view(cam_x, cam_y)
        self._draw_standing(surf, stand, crowd, px, py, cam_x, cam_y)
        self._screen_pos = (px - cam_x + TILE // 2, py - cam_y + TILE // 2)
        # second tile pass: tiles from higher Z layers and tiles flagged `over`
        # (canopies, roofs) draw above the player and NPCs.
        if self.map.is_seamless:
            self.world.draw(surf, self.map.id, cam_x, cam_y, over=True,
                            player_z=player_z)
        else:
            self.map.draw(surf, cam_x, cam_y, over=True, player_z=player_z)
        stand.draw_above(surf)
        self._draw_alerts(surf, crowd, cam_x, cam_y)
        if self.healing is not None:
            self.healing.draw(surf, cam_x, cam_y)
        self.sky.draw(surf)
        day = daytime.tint(phase)
        if day[3]:
            scenery.darken(surf, day, stand)
        if self.map.props.get("dark_cave") and not self.game.state.can_flash:
            self._draw_dark_cave(surf, px - cam_x, py - cam_y)
        self._draw_place_sign(surf)
        self._draw_wince(surf)
        self._draw_screen_fx(surf)
        self._draw_fade(surf)

    def _scenery_in_view(self, surf, cam_x: int, cam_y: int,
                         phase: str) -> scenery.View:
        """What stands on this map and on the neighbours its seamless edges
        show. A tree just past the screen still has its crown in it."""
        maps = [(self.map, 0, 0)]
        if self.map.is_seamless and self.map.pictures:
            # and it may stand past the edge of its map, on the apron
            n = scenery.REACH + self.world.layout(self.map.id).margin
            maps = self.world.in_view(self.map.id, (
                cam_x // TILE - n, cam_y // TILE - n,
                (cam_x + LOGICAL_W) // TILE + n, (cam_y + LOGICAL_H) // TILE + n))
        return scenery.View(maps, (cam_x, cam_y), surf.get_size(),
                            self.game.state.flags, now=pygame.time.get_ticks(),
                            player_z=self.game.state.z,
                            dark=phase in scenery.LIT_PHASES)

    def _draw_standing(self, surf, stand, crowd, px, py,
                       cam_x: int, cam_y: int) -> None:
        """Everyone and everything that stands, back to front: whoever
        touches the ground further down the screen is in front. On the same
        line scenery comes first, then people, then the player."""
        row = [(foot, 0, spot) for foot, spot in stand.standing]
        row += [(p[2] + TILE, 1, p) for p in crowd]
        if self.follower.seen():
            fx, fy = self.follower.px()
            row.append((fy + TILE, 1, (self.follower, fx, fy)))
        row.append((py + TILE, 2, None))
        for _, kind, what in sorted(row, key=lambda e: e[:2]):
            if kind == 0:
                stand.draw(surf, what)
            elif kind == 1:
                self._draw_person(surf, stand, *what, cam_x, cam_y)
            else:
                self._draw_player(surf, stand, px, py, cam_x, cam_y)

    def _people_in_view(self, cam_x: int, cam_y: int) -> list[tuple]:
        """(person, x, y) in map pixels for everyone on screen, on this map
        and on the neighbours its seamless edges show."""
        if not self.map.is_seamless:
            return [(n, *self._npc_px(n)) for n in self.npcs if not n.hidden]
        # one tile extra below: a head shows before the feet do
        rect = (cam_x // TILE - 1, cam_y // TILE - 1,
                (cam_x + LOGICAL_W) // TILE + 1, (cam_y + LOGICAL_H) // TILE + 2)
        out = []
        for tm, ox, oy in self.world.in_view(self.map.id, rect):
            for n in self.people_on(tm):
                if n.hidden:
                    continue
                if tm is not self.map:      # drawn only where its tile is
                    r = self.world.resolve(self.map.id, n.tile[0] + ox,
                                           n.tile[1] + oy)
                    if r is None:
                        r = self.world.beyond(self.map.id, n.tile[0] + ox,
                                              n.tile[1] + oy)
                    if r is None or (r[0].id, r[1], r[2]) != self._spot(n):
                        continue
                x, y = self._npc_px(n)
                out.append((n, x + ox * TILE, y + oy * TILE))
        return out

    def _draw_person(self, surf, stand, npc, nx, ny, cam_x: int, cam_y: int) -> None:
        if isinstance(npc, Thing):
            img = npc.image(self)
            if img is None:
                return
        else:
            frames = self.game.assets.character(npc.sprite)[0][npc.facing]
            img = frames[self._frame_idx(npc.walk_t, bool(npc.path), len(frames))]
        x = nx - cam_x - (img.get_width() - TILE) // 2      # wide ones: centred
        y = ny - cam_y + TILE - img.get_height()
        surf.blit(img, (x, y))
        stand.cover(img, x, y)

    def _draw_alerts(self, surf, crowd, cam_x: int, cam_y: int) -> None:
        """'!' over a trainer who has spotted the player or wants a rematch:
        after everything that stands, or a tree in front would hide it."""
        for npc, nx, ny in crowd:
            if self.cutscene and self.cutscene["npc"] is npc \
                    and self.cutscene["pause"] > 0:
                t = 30 - self.cutscene["pause"]
            elif isinstance(npc, Trainer) and npc.flag in self.rematches.ready \
                    and self.cutscene is None and not npc.path:
                t = 30
            else:
                continue
            head = ny - cam_y + TILE - self.game.assets.character(npc.sprite)[1]
            self._draw_alert(surf, nx - cam_x + TILE // 2, head - 2 * S, t)

    def _draw_player(self, surf, stand, px, py, cam_x: int, cam_y: int) -> None:
        st = self.game.state
        sheet, sheet_h, drawn_bike = self.game.assets.player, \
            self.game.assets.player_h, False
        if st.bike:                       # the game's cycling sheet, if any
            own = self.game.assets.cycling()
            drawn_bike = own is None
            sheet, sheet_h = own or (sheet, sheet_h)
        pframes = sheet[self._sprite_facing()]
        pimg = pframes[self._frame_idx(self.walk_t, self.moving
                                       and not self._glide
                                       and not drawn_bike, len(pframes))]
        pyoff = sheet_h - TILE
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
        if drawn_bike:
            sy -= 2 * S
            self._draw_bike(surf, px - cam_x, py - cam_y, pimg, sx, sy)
        else:
            surf.blit(pimg, (sx, sy))
        stand.cover(pimg, sx, sy)

    def _draw_bike(self, surf, x: int, y: int, rider, sx: int, sy: int) -> None:
        """A plain bicycle under the walking sprite, for games without a
        `player-bike.png` of their own."""
        dark, frame = (40, 40, 52), (216, 64, 56)
        side = self.game.state.facing in (LEFT, RIGHT)
        base = y + TILE
        if not side:                         # seen end on: one wheel
            surf.blit(rider, (sx, sy))
            surf.fill(frame, (x + 4 * S, base - 6 * S, 8 * S, S))
            surf.fill(dark, (x + 7 * S, base - 6 * S, 2 * S, 6 * S))
            return
        for wx in (3, 13):
            c = (x + wx * S, base - 3 * S)
            pygame.draw.circle(surf, dark, c, 3 * S)
            pygame.draw.circle(surf, (200, 204, 212), c, 2 * S)
            spoke = int(self.walk_t) // (2 * S) % 2 if self.moving else 0
            surf.fill(dark, (c[0] - S // 2 - (S if spoke else 0), c[1] - S // 2,
                             S * (3 if spoke else 1), S) if spoke else
                      (c[0] - S // 2, c[1] - S - S // 2, S, 3 * S))
        surf.blit(rider, (sx, sy))
        surf.fill(frame, (x + 4 * S, base - 5 * S, 9 * S, S))
        surf.fill(frame, (x + 8 * S, base - 7 * S, S, 3 * S))

    def _draw_place_sign(self, surf) -> None:
        """The name of the place just entered. Like the fade it moves by
        drawn frames, once the map can be seen."""
        if self.place_sign is None or self.fade_in > 0:
            return
        self.place_sign.draw(surf, self.game.assets.font)
        if self.fade_out is None:
            self.place_sign = self.place_sign.tick()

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

    def _draw_wince(self, surf) -> None:
        """A short wince of the screen: poison, or a harsh map."""
        if self.wince_t is None:
            return
        k = 1 - abs(2 * self.wince_t / WINCE - 1)
        veil = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        veil.fill((*self.wince_color, int(90 * k)))
        surf.blit(veil, (0, 0))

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
