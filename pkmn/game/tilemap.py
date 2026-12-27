"""Tiled (.tmx) map wrapper: tile rendering plus the gameplay queries
the overworld needs (collision, tall grass, warps, NPC spawns)."""
from __future__ import annotations

import os
from collections import OrderedDict
from dataclasses import dataclass

import pygame
from pytmx import TiledTileLayer

from . import apron, platforms, scenery
from .config import ASSET_DIR, TILE
from .elevation import LAYER as ELEV_LAYER, Cell, cell_from_props
from .contract import (BASE_LAYER, DIR_BLOCK_FLAGS, DIRECTIONS,
                       LEDGE_FLAGS, RULES_LAYER, rebase)
from .tmxload import load_map


@dataclass
class Warp:
    tile: tuple
    to_map: str
    to_tile: tuple
    facing: str


@dataclass
class NpcSpawn:
    tile: tuple
    name: str
    facing: str
    dialog: list
    heal: bool
    script: str = ""               # id in scripts.json (preferred)
    visible_unless: str = ""       # hide NPC when this flag is set
    sprite: str = ""               # character sheet file; "" -> npc.png
    visible_if: str = ""           # show NPC only while this flag is set
    move: str = ""                 # contract.NPC_MOVES; "" stands still
    range: int = 2                 # tiles from home it may walk


@dataclass
class TrainerSpawn:
    tile: tuple
    name: str
    facing: str
    sight: int
    party: str                     # "species:lv|species:lv"
    prize: int | None              # None: what the class pays
    flag: str                      # defeat flag
    before: list
    after: list
    sprite: str = ""               # character sheet file; "" -> npc.png
    visible_if: str = ""           # stand here only while this flag is set
    visible_unless: str = ""       # ...and not once this flag is set
    music: str = ""                # battle song; "" -> battle_trainer
    move: str = ""
    range: int = 2
    format: str = "single"         # or "double"
    partner: str = ""              # display name of who fights alongside
    items: str = ""                # what they use in battle: "potion:2|x-attack"
    ai: str = ""                   # "basic" or "smart"; "" -> trainer_ai setting
    rematch: str = ""              # later parties (rematch.py)
    phone: str = ""                # phone.json entry they offer to swap
    trainer_class: str = ""        # game.json trainer_classes
    style: str = ""                # contract.TRAINER_STYLES
    last_music: str = ""           # battle song for their last Pokemon


@dataclass
class ThingSpawn:
    """An item, hidden item, boulder or berry plot (pkmn/game/people.py)."""
    tile: tuple
    kind: str
    props: dict
    name: str = ""
    flag: str = ""                 # item picked up
    visible_if: str = ""
    visible_unless: str = ""


@dataclass
class TriggerSpawn:
    tile: tuple
    script: str
    unless_flag: str = ""
    when: str = "step"             # 'step' | 'enter' (map load)
    time: str = ""                 # phases it may fire in (e.g. "night,evening")


@dataclass
class SignSpawn:
    tile: tuple
    dialog: list
    script: str = ""


_MAP_INDEX: dict[str, dict[str, str]] = {}


MAX_SCALED = 4096                   # tiles kept at screen size: 64 MB
_SCALED: OrderedDict = OrderedDict()    # id of a tile's image -> (it, scaled)


def resolve_map_path(root: str, map_id: str) -> str:
    """Locate ``maps/{map_id}.tmx`` anywhere under ``maps/``.

    Maps may live in subfolders (e.g. ``maps/Senkile/senkile.tmx``); ids
    stay bare filename stems, so folders are purely organizational and
    warps/saves are unaffected. A flat layout keeps working unchanged.
    Duplicate stems across folders raise, keeping ids unambiguous.
    """
    flat = os.path.join(root, "maps", f"{map_id}.tmx")
    if os.path.isfile(flat):
        return flat
    mdir = os.path.join(root, "maps")
    cache = _MAP_INDEX.get(mdir)
    if cache is None or map_id not in cache:
        cache = {}
        for dirpath, _dirs, files in os.walk(mdir):
            for fn in sorted(files):
                if not fn.endswith(".tmx"):
                    continue
                stem = fn[:-4]
                other = cache.get(stem)
                if other:
                    raise ValueError(
                        f"duplicate map id {stem!r}: {other} vs "
                        f"{os.path.join(dirpath, fn)}")
                cache[stem] = os.path.join(dirpath, fn)
        _MAP_INDEX[mdir] = cache
    path = cache.get(map_id)
    if path is None:
        raise FileNotFoundError(f"map {map_id!r} not found under {mdir}")
    return path


class TileMap:
    def __init__(self, map_id: str, root: str = ASSET_DIR, path: str = ""):
        """`path`: the file, if it isn't the map of that id."""
        self.id = map_id
        self.tmx = load_map(path or resolve_map_path(root, map_id))
        self.props = dict(getattr(self.tmx, "properties", {}) or {})
        self.width = self.tmx.width
        self.height = self.tmx.height
        # seamless-overworld metadata: per-edge neighbour + alignment offset.
        # A map with no connections is a discrete, warp-linked map.
        self.connections: dict[str, tuple] = {}
        for d in DIRECTIONS:
            nb = self.props.get(f"connect_{d}")
            if nb:
                self.connections[d] = (nb,
                                       int(self.props.get(f"offset_{d}") or 0))
        self.is_seamless = bool(self.connections)
        self.border = self.props.get("border")     # gid filling open edges
        self._border = None                        # (own gid, image) of it
        self.cut: set[tuple] = set()                # tiles cleared by Cut
        self.smashed: set[tuple] = set()            # tiles cleared by Rock Smash
        # All tile layers, in draw order (bottom -> top). pytmx indexes
        # tile lookups by the layer's position among *all* layers, so we
        # keep the global indices. BASE_LAYER must be present.
        # Each layer may carry a custom int property `z` (default 0) that
        # declares which elevation level its tiles belong to.
        self.tile_layers: list[int] = []
        self.rule_layers: list[int] = []     # those whose flags count
        self.layer_z: dict[int, int] = {}   # layer_index -> z level
        self.elev_layer: int | None = None   # the `elevation` layer, if any
        self._elev_cache: dict = {}
        for i, lyr in enumerate(self.tmx.layers):
            if isinstance(lyr, TiledTileLayer) and lyr.name == ELEV_LAYER:
                self.elev_layer = i          # rules only: never drawn, no flags
                continue
            if isinstance(lyr, TiledTileLayer):
                self.rule_layers.append(i)
                if lyr.name != RULES_LAYER:      # flags only: never drawn
                    self.tile_layers.append(i)
                lp = dict(getattr(lyr, "properties", {}) or {})
                self.layer_z[i] = int(lp.get("z", 0) or 0)
        self.ground = self.tmx.get_layer_by_name(BASE_LAYER)   # base (required)
        # animated tiles: base gid -> [(frame_gid, duration_ms), ...]
        self.anim: dict[int, list] = {}
        for gid, props in (getattr(self.tmx, "tile_properties", {}) or {}).items():
            frames = props.get("frames") if props else None
            if frames:
                self.anim[gid] = [(f.gid, f.duration) for f in frames]
        self.warps: dict[tuple, Warp] = {}
        self.npcs: list[NpcSpawn] = []
        self.trainers: list[TrainerSpawn] = []
        self.things: list[ThingSpawn] = []
        self.triggers: list[TriggerSpawn] = []
        self.signs: dict[tuple, SignSpawn] = {}
        self.platforms: list[platforms.PlatformSpawn] = []
        self.areas: list[tuple] = []        # (Rect in tiles, properties)
        # what stands on the map and is sorted with the people (scenery.py)
        self.pictures = scenery.atlas(root)
        pieces: list[scenery.Piece] = []
        # tiles a platform is resting on: floor, whatever lies beneath
        self.decks: dict = {}
        self.spawn = (1, 1)
        tw, th = self.tmx.tilewidth, self.tmx.tileheight
        for obj in self.tmx.objects:
            t = (int(obj.x // tw), int(obj.y // th))
            p = obj.properties
            if obj.name == "warp":
                self.warps[t] = Warp(t, p["to_map"],
                                     (int(p["to_x"]), int(p["to_y"])),
                                     p.get("facing", "down"))
            elif obj.name == "npc":
                self.npcs.append(NpcSpawn(
                    t, p.get("display", "NPC"), p.get("facing", "down"),
                    [s for s in p.get("dialog", "...").split("|")],
                    bool(p.get("heal", False)),
                    p.get("script", ""), p.get("visible_unless", ""),
                    p.get("sprite", ""), p.get("visible_if", ""),
                    p.get("move", ""), int(p.get("range", 2))))
            elif obj.name == "trainer":
                self.trainers.append(TrainerSpawn(
                    t, p.get("display", "Trainer"), p.get("facing", "down"),
                    int(p.get("sight", 3)), p.get("party", "patrat:3"),
                    int(p.get("prize", 100)) if "prize" in p
                    or not p.get("trainer_class") else None, p.get("flag", f"beat_{t[0]}_{t[1]}"),
                    p.get("before", "...").split("|"),
                    p.get("after", "...").split("|"),
                    p.get("sprite", ""), p.get("visible_if", ""),
                    p.get("visible_unless", ""), p.get("music", ""),
                    p.get("move", ""), int(p.get("range", 2)),
                    p.get("format", "single"), p.get("partner", ""),
                    p.get("items", ""), p.get("ai", ""),
                    p.get("rematch", ""), p.get("phone", ""),
                    p.get("trainer_class", ""), p.get("style", ""),
                    p.get("last_music", "")))
            elif obj.name in ("item", "hidden_item", "boulder", "berry_plot",
                              "honey_tree"):
                self.things.append(ThingSpawn(
                    t, obj.name, dict(p), p.get("display", ""),
                    p.get("flag") or f"item:{self.id}:{t[0]},{t[1]}",
                    p.get("visible_if", ""), p.get("visible_unless", "")))
            elif obj.name == "platform":
                try:
                    self.platforms.append(platforms.read(
                        t, max(1, round((obj.width or 0) / tw)),
                        max(1, round((obj.height or 0) / th)), p))
                except ValueError as e:
                    raise ValueError(f"{map_id}: platform at {t}: {e}") from e
            elif obj.name == "scenery":
                try:
                    pieces.append(scenery.place(self.pictures, obj))
                except ValueError as e:
                    raise ValueError(f"{map_id}: scenery at {t}: {e}") from e
            elif obj.name == "area":
                self.areas.append((pygame.Rect(
                    *t, max(1, round((obj.width or 0) / tw)),
                    max(1, round((obj.height or 0) / th))), dict(p)))
            elif obj.name == "trigger":
                self.triggers.append(TriggerSpawn(
                    t, p.get("script", ""), p.get("unless_flag", ""),
                    p.get("when", "step"), p.get("time", "")))
            elif obj.name == "sign":
                self.signs[t] = SignSpawn(t, p.get("dialog", "...").split("|"),
                                          p.get("script", ""))
            elif obj.name == "spawn":
                self.spawn = t
        self.scenery = scenery.Stand(pieces)

    # ── queries ──────────────────────────────────────────────────────
    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def where(self, x: int, y: int) -> tuple[str, str]:
        """(district, place) at a tile, "" for what has no name: the map's,
        or those of the last `area` over the tile that gives its own."""
        names = [self.props.get("district"), self.props.get("place")]
        for rect, p in self.areas:
            if rect.collidepoint(x, y):
                names = [p.get("district", names[0]), p.get("place", names[1])]
        return str(names[0] or ""), str(names[1] or "")

    def elevation(self, x: int, y: int) -> Cell | None:
        """The elevation cell at a tile (pkmn/game/elevation.py), or None
        when the map has no elevation layer or the cell is unpainted."""
        if self.elev_layer is None or not self.in_bounds(x, y):
            return None
        key = (x, y)
        if key in self.decks:
            return None
        if key not in self._elev_cache:
            self._elev_cache[key] = cell_from_props(
                self.tmx.get_tile_properties(x, y, self.elev_layer))
        return self._elev_cache[key]

    def _merged(self, x: int, y: int, player_z: int = 0) -> dict:
        """Behaviour flags OR'd across tile layers at the player's Z level.

        Only layers whose `z` property equals `player_z` contribute flags,
        so a bridge at z=1 does not block a player walking under it at z=0,
        and ground-level obstacles don't affect players on the bridge above.
        Layers without a `z` property default to z=0 (backward-compatible).
        """
        if not self.in_bounds(x, y):
            return {"blocked": True}
        if (x, y) in self.decks:
            return {}
        out: dict = {}
        for li in self.rule_layers:
            if self.layer_z.get(li, 0) != player_z:
                continue
            tp = self.tmx.get_tile_properties(x, y, li)
            if tp:
                for k, v in tp.items():
                    if v is not None and v is not False:
                        out[k] = v
        return out

    def blocked(self, x: int, y: int, player_z: int = 0) -> bool:
        if (x, y) in self.cut:                      # cut down -> walkable
            return False
        if (x, y) in self.smashed:                  # smashed -> walkable
            return False
        p = self._merged(x, y, player_z)
        if p.get("blocked") or p.get("rock_climb"):
            return True
        return any(p.get(f) for f in LEDGE_FLAGS.values())   # ledges block

    def standing_room(self, x: int, y: int) -> tuple:
        """(x, y), or the nearest open tile if that one is walled in on every
        side: a map can change under a save, and nobody may be stuck in it."""
        def ways(a, b):
            return any(self.in_bounds(a + u, b + v) and not self.blocked(a + u, b + v)
                       for u, v in ((0, 1), (1, 0), (0, -1), (-1, 0)))

        if not self.blocked(x, y) or self.is_surf(x, y) or ways(x, y):
            return x, y
        taken = set(self.warps) | {n.tile for n in self.npcs} | {t.tile for t in self.triggers}
        free = [(a, b) for b in range(self.height) for a in range(self.width)
                if not self.blocked(a, b) and (a, b) not in taken and ways(a, b)]
        return min(free, key=lambda t: (t[0] - x) ** 2 + (t[1] - y) ** 2, default=(x, y))

    def is_grass(self, x: int, y: int, player_z: int = 0) -> bool:
        return bool(self._merged(x, y, player_z).get("grass"))

    def battle_bg(self, x: int, y: int, player_z: int = 0) -> str:
        """The battle backdrop this tile asks for, or ""."""
        return self._merged(x, y, player_z).get("battle_bg") or ""

    def is_surf(self, x: int, y: int, player_z: int = 0) -> bool:
        return bool(self._merged(x, y, player_z).get("surf"))

    def is_cuttable(self, x: int, y: int, player_z: int = 0) -> bool:
        return ((x, y) not in self.cut
                and bool(self._merged(x, y, player_z).get("cuttable")))

    def is_rock_smash(self, x: int, y: int, player_z: int = 0) -> bool:
        return ((x, y) not in self.smashed
                and bool(self._merged(x, y, player_z).get("rock_smash")))

    def do_rock_smash(self, x: int, y: int, player_z: int = 0) -> bool:
        if self.is_rock_smash(x, y, player_z):
            self.smashed.add((x, y))
            return True
        return False

    def is_waterfall(self, x: int, y: int, player_z: int = 0) -> bool:
        return bool(self._merged(x, y, player_z).get("waterfall"))

    def is_headbutt_tree(self, x: int, y: int, player_z: int = 0) -> bool:
        return bool(self._merged(x, y, player_z).get("headbutt_tree"))

    def has_ledge(self, x: int, y: int, facing: str, player_z: int = 0) -> bool:
        """True if a tile is a ledge jumped over by moving `facing`."""
        return bool(self._merged(x, y, player_z).get(LEDGE_FLAGS.get(facing, "")))

    def passable(self, x: int, y: int, direction: str, player_z: int = 0) -> bool:
        """Is this tile's edge open for crossing in `direction`? This is the
        *directional* (partial) check only -- full solidity and surf access
        are decided by the walkability path, so a blocked+surf water tile is
        still crossable here. Out-of-bounds is never crossable."""
        if (x, y) in self.cut:
            return True
        if not self.in_bounds(x, y):
            return False
        m = self._merged(x, y, player_z)
        return not m.get(DIR_BLOCK_FLAGS.get(direction, ""))

    def do_cut(self, x: int, y: int, player_z: int = 0) -> bool:
        if self.is_cuttable(x, y, player_z):
            self.cut.add((x, y))
            return True
        return False

    def z_transition(self, x: int, y: int, player_z: int = 0) -> int | None:
        """Returns the absolute target Z level if this tile triggers a Z
        transition, or None for no change.

        z_up / z_down tile properties must carry the integer destination level
        (e.g. z_up: 1, z_down: 0).  Using an absolute target means stepping
        on a staircase tile when already at the correct level is a no-op, so
        backtracking never overshoots."""
        m = self._merged(x, y, player_z)
        z_up = m.get("z_up")
        if z_up is not None:
            return int(z_up)
        z_down = m.get("z_down")
        if z_down is not None:
            return int(z_down)
        return None

    def border_image(self):
        """The scaled tile that fills this map's unconnected edges, or
        None to leave them empty (the GB 'creepy tall grass' effect)."""
        if self.border is None:
            return None
        if self._border is None:
            self._border = self._find_border(int(self.border))
        gid, img = self._border
        if gid in self.anim:
            img = self.tmx.get_tile_image_by_gid(self._anim_gid(gid))
        return self._scaled(img) if img else None

    def _find_border(self, number: int) -> tuple:
        """(gid, image) of a tile by its number in the .tmx. pytmx numbers
        tiles anew as it loads a map, and leaves out those it doesn't use."""
        tmx = self.tmx
        for gid, flags in tmx.gidmap.get(number, ()):
            if not any(flags or ()):                # not a turned copy
                return gid, tmx.images[gid]
        for ts in tmx.tilesets:
            i = number - ts.firstgid
            if ts.source and 0 <= i < ts.tilecount:
                row, col = divmod(i, ts.columns)
                cut = tmx.image_loader(
                    os.path.join(os.path.dirname(tmx.filename), ts.source),
                    getattr(ts, "trans", None), tileset=ts)
                return None, cut((
                    ts.margin + col * (ts.tilewidth + ts.spacing),
                    ts.margin + row * (ts.tileheight + ts.spacing),
                    ts.tilewidth, ts.tileheight), None)
        return None, None

    def _is_over(self, x: int, y: int, li: int, player_z: int = 0) -> bool:
        """Should this layer/tile render in the "over" (above-player) pass?

        A layer whose z > player_z is entirely above the player's level and
        always renders over them (e.g. a bridge when you're walking under it).
        A layer whose z < player_z is below the player and always renders under.
        At the same z level, the tile's own `over` property decides (canopies,
        rooftops, etc.) — preserving the existing single-level behavior.
        """
        layer_z = self.layer_z.get(li, 0)
        if layer_z > player_z:
            return True
        if layer_z < player_z:
            return False
        tp = self.tmx.get_tile_properties(x, y, li)
        return bool(tp and tp.get("over"))

    def _anim_gid(self, gid: int) -> int:
        """Current frame gid for an animated tile (cycles on the wall clock),
        or the gid unchanged for a static tile."""
        fr = self.anim.get(gid)
        if not fr:
            return gid
        total = sum(d for _, d in fr) or 1
        t = pygame.time.get_ticks() % total
        acc = 0
        for fg, d in fr:
            acc += d
            if t < acc:
                return fg
        return fr[-1][0]

    def _cell_image(self, x: int, y: int, li: int):
        """Scaled image for one layer at a cell, or None. Resolves tile
        animation; a cuttable tile on a cut cell is hidden so the layers
        beneath it show through."""
        gid = self.tmx.get_tile_gid(x, y, li)
        if not gid:
            return None
        if (x, y) in self.cut:
            tp = self.tmx.get_tile_properties(x, y, li)
            if tp and tp.get("cuttable"):
                return None
        if (x, y) in self.smashed:
            tp = self.tmx.get_tile_properties(x, y, li)
            if tp and tp.get("rock_smash"):
                return None
        img = self.tmx.get_tile_image_by_gid(self._anim_gid(gid))
        return self._scaled(img) if img else None

    def draw_cell(self, surf, lx: int, ly: int, sx: int, sy: int,
                  over: bool = False, player_z: int = 0) -> None:
        """Blit every tile layer at one cell that matches the draw phase.
        Below pass (over=False) also paints the border under a cut tile so
        a felled obstacle leaves ground, not a hole."""
        if not over and (lx, ly) in self.cut:
            b = self.border_image()
            if b:
                surf.blit(b, (sx, sy))
        for li in self.tile_layers:
            if self._is_over(lx, ly, li, player_z) != over:
                continue
            img = self._cell_image(lx, ly, li)
            if img:
                surf.blit(img, (sx, sy))

    # ── drawing ──────────────────────────────────────────────────────
    def _scaled(self, img):
        """Upscale an authored tile (16px or 32px) to the render TILE size
        with nearest-neighbour. The last ones drawn are kept, for all maps
        together: a painted map can have thousands of tiles of its own."""
        kept = _SCALED.get(id(img))
        if kept is None:
            kept = _SCALED[id(img)] = (
                img, pygame.transform.scale(img, (TILE, TILE)))
            if len(_SCALED) > MAX_SCALED:
                _SCALED.popitem(last=False)
        else:
            _SCALED.move_to_end(id(img))
        return kept[1]

    def draw(self, surf: pygame.Surface, cam_x: int, cam_y: int,
             over: bool = False, player_z: int = 0) -> None:
        x0 = max(0, cam_x // TILE)
        y0 = max(0, cam_y // TILE)
        x1 = min(self.width, (cam_x + surf.get_width()) // TILE + 2)
        y1 = min(self.height, (cam_y + surf.get_height()) // TILE + 2)
        for y in range(y0, y1):
            for x in range(x0, x1):
                self.draw_cell(surf, x, y, x * TILE - cam_x,
                               y * TILE - cam_y, over, player_z)

    @property
    def px_size(self) -> tuple:
        return self.width * TILE, self.height * TILE


class World:
    """A region's maps plus the recursive lookup that stitches connected
    maps into one continuous overworld.

    Everything seamless falls out of one primitive, `resolve` -- exactly
    as Pokemon Gen 1's get_tile does: an in-bounds coordinate returns its
    own tile; an off-edge coordinate recurses into the neighbour declared
    on that edge (shifted by the connection offset and the crossed map's
    size); an edge with no neighbour returns None (a border tile / wall).
    Rendering, collision, and border fill all call through it, so the
    stitch is defined in exactly one place.
    """

    def __init__(self, root: str = ASSET_DIR):
        self.root = root
        self.maps: dict[str, TileMap] = {}
        self._layouts: dict[str, apron.Layout] = {}     # of every map in it
        self._aprons: dict[str, TileMap | None] = {}
        self._beyond: dict = {}

    def get(self, map_id: str) -> TileMap:
        tm = self.maps.get(map_id)
        if tm is None:
            tm = TileMap(map_id, self.root)        # raises if truly missing
            self.maps[map_id] = tm
        return tm

    def _try(self, map_id: str):
        try:
            return self.get(map_id)
        except Exception:
            return None                            # bad neighbour -> border

    def resolve(self, map_id: str, x: int, y: int, depth: int = 0):
        """(TileMap, local_x, local_y) for a tile, following connections
        across edges, or None when it falls beyond an unconnected edge."""
        tm = self._try(map_id)
        if tm is None or depth > 16:
            return None
        if tm.in_bounds(x, y):
            return tm, x, y
        for d, off_edge in (("north", y < 0), ("south", y >= tm.height),
                            ("west", x < 0), ("east", x >= tm.width)):
            if off_edge:
                conn = tm.connections.get(d)
                if not conn:
                    return None
                nb_id, offset = conn
                nb = self._try(nb_id)
                if nb is None:
                    return None
                nx, ny = rebase(d, x, y, tm.width, tm.height,
                                nb.width, nb.height, offset)
                return self.resolve(nb_id, nx, ny, depth + 1)
        return None

    # ── beyond the open edges (apron.py): only to be seen ────────────
    def layout(self, map_id: str) -> apron.Layout:
        """Where the maps joined to this one lie."""
        if map_id not in self._layouts:
            found = apron.Layout(lambda i: resolve_map_path(self.root, i), map_id)
            for i in found.at:
                self._layouts.setdefault(i, found)
        return self._layouts[map_id]

    def beyond(self, map_id: str, x: int, y: int):
        """What is drawn at a tile that `resolve` finds nothing at: (TileMap,
        x, y) of a map's apron, or of a map that lies there though no edge
        leads to it from here. None: the border tile."""
        key = map_id, x, y
        if key not in self._beyond:
            self._beyond[key] = self._find_beyond(*key)
        return self._beyond[key]

    def _find_beyond(self, map_id: str, x: int, y: int):
        layout = self.layout(map_id)
        x, y = x + layout.at[map_id].x, y + layout.at[map_id].y
        p = layout.nearest(x, y)
        if p is None:
            return None
        if p.far(x, y) == (0, 0):
            tm, m = self._try(p.id), 0
        else:
            tm, m = self._apron(p), p.margin
        if tm is None:
            return None
        x, y = x - p.x + m, y - p.y + m
        if not any(tm.tmx.get_tile_gid(x, y, li) for li in tm.tile_layers):
            return None                             # left empty
        return tm, x, y

    def _apron(self, p: apron.Plot) -> TileMap | None:
        if p.id not in self._aprons:
            try:
                self._aprons[p.id] = TileMap(p.id, self.root, p.apron)
            except Exception:
                self._aprons[p.id] = None
        return self._aprons[p.id]

    def in_view(self, map_id: str, rect) -> list[tuple]:
        """`regions`, and the maps with an apron that lie in the rectangle
        though the way there leads round outside it."""
        out = self.regions(map_id, rect)
        layout = self.layout(map_id)
        if layout.aprons:
            here, have = layout.at[map_id], {tm.id for tm, _, _ in out}
            x0, y0, x1, y1 = rect
            for p in layout.aprons:
                ox, oy = p.x - here.x, p.y - here.y
                if p.id not in have and ox <= x1 and oy <= y1 \
                        and ox + p.w > x0 and oy + p.h > y0:
                    tm = self._try(p.id)
                    if tm is not None:
                        out.append((tm, ox, oy))
        return out

    def regions(self, map_id: str, rect) -> list[tuple]:
        """The maps a rectangle of tiles (x0, y0, x1, y1, inclusive, in
        `map_id`'s frame) can show, as (TileMap, ox, oy): a tile (x, y) of
        that map sits at (x + ox, y + oy). The map itself comes first."""
        cur = self._try(map_id)
        if cur is None:
            return []
        x0, y0, x1, y1 = rect
        out, seen, todo = [], set(), [(cur, 0, 0)]
        while todo:
            tm, ox, oy = todo.pop(0)
            if (tm.id, ox, oy) in seen:
                continue
            seen.add((tm.id, ox, oy))
            if out and (ox > x1 or oy > y1 or ox + tm.width <= x0
                        or oy + tm.height <= y0):
                continue
            out.append((tm, ox, oy))
            sides = {"north": oy > y0, "south": oy + tm.height <= y1,
                     "west": ox > x0, "east": ox + tm.width <= x1}
            for d, (nb_id, offset) in tm.connections.items():
                nb = self._try(nb_id) if sides[d] else None
                if nb is not None:
                    nx, ny = rebase(d, 0, 0, tm.width, tm.height,
                                    nb.width, nb.height, offset)
                    todo.append((nb, ox - nx, oy - ny))
        return out

    # collision / encounter queries that respect connections
    def blocked(self, map_id: str, x: int, y: int, player_z: int = 0) -> bool:
        r = self.resolve(map_id, x, y)
        return r is None or r[0].blocked(r[1], r[2], player_z)

    def is_grass(self, map_id: str, x: int, y: int, player_z: int = 0) -> bool:
        r = self.resolve(map_id, x, y)
        return bool(r) and r[0].is_grass(r[1], r[2], player_z)

    def is_surf(self, map_id: str, x: int, y: int, player_z: int = 0) -> bool:
        r = self.resolve(map_id, x, y)
        return bool(r) and r[0].is_surf(r[1], r[2], player_z)

    def passable(self, map_id: str, x: int, y: int, direction: str,
                 player_z: int = 0) -> bool:
        r = self.resolve(map_id, x, y)
        return bool(r) and r[0].passable(r[1], r[2], direction, player_z)

    def z_transition(self, map_id: str, x: int, y: int,
                     player_z: int = 0) -> int | None:
        r = self.resolve(map_id, x, y)
        return r[0].z_transition(r[1], r[2], player_z) if r else None

    def draw(self, surf: pygame.Surface, map_id: str,
             cam_x: int, cam_y: int, over: bool = False,
             player_z: int = 0) -> None:
        """Draw the viewport across map boundaries via `resolve`; the
        camera is not clamped, so neighbours scroll seamlessly into view
        and open edges show the apron of the nearest map that has one, or
        else the current map's border tile. Called twice
        per frame: below the player (over=False) then above (over=True)."""
        cur = self._try(map_id)
        x0, y0 = cam_x // TILE, cam_y // TILE        # floor (handles cam<0)
        x1 = (cam_x + surf.get_width()) // TILE
        y1 = (cam_y + surf.get_height()) // TILE
        for ty in range(y0, y1 + 1):
            for tx in range(x0, x1 + 1):
                sx, sy = tx * TILE - cam_x, ty * TILE - cam_y
                r = self.resolve(map_id, tx, ty)
                if r is None and cur is not None:
                    r = self.beyond(map_id, tx, ty)
                if r:
                    tm, lx, ly = r
                    tm.draw_cell(surf, lx, ly, sx, sy, over, player_z)
                elif not over and cur is not None:
                    b = cur.border_image()
                    if b:
                        surf.blit(b, (sx, sy))
