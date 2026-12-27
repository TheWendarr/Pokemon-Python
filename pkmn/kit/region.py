"""Build a region from ASCII layouts: a tileset that collects tiles on
demand, maps with object markers, auto-linked doors, terraces and
stairs, and the TMX writer.

    R = Region("games/mine", look)            # look: what the tiles are
    R.add(Map("town", rows, heights=heights, markers={...}))
    R.connect("town", "north", "route1", 10, 4)
    R.build()                                 # tiles.png/.tsx, maps/*.tmx

A `Look` is the game's half: its ground and water painters, its named
tiles, and the legends that map layout characters to tiles. The kit
ships one (pkmn/kit/looks.py, `basic()`); Velmire's is in
tools/velmire_maps.py.

Layout conventions (outdoor maps):
    uppercase letters and symbols are tiles (see the look's `outdoor`
    legend); lowercase letters and digits are *markers*: an object (NPC,
    warp, sign, trigger...) stands there, on the tile named in its spec
    (default: the map's ground). '%' cells are building footprints; the
    building is drawn around the door marker inside it.

Interior maps (room=True) use the look's `room` legend instead.

Legend values are tile names from `look.tiles` / `look.grounds`, or
roles the map fills in: @ground @path @water @tall @tree @deco @cliff
@crag @wall @bldg @stairs @woodstairs, plus any role in `look.roles`.

Heights (optional, one character per cell: digits natural rock, A-J
rock levels 10-19, a-t masonry 0-19) raise terraces: cliff faces, rims
and stairs are drawn from the height changes, and the map gets the
engine's `elevation` layer (pkmn/game/elevation.py) so stairs are the
only way up.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Callable
from xml.sax.saxutils import quoteattr

import pygame

from pkmn.game import elevation as ELEV

from . import art
from . import forest as VF
from . import terrain as VT

T = 16
FRAMES, FRAME_MS = 3, 320

# map-relative roles a legend char can name by default
ROLES = {".": "@ground", ":": "@path", "~": "@water", ",": "@tall",
         "T": "@tree"}
STAIR_ROLES = ("@stairs", "@woodstairs")


@dataclass
class Look:
    """Everything a region needs to know about a game's tiles.

    grounds   name -> painter(s): full-tile grounds (grass, sand, floor)
    waters    name -> painter(s, phase): animated water
    tiles     name -> (painter(s, ground_painter, phase), flags, animated)
    outdoor   legend char -> tile name or role, for outdoor maps
    room      legend char -> tile name or role, for interiors
    upper     tiles drawn on the upper (obstacles) layer over the ground
    watery    tiles that lie on water: no cliff faces, autotile as water
    path_like tiles that autotile as path (boardwalks, mats)
    forest_of one-tile tree name -> big-tree style (pkmn/kit/forest.py)
    building  painter(s, style, part) for building pieces
    grid_buildings  styles whose parts are named by cell, r{row}c{col}
    roles     extra role -> fn(map, x, y) -> tile name
    foam      water name -> shoreline foam colour
    wall_cap / uncapped_walls  the tile drawn on top of interior walls,
              and wall tiles that never get it
    tint      painter(s, level): lights higher terraces
    edges     (inner, outer) ground/water names -> painter(s, mask8,
              phase): sheet autotiles for path edges and shores (see
              pkmn/kit/sheets.py); pairs not listed are blended in code
    trees     big-tree style -> art with sprite(tall) and small()
              (sheets.TreeArt), drawn instead of the code-painted style
    autotiles tile or ground name -> painter(s, ground_painter, mask8):
              tiles that join up with neighbours of the same name (rock
              ranges, sand patches on grass); flags still come from
              `tiles`; a painter's `joins` attribute names other tiles
              that count as the same (e.g. water for a beach); with
              `wet` set, bits 8-15 (same order) mark open-water
              neighbours (docks: posts and see-through gaps over water)
    side_walls  a terrace that juts out past the cliff beside it gets a
              rock side wall (rims beside a face), and rim sides are
              drawn as short walls instead of thin lips
    props_on_path  a one-cell prop (lamp, sign, barrel) with road on
              three sides, or two opposite ones, stands on the road
              surface and the road autotiles straight past it
    elev_art  optional painter(s, key, ground_painter) -> bool tried
              before the kit's cliffs: key is the elevation key
              (kind, ground, style, ...) as paint_elev gets it; return
              True when it painted the tile (e.g. from a sheet)
    battle_bgs  ground name -> battle backdrop ("sand": "beach"):
              written on every tile that shows the ground, so a battle
              looks like the spot it starts on, whatever the map says
    sized_buildings  styles whose parts are named by cell with the
              footprint's size and door column, r{row}c{col}w{w}h{h}d{door},
              so one painter can fit sheet art to any footprint
    """
    grounds: dict
    waters: dict
    tiles: dict
    outdoor: dict
    room: dict
    upper: set = field(default_factory=set)
    watery: set = field(default_factory=set)
    path_like: set = field(default_factory=set)
    forest_of: dict = field(default_factory=dict)
    building: Callable | None = None
    grid_buildings: set = field(default_factory=set)
    roles: dict = field(default_factory=dict)
    foam: dict = field(default_factory=dict)
    wall_cap: str = "wall_cap"
    uncapped_walls: set = field(default_factory=set)
    tint: Callable = VT.tint
    edges: dict = field(default_factory=dict)
    trees: dict = field(default_factory=dict)
    autotiles: dict = field(default_factory=dict)
    side_walls: bool = False
    props_on_path: bool = False
    elev_art: Callable | None = None
    sized_buildings: set = field(default_factory=set)
    battle_bgs: dict = field(default_factory=dict)

    def __post_init__(self):
        for legend in (self.outdoor, self.room):
            for c, role in ROLES.items():
                legend.setdefault(c, role)

    # ── painters ─────────────────────────────────────────────────────
    def ground_painter(self, gk):
        """Painter for a ground key: a ground name, optionally suffixed
        '^level' (higher terraces are lit a little brighter), or an
        elevation key tuple (rim, notch, shadow) whose ground shows."""
        if isinstance(gk, tuple):
            return lambda s: self.paint_elev(s, gk)
        base, _, lvl = gk.partition("^")
        f = self.grounds[base]
        if not lvl or lvl == "0":
            return f

        def p(s):
            f(s)
            self.tint(s, int(lvl))
        return p

    def paint_elev(self, s, key):
        kind, gname, style = key[0], key[1], key[2]
        g = self.ground_painter(gname)
        if self.elev_art is not None and self.elev_art(s, key, g):
            return
        if kind == "rim":
            VT.rim(s, g, style, *key[3:], walls=self.side_walls)
        elif kind == "notch":
            VT.notch(s, g, style, key[3])
        elif kind == "shadow":
            VT.shadow(s, g, style=style)
        elif kind == "face":
            part, side, lip = key[3:6]
            VT.face(s, g, style, part, side, lip)
        elif kind == "stairs":
            skind, left, right, wood = key[3:7]
            VT.stairs(s, g, style, skind, left, right, wood)
        elif kind == "drop":                       # a face you can hop down
            VT.face(s, g, style, "face", key[3], True)
            VT.ledge_lip(s, style)
        else:
            raise ValueError(key)


def _wide(art) -> bool:
    """Is this Look.trees art bigger than the kit's 2x2 box allows for
    (wider than 32px, or reaching more than 8px into the row behind)?"""
    return art is not None and (getattr(art, "dx", 0) < 0
                                or art.sprite(True).get_height() > 40)


def _wide_cells(art, ax, ay, tall):
    """The cells a wide tree anchored at (ax, ay) draws over."""
    img = art.sprite(tall)
    left = ax * T + getattr(art, "dx", 0)
    bottom = (ay + 2) * T
    top = bottom - img.get_height()
    return {(cx, cy)
            for cy in range(top // T, (bottom - 1) // T + 1)
            for cx in range(left // T, (left + img.get_width() - 1) // T + 1)}


def is_marker(ch: str) -> bool:
    return ch.isdigit() or (ch.isalpha() and ch.islower())


# painter adapters for Look.tiles
def plain(f):
    """Painter that ignores ground and phase."""
    return lambda s, g, p: f(s)


def on_ground(f, *a, **k):
    """Painter drawn on the map's ground."""
    return lambda s, g, p: f(s, g, *a, **k)


def animated(f, *a):
    """Painter that takes the animation phase."""
    return lambda s, g, p: f(s, p, *a)


# ── tileset ──────────────────────────────────────────────────────────

class Tileset:
    COLS = 16

    def __init__(self, look: Look):
        self.look = look
        self.keys: list = []
        self.index: dict = {}
        self.flags: dict = {}                 # id -> {flag: value}
        self.anim: dict = {}                  # first id -> [ids]

    def _add(self, key, flags) -> int:
        if key not in self.index:
            self.index[key] = len(self.keys)
            self.keys.append(key)
            if flags:
                self.flags[self.index[key]] = dict(flags)
        return self.index[key]

    def get(self, key, flags=None, animated=False) -> int:
        """Tile id for `key` (a tuple whose last element is the frame when
        animated); animated keys register all frames and the animation."""
        if not animated:
            return self._add(key, flags)
        ids = [self._add(key + (f,), flags) for f in range(FRAMES)]
        self.anim[ids[0]] = ids
        return ids[0]

    def _paint(self, s, key):
        look = self.look
        kind = key[0]
        if kind == "ground":
            look.ground_painter(key[1])(s)
        elif kind == "elev":
            look.paint_elev(s, key[1:])
        elif kind == "water":
            look.waters[key[1]](s, key[-1])
        elif kind == "tile":
            _, name, ground = key[:3]
            phase = key[3] if len(key) > 3 else 0
            paint = look.tiles[name][0]
            paint(s, look.ground_painter(ground), phase)
        elif kind == "edge":
            _, inner_kind, inner, outer, mask = key[:5]
            phase = key[5] if len(key) > 5 else 0
            ibase, _, ilvl = inner.partition("^")
            obase, _, olvl = outer.partition("^")
            sheet_edge = look.edges.get((ibase, obase))
            if sheet_edge is not None:
                from .sheets import from_kit_mask
                sheet_edge(s, from_kit_mask(mask), phase)
                if olvl and olvl != "0":
                    look.tint(s, int(olvl))
                return
            a = pygame.Surface((T, T))
            if inner_kind == "water":
                look.waters[inner](a, phase)
            else:
                look.ground_painter(inner)(a)
            b = pygame.Surface((T, T))
            look.ground_painter(outer)(b)
            if inner_kind == "water":
                art.blend_edges(s, a, b, mask, depth=(2, 4),
                                foam=look.foam.get(inner))
            else:
                art.blend_edges(s, a, b, mask, depth=(1, 3),
                                rim=art.shade(a.get_at((8, 8))[:3], -0.22))
        elif kind == "auto":
            _, name, ground, m8 = key
            look.autotiles[name](s, look.ground_painter(ground), m8)
        elif kind == "canopy":
            VF.canopy(s, key[1], look.trees.get(key[1]))
        elif kind == "forest":
            _, style, ground, single, own, others = key[:6]
            behind = key[6] if len(key) > 6 else ()
            gp = look.ground_painter(ground)
            if own is None and behind:
                # wide sheet trees further back reach over this cell:
                # they stand behind its one-tile tree
                VF.paint_cell(s, gp, style, None, behind, look.trees.get(style))
                gp = lambda surf: surf.blit(s, (0, 0))       # noqa: E731
                behind = ()
            if own is None:
                # no big tree here: a one-tile tree of the same kind,
                # with a soft shadow under it
                gp(s)
                shd = pygame.Surface((T, 5), pygame.SRCALPHA)
                pygame.draw.ellipse(shd, (0, 0, 0, 60), (1, 0, 14, 5))
                s.blit(shd, (0, 11))
                tree = look.trees.get(style)
                s.blit(tree.small() if tree else VF.small(style), (0, 0))
                gp = lambda surf: surf.blit(s, (0, 0))       # noqa: E731
            VF.paint_cell(s, gp, style, own, others, look.trees.get(style),
                          behind=behind)
        elif kind == "bldg":
            _, style, part, ground = key
            look.ground_painter(ground)(s)
            top = pygame.Surface((T, T), pygame.SRCALPHA)
            look.building(top, style, part)
            s.blit(top, (0, 0))

    def _battle_bg(self, key) -> str:
        """The backdrop of the first ground named in a tile's key: the
        patch before what it lies on, the road before its verge."""
        for part in key[1:]:
            if isinstance(part, tuple):
                bg = self._battle_bg(("", *part))
            else:
                bg = self.look.battle_bgs.get(str(part).partition("^")[0])
            if bg:
                return bg
        return ""

    def write(self, out: str, name: str) -> None:
        n = len(self.keys)
        rows = -(-n // self.COLS)
        sheet = pygame.Surface((self.COLS * T, rows * T), pygame.SRCALPHA)
        for i, key in enumerate(self.keys):
            cell = pygame.Surface((T, T), pygame.SRCALPHA)
            self._paint(cell, key)
            sheet.blit(cell, ((i % self.COLS) * T, (i // self.COLS) * T))
        pygame.image.save(sheet, f"{out}/tiles.png")
        out_tiles = []
        for i in range(n):
            fl = self.flags.get(i, {})
            props = "".join(
                f'<property name="{k}" type="bool" value="true"/>'
                for k, v in sorted(fl.items()) if v is True)
            if self.look.battle_bgs and not fl.get("blocked"):
                bg = self._battle_bg(self.keys[i])
                if bg:
                    props += f'<property name="battle_bg" value="{bg}"/>'
            anim = self.anim.get(i)
            if not props and not anim:
                continue
            body = f"<properties>{props}</properties>" if props else ""
            if anim:
                body += "<animation>" + "".join(
                    f'<frame tileid="{f}" duration="{FRAME_MS}"/>'
                    for f in anim) + "</animation>"
            out_tiles.append(f'  <tile id="{i}">{body}</tile>')
        with open(f"{out}/tiles.tsx", "w") as f:
            f.write(
                f'<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<tileset version="1.10" name="{name}" tilewidth="{T}"'
                f' tileheight="{T}" tilecount="{n}" columns="{self.COLS}">\n'
                f' <image source="tiles.png" width="{self.COLS * T}"'
                f' height="{rows * T}"/>\n' + "\n".join(out_tiles)
                + "\n</tileset>\n")


# ── maps ─────────────────────────────────────────────────────────────

class Map:
    """One map: an ASCII layout plus how its roles resolve, its marker
    objects and its properties. `resolve` turns a cell into tile ids once
    the map belongs to a Region (which gives it the game's Look).

    Marker specs (markers={char: spec}) may hold:
        tile    the tile under the object (default @ground)
        to      (map, marker): a warp; its landing is worked out
        bldg    a building style: the '%' footprint around this door
        land    (dx, dy, facing): where a warp in here puts the player
        npc / trainer / sign / trigger / spawn   object properties
        also    [(kind, props), ...] more objects on the same cell
    """

    def __init__(self, name, rows, *, room=False, ground="grass",
                 path=None, water="sea", tall="tall", tree="conifer",
                 deco="flowers", cliff="cliff", wall="wall", props=None,
                 markers=None, objects=None, heights=None, rock="granite",
                 crag="crag", forest=None):
        self.name = name
        w = max(len(r) for r in rows)
        bad = [i for i, r in enumerate(rows) if len(r) != w]
        if bad:
            raise ValueError(f"{name}: rows {bad} are not {w} wide")
        self.rows = [list(r) for r in rows]
        self.w, self.h = w, len(rows)
        self.room = room
        self.ground, self.path, self.water = ground, path or ground, water
        self.tall, self.tree, self.deco = tall, tree, deco
        self.cliff, self.wall = cliff, wall
        self.rock, self.crag = rock, crag
        # big 2x2 trees for 'T' (pkmn/kit/forest.py); None: one-tile
        # trees. Unset: the look's forest_of[tree], once bound.
        self._forest = forest
        self.forest = forest
        self.heights = None
        if heights:
            if len(heights) != self.h or any(len(r) != w for r in heights):
                raise ValueError(f"{name}: heights grid is not {w}x{self.h}")
            self.heights = [list(r) for r in heights]
        self.props = dict(props or {})
        self.markers = dict(markers or {})
        self.extra = objects or []          # (kind, x, y, props)
        self.look: Look | None = None
        self.legend: dict = {}
        self.pos: dict = {}                 # marker -> [(x, y)]
        for y, row in enumerate(self.rows):
            for x, ch in enumerate(row):
                if is_marker(ch):
                    self.pos.setdefault(ch, []).append((x, y))
        missing = set(self.pos) - set(self.markers)
        if missing:
            raise ValueError(f"{name}: markers without specs: {sorted(missing)}")
        self.buildings: dict = {}           # (x, y) -> (style, part)
        self.pieces: dict = {}              # (x, y) -> (style, part), extra
        self.doors: set = set()
        # seamless joins (see Region.connect callers): where this map
        # sits in the stitched region, for the big-tree grid, and road
        # cells drawn in another surface (a road taking the next map's
        # surface as it nears the edge)
        self.tree_phase = (0, 0)
        self.path_cells: dict = {}          # (x, y) -> ground name

    def bind(self, look: Look) -> None:
        """Use `look`'s legends and painters (Region.add does this)."""
        self.look = look
        self.legend = look.room if self.room else look.outdoor
        if self._forest is None:
            self.forest = look.forest_of.get(self.tree)

    def at(self, m):
        return self.pos[m][0]

    # cell -> tile name or role, with markers replaced by their tile
    def cell(self, x, y) -> str:
        ch = self.rows[y][x]
        if is_marker(ch):
            spec = self.markers[ch]
            return spec.get("tile", "@ground")
        if ch not in self.legend:
            raise ValueError(f"{self.name}: unknown char {ch!r} at {x},{y}")
        return self.legend[ch]

    def on_water(self, x, y) -> bool:
        """A boardwalk drawn by a `wet` autotile (Look.autotiles): it
        stands in the water, so shores don't wrap round it."""
        name = self.tile_name(x, y)
        if name not in self.look.autotiles:
            name = self.patch_at(x, y)
        return getattr(self.look.autotiles.get(name), "wet", False)

    def kind(self, x, y) -> str:
        """Terrain class used for autotiling: 'water', 'path' or 'other'."""
        if not (0 <= x < self.w and 0 <= y < self.h):
            return None
        if (x, y) in self.buildings:
            return "other"
        c = self.cell(x, y)
        if c == "@water":
            return "water"
        if c in self.look.watery and c not in self.look.path_like:
            return "water"
        if c in STAIR_ROLES:
            return "path"
        if c == "@path" or c in self.look.path_like:
            ev = self.elev(x, y)
            if ev and ev[0] in ("face", "rim"):
                return "other"
            return "path"
        if self.on_path(x, y):
            return "path"
        return "other"

    def on_path(self, x, y) -> bool:
        """A one-cell prop (a lamp, a sign, a barrel) standing in a road:
        road on three sides, or on two opposite sides. It stands on the
        road surface and the road autotiles straight past it, instead of
        the ground bulging into the road round it."""
        if (not self.look.props_on_path or self.room
                or not (0 <= x < self.w and 0 <= y < self.h)):
            return False
        look = self.look
        c = self.cell(x, y)
        if (c not in look.tiles or c in look.autotiles or c in look.watery
                or c in look.path_like or c in look.upper
                or (x, y) in self.buildings):
            return False
        ev = self.elev(x, y)
        if ev and ev[0] in ("face", "rim"):
            return False

        def road(dx, dy):
            xx, yy = x + dx, y + dy
            return (0 <= xx < self.w and 0 <= yy < self.h
                    and (xx, yy) not in self.buildings
                    and self.cell(xx, yy) == "@path")
        n, s, e, w = road(0, -1), road(0, 1), road(1, 0), road(-1, 0)
        return n + s + e + w >= 3 or (n and s) or (e and w)

    # ── elevation ────────────────────────────────────────────────────
    def level(self, x, y):
        """(level, masonry?) of a cell; outside the map, the nearest
        edge cell (so map borders never grow rims)."""
        if not self.heights:
            return 0, False
        x = min(max(x, 0), self.w - 1)
        y = min(max(y, 0), self.h - 1)
        ch = self.heights[y][x]
        if ch.isdigit():
            return int(ch), False
        if "A" <= ch <= "J":                    # natural rock, 10-19
            return 10 + ord(ch) - ord("A"), False
        if "a" <= ch <= "t":                    # masonry terraces, 0-19
            return ord(ch) - ord("a"), True
        raise ValueError(f"{self.name}: bad height {ch!r} at {x},{y}")

    def L(self, x, y):
        return self.level(x, y)[0]

    def rock_at(self, x, y):
        return "masonry" if self.level(x, y)[1] else self.rock

    def elev(self, x, y):
        """What the terrain does at this cell because of height changes:
        ('face', part, side, lip), ('rim', n, w, e), ('notch', corner),
        ('shadow',) or None."""
        if not self.heights:
            return None
        if self.cell(x, y) in self.look.watery:  # water lies at its level
            return None
        h0 = self.L(x, y)

        def lower(dx, dy):
            return self.L(x + dx, y + dy) < h0
        n, s_, w, e = lower(0, -1), lower(0, 1), lower(-1, 0), lower(1, 0)
        side = ("l" if w else "") + ("r" if e else "")
        if s_:
            above = (self.L(x, y - 1) == h0 and y > 0
                     and self.L(x, y + 1) <= h0 - 2)
            return ("face", "face", side, not above)
        if (y + 2 < self.h and self.L(x, y + 1) == h0
                and self.L(x, y + 2) <= h0 - 2):
            return ("face", "face_top", side, True)
        # the side of a terrace that juts out past the cliff beside it:
        # the neighbour is that cliff's face (same level, dropping just
        # below), so this edge gets a side wall like a rim
        def face_beside(dx):
            return (self.L(x + dx, y) == h0 and 0 <= x + dx < self.w
                    and (self.L(x + dx, y + 1) < h0
                         or (y + 2 < self.h and self.L(x + dx, y + 1) == h0
                             and self.L(x + dx, y + 2) <= h0 - 2)))
        if self.look.side_walls:
            w = w or face_beside(-1)
            e = e or face_beside(1)
        if n or w or e:
            return ("rim", n, w, e)
        for corner, dx, dy in (("nw", -1, -1), ("ne", 1, -1),
                               ("sw", -1, 1), ("se", 1, 1)):
            if lower(dx, dy):
                return ("notch", corner)
        if self.L(x, y - 1) > h0:
            return ("shadow",)
        return None

    def tile_name(self, x, y):
        """The tile name a cell resolves to through the simple roles
        (@crag, @cliff, @tree, @tall, @deco); other roles as they are."""
        c = self.cell(x, y)
        return {"@crag": self.crag, "@cliff": self.cliff, "@tree": self.tree,
                "@tall": self.tall, "@deco": self.deco}.get(c, c)

    def patch_at(self, x, y):
        """The ground-patch autotile (Look.autotiles naming a ground,
        e.g. sand on a grass map) this cell stands in: one that holds at
        least three of its four sides. People, lamps and single ground
        cells inside a beach then stand on sand, not on grass islands.
        Also a boardwalk autotile (path_like) that runs on through a
        plain cell on both opposite sides: someone standing on a dock."""
        here = self.tile_name(x, y)

        def is_(dx, dy, name):
            return 0 <= x + dx < self.w and 0 <= y + dy < self.h \
                and self.tile_name(x + dx, y + dy) == name

        for name in self.look.autotiles:
            if here == name:
                continue
            if name in self.look.path_like:
                # a boardwalk running through a marker cell (someone
                # standing on the dock): planks on both opposite sides
                if here == "@ground" and (is_(-1, 0, name) and is_(1, 0, name)
                                          or is_(0, -1, name) and is_(0, 1, name)):
                    return name
                continue
            if name not in self.look.grounds:
                continue
            n = sum(1 for dx, dy in ((0, -1), (1, 0), (0, 1), (-1, 0))
                    if is_(dx, dy, name))
            if n >= 3:
                return name
        return None

    def tile_mask(self, x, y, name) -> int:
        """mask8 (pkmn/kit/sheets.py order: TL T TR L R BL B BR, bit set
        where the neighbour is the same tile) for Look.autotiles; past
        the map edge counts as the same, so ranges run off the map.
        Painters with `wet` also get water neighbours in bits 8-15."""
        art_ = self.look.autotiles.get(name)
        joins = {name, *getattr(art_, "joins", ())}
        wet = getattr(art_, "wet", False)
        water = {"@water"} | (self.look.watery - self.look.path_like)
        m = 0
        for bit, (dx, dy) in enumerate(((-1, -1), (0, -1), (1, -1), (-1, 0),
                                        (1, 0), (-1, 1), (0, 1), (1, 1))):
            xx, yy = x + dx, y + dy
            if not (0 <= xx < self.w and 0 <= yy < self.h) \
                    or self.tile_name(xx, yy) in joins \
                    or self.patch_at(xx, yy) == name:
                m |= 1 << bit
            elif wet and self.tile_name(xx, yy) in water:
                m |= 1 << (bit + 8)
        return m

    def mask(self, x, y, kind) -> int:
        def out(xx, yy):
            k = self.kind(xx, yy)
            if kind == "water" and k is not None and self.on_water(xx, yy):
                return False
            return k is not None and k != kind

        m = 0
        for bit, dx, dy in ((art.N, 0, -1), (art.E, 1, 0),
                            (art.S_, 0, 1), (art.W, -1, 0)):
            if out(x + dx, y + dy):
                m |= bit
        for bit, dx, dy, a, b in ((art.NE, 1, -1, art.N, art.E),
                                  (art.SE, 1, 1, art.S_, art.E),
                                  (art.SW, -1, 1, art.S_, art.W),
                                  (art.NW, -1, -1, art.N, art.W)):
            if not (m & a) and not (m & b) and out(x + dx, y + dy):
                m |= bit
        return m

    def place_buildings(self, specs):
        """Draw each door marker's building over its '%' footprint."""
        seen = set()
        for m, spec in specs.items():
            if "bldg" not in spec:
                continue
            for (dx, dy) in self.pos[m]:
                cells = self._footprint(dx, dy)
                seen |= cells
                xs = [c[0] for c in cells]
                ys = [c[1] for c in cells]
                x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
                style = spec["bldg"]
                for y in range(y0, y1 + 1):
                    for x in range(x0, x1 + 1):
                        if (x, y) not in cells:
                            raise ValueError(f"{self.name}: footprint of {m!r} not a rectangle")
                        side = "l" if x == x0 else "r" if x == x1 else ""
                        if style in self.look.grid_buildings:
                            part = f"r{y - y0}c{x - x0}"
                        elif style in self.look.sized_buildings:
                            part = (f"r{y - y0}c{x - x0}w{x1 - x0 + 1}"
                                    f"h{y1 - y0 + 1}d{dx - x0}")
                        elif y == y0:
                            part = f"roof_t{side}"
                        elif y == y0 + 1:
                            part = f"roof_b{side}"
                        elif (x, y) == (dx, dy):
                            part = f"door_{side}" if side else "door"
                        elif side:
                            part = f"wall_{side}"
                        else:
                            part = "window" if (x - x0) % 2 == 1 else "wall"
                        self.buildings[(x, y)] = (style, part)
                self.doors.add((dx, dy))
        for y, row in enumerate(self.rows):
            for x, ch in enumerate(row):
                if ch == "%" and (x, y) not in seen:
                    raise ValueError(f"{self.name}: stray building cell at {x},{y}")
        self.buildings.update(self.pieces)

    def _footprint(self, x, y):
        cells, todo = set(), [(x, y)]
        while todo:
            c = todo.pop()
            if c in cells:
                continue
            cx, cy = c
            if not (0 <= cx < self.w and 0 <= cy < self.h):
                continue
            if c != (x, y) and self.rows[cy][cx] != "%":
                continue
            cells.add(c)
            todo += [(cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)]
        return cells

    # ── forests ──────────────────────────────────────────────────────
    def _woody(self, x, y):
        """Can a big tree stand on this cell? Past the map edge: yes, so
        woods run off the map instead of thinning at its border."""
        if not (0 <= x < self.w and 0 <= y < self.h):
            return True
        if is_marker(self.rows[y][x]) or self.cell(x, y) != "@tree":
            return False
        ev = self.elev(x, y)
        return ev is None or ev[0] == "shadow"

    def _anchor(self, x, y):
        """Top-left cell of the 2x2 box holding (x, y): boxes in
        alternate rows are shifted one tile. `tree_phase` (the map's
        place in a stitched region) lines the boxes up with the maps
        it joins, so trees carry on across the seam."""
        px, py = self.tree_phase
        x, y = x + px, y + py
        ay = y - (y % 2)
        shift = (ay // 2) % 2
        return x - ((x - shift) % 2) - px, ay - py

    def _tree_at(self, ax, ay):
        """(present?, tall?) for the box anchored at (ax, ay); the crown
        only reaches into the row behind when that row is forest too and
        on the same level. A Look.trees tree taller than its box needs
        that row, or the box gets one-tile trees."""
        lv = self.L(ax, ay)
        cells = ((ax, ay), (ax + 1, ay), (ax, ay + 1), (ax + 1, ay + 1))
        if not all(self._woody(*c) for c in cells):
            return False, False
        if any(self.L(*c) != lv for c in cells):
            return False, False
        behind = ((ax, ay - 1), (ax + 1, ay - 1))
        tall = all(self._woody(*c) and self.L(*c) == lv for c in behind)
        art = self.look.trees.get(self.forest)
        if _wide(art):
            # a sheet tree wider or taller than the kit's: every cell it
            # reaches over must be forest on the same level, or the box
            # gets one-tile trees
            for t in (True, False):
                if all(self._woody(*c) and self.L(*c) == lv
                       for c in _wide_cells(art, ax, ay, t)):
                    return True, t
            return False, False
        if not tall and art is not None and art.sprite(False).get_height() > 2 * T:
            # a sheet tree too tall for its box would be cut off by the
            # row behind: one-tile trees stand here instead
            return False, False
        return True, tall

    def forest_key(self, x, y, g):
        ax, ay = self._anchor(x, y)
        art = self.look.trees.get(self.forest)
        if _wide(art):
            return self._wide_forest_key(x, y, g, ax, ay, art)
        present, tall = self._tree_at(ax, ay)
        own = None
        if present:
            own = ((ax - x) * T, (ay - y) * T - (8 if tall else 0), tall)
        others = []
        if (y + self.tree_phase[1]) % 2 == 1:   # the crown of the tree in front
            bx, by = self._anchor(x, y + 1)
            p2, t2 = self._tree_at(bx, by)
            if p2 and t2:
                others.append(((bx - x) * T, (by - y) * T - 8, True))
        return ("forest", self.forest, g, self.tree, own, tuple(others))

    def _wide_forest_key(self, x, y, g, ax, ay, art):
        """forest_key for wide sheet trees: every tree whose sprite covers
        this cell, the ones further back (or beside it) drawn under the
        cell's own tree and the ones in front over it."""
        H = max(art.sprite(True).get_height(), art.sprite(False).get_height())
        own, behind, front = None, [], []
        for by in range(y - 2, y + H // T + 2):
            for bx in range(x - 4, x + 3):
                if self._anchor(bx, by) != (bx, by):
                    continue
                present, tall = self._tree_at(bx, by)
                if not present or (x, y) not in _wide_cells(art, bx, by, tall):
                    continue
                spot = ((bx - x) * T, (by - y) * T - (8 if tall else 0), tall)
                if (bx, by) == (ax, ay):
                    own = spot
                elif by > ay:
                    front.append((by, bx, spot))
                else:
                    behind.append((by, bx, spot))
        return ("forest", self.forest, g, self.tree, own,
                tuple(s for *_, s in sorted(front)),
                tuple(s for *_, s in sorted(behind)))

    def _is_wall(self, x, y) -> bool:
        """Is (x, y) wall or void (the edge of an interior)?"""
        if not (0 <= x < self.w and 0 <= y < self.h):
            return True
        ch = self.rows[y][x]
        return not is_marker(ch) and self.legend.get(ch) in ("@wall", "void")

    def resolve(self, ts: Tileset, x, y):
        """(ground_id, upper_id or None) for one cell."""
        look = self.look
        lv = self.L(x, y)
        g = self.ground if self.room or not self.heights else f"{self.ground}^{lv}"
        pathg = self.path if self.room or not self.heights else f"{self.path}^{lv}"
        style = self.rock_at(x, y)
        ev = self.elev(x, y)
        if (x, y) in self.buildings:
            style, part = self.buildings[(x, y)]
            flags = {} if (x, y) in self.doors else {"blocked": True}
            return ts.get(("bldg", style, part, g), flags), None
        c = self.cell(x, y)
        if c in STAIR_ROLES:
            kind = "face"
            if ev and ev[0] == "face":
                kind = ev[1]
            elif ev and ev[0] == "rim":
                kind = "back" if ev[1] else "side"

            def is_st(xx):
                return 0 <= xx < self.w and self.cell(xx, y) in STAIR_ROLES
            key = ("elev", "stairs", g, style, kind, not is_st(x - 1),
                   not is_st(x + 1), c == "@woodstairs")
            return ts.get(key), None
        if ev and ev[0] == "face":
            _, part, side, lip = ev
            if c == "ledge_down" and part == "face":
                return ts.get(("elev", "drop", g, style, side),
                              {"ledge_down": True}), None
            if c not in ("@ground", "@tree", "@crag", "@cliff"):
                raise ValueError(f"{self.name}: {c} on a cliff face at {x},{y}")
            return ts.get(("elev", "face", g, style, part, side, lip),
                          {"blocked": True}), None
        edge_flags = {}
        if ev and ev[0] == "rim":
            if c == "@path" or c == "@water" or c in look.path_like:
                raise ValueError(f"{self.name}: {c} on a terrace rim at {x},{y}"
                                 " (use stairs)")
            g = ("rim", g, style, *ev[1:])
            edge_flags = {"blocked": True}
        elif ev and ev[0] == "notch":
            g = ("notch", g, style, ev[1])
        elif ev and ev[0] == "shadow" and c in ("@ground", "@tall"):
            g = ("shadow", g, style)
        if self.on_path(x, y):                  # a lamp standing in a road
            mat = next((self.path_cells[q] for q in ((x, y), (x, y + 1),
                        (x, y - 1), (x - 1, y), (x + 1, y))
                        if q in self.path_cells), self.path)
            g = mat if not self.heights else f"{mat}^{lv}"
        patch = None if ev or self.room or self.on_path(x, y) \
            else self.patch_at(x, y)
        if patch and c == "@ground":            # a hole in a sand patch
            c = patch
        elif patch in look.grounds and isinstance(g, str):  # a prop in one
            g = patch
        if c == "@ground":
            return ts.get(("ground", g), edge_flags or None), None
        if c == "@path":
            gplain = g if isinstance(g, str) else g[1]
            mat = self.path_cells.get((x, y))
            if mat:
                pathg = mat if self.room or not self.heights else f"{mat}^{lv}"
            if (mat or self.path) != self.ground and not self.room:
                m = self.mask(x, y, "path")
                if m:
                    return ts.get(("edge", "ground", pathg, gplain, m)), None
            return ts.get(("ground", pathg)), None
        if c == "@water":
            m = self.mask(x, y, "water")
            surf = {"surf": True}
            if m:
                gplain = g if isinstance(g, str) else g[1]
                return ts.get(("edge", "water", self.water, gplain, m), surf, True), None
            return ts.get(("water", self.water), surf, True), None
        if (c == "@tree" and self.forest and not self.room
                and self._woody(x, y)):
            gk = g if isinstance(g, str) else g[1]
            return ts.get(self.forest_key(x, y, gk), {"blocked": True}), None
        if c == "@tall":
            c = self.tall
        elif c == "@tree":
            c = self.tree
        elif c == "@deco":
            c = self.deco
        elif c == "@cliff":
            c = self.cliff
        elif c == "@crag":
            c = self.crag
        elif c == "@wall":
            face = not self._is_wall(x, y + 1)
            c = (self.wall if face or self.wall in look.uncapped_walls
                 else look.wall_cap)
        elif c in look.roles:
            c = look.roles[c](self, x, y)
        elif c == "@bldg":
            raise ValueError(f"{self.name}: building cell {x},{y} has no door")
        if c in look.autotiles and c in look.grounds:
            # a ground patch inside another ground (sand on grass)
            flags = look.tiles.get(c, (None, {}, False))[1]
            return ts.get(("auto", c, g, self.tile_mask(x, y, c)), flags or None), None
        if c in look.grounds:
            return ts.get(("ground", c)), None
        if c not in look.tiles:
            raise ValueError(f"{self.name}: unknown tile {c!r} at {x},{y}")
        paint, flags, anim = look.tiles[c]
        if edge_flags:
            flags = dict(flags, **edge_flags)
        if c in look.autotiles and not anim:
            m8 = self.tile_mask(x, y, c)
            tid = ts.get(("auto", c, g, m8), flags)
        else:
            tid = ts.get(("tile", c, g), flags, anim)
        if c in look.upper:
            return ts.get(("ground", g), edge_flags or None), tid
        return tid, None


def _attr(v) -> str:
    if isinstance(v, bool):
        return f'type="bool" value="{str(v).lower()}"'
    if isinstance(v, int):
        return f'type="int" value="{v}"'
    if isinstance(v, (list, dict)):
        v = json.dumps(v)
    return f"value={quoteattr(str(v))}"


def elevation_grid(m: Map) -> list | None:
    """The map's `elevation` layer as elevation-tileset ids (None for maps
    without terraces): each cell's height, stairs climbing toward their
    higher end (pkmn/game/elevation.py)."""
    if m.room or not m.heights:
        return None
    levels = [[m.L(x, y) for x in range(m.w)] for y in range(m.h)]

    def is_stair(x, y):     # waterfalls climb between water levels too
        return m.cell(x, y) in ("@stairs", "@woodstairs", "waterfall")
    ups = ELEV.infer_stairs(levels, is_stair)
    grid = []
    for y in range(m.h):
        row = []
        for x in range(m.w):
            if is_stair(x, y):
                up = ups.get((x, y))
                spec = {"stairs": up} if up else {"elev_any": True}
                if up and m.cell(x, y) == "waterfall":
                    spec["stairs_style"] = "ramp"     # no treads to step on
            else:
                spec = {"elev": levels[y][x]}
            row.append(ELEV.tile_id(spec))
        grid.append(row)
    return grid


def write_tmx(out, m: Map, ts: Tileset, objects, elev_gid=None) -> None:
    """Write one map. `elev_gid` is the elevation tileset's firstgid, so
    terraced maps get an `elevation` layer (heights and stairs)."""
    ground, upper = [], []
    for y in range(m.h):
        gr, up = [], []
        for x in range(m.w):
            a, b = m.resolve(ts, x, y)
            gr.append(a + 1)
            up.append(0 if b is None else b + 1)
        ground.append(gr)
        upper.append(up)
    elev = elevation_grid(m) if elev_gid else None

    def csv(grid):
        return ",\n".join(",".join(str(c) for c in row) for row in grid)

    props = ""
    if m.props:
        props = " <properties>" + "".join(
            f'<property name="{k}" {_attr(v)}/>' for k, v in m.props.items()) \
            + "</properties>\n"
    layers = (f' <layer id="1" name="ground" width="{m.w}" height="{m.h}">\n'
              f'  <data encoding="csv">\n{csv(ground)}\n</data>\n </layer>\n')
    if any(any(r) for r in upper):
        layers += (f' <layer id="3" name="obstacles" width="{m.w}" height="{m.h}">\n'
                   f'  <data encoding="csv">\n{csv(upper)}\n</data>\n </layer>\n')
    tilesets = ' <tileset firstgid="1" source="../tiles.tsx"/>\n'
    if elev is not None:
        tilesets += f' <tileset firstgid="{elev_gid}" source="../elevation.tsx"/>\n'
        layers += (f' <layer id="4" name="elevation" width="{m.w}" height="{m.h}"'
                   f' visible="0">\n  <data encoding="csv">\n'
                   f'{csv([[c + elev_gid for c in r] for r in elev])}\n</data>\n </layer>\n')
    objs = []
    for i, (kind, x, y, p) in enumerate(objects, 1):
        w, h = p.pop("size", (1, 1))
        ps = "".join(f'<property name="{k}" {_attr(v)}/>' for k, v in p.items())
        objs.append(f'  <object id="{i}" name="{kind}" x="{x * T}" y="{y * T}"'
                    f' width="{w * T}" height="{h * T}"><properties>{ps}</properties>'
                    f'</object>')
    with open(f"{out}/maps/{m.name}.tmx", "w") as f:
        f.write(
            f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<map version="1.10" orientation="orthogonal" renderorder="right-down"'
            f' width="{m.w}" height="{m.h}" tilewidth="{T}" tileheight="{T}"'
            f' infinite="0" nextobjectid="{len(objects) + 1}">\n{props}'
            f'{tilesets}{layers}'
            f' <objectgroup id="2" name="objects">\n' + "\n".join(objs)
            + "\n </objectgroup>\n</map>\n")


# ── region assembly ──────────────────────────────────────────────────

OBJ_KEYS = ("npc", "trainer", "sign", "trigger", "spawn",
            "item", "hidden_item", "boulder", "berry_plot", "honey_tree", "platform",
            "area")


class Region:
    def __init__(self, out, look: Look):
        self.out = out
        self.look = look
        self.maps: dict[str, Map] = {}
        self.ts = Tileset(look)

    def add(self, m: Map) -> Map:
        m.bind(self.look)
        self.maps[m.name] = m
        return m

    def connect(self, a, d, b, a_at, b_at):
        """Seamlessly join map `a`'s edge `d` to map `b`, aligning the
        column (north/south) or row (east/west) `a_at` in a with `b_at`
        in b; writes the reciprocal connection too."""
        rev = {"north": "south", "south": "north", "east": "west", "west": "east"}[d]
        A, B = self.maps[a], self.maps[b]
        A.props[f"connect_{d}"] = b
        A.props[f"offset_{d}"] = a_at - b_at
        B.props[f"connect_{rev}"] = a
        B.props[f"offset_{rev}"] = b_at - a_at

    def _landing(self, target_map, marker):
        """Where a warp into `target_map` at `marker` puts the player."""
        tm = self.maps[target_map]
        spec = tm.markers[marker]
        x, y = tm.at(marker)
        if "bldg" in spec:
            return x, y + 1, "down"
        land = spec.get("land")
        if land:
            return x + land[0], y + land[1], land[2]
        return x, y - 1, "up"                       # mats and cave mouths

    def objects_for(self, m: Map) -> list:
        objs = []
        for mk, spec in m.markers.items():
            for (x, y) in m.pos.get(mk, []):
                if "to" in spec:
                    tmap, tmk = spec["to"]
                    tx, ty, facing = self._landing(tmap, tmk)
                    objs.append(("warp", x, y, {"to_map": tmap, "to_x": tx,
                                                "to_y": ty, "facing": facing}))
                for kind in OBJ_KEYS:
                    if kind in spec:
                        objs.append((kind, x, y, dict(spec[kind])))
                for kind, p in spec.get("also", ()):
                    objs.append((kind, x, y, dict(p)))
        for kind, x, y, p in m.extra:
            objs.append((kind, x, y, dict(p)))
        if not any(o[0] == "spawn" for o in objs):
            objs.append(("spawn", *self._default_spawn(m), {}))
        return objs

    def _default_spawn(self, m: Map):
        """Where the map starts the player when no tile is given: the
        first door or ladder landing into it, else its first path cell."""
        for other in self.maps.values():
            for mk, spec in other.markers.items():
                if "to" in spec and spec["to"][0] == m.name:
                    x, y, _ = self._landing(*spec["to"])
                    return x, y
        for y in range(m.h):
            for x in range(m.w):
                if m.cell(x, y) == "@path" or m.cell(x, y) in self.look.path_like:
                    return x, y
        return 1, 1

    def positions(self) -> dict:
        """{(map, marker): [x, y]} for every marker, so scripts can name
        places instead of hard-coding tiles (pkmn/kit/story.py, POS)."""
        return {(name, mk): list(m.at(mk)) for name, m in self.maps.items()
                for mk in m.pos}

    def build(self, tileset_name="tiles"):
        os.makedirs(f"{self.out}/maps", exist_ok=True)
        for m in self.maps.values():
            m.place_buildings(m.markers)
        # validate warps both ways before writing anything
        for m in self.maps.values():
            for mk, spec in m.markers.items():
                if "to" in spec:
                    tmap, tmk = spec["to"]
                    if tmap not in self.maps or tmk not in self.maps[tmap].pos:
                        raise ValueError(f"{m.name}:{mk} warps to missing {spec['to']}")
        # resolve every map first so the tileset is complete; the
        # elevation tileset's gids start after it
        for m in self.maps.values():
            for y in range(m.h):
                for x in range(m.w):
                    m.resolve(self.ts, x, y)
        elev_gid = len(self.ts.keys) + 1
        for m in self.maps.values():
            write_tmx(self.out, m, self.ts, self.objects_for(m), elev_gid)
        self.ts.write(self.out, tileset_name)
        ELEV.write_tileset(self.out)

    def gid(self, key, flags=None, animated=False) -> int:
        return self.ts.get(key, flags, animated) + 1


# ── marker specs ─────────────────────────────────────────────────────
# Helpers for Map(markers={char: spec}); combine them with both().

def npc(display, sprite, script=None, dialog=None, facing="down", **kw):
    """A person: runs `script` (scripts.json) or says `dialog`."""
    p = {"display": display, "facing": facing, "sprite": sprite}
    if script:
        p["script"] = script
    else:
        p["dialog"] = dialog or "..."
    p.update(kw)
    return {"npc": p}


def sign(text):
    """A signpost tile that reads `text` ('|' between pages)."""
    return {"sign": {"dialog": text}, "tile": "sign"}


def trigger(script, when="step", unless=None, **kw):
    """Runs `script` when stepped on (when="step") or on entering the map
    (when="autorun"), unless flag `unless` is set."""
    p = {"script": script, "when": when}
    if unless:
        p["unless_flag"] = unless
    p.update(kw)
    return {"trigger": p}


def item(item_id, qty=1, hidden=False, **kw):
    """An item ball, or with `hidden` an item to be searched for."""
    p = {"item": item_id, **({"qty": qty} if qty != 1 else {}), **kw}
    return {"hidden_item" if hidden else "item": p}


def platform(route, w=1, h=1, **kw):
    """A moving platform, `w` by `h` tiles with its top left corner on the
    marker (pkmn/game/platforms.py): platform("right:6", when="loop")."""
    return {"platform": {"route": route, "size": (w, h), **kw}}


def area(w, h, place="", district=""):
    """The `w` by `h` tiles from the marker on, with a name of their own on
    the sign that shows when the player walks in."""
    names = {"place": place, "district": district}
    return {"area": {"size": (w, h), **{k: v for k, v in names.items() if v}}}


def boulder(**kw):
    """A boulder to push with Strength."""
    return {"boulder": kw}


def berry_plot(berry="", **kw):
    """Soft soil to plant berries in, with ripe `berry` to begin with."""
    return {"berry_plot": {**({"berry": berry} if berry else {}), **kw}}


def honey_tree(**kw):
    """A tree to slather with Honey (encounters.json, method `honey`)."""
    return {"honey_tree": kw}


def door(style, room, mk="m"):
    """A building door: draws a `style` building over the '%' footprint
    around this marker and warps to marker `mk` in map `room`."""
    return {"bldg": style, "to": (room, mk)}


def both(*specs):
    """Merge several marker specs onto one cell."""
    out = {}
    for s in specs:
        out.update(s)
    return out
