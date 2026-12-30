"""Game-folder validator.

Lints a content folder (manifest, maps, scripts, encounters, trainers)
against the dataset and the engine's command set — the authoring
equivalent of `pkmn.cli.audit` for data. Runs headless (no pygame):
maps are parsed without their images.

    pkmn-lint examples/isleton [--data game/data] [--strict]

Beyond schema and references it follows story flags (one read but never
set is an error; one set but never read, a warning), song names, warps
with no way back, and, with --strict, files nothing uses.
"""
from __future__ import annotations

import argparse
import json
import os
import re

import pytmx

from ..battle.tactics import parse_items
from ..core.evolution import KEYS as EVOLUTION_KEYS, SITES as EVOLUTION_SITES
from ..core.ids import Capability, status_id
from ..data.repository import GameData
from ..game import (apron, elevation, healing, partners, platforms, poketch, rematch, scenery,
                    ribbons, safari, seals, text_boxes, theme, trainer_class,
                    weather)
from ..game.assets import Assets
from ..game.daytime import PHASES
from ..game.follower import FOLDER
from ..game.phone import CONTACT_KEYS
from ..game.raising import EGG_FLAG
from ..game.regionmap import SHAPES
from ..game.tmxload import load_map
from ..game.wild import ANYWHERE, SLOT_KEYS
from ..game.contract import (BASE_LAYER, BATTLE_BGS, DIRECTIONS, ELEVATION_LAYER,
                             ELEVATION_PROPS, ENGINE_VERSION, FEATURES,
                             MAP_PROPS, NPC_MOVES, OBJECT_TYPES, OPPOSITE,
                             PLACE_SIGNS, PLATFORM_WHEN,
                             RENDER_FLAGS, RULESETS, SCRIPT_COMMANDS, SETTINGS,
                             TILE_FLAGS, TILE_META, TILE_NAMES, TRAINER_AI,
                             TRAINER_STYLES, TRIGGER_WHEN,
                             WEATHERS, battle_bg_base, compatible)

DIRS = {"up", "down", "left", "right"}      # sprite facings (not map edges)


def _png_size(path: str) -> tuple:
    with open(path, "rb") as f:
        head = f.read(24)
    return int.from_bytes(head[16:20]), int.from_bytes(head[20:24])


class Lint:
    def __init__(self, game_dir: str, data: GameData, strict: bool = False):
        self.dir = game_dir
        self.data = data
        self.strict = strict
        self.manifest: dict = {}
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.maps: dict[str, pytmx.TiledMap] = {}
        self.scripts: dict = {}
        self.scenery_art: set = set()          # names in scenery.json
        self.dex: set | None = None

    def err(self, where, msg):
        self.errors.append(f"{where}: {msg}")

    def warn(self, where, msg):
        self.warnings.append(f"{where}: {msg}")

    # ── pieces ───────────────────────────────────────────────────────
    def _json(self, name, required=False):
        path = os.path.join(self.dir, name)
        if not os.path.exists(path):
            if required:
                self.err(name, "missing")
            return {}
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            self.err(name, f"invalid JSON ({e})")
            return {}

    def check_species(self, where, sid, level=None):
        try:
            self.data.species(sid)
        except Exception:
            self.err(where, f"unknown species {sid!r}")
            return
        if self.dex is not None and sid not in self.dex:
            self.err(where, f"species {sid!r} not in the manifest dex subset")
        if level is not None and not 1 <= int(level) <= 100:
            self.err(where, f"bad level {level} for {sid}")

    def check_lesson(self, where, key, spec):
        """`relearn_move` / `teach_move`: the fee, and what is taught."""
        if key == "relearn_move" and spec is True:
            return
        keys = {"item", "qty", "money"} | (
            {"move", "moves", "species", "flag"} if key == "teach_move" else set())
        if not isinstance(spec, dict) or set(spec) - keys:
            self.err(where, f"{key} takes {', '.join(sorted(keys))}")
            return
        if spec.get("item") and self.data.item(spec["item"]) is None:
            self.err(where, f"{key}: unknown item {spec['item']!r}")
        if key == "teach_move":
            moves = spec.get("moves") or [spec.get("move")]
            for m in moves:
                if not m or not self.data.has_move(m):
                    self.err(where, f"{key}: unknown move {m!r}")
            for s in spec.get("species") or ():
                self.check_species(where, s)

    def check_party_spec(self, where, spec):
        if isinstance(spec, str) and spec.lstrip().startswith("["):
            try:                                  # rich party on a map object
                spec = json.loads(spec)
            except ValueError as e:
                self.err(where, f"party is not valid JSON ({e})")
                return
        if isinstance(spec, list):                # rich per-mon party
            for m in spec:
                self.check_species(where, m.get("species", "?"),
                                   m.get("level", 5))
                if m.get("item"):
                    self.check_item(where, m["item"])
                self.check_status(where, m.get("status"))
                for mv in (m.get("moves") or []):
                    if not self.data.has_move(mv):
                        self.warn(where, f"unknown move {mv!r}")
            return
        for part in str(spec).split("|"):
            sid, _, rest = part.strip().partition(":")
            lvl, _, item = rest.partition("@")
            self.check_species(where, sid, lvl or 5)
            if item:
                self.check_item(where, item)

    def check_carried(self, where, spec) -> None:
        """What a trainer, a class or a partner brings besides a party."""
        items, ai = spec.get("items"), spec.get("ai", "")
        for s in parse_items(spec.get("style")):
            if s not in TRAINER_STYLES:
                self.err(where, f"unknown style {s!r} "
                                f"(known: {sorted(TRAINER_STYLES)})")
        cls = spec.get("trainer_class")
        if cls and cls not in trainer_class.known(self.manifest):
            self.err(where, f"trainer_class {cls!r} is not in game.json "
                            "trainer_classes")
        try:
            for iid in parse_items(items):
                self.check_item(where, iid)
        except ValueError:
            self.err(where, f"bad items {items!r} (use \"potion:2|x-attack\")")
        if ai and ai not in TRAINER_AI:
            self.err(where, f"unknown ai {ai!r} (known: {sorted(TRAINER_AI)})")

    def check_partner(self, where, p) -> None:
        if p is True or not p:
            return
        if not isinstance(p, dict) or not p.get("name") or not p.get("party"):
            self.err(where, "a partner needs a name and a party")
            return
        if set(p) - partners.KEYS:
            self.err(where, f"partner: unknown {sorted(set(p) - partners.KEYS)}")
        self.check_party_spec(where, p["party"])
        self.check_carried(where, p)
        spr = p.get("sprite", "")
        if spr and not os.path.exists(Assets.sheet_path(self.dir, spr)):
            self.err(where, f"partner: sprite sheet {spr!r} not found")

    def check_followers(self) -> None:
        """followers/: a walk sheet for each species, named by its id."""
        folder = os.path.join(self.dir, FOLDER)
        for f in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
            sid, ext = os.path.splitext(f)
            if ext != ".png":
                continue
            try:
                self.data.species(sid.removesuffix("-shiny"))
            except Exception:
                self.warn(f"{FOLDER}/{f}", "no such species: never used")

    def tiers_of(self, where, spec) -> list:
        try:
            return rematch.tiers(spec)
        except ValueError as e:
            self.err(where, f"rematch is not valid JSON ({e})")
            return []

    def check_phone(self) -> None:
        """phone.json: names, scripts, and trainers who can fight again."""
        where, path = "phone.json", os.path.join(self.dir, "phone.json")
        self.phone = {}
        if not os.path.exists(path):
            return
        try:
            with open(path, encoding="utf-8") as f:
                self.phone = json.load(f)
        except ValueError as e:
            self.err(where, f"invalid JSON: {e}")
            return
        if not isinstance(self.phone, dict):
            self.err(where, "must be {id: {name, ...}}")
            self.phone = {}
            return
        for cid, c in self.phone.items():
            at = f"{where}[{cid}]"
            if not isinstance(c, dict) or not c.get("name"):
                self.err(at, "needs a name")
                continue
            for k in sorted(set(c) - CONTACT_KEYS):
                self.err(at, f"unknown key {k!r}")
            for k in ("chat", "calls"):
                if not isinstance(c.get(k, []), list):
                    self.err(at, f"{k} must be a list of texts")
            if c.get("script") and c["script"] not in self.scripts:
                self.err(at, f"unknown script {c['script']!r}")
            if c.get("map") and c["map"] not in self.maps:
                self.err(at, f"map {c['map']!r} not found")
            elif c.get("trainer"):
                tm = self.maps.get(c.get("map"))
                t = next((o for o in (tm.objects if tm else ())
                          if o.name == "trainer"
                          and o.properties.get("flag") == c["trainer"]), None)
                if t is None:
                    self.err(at, f"no trainer with flag {c['trainer']!r} on "
                                 f"its map")
                elif not t.properties.get("rematch"):
                    self.warn(at, "its trainer has no `rematch`")

    def check_region_map(self) -> None:
        """region_map.json: every place needs a name, a cell and maps that
        exist; the picture has to be there."""
        where, path = "region_map.json", os.path.join(self.dir, "region_map.json")
        if not os.path.exists(path):
            return
        try:
            with open(path, encoding="utf-8") as f:
                spec = json.load(f)
        except ValueError as e:
            self.err(where, f"invalid JSON: {e}")
            return
        for region in spec if isinstance(spec, list) else [spec]:
            if not isinstance(region, dict):
                self.err(where, "a region must be an object")
                continue
            img = region.get("image")
            if img and not os.path.exists(os.path.join(self.dir, img)):
                self.err(where, f"image {img!r} not found")
            if not region.get("places"):
                self.err(where, "a region needs `places`")
            for kind, shape in (region.get("shapes") or {}).items():
                if kind not in SHAPES or shape not in ("square", "circle"):
                    self.err(where, f"shapes: {kind!r}: {shape!r} should be one "
                                    f"of {', '.join(SHAPES)}, as \"square\" or "
                                    f"\"circle\"")
            for p in region.get("places") or []:
                name = p.get("name")
                if not name:
                    self.err(where, f"a place has no name: {p}")
                if not all(isinstance(p.get(k), int) for k in ("x", "y")):
                    self.err(where, f"place {name!r} needs whole numbers x and y")
                if p.get("kind", "") not in ("", *SHAPES):
                    self.err(where, f"place {name!r}: unknown kind {p['kind']!r} "
                                    f"(use {', '.join(SHAPES)})")
                for mid in p.get("maps", []):
                    if mid not in self.maps:
                        self.err(where, f"place {name!r}: map {mid!r} not found")

    def check_item(self, where, iid):
        if self.data.item(iid) is None:
            self.err(where, f"unknown item {iid!r}")

    def check_status(self, where, status):
        if status and status_id(status) is None:
            self.err(where, f"unknown status {status!r}")

    # ── sections ─────────────────────────────────────────────────────
    def load_maps(self):
        mdir = os.path.join(self.dir, "maps")
        if not os.path.isdir(mdir):
            self.err("maps/", "missing directory")
            return
        # tile flags: typos here silently disable collision/grass
        allowed = (TILE_FLAGS | TILE_NAMES | RENDER_FLAGS | ELEVATION_PROPS
                   | TILE_META)
        grounds = {}                 # battle_bg -> the first place naming it
        bad_flags = {}
        seen = {}
        for dirpath, _dirs, files in os.walk(mdir):
            for fn in sorted(files):
                if not fn.endswith(".tmx"):
                    continue
                mid = fn[:-4]
                rel = os.path.relpath(os.path.join(dirpath, fn), self.dir)
                if mid in seen:
                    self.err(rel, f"duplicate map id {mid!r} (also {seen[mid]})")
                    continue
                seen[mid] = rel
                try:
                    tm = load_map(os.path.join(dirpath, fn), images=False)
                    bad_flags[mid] = [key for key in tm.tile_flags.elements()
                                      if key not in allowed]
                    self.maps[mid] = tm
                except Exception as e:
                    self.err(rel, f"failed to parse ({e})")
        for mid, tm in self.maps.items():
            try:
                tm.get_layer_by_name(BASE_LAYER)
            except Exception:
                self.err(f"maps/{mid}", f"no {BASE_LAYER!r} layer")
            props = getattr(tm, "properties", {}) or {}
            try:
                weather.parse(props.get("weather"))
            except ValueError as e:
                self.err(f"maps/{mid}", str(e))
            for key in props:
                if key not in MAP_PROPS:
                    self.warn(f"maps/{mid}", f"unknown map property {key!r}")
            harsh = props.get("step_damage", 0)
            if not str(harsh).isdigit():
                self.err(f"maps/{mid}", f"step_damage {harsh!r} is not a "
                                        "number of steps")
            if props.get("step_damage_item"):
                self.check_item(f"maps/{mid}", props["step_damage_item"])
            for bg in [props.get("battle_bg")] + [
                    (p or {}).get("battle_bg")
                    for p in tm.tile_properties.values()]:
                if bg:
                    grounds.setdefault(bg, mid)
            site = tm.properties.get("evolution_site")
            if site and site not in EVOLUTION_SITES:
                self.err(f"maps/{mid}", f"evolution_site {site!r} is not one "
                                        f"of {', '.join(EVOLUTION_SITES)}")
            for key in bad_flags[mid]:
                self.err(f"maps/{mid}",
                         f"unknown tile flag {key!r} "
                         f"(known: {sorted(TILE_FLAGS | RENDER_FLAGS)})")
        for bg, mid in grounds.items():
            base = battle_bg_base(bg)
            if base not in BATTLE_BGS:
                self.warn(f"maps/{mid}", f"unknown battle_bg {bg!r}: battles "
                          f"show 'field' (known: {', '.join(BATTLE_BGS)})")
            elif bg != base and not os.path.exists(
                    os.path.join(self.dir, "battle", f"{bg}.png")):
                self.warn(f"maps/{mid}", f"battle_bg {bg!r} has no picture "
                          f"battle/{bg}.png: battles show {base!r}")

    def check_elevation(self):
        """Staircases on `elevation` layers must join two heights along
        their axis, climbing the way they say (pkmn/game/elevation.py)."""
        for mid, tm in self.maps.items():
            li = next((i for i, l in enumerate(tm.layers)
                       if isinstance(l, pytmx.TiledTileLayer)
                       and l.name == ELEVATION_LAYER), None)
            if li is None:
                continue
            cache = {}

            def cell(x, y, tm=tm, li=li, cache=cache):
                if (x, y) not in cache:
                    cache[(x, y)] = elevation.cell_from_props(
                        tm.get_tile_properties(x, y, li))
                return cache[(x, y)]
            for x, y, msg in elevation.validate(cell, tm.width, tm.height):
                self.err(f"maps/{mid}", f"elevation at ({x}, {y}): {msg}")

    def _blocked(self, tm, x, y, flags=("blocked",)) -> bool:
        if not (0 <= x < tm.width and 0 <= y < tm.height):
            return True
        layers = [i for i, l in enumerate(tm.layers)
                  if isinstance(l, pytmx.TiledTileLayer)]
        for li in layers:
            props = tm.get_tile_properties(x, y, li) or {}
            if any(props.get(f) for f in flags):
                return True
        return False

    def check_connections(self):
        for mid, tm in self.maps.items():
            props = getattr(tm, "properties", {}) or {}
            for d in DIRECTIONS:
                nb = props.get(f"connect_{d}")
                if nb is None:
                    continue
                where = f"maps/{mid}"
                if nb not in self.maps:
                    self.err(where, f"connect_{d} -> unknown map {nb!r}")
                    continue
                off = props.get(f"offset_{d}", 0)
                try:
                    int(off)
                except (TypeError, ValueError):
                    self.err(where, f"offset_{d} {off!r} is not an integer")
                back = (getattr(self.maps[nb], "properties", {}) or {}).get(
                    f"connect_{OPPOSITE[d]}")
                if back != mid:
                    self.warn(where, f"connect_{d} -> {nb} is one-way "
                                     f"({nb} does not connect {OPPOSITE[d]} "
                                     f"back to {mid})")

    def check_aprons(self):
        """`apron`: a .tmx that lies evenly round its map."""
        for mid, tm in self.maps.items():
            name = (getattr(tm, "properties", {}) or {}).get("apron")
            if not name:
                continue
            where = f"maps/{mid}"
            path = os.path.join(os.path.dirname(tm.filename), str(name))
            if not os.path.isfile(path):
                self.err(where, f"apron: no file {name!r} (the path is seen "
                                "from the map's own file)")
                continue
            try:
                around = load_map(path, images=False)
                apron.margin((tm.width, tm.height), (around.width, around.height))
            except Exception as e:
                self.err(where, f"apron {name!r}: {e}")
                continue
            if BASE_LAYER not in {layer.name for layer in around.layers}:
                self.err(where, f"apron {name!r}: no {BASE_LAYER!r} layer")
            if around.tilewidth != tm.tilewidth:
                self.err(where, f"apron {name!r}: tiles of {around.tilewidth} "
                                f"pixels round a map of {tm.tilewidth}")
            if not any(f"connect_{d}" in tm.properties for d in DIRECTIONS):
                self.warn(where, "apron is only drawn on maps with seamless edges")

    def check_scenery(self) -> set:
        """scenery.json (pkmn/game/scenery.py): its pictures lie on the
        sheet. Returns the names a map may use."""
        spec = self._json(scenery.FILE) or {}
        if not spec:
            return set()
        image = spec.get("image", "scenery.png")
        path = os.path.join(self.dir, image)
        if not os.path.isfile(path):
            self.err(scenery.FILE, f"missing image {image!r}")
            return set(spec.get("art") or {})
        w, h = _png_size(path)
        for name, entry in (spec.get("art") or {}).items():
            try:
                art = scenery.read_art(name, entry)
            except (ValueError, TypeError) as e:
                self.err(scenery.FILE, str(e))
                continue
            aw, ah = art.size
            for x, y in (art.at[:2], art.lit or art.at[:2]):
                if x + aw * art.frames > w or y + ah > h:
                    self.err(scenery.FILE, f"{name}: runs off {image}")
        return set(spec.get("art") or {})

    def check_map_objects(self):
        for mid, tm in self.maps.items():
            where = f"maps/{mid}"
            tw, th = tm.tilewidth, tm.tileheight
            seen_spawn = False
            for obj in tm.objects:
                t = (int(obj.x // tw), int(obj.y // th))
                p = obj.properties
                if obj.name == "spawn":
                    seen_spawn = True
                    if self._blocked(tm, *t):
                        self.err(where, f"spawn at {t} is blocked")
                elif obj.name == "warp":
                    dest = p.get("to_map")
                    if dest not in self.maps:
                        self.err(where, f"warp at {t} -> unknown map {dest!r}")
                        continue
                    dt = (int(p.get("to_x", -1)), int(p.get("to_y", -1)))
                    target = self.maps[dest]
                    if not (0 <= dt[0] < target.width
                            and 0 <= dt[1] < target.height):
                        self.err(where, f"warp at {t} -> {dest} {dt} out of bounds")
                    elif self._blocked(target, *dt):
                        self.warn(where, f"warp at {t} -> {dest} {dt} lands on a blocked tile")
                    if p.get("facing", "down") not in DIRS:
                        self.err(where, f"warp at {t}: bad facing")
                elif obj.name in ("npc", "sign", "trigger"):
                    sid = p.get("script", "")
                    if sid and sid not in self.scripts:
                        self.err(where, f"{obj.name} at {t}: unknown script {sid!r}")
                elif obj.name == "trainer":
                    self.check_party_spec(f"{where} trainer at {t}",
                                          p.get("party", "patrat:3"))
                    if p.get("facing", "down") not in DIRS:
                        self.err(where, f"trainer at {t}: bad facing")
                if obj.name in ("npc", "trainer") \
                        and p.get("move") and p["move"] not in NPC_MOVES:
                    self.err(where, f"{obj.name} at {t}: bad move "
                                    f"{p['move']!r} (known: {sorted(NPC_MOVES)})")
                if obj.name == "trainer":
                    if p.get("format", "single") not in ("single", "double"):
                        self.err(where, f"trainer at {t}: bad format")
                    self.check_carried(f"{where} trainer at {t}", p)
                    for _, again in self.tiers_of(f"{where} trainer at {t}",
                                                  p.get("rematch")):
                        if again != "same":
                            self.check_party_spec(f"{where} trainer at {t} "
                                                  "rematch", again)
                    if p.get("phone") and p["phone"] not in self.phone:
                        self.err(where, f"trainer at {t}: no {p['phone']!r} "
                                        "in phone.json")
                    mate = p.get("partner")
                    if mate and not any(
                            o.name == "trainer" and o is not obj
                            and o.properties.get("display") == mate
                            for o in tm.objects):
                        self.err(where, f"trainer at {t}: no trainer called "
                                        f"{mate!r} on this map")
                if obj.name == "area" and not (p.get("place")
                                               or p.get("district")):
                    self.warn(where, f"area at {t} has no place or district")
                if obj.name == "scenery" and p.get("art") not in self.scenery_art:
                    self.err(where, f"scenery at {t}: no art {p.get('art')!r} "
                                    f"in {scenery.FILE}")
                if obj.name == "platform":
                    self.check_platform(f"{where} platform at {t}", tm, obj, t)
                if obj.name in ("item", "hidden_item"):
                    self.check_item(f"{where} {obj.name} at {t}",
                                    p.get("item", "?"))
                if obj.name in ("item", "boulder", "berry_plot",
                                "honey_tree") \
                        and self._blocked(tm, *t):
                    self.warn(where, f"{obj.name} at {t} is on a blocked tile")
                if obj.name == "berry_plot" and p.get("berry") \
                        and self.data.berry(p["berry"]) is None:
                    self.err(where, f"berry_plot at {t}: unknown berry "
                                    f"{p['berry']!r}")
                spr = p.get("sprite", "")
                if spr and obj.name in ("npc", "trainer", "item", "boulder",
                                        "honey_tree", "platform"):
                    if not os.path.exists(Assets.sheet_path(self.dir, spr)):
                        self.err(where, f"{obj.name} at {t}: sprite sheet "
                                        f"{spr!r} not found")
                if obj.name not in OBJECT_TYPES:
                    self.err(where, f"unknown object type {obj.name!r} at {t} "
                                    f"(known: {sorted(OBJECT_TYPES)})")
                else:
                    for key in p:
                        if key not in OBJECT_TYPES[obj.name]:
                            self.warn(where, f"{obj.name} at {t}: "
                                             f"unknown property {key!r}")
                if obj.name == "trigger":
                    if not p.get("script"):
                        self.err(where, f"trigger at {t}: no script")
                    if p.get("when", "step") not in TRIGGER_WHEN:
                        self.err(where, f"trigger at {t}: bad 'when' "
                                        f"{p.get('when')!r}")
            if not seen_spawn:
                self.warn(where, "no spawn object")

    def check_platform(self, where, tm, obj, t) -> None:
        p = obj.properties
        if p.get("when", "step") not in PLATFORM_WHEN:
            self.err(where, f"bad 'when' {p.get('when')!r} "
                            f"(known: {sorted(PLATFORM_WHEN)})")
        if p.get("when") == "script" and not p.get("display"):
            self.err(where, "needs a display name for move_platform")
        try:
            s = platforms.read(
                t, max(1, round((obj.width or 0) / tm.tilewidth)),
                max(1, round((obj.height or 0) / tm.tileheight)), p)
        except ValueError as e:
            self.err(where, str(e))
            return
        if s.name and sum(o.name == "platform" and o.properties.get("display")
                          == s.name for o in tm.objects) > 1:
            self.err(where, f"another platform is called {s.name!r}")
        if s.speed <= 0:
            self.err(where, "speed must be above 0")
        if any(not (0 <= x < tm.width and 0 <= y < tm.height)
               for x, y in s.swept()):
            self.err(where, "its route leaves the map")
            return
        open_ = [at for at in s.stops
                 if not any(self._blocked(tm, *c, ("blocked", "surf"))
                            for c in s.tiles(at))]
        if open_:
            self.warn(where, f"stops at {open_[0]} on ground people can walk "
                             "on without it")

    def check_scripts(self):
        def branches(step):
            out = []
            if "if" in step or "if_flag" in step:
                out += [step.get("then", []), step.get("else", [])]
            for k in ("if_money", "if_var", "if_self_switch"):
                if k in step:
                    out += [step[k].get("then", []), step[k].get("else", [])]
            if "while" in step:
                out.append(step.get("do", []))
            if "choice" in step:
                out += [o.get("then", [])
                        for o in step["choice"].get("options", [])]
            return out

        def walk(name, steps):
            if not isinstance(steps, list):
                self.err(f"scripts.json[{name}]", "not a list")
                return
            for i, step in enumerate(steps):
                where = f"scripts.json[{name}][{i}]"
                if not isinstance(step, dict) or not set(step) & SCRIPT_COMMANDS:
                    self.err(where, f"unknown command in {sorted(step)}")
                    continue
                if "battle" in step:
                    b = step["battle"]
                    self.check_party_spec(where, b.get("party", ""))
                    self.check_carried(where, b)
                    self.check_partner(where, b.get("partner"))
                if "partner" in step:
                    self.check_partner(where, step["partner"])
                if "move_platform" in step:
                    m = step["move_platform"]
                    m = m if isinstance(m, dict) else {"name": m}
                    if set(m) - platforms.KEYS:
                        self.err(where, "move_platform takes name, to and wait")
                    routes = [o.properties.get("route", "")
                              for tm in self.maps.values() for o in tm.objects
                              if o.name == "platform"
                              and o.properties.get("display") == m.get("name")]
                    if not routes:
                        self.err(where, f"no platform called {m.get('name')!r}")
                    elif m.get("to") is not None and not any(
                            0 <= int(m["to"]) <= r.count("|") + 1
                            for r in routes):
                        self.err(where, f"platform {m['name']!r} has no stop "
                                        f"{m['to']}")
                if "poketch" in step:
                    apps = step["poketch"]
                    for a in [apps] if isinstance(apps, str) else apps or []:
                        if a not in poketch.APPS:
                            self.err(where, f"unknown Poketch app {a!r} "
                                            f"(known: {', '.join(poketch.APPS)})")
                if "ribbon" in step:
                    r = step["ribbon"]
                    r = r if isinstance(r, dict) else {"id": r}
                    if r.get("id") not in ribbons.known(self.manifest):
                        self.err(where, f"unknown ribbon {r.get('id')!r}")
                    if r.get("who", "lead") not in ("lead", "party"):
                        self.err(where, "ribbon: who is lead or party")
                for sid in seals.ids_of(step.get("give_seals") or []):
                    if sid not in seals.SEALS:
                        self.err(where, f"unknown seal {sid!r}")
                if "weather" in step:
                    w = step["weather"]
                    w = w if isinstance(w, dict) else {"kind": w}
                    if w.get("kind") not in WEATHERS | {"none", "default"}:
                        self.err(where, f"unknown weather {w.get('kind')!r}")
                    if w.get("map") and w["map"] not in self.maps:
                        self.err(where, f"weather on unknown map {w['map']!r}")
                if isinstance(step.get("heal"), dict):
                    self.check_healing(where, step["heal"])
                if "phone" in step:
                    p = step["phone"]
                    if not isinstance(p, dict) or not p or set(p) - {
                            "add", "remove", "call", "say"}:
                        self.err(where, "phone takes add, remove, call and say")
                    else:
                        for k in ("add", "remove", "call"):
                            if p.get(k) and p[k] not in self.phone:
                                self.err(where, f"phone {k}: no {p[k]!r} in "
                                                "phone.json")
                if step.get("safari"):
                    s = step["safari"]
                    if s is not True and (not isinstance(s, dict)
                                          or set(s) - safari.KEYS):
                        self.err(where, "safari takes balls and steps")
                    if not any(tm.props.get("safari")
                               for tm in self.maps.values()):
                        self.warn(where, "no map has the property safari")
                if "wild" in step:
                    self.check_party_spec(where, [step["wild"]])
                if "give_item" in step:
                    self.check_item(where, step["give_item"].get("item", "?"))
                if "warp" in step and step["warp"].get("map") not in self.maps:
                    self.err(where, f"warp to unknown map "
                                    f"{step['warp'].get('map')!r}")
                if "trade" in step:
                    t = step["trade"]
                    if not isinstance(t, dict) or not isinstance(
                            t.get("give"), dict) or not t["give"].get("species"):
                        self.err(where, "trade needs give: {species, ...}")
                    else:
                        self.check_party_spec(where, [t["give"]])
                        if t.get("want"):
                            self.check_species(where, t["want"])
                for k in ("relearn_move", "teach_move"):
                    if k in step:
                        self.check_lesson(where, k, step[k])
                if "ask_name" in step:
                    a = step["ask_name"]
                    if not isinstance(a, dict) or set(a) - {
                            "for", "prompt", "default", "max", "slot"}:
                        self.err(where, "ask_name takes for, prompt, default, "
                                        "max and slot")
                if "cutscene" in step:
                    self.check_cutscene(where, step["cutscene"])
                if "choice" in step and not step["choice"].get("options"):
                    self.err(where, "choice with no options")
                if "shop" in step:
                    for iid in (*step["shop"].get("items", []),
                                *step["shop"].get("prices", {})):
                        if iid not in seals.SEALS:
                            self.check_item(where, iid)
                if "give_pokemon" in step:
                    g = step["give_pokemon"]
                    self.check_species(where, g.get("species", "?"),
                                       g.get("level", 5))
                    if g.get("item"):
                        self.check_item(where, g["item"])
                    self.check_status(where, g.get("status"))
                for j, sub in enumerate(branches(step)):
                    walk(f"{name}.{i}.{j}", sub)

        for name, defn in self.scripts.items():
            if isinstance(defn, dict) and "pages" in defn:
                for pi, page in enumerate(defn["pages"]):
                    walk(f"{name}.page{pi}", page.get("do", []))
            else:
                walk(name, defn)

    def check_healing(self, where, h):
        """`heal` with someone to do it: {by, machine, balls?}."""
        def numbers(v, n):
            return isinstance(v, list) and len(v) == n \
                and all(isinstance(c, (int, float)) for c in v)
        if set(h) - healing.KEYS:
            self.err(where, "heal takes by, machine and balls")
        if not numbers(h.get("machine"), 4):
            self.err(where, "heal: machine is [x, y, width, height] in tiles")
        if "balls" in h and not (isinstance(h["balls"], list) and all(
                numbers(b, 2) for b in h["balls"])):
            self.err(where, "heal: balls is a list of [x, y] in pixels")
        elif 0 < len(h.get("balls") or []) < 6:
            self.warn(where, "heal: balls has fewer than six places")
        if not any(o.name == "npc"
                   and o.properties.get("display", "NPC") == h.get("by")
                   for tm in self.maps.values() for o in tm.objects):
            self.err(where, f"heal: nobody is called {h.get('by')!r}")

    ENC_METHODS = {"land", "surf", "old_rod", "good_rod", "super_rod",
                   "rock_smash", "headbutt", "cave", "honey"}

    def check_encounters(self, enc):
        def check_table(where, table):
            if not isinstance(table, list):
                self.err(where, "encounter table must be a list")
                return
            for e in table:
                self.check_species(where, e.get("species", "?"))
                if int(e.get("min", 1)) > int(e.get("max", 1)):
                    self.err(where, f"min > max for {e.get('species')}")
                if int(e.get("weight", 1)) <= 0:
                    self.err(where, "non-positive weight")
                if not 0 <= int(e.get("flee", 0)) <= 255:
                    self.err(where, f"flee of {e.get('species')} must be "
                                    "0 to 255")
                for key in set(e) - SLOT_KEYS:
                    self.warn(where, f"unknown key {key!r} for "
                                     f"{e.get('species')}")
                for t in str(e.get("time") or "day").split(","):
                    if t.strip() not in PHASES:
                        self.err(where, f"unknown time {t.strip()!r} "
                                        f"(known: {', '.join(PHASES)})")

        for mid, table in enc.items():
            where = f"encounters.json[{mid}]"
            if mid == ANYWHERE:              # honey and roaming, game-wide
                for method, slots in table.items():
                    if method == "honey":
                        check_table(f"{where}.honey", slots)
                    elif method == "roaming":
                        for e in slots:
                            self.check_species(f"{where}.roaming",
                                               e.get("species", "?"))
                            if not e.get("maps"):
                                self.err(f"{where}.roaming",
                                         f"{e.get('species')} needs `maps`")
                            for m in set(e.get("maps") or []) - set(self.maps):
                                self.err(f"{where}.roaming",
                                         f"unknown map {m!r}")
                    else:
                        self.err(where, f"{method!r} can't be game-wide "
                                        "(only honey and roaming)")
                continue
            if mid not in self.maps:
                self.err(where, "unknown map")
            if isinstance(table, dict):           # per-method tables
                for method, slots in table.items():
                    if method not in self.ENC_METHODS:
                        self.warn(where, f"unknown encounter method {method!r}")
                    check_table(f"{where}.{method}", slots)
            else:                                 # legacy flat list == land
                check_table(where, table)

    def check_manifest(self, m):
        if not m:
            self.err("game.json", "missing or empty manifest")
            return
        ev = m.get("engine_version", ENGINE_VERSION)
        if not compatible(ev):
            self.err("game.json", f"engine_version {ev!r} unsupported "
                                  f"(engine is v{ENGINE_VERSION})")
        gid = m.get("game_id")
        if gid is not None and not (isinstance(gid, str)
                                    and re.fullmatch(r"[a-z0-9_-]+", gid)):
            self.err("game.json", f"game_id {gid!r} must be lowercase letters, "
                                  "digits, '-' or '_' (it names the save folder)")
        self.dex = set(m["dex"]) if m.get("dex") else None
        st = m.get("starter") or {}          # absent/null -> empty party, OK
        if st.get("species"):
            self.check_species("game.json starter", st["species"],
                               st.get("level", 5))
        # start (required) and whiteout (optional) must point at real,
        # walkable tiles -- both are entry points into the world graph.
        for key, required in (("start", True), ("whiteout", False)):
            loc = m.get(key)
            if loc is None:
                if required:
                    self.err("game.json", f"missing {key} location")
                continue
            if loc.get("map") not in self.maps:
                self.err("game.json", f"{key} map {loc.get('map')!r} not found")
            elif loc.get("tile") and self._blocked(self.maps[loc["map"]],
                                                   *loc["tile"]):
                self.err("game.json", f"{key} tile {loc['tile']} is blocked")
        again = m.get("on_continue")
        if again and again not in self.scripts:
            self.err("game.json", f"on_continue script {again!r} not found")
        for key in m.get("features", {}):
            if key not in FEATURES:
                self.err("game.json features",
                         f"unknown feature toggle {key!r} "
                         f"(known: {sorted(FEATURES)})")
        ruleset = m.get("settings", {}).get("ruleset")
        if ruleset is not None and ruleset not in RULESETS:
            self.err("game.json settings", f"unknown ruleset {ruleset!r} "
                                           f"(known: {sorted(RULESETS)})")
        ai = m.get("settings", {}).get("trainer_ai", "basic")
        if ai not in TRAINER_AI:
            self.err("game.json settings", f"unknown trainer_ai {ai!r} "
                                           f"(known: {sorted(TRAINER_AI)})")
        look = m.get("settings", {}).get("place_sign", "box")
        if look not in PLACE_SIGNS:
            self.err("game.json settings", f"unknown place_sign {look!r} "
                                           f"(known: {', '.join(PLACE_SIGNS)})")
        cues = m.get("settings", {}).get("evolution_cues")
        if cues is not None and not (
                isinstance(cues, list) and len(cues) == 2
                and all(isinstance(c, (int, float)) for c in cues)
                and 0 < cues[0] <= cues[1]):
            self.err("game.json settings", "evolution_cues is two times in "
                     "seconds, the first one first")
        for key in m.get("settings", {}):
            if key not in SETTINGS:
                self.err("game.json settings",
                         f"unknown setting {key!r} "
                         f"(known: {sorted(SETTINGS)})")
        caps = m.get("settings", {}).get("obedience", False)
        if not isinstance(caps, bool) and not (isinstance(caps, list) and all(
                isinstance(c, int) for c in caps)):
            self.err("game.json settings", "obedience is true, false or a "
                                           "list of levels")
        for rid, r in (m.get("ribbons") or {}).items():
            if not isinstance(r, dict) or set(r) - ribbons.KEYS:
                self.err(f"game.json ribbons[{rid}]",
                         "takes name, text and color")
        for cid, c in trainer_class.known(m).items():
            where = f"game.json trainer_classes[{cid}]"
            if not isinstance(c, dict) or set(c) - trainer_class.KEYS:
                self.err(where, f"takes {', '.join(sorted(trainer_class.KEYS))}")
                continue
            self.check_carried(where, c)
            if c.get("sprite") and not os.path.exists(
                    Assets.sheet_path(self.dir, c["sprite"])):
                self.err(where, f"sprite sheet {c['sprite']!r} not found")
        for msg in theme.validate(m.get("theme")):
            self.err("game.json theme", msg)
        for text, bg, ratio in theme.low_contrast(m.get("theme")):
            self.warn("game.json theme",
                      f"{text} on {bg} has contrast {ratio}:1 "
                      f"(under {theme.MIN_CONTRAST}:1, hard to read)")
        self.check_text_boxes(m)
        for iid in m.get("bag", {}):
            self.check_item("game.json bag", iid)
        self.check_region_map()
        self.check_followers()
        for spr in ("player.png", "npc.png"):
            if not os.path.exists(os.path.join(self.dir, spr)):
                self.err(spr, "missing sprite sheet")


    def check_text_boxes(self, m):
        """game.json "text_boxes": the ones the player can choose from."""
        bad = text_boxes.validate(m)
        for msg in bad:
            self.err("game.json", msg)
        boxes = text_boxes.listed(m)
        for b in () if bad else boxes:
            for text, bg, ratio in theme.low_contrast(text_boxes.themed(m, b)):
                self.warn(f"game.json text_boxes[{b['id']}]",
                          f"{text} on {bg} has contrast {ratio}:1 "
                          f"(under {theme.MIN_CONTRAST}:1, hard to read)")
        art = os.path.join(self.dir, "ui", "boxes")
        for d in sorted(os.listdir(art)) if os.path.isdir(art) else ():
            if d not in {b["id"] for b in boxes}:
                self.warn(f"ui/boxes/{d}", "not in game.json text_boxes, "
                                           "so nobody can choose it")

    def check_types(self, m):
        """game.json "types" (type packs) and "species" (patches): load
        them over the dataset so every later check sees the game's own
        types, species and moves."""
        types, species = m.get("types"), m.get("species")
        if not types and not species:
            return
        if types is not None and not (isinstance(types, list) and all(
                isinstance(t, str) for t in types)):
            self.err("game.json types", "must be a list of pack names or"
                                        " paths, e.g. [\"fairy\"]")
            return
        if species is not None and not (isinstance(species, dict) and all(
                isinstance(v, dict) for v in species.values())):
            self.err("game.json species", "must be {species id: {field:"
                                          " value}}")
            return
        try:
            self.data = GameData.for_game(self.data.data_dir, m, self.dir)
        except Exception as e:
            self.err("game.json types", str(e))
            return
        for msg in self.data.validate():
            if msg.startswith(("type pack", "type pack/species")):
                self.err("game.json types", msg)
        for sid, patch in (species or {}).items():
            for evo in patch.get("evolves_to", []) or []:
                tgt = evo.get("species") if isinstance(evo, dict) else None
                try:
                    self.data.species(tgt or "")
                except Exception:
                    self.err(f"game.json species.{sid}",
                             f"evolves_to names unknown species {tgt!r}")
                if isinstance(evo, dict) and set(evo) - EVOLUTION_KEYS:
                    self.err(f"game.json species.{sid}",
                             "unknown evolution condition "
                             f"{sorted(set(evo) - EVOLUTION_KEYS)}")
                if isinstance(evo, dict) and evo.get("item") \
                        and self.data.item(evo["item"]) is None:
                    self.err(f"game.json species.{sid}",
                             f"evolution item {evo['item']!r} not in"
                             " items.json")
            for e in patch.get("learnset_add", []) or []:
                if not self.data.has_move(e.get("move", "")):
                    self.err(f"game.json species.{sid}",
                             f"learnset_add move {e.get('move')!r} unknown")

    # ── story flags ──────────────────────────────────────────────────
    def collect_flags(self):
        """(set, read) flag names with where each is first seen. Set by
        set_flag, battle steps and trainers (on defeat) and the manifest;
        read by conditions, if_flag, clear_flag, visible_if/unless and
        trigger unless_flag. The engine reads every capability flag."""
        sets: dict = {}
        reads: dict = {}

        def walk(obj, where, parent=None):
            if isinstance(obj, list):
                for i, v in enumerate(obj):
                    walk(v, f"{where}[{i}]", parent)
                return
            if not isinstance(obj, dict):
                return
            if "daycare" in obj:
                sets.setdefault(EGG_FLAG, where)
            for k, v in obj.items():
                if not isinstance(v, str):
                    walk(v, where, k)
                    continue
                if k == "set_flag":
                    sets.setdefault(v, where)
                elif k in ("if_flag", "clear_flag", "visible_if",
                           "visible_unless", "unless_flag"):
                    reads.setdefault(v, where)
                elif k == "caught_flag":
                    sets.setdefault(v, where)
                elif k == "flag":
                    (sets if parent in ("battle", "wild", "trade",
                                       "trade_machine", "teach_move") else reads).setdefault(v, where)

        for name, defn in self.scripts.items():
            walk(defn, f"scripts.json[{name}]")
        for f in self.manifest.get("flags", []):
            sets.setdefault(f, "game.json flags")
        for mid, tm in self.maps.items():
            for obj in tm.objects:
                p = obj.properties
                where = f"maps/{mid} {obj.name}"
                if obj.name in ("trainer", "item", "hidden_item") \
                        and p.get("flag"):
                    sets.setdefault(p["flag"], where)
                    reads.setdefault(p["flag"], where)
                if obj.name == "trainer":
                    for f, _ in self.tiers_of(where, p.get("rematch")):
                        if f:
                            reads.setdefault(f, where)
                for k in ("visible_if", "visible_unless", "unless_flag"):
                    if p.get(k):
                        reads.setdefault(p[k], where)
        return sets, reads

    def check_flags(self):
        sets, reads = self.collect_flags()
        caps = {c.value for c in Capability}
        for f, where in sorted({**sets, **reads}.items()):
            if f.startswith("can_") and f not in caps:
                self.err(where, f"unknown capability flag {f!r} "
                                f"(known: {sorted(caps)})")
        for f, where in sorted(reads.items()):
            if f not in sets:
                self.err(where, f"flag {f!r} is read but nothing sets it")
        for f, where in sorted(sets.items()):
            if f not in reads and f not in caps:
                self.warn(where, f"flag {f!r} is set but nothing reads it")

    # ── songs ────────────────────────────────────────────────────────
    def song_names(self) -> set:
        from ..game.audio import SONGS, load_songbook, _MUSIC_EXTS
        names = set(SONGS) | set(load_songbook(os.path.join(self.dir, "audio")))
        mdir = os.path.join(self.dir, "audio", "music")
        if os.path.isdir(mdir):
            names |= {os.path.splitext(f)[0] for f in os.listdir(mdir)
                      if f.lower().endswith(_MUSIC_EXTS)}
        return names

    def check_move_fx(self):
        """game.json `move_fx`: per-move battle effect overrides (2.5)."""
        table = self.manifest.get("move_fx") or {}
        if not table:
            return
        if not isinstance(table, dict):
            self.err("game.json move_fx", "must be an object of move ids")
            return
        from ..data.models import move_fx_problems
        fx_json = os.path.join(os.path.dirname(__file__), "..", "game", "fx",
                               "fx.json")
        try:
            with open(fx_json, encoding="utf-8") as f:
                sheets = set(json.load(f).get("anims", {}))
        except (OSError, ValueError):
            sheets = set()
        for mid, v in table.items():
            where = f"game.json move_fx {mid!r}"
            if not self.data.has_move(mid):
                self.err(where, "unknown move")
            for msg in move_fx_problems(v, sheets):
                self.err(where, msg)

    def check_cutscene(self, where, spec):
        """A cutscene shot's images must exist (a missing one would be
        skipped silently at run time)."""
        if not isinstance(spec, dict):
            self.err(where, "cutscene is not an object")
            return
        for i, ly in enumerate(spec.get("layers") or []):
            img = ly.get("image") if isinstance(ly, dict) else None
            if img and not os.path.exists(os.path.join(self.dir, img)):
                self.err(f"{where} layer {i}", f"missing image {img!r}")

    def check_songs(self):
        known = self.song_names()

        def need(where, name):
            if name and name not in known:
                self.err(where, f"unknown song {name!r}")

        title = self.manifest.get("title") or {}
        if isinstance(title, dict):
            need("game.json title", title.get("music"))
        need("game.json bike_music",
             (self.manifest.get("settings") or {}).get("bike_music"))
        for cid, c in trainer_class.known(self.manifest).items():
            for k in ("music", "last_music", "victory"):
                need(f"game.json trainer_classes[{cid}] {k}", c.get(k))
        for mid, tm in self.maps.items():
            need(f"maps/{mid} music", (getattr(tm, "properties", {}) or {}).get("music"))
            for obj in tm.objects:
                if obj.name == "trainer":
                    for k in ("music", "last_music"):
                        need(f"maps/{mid} trainer {obj.properties.get('display', '')!r}",
                             obj.properties.get(k))

        def walk(obj, where):
            if isinstance(obj, list):
                for i, v in enumerate(obj):
                    walk(v, f"{where}[{i}]")
            elif isinstance(obj, dict):
                if "music" in obj and isinstance(obj["music"], (str, dict)):
                    m = obj["music"]
                    need(where, m.get("name") if isinstance(m, dict) else m)
                if isinstance(obj.get("battle"), dict):
                    for k in ("last_music", "victory"):
                        need(where, obj["battle"].get(k))
                for k, v in obj.items():
                    if isinstance(v, (list, dict)) and k != "music":
                        walk(v, where)
        for name, defn in self.scripts.items():
            walk(defn, f"scripts.json[{name}]")

    # ── warps ────────────────────────────────────────────────────────
    def check_warp_returns(self):
        """A warp into a map that has no warp back is usually a missing
        exit (a one-way drop is fine: ignore the warning)."""
        out = {}
        for mid, tm in self.maps.items():
            for obj in tm.objects:
                if obj.name == "warp":
                    out.setdefault(mid, set()).add(obj.properties.get("to_map"))
        for mid, targets in out.items():
            for dest in sorted(t for t in targets if t in self.maps):
                if dest != mid and mid not in out.get(dest, set()):
                    self.warn(f"maps/{mid}", f"warps to {dest}, but {dest} "
                                             f"has no warp back to {mid}")

    # ── files nothing uses (--strict) ────────────────────────────────
    def check_unused_files(self):
        words: set = set()

        def collect(obj):
            if isinstance(obj, str):
                words.add(obj)
                words.update(re.split(r"[^A-Za-z0-9_.-]+", obj))
            elif isinstance(obj, list):
                for v in obj:
                    collect(v)
            elif isinstance(obj, dict):
                for k, v in obj.items():
                    collect(k)
                    collect(v)
        collect(self.scripts)
        collect(self.manifest)
        for tm in self.maps.values():
            collect(dict(getattr(tm, "properties", {}) or {}))
            for obj in tm.objects:
                collect(dict(obj.properties))
        for fn in sorted(os.listdir(self.dir)):
            stem, ext = os.path.splitext(fn)
            if ext != ".png" or stem in ("player", "npc", "tiles", "elevation",
                                           "scenery", "item", "boulder", "platform"):
                continue
            if stem not in words and fn not in words:
                self.warn(fn, "not used by any map, script or the manifest")
        from ..game.audio import SONGS
        # files named after the engine's own songs replace them: in use
        words |= set(SONGS) | {"victory_wild", "victory_trainer"}
        mdir = os.path.join(self.dir, "audio", "music")
        if os.path.isdir(mdir):
            for fn in sorted(os.listdir(mdir)):
                if os.path.splitext(fn)[0] not in words:
                    self.warn(f"audio/music/{fn}", "no map or script plays it")

    # ── run ──────────────────────────────────────────────────────────
    def run(self) -> int:
        manifest = self.manifest = self._json("game.json", required=True)
        self.check_types(manifest or {})
        self.scripts = self._json("scripts.json")
        self.load_maps()
        self.scenery_art = self.check_scenery()
        self.check_manifest(manifest)
        self.check_phone()
        self.check_map_objects()
        self.check_connections()
        self.check_aprons()
        self.check_elevation()
        self.check_scripts()
        self.check_encounters(self._json("encounters.json"))
        self.check_flags()
        self.check_songs()
        self.check_move_fx()
        self.check_warp_returns()
        if self.strict:
            self.check_unused_files()
        for w in self.warnings:
            print("WARN ", w)
        for e in self.errors:
            print("ERROR", e)
        n_obj = sum(len(list(t.objects)) for t in self.maps.values())
        print(f"checked {len(self.maps)} maps, {n_obj} objects, "
              f"{len(self.scripts)} scripts -> "
              f"{len(self.errors)} error(s), {len(self.warnings)} warning(s)")
        return 1 if self.errors else 0


def main() -> None:
    import pathlib as _pl
    _data_default = str(_pl.Path(__file__).resolve().parent.parent.parent / "game" / "data")
    ap = argparse.ArgumentParser(prog="pkmn-lint")
    ap.add_argument("game", nargs="?", help="game folder (or --game)")
    ap.add_argument("--game", dest="game_opt", default=None)
    ap.add_argument("--data", default=_data_default)
    ap.add_argument("--strict", action="store_true",
                    help="also warn about files nothing uses")
    a = ap.parse_args()
    game = a.game or a.game_opt or "game/assets"
    from ..game import gamefs
    game = gamefs.open_game(game).root            # a folder or a .pkmn.zip
    raise SystemExit(Lint(game, GameData(a.data), strict=a.strict).run())


if __name__ == "__main__":
    main()
