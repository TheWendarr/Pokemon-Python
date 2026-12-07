"""Map toolkit for the Velmire region: a tileset that collects tiles on
demand, ASCII map layouts with object markers, auto-linked doors, and
the TMX writer.

Layout conventions (outdoor maps):
    uppercase letters and symbols are tiles (see OUTDOOR legend);
    lowercase letters and digits are *markers*: an object (NPC, warp,
    sign, trigger...) stands there, on the tile named in its spec
    (default: the map's ground). '%' cells are building footprints; the
    building is drawn around the door marker inside it.

Interior maps use the ROOM legend instead.
"""
from __future__ import annotations

import json
import os
from xml.sax.saxutils import quoteattr

import pygame

import art
from pkmn.game import elevation as ELEV
import velmire_art as V
import velmire_forest as VF
import velmire_terrain as VT

T = 16
FRAMES, FRAME_MS = 3, 320

# ── tile definitions ─────────────────────────────────────────────────
# name -> (painter(s, ground_painter, phase), flags, animated)
GROUNDS = {
    "grass": VT.grass, "peat": VT.peat, "moss": VT.moss, "salt": VT.salt,
    "sand": VT.sand, "cobble": VT.cobble, "dirt": VT.dirt, "cave": V.cave_floor,
    "wood": V.floor_wood, "tile": V.floor_tile, "stone": V.floor_stone,
    "flagstone": VT.stone_floor,
    "deck": lambda s: V.boardwalk(s, True),
}
WATERS = {"sea": lambda s, p: VT.water(s, p, "sea"),
          "bog": lambda s, p: VT.water(s, p, "bog"),
          "flood": lambda s, p: VT.water(s, p, "flood")}


def ground_painter(gk):
    """Painter for a ground key: a ground name, optionally suffixed
    '^level' (higher terraces are lit a little brighter), or an
    elevation key tuple (rim, notch, shadow) whose ground shows."""
    if isinstance(gk, tuple):
        return lambda s: paint_elev(s, gk)
    base, _, lvl = gk.partition("^")
    f = GROUNDS[base]
    if not lvl or lvl == "0":
        return f

    def p(s):
        f(s)
        VT.tint(s, int(lvl))
    return p


def paint_elev(s, key):
    kind, gname, style = key[0], key[1], key[2]
    g = ground_painter(gname)
    if kind == "rim":
        VT.rim(s, g, style, *key[3:])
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


def _g(f):
    """Painter that ignores ground and phase."""
    return lambda s, g, p: f(s)


def _on(f, *a, **k):
    """Painter drawn on the map's ground."""
    return lambda s, g, p: f(s, g, *a, **k)


def _anim(f, *a):
    return lambda s, g, p: f(s, p, *a)


TILES = {
    # walkable decoration
    "flowers": (_on(VT.flowers), {}, False),
    "flowers_w": (_on(VT.flowers, petal=(236, 236, 246)), {}, False),
    "flowers_y": (_on(VT.flowers, petal=(240, 200, 90), seed=35), {}, False),
    "spores": (_on(VT.glow_specks), {}, False),
    "small_caps": (_g(V.small_caps), {}, False),
    "board_v": (_g(V.boardwalk), {}, False),
    "board_h": (_g(lambda s: V.boardwalk(s, True)), {}, False),
    "rails": (_on(V.rails), {}, False),
    "nets": (_on(V.nets), {}, False),
    "dark": (_g(lambda s: s.fill((20, 16, 22))), {}, False),
    # tall grass (wild encounters)
    "sedge": (_g(VT.sedge), {"grass": True}, False),
    "glowgrass": (_g(VT.glowgrass), {"grass": True}, False),
    "saltgrass": (_g(VT.saltgrass), {"grass": True}, False),
    "beachgrass": (_g(VT.beachgrass), {"grass": True}, False),
    "tall": (_g(VT.tall), {"grass": True}, False),
    # water
    "lily": (_anim(V.lily), {"surf": True}, True),
    "waterfall": (_anim(V.waterfall), {"surf": True, "waterfall": True}, True),
    "sea_rock": (_anim(V.sea_rock), {"blocked": True}, True),
    "punt": (_anim(V.punt), {"blocked": True}, True),
    "chimney": (_anim(V.chimney), {"blocked": True}, True),
    "sunk_l": (_anim(lambda s, p: V.sunken_roof(s, "l", p)), {"blocked": True}, True),
    "sunk_m": (_anim(lambda s, p: V.sunken_roof(s, "", p)), {"blocked": True}, True),
    "sunk_r": (_anim(lambda s, p: V.sunken_roof(s, "r", p)), {"blocked": True}, True),
    # solid
    "conifer": (_on(VT.conifer), {"blocked": True}, False),
    "broadleaf": (_on(VT.broadleaf), {"blocked": True}, False),
    "darkpine": (_on(VT.conifer, ramp=[(10, 24, 30), (18, 40, 44), (28, 62, 58),
                                        (46, 90, 74), (78, 122, 96)], seed=29),
                 {"blocked": True}, False),
    "glowcap": (lambda s, g, p: V.glowcap(s, p, g), {"blocked": True}, True),
    "headbutt": (_on(V.headbutt_tree), {"blocked": True, "headbutt_tree": True}, False),
    "cattail": (_g(V.cattail), {"blocked": True}, False),
    "stump": (_on(V.stump), {"blocked": True}, False),
    "boulder": (_on(VT.boulder), {"blocked": True}, False),
    "boulder_salt": (_on(VT.boulder, "salt"), {"blocked": True}, False),
    "crag": (_g(VT.crag), {"blocked": True}, False),
    "crag_salt": (_g(lambda s: VT.crag(s, "salt")), {"blocked": True}, False),
    "crag_moss": (_g(lambda s: VT.crag(s, "mossrock")), {"blocked": True}, False),
    "crag_earth": (_g(lambda s: VT.crag(s, "earth")), {"blocked": True}, False),
    "salt_pile": (_g(V.salt_pile), {"blocked": True}, False),
    "cliff": (_g(VT.crag), {"blocked": True}, False),
    "cliff_salt": (_g(lambda s: VT.crag(s, "salt")), {"blocked": True}, False),
    "cliff_top": (_on(V.cliff_top), {"blocked": True}, False),
    "cave_wall": (_g(V.cave_wall), {"blocked": True}, False),
    "cave_mouth": (_g(V.cave_entrance), {}, False),
    "mine_beam": (_g(V.mine_beam), {"blocked": True}, False),
    "minecart": (_g(V.minecart), {"blocked": True}, False),
    "ladder": (_g(V.ladder), {}, False),
    "sign": (_on(V.sign), {"blocked": True}, False),
    "lamp": (lambda s, g, p: V.lamp_post(s, g, p), {"blocked": True}, True),
    "fence": (_on(V.fence), {"blocked": True}, False),
    "pen": (_on(V.pen_fence), {"blocked": True}, False),
    "barricade": (_on(V.barricade), {"blocked": True}, False),
    "crate": (_on(V.crate), {"blocked": True}, False),
    "barrel": (_on(V.barrel), {"blocked": True}, False),
    # one-way ledges
    "ledge_down": (_on(VT.ledge, "down"), {"ledge_down": True}, False),
    "ledge_left": (_on(VT.ledge, "left"), {"ledge_left": True}, False),
    "ledge_right": (_on(VT.ledge, "right"), {"ledge_right": True}, False),
    # field-move obstacles: drawn on an upper layer over the ground
    "bramble": (_on(V.bramble), {"blocked": True, "cuttable": True}, False),
    "rubble": (_on(V.rubble), {"blocked": True, "rock_smash": True}, False),
    # interiors
    "wall": (_g(V.int_wall), {"blocked": True}, False),
    "wall_win": (_g(V.int_wall_window), {"blocked": True}, False),
    "wall_clinic": (_g(lambda s: V.int_wall(s, (236, 228, 228), (176, 90, 90))), {"blocked": True}, False),
    "wall_stone": (_g(lambda s: V.int_wall(s, (150, 146, 150), (96, 90, 96))), {"blocked": True}, False),
    "wall_mine": (_g(V.cave_wall), {"blocked": True}, False),
    "stained": (_g(V.stained_glass), {"blocked": True}, False),
    "void": (_g(V.void), {"blocked": True}, False),
    "wall_cap": (_g(V.wall_cap), {"blocked": True}, False),
    "counter": (_on(V.counter), {"blocked": True, "counter": True}, False),
    "bed_t": (lambda s, g, p: V.bed(s, "top", g), {"blocked": True}, False),
    "bed_b": (lambda s, g, p: V.bed(s, "bottom", g), {"blocked": True}, False),
    "table": (_on(V.table), {"blocked": True}, False),
    "chair": (_on(V.chair), {}, False),
    "books": (_g(V.shelf), {"blocked": True}, False),
    "jars": (_g(lambda s: V.shelf(s, False)), {"blocked": True}, False),
    "plant": (_on(V.plant), {"blocked": True}, False),
    "rug": (_on(V.rug), {}, False),
    "rug_blue": (_on(V.rug, color=(60, 80, 140)), {}, False),
    "mat": (_on(V.mat), {}, False),
    "pc": (_g(V.pc_terminal), {"blocked": True}, False),
    "healer": (_g(V.heal_machine), {"blocked": True}, False),
    "fireplace": (_g(V.fireplace), {"blocked": True}, False),
    "pew": (_g(V.pew), {"blocked": True}, False),
    "altar": (_g(V.altar), {"blocked": True}, False),
    "stairs_up": (lambda s, g, p: V.stairs(s, True), {}, False),
    "stairs_down": (lambda s, g, p: V.stairs(s, False), {}, False),
    "bell_tl": (_g(lambda s: V.bell_great(s, "tl")), {"blocked": True}, False),
    "bell_tr": (_g(lambda s: V.bell_great(s, "tr")), {"blocked": True}, False),
    "bell_bl": (_g(lambda s: V.bell_great(s, "bl")), {"blocked": True}, False),
    "bell_br": (_g(lambda s: V.bell_great(s, "br")), {"blocked": True}, False),
}
UPPER = {"bramble", "rubble"}           # live on the upper layer
WATERY = {"@water", "lily", "waterfall", "sea_rock", "punt", "chimney",
          "sunk_l", "sunk_m", "sunk_r", "board_v", "board_h"}

# which big-tree style grows where a map's one-tile tree would
FOREST_OF = {"conifer": "pine", "broadleaf": "oak", "darkpine": "darkpine"}

# map-relative roles a legend char can name
ROLES = {".": "@ground", ":": "@path", "~": "@water", ",": "@tall",
         "T": "@tree"}

OUTDOOR = {
    "=": "board_v", "-": "board_h", "O": "lily", "W": "waterfall",
    "Q": "sea_rock", "Y": "headbutt", "G": "glowcap", "*": "@deco",
    "B": "bramble", "R": "rubble", "K": "boulder", "^": "@cliff",
    "_": "cliff_top", "V": "ledge_down", "<": "ledge_left",
    ">": "ledge_right", "#": "cave_wall", "|": "fence", "F": "pen",
    "X": "barricade", "L": "lamp", "C": "crate", "U": "barrel",
    "J": "nets", "P": "punt", "S": "salt_pile", "I": "cattail",
    "H": "rails", "M": "minecart", "Z": "mine_beam", "E": "stump",
    "&": "chimney", "(": "sunk_l", "+": "sunk_m", ")": "sunk_r",
    "N": "sign", "A": "small_caps", "D": "cave_mouth", "!": "dark",
    "%": "@bldg", "/": "@stairs", "[": "@woodstairs", "$": "@crag",
    "?": "flowers_y", "'": "spores", "@": "darkpine",
}
ROOM = {
    "#": "@wall", "Y": "wall_win", "K": "books", "J": "jars", "C": "counter",
    "B": "bed_t", "E": "bed_b", "T": "table", "H": "chair", "P": "plant",
    "R": "rug", "Q": "pc", "+": "healer", "F": "fireplace", "=": "pew",
    "A": "altar", "S": "stained", "U": "stairs_up", "D": "stairs_down",
    " ": "void", "~": "@water", "G": "@bell", "!": "crate", "?": "barrel",
    "Z": "mine_beam", "M": "minecart", "L": "ladder", "O": "rug_blue",
    "X": "rubble", "^": "@wall",
}
for _c in ROLES:
    OUTDOOR.setdefault(_c, ROLES[_c])
    ROOM.setdefault(_c, ROLES[_c])
ROOM.pop("T", None)
ROOM["T"] = "table"
ROOM["R"] = "rug"


def is_marker(ch: str) -> bool:
    return ch.isdigit() or (ch.isalpha() and ch.islower())


# ── tileset ──────────────────────────────────────────────────────────

class Tileset:
    COLS = 16

    def __init__(self):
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
        kind = key[0]
        if kind == "ground":
            ground_painter(key[1])(s)
        elif kind == "elev":
            paint_elev(s, key[1:])
        elif kind == "water":
            WATERS[key[1]](s, key[-1])
        elif kind == "tile":
            _, name, ground = key[:3]
            phase = key[3] if len(key) > 3 else 0
            paint = TILES[name][0]
            paint(s, ground_painter(ground), phase)
        elif kind == "edge":
            _, inner_kind, inner, outer, mask = key[:5]
            phase = key[5] if len(key) > 5 else 0
            a = pygame.Surface((T, T))
            if inner_kind == "water":
                WATERS[inner](a, phase)
            else:
                ground_painter(inner)(a)
            b = pygame.Surface((T, T))
            ground_painter(outer)(b)
            if inner_kind == "water":
                art.blend_edges(s, a, b, mask, depth=(2, 4),
                                foam=(222, 238, 250) if inner == "sea" else None)
            else:
                art.blend_edges(s, a, b, mask, depth=(1, 3),
                                rim=art.shade(a.get_at((8, 8))[:3], -0.22))
        elif kind == "canopy":
            VF.canopy(s, key[1])
        elif kind == "forest":
            _, style, ground, single, own, others = key
            gp = ground_painter(ground)
            if own is None:
                # no big tree here: a one-tile tree of the same kind,
                # with a soft shadow under it
                gp(s)
                shd = pygame.Surface((T, 5), pygame.SRCALPHA)
                pygame.draw.ellipse(shd, (0, 0, 0, 60), (1, 0, 14, 5))
                s.blit(shd, (0, 11))
                s.blit(VF.small(style), (0, 0))
                gp = lambda surf: surf.blit(s, (0, 0))       # noqa: E731
            VF.paint_cell(s, gp, style, own, others)
        elif kind == "bldg":
            _, style, part, ground = key
            ground_painter(ground)(s)
            top = pygame.Surface((T, T), pygame.SRCALPHA)
            if style == "lighthouse":
                V.lighthouse(top, part)
            elif style == "steeple":
                V.steeple(top, part)
            else:
                V.building(top, style, part)
            s.blit(top, (0, 0))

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
    objects and its properties. `build` turns it into tile ids."""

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
        # big 2x2 trees for 'T' (see velmire_forest); None: one-tile trees
        self.forest = forest if forest is not None else FOREST_OF.get(tree)
        self.heights = None
        if heights:
            if len(heights) != self.h or any(len(r) != w for r in heights):
                raise ValueError(f"{name}: heights grid is not {w}x{self.h}")
            self.heights = [list(r) for r in heights]
        self.props = dict(props or {})
        self.markers = markers or {}
        self.extra = objects or []          # (kind, x, y, props)
        self.legend = ROOM if room else OUTDOOR
        self.pos: dict = {}                 # marker -> [(x, y)]
        for y, row in enumerate(self.rows):
            for x, ch in enumerate(row):
                if is_marker(ch):
                    self.pos.setdefault(ch, []).append((x, y))
        self.markers = {k: v for k, v in self.markers.items()}
        missing = set(self.pos) - set(self.markers)
        if missing:
            raise ValueError(f"{name}: markers without specs: {sorted(missing)}")
        self.buildings: dict = {}           # (x, y) -> (style, part)
        self.doors: set = set()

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

    def kind(self, x, y) -> str:
        """Terrain class used for autotiling: 'water', 'path' or 'other'."""
        if not (0 <= x < self.w and 0 <= y < self.h):
            return None
        if (x, y) in self.buildings:
            return "other"
        c = self.cell(x, y)
        if c == "@water":
            return "water"
        if c in ("lily", "waterfall", "sea_rock", "punt", "chimney",
                 "sunk_l", "sunk_m", "sunk_r"):
            return "water"
        if c in ("@stairs", "@woodstairs"):
            return "path"
        if c in ("@path", "board_v", "board_h", "mat"):
            ev = self.elev(x, y)
            if ev and ev[0] in ("face", "rim"):
                return "other"
            return "path"
        return "other"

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
        if self.cell(x, y) in WATERY:           # water just lies at its level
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
        if n or w or e:
            return ("rim", n, w, e)
        for corner, dx, dy in (("nw", -1, -1), ("ne", 1, -1),
                               ("sw", -1, 1), ("se", 1, 1)):
            if lower(dx, dy):
                return ("notch", corner)
        if self.L(x, y - 1) > h0:
            return ("shadow",)
        return None

    def mask(self, x, y, kind) -> int:
        def out(xx, yy):
            k = self.kind(xx, yy)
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
                        if style == "lighthouse":
                            part = f"r{y - y0}c{x - x0}"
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
        for (x, y), part in specs.get("_steeples", {}).items():
            self.buildings[(x, y)] = ("steeple", part)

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

    @staticmethod
    def _anchor(x, y):
        """Top-left cell of the 2x2 box holding (x, y): boxes in
        alternate rows are shifted one tile."""
        ay = y - (y % 2)
        shift = (ay // 2) % 2
        return x - ((x - shift) % 2), ay

    def _tree_at(self, ax, ay):
        """(present?, tall?) for the box anchored at (ax, ay); the crown
        only reaches into the row behind when that row is forest too and
        on the same level."""
        lv = self.L(ax, ay)
        cells = ((ax, ay), (ax + 1, ay), (ax, ay + 1), (ax + 1, ay + 1))
        if not all(self._woody(*c) for c in cells):
            return False, False
        if any(self.L(*c) != lv for c in cells):
            return False, False
        behind = ((ax, ay - 1), (ax + 1, ay - 1))
        tall = all(self._woody(*c) and self.L(*c) == lv for c in behind)
        return True, tall

    def forest_key(self, x, y, g):
        ax, ay = self._anchor(x, y)
        present, tall = self._tree_at(ax, ay)
        own = None
        if present:
            own = ((ax - x) * T, (ay - y) * T - (8 if tall else 0), tall)
        others = []
        if y % 2 == 1:                       # the crown of the tree in front
            bx, by = self._anchor(x, y + 1)
            p2, t2 = self._tree_at(bx, by)
            if p2 and t2:
                others.append(((bx - x) * T, (by - y) * T - 8, True))
        return ("forest", self.forest, g, self.tree, own, tuple(others))

    def resolve(self, ts: Tileset, x, y):
        """(ground_id, upper_id or None) for one cell."""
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
        if c in ("@stairs", "@woodstairs"):
            kind = "face"
            if ev and ev[0] == "face":
                kind = ev[1]
            elif ev and ev[0] == "rim":
                kind = "back" if ev[1] else "side"
            is_st = lambda xx: (0 <= xx < self.w and self.rows[y][xx] in "/[")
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
            if c in ("@path", "board_v", "board_h", "@water"):
                raise ValueError(f"{self.name}: {c} on a terrace rim at {x},{y}"
                                 " (use stairs)")
            g = ("rim", g, style, *ev[1:])
            edge_flags = {"blocked": True}
        elif ev and ev[0] == "notch":
            g = ("notch", g, style, ev[1])
        elif ev and ev[0] == "shadow" and c in ("@ground", "@tall"):
            g = ("shadow", g, style)
        if c == "@ground":
            return ts.get(("ground", g), edge_flags or None), None
        if c == "@path":
            gplain = g if isinstance(g, str) else g[1]
            if self.path != self.ground and not self.room:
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
            below = self.rows[y + 1][x] if y + 1 < self.h else "#"
            face = below not in ("#", " ", "^") and self.legend.get(below) != "@wall"
            c = self.wall if face or self.wall == "wall_mine" else "wall_cap"
        elif c == "@bell":
            left = self.rows[y][x - 1] == "G" if x else False
            up = self.rows[y - 1][x] == "G" if y else False
            c = "bell_" + ("b" if up else "t") + ("r" if left else "l")
        elif c == "@bldg":
            raise ValueError(f"{self.name}: building cell {x},{y} has no door")
        if c in GROUNDS:
            return ts.get(("ground", c)), None
        paint, flags, animated = TILES[c]
        if edge_flags:
            flags = dict(flags, **edge_flags)
        tid = ts.get(("tile", c, g), flags, animated)
        if c in UPPER:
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
        ps = "".join(f'<property name="{k}" {_attr(v)}/>' for k, v in p.items())
        objs.append(f'  <object id="{i}" name="{kind}" x="{x * T}" y="{y * T}"'
                    f' width="{T}" height="{T}"><properties>{ps}</properties>'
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

OBJ_KEYS = ("npc", "trainer", "sign", "trigger", "spawn")


class Region:
    def __init__(self, out):
        self.out = out
        self.maps: dict[str, Map] = {}
        self.ts = Tileset()

    def add(self, m: Map) -> Map:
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
                if m.cell(x, y) in ("@path", "board_v", "board_h"):
                    return x, y
        return 1, 1

    def build(self, tileset_name="velmire"):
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
