"""Tiles read from sprite sheets instead of painted in code.

A game that ships its own art (a CC0 pack, say) points painters at
pixel rects on its sheets; everything else about the kit stays the
same: tile names, flags, legends, autotiling decisions. Sheet painters
have the same shapes as the code painters, so they drop into a Look:

    from pkmn.kit import looks, sheets
    S = sheets.Sheets("games/mine/art")          # folder of PNGs
    floor = "TilesetFloor.png"
    look = looks.basic(
        grounds=dict(looks.GROUNDS, grass=S.fill(floor, 0, 12)),
        tiles=dict(looks.TILES, crate=(S.prop("TilesetElement.png", 0, 0),
                                       {"blocked": True}, False)),
        edges={("dirt", "grass"): S.blob(floor, 0, 7)},
        trees={"oak": S.tree("TilesetNature.png", 0, 0)},
        building=S.buildings({"house": S.parts("TilesetHouse.png", 0, 0,
                                                HOUSE_4X3)}, fallback=looks.building))

Positions are (col, row) in 16px cells. What each kind of painter is:

    fill(sheet, c, r)          ground: painter(s)
    prop(sheet, c, r)          tile on the map's ground: painter(s, g, phase)
    animated(base, strip, n)   water: painter(s, phase), base + strip frame
    blob(sheet, c, r)          autotile: painter(s, mask8, phase), one cell
                               of a 47-tile blob block (BLOB_47 layout)
    tree(sheet, c, r)          a 2x2 big tree for Look.trees
    parts(sheet, c, r, table)  building pieces by kit part name
    grid(sheet, c, r, w, h)    building pieces by cell, r{row}c{col}

Blob masks (`mask8`) set one bit per neighbour that is the same terrain,
in the order TL, T, TR, L, R, BL, B, BR (bit 0 first); a corner only
counts when both sides next to it do. `from_kit_mask` converts the
region's edge masks (bits for *different* neighbours) to this form.
"""
from __future__ import annotations

import os

import pygame

from . import art

T = 16

# mask8 bits
TL, TOP, TR, LEFT, RIGHT, BL, BOT, BR = (1 << i for i in range(8))

# The common 47-tile blob layout (11 columns x 5 rows; RPG Maker / Godot
# "3x3 minimal" order, as the Ninja Adventure floor and water sheets use
# it): mask8 -> (column, row) inside the block.
BLOB_47 = {
    208: (0, 0), 248: (1, 0), 104: (2, 0), 64: (3, 0), 80: (4, 0),
    120: (5, 0), 216: (6, 0), 72: (7, 0), 88: (8, 0), 219: (9, 0),
    214: (0, 1), 255: (1, 1), 107: (2, 1), 66: (3, 1), 86: (4, 1),
    127: (5, 1), 223: (6, 1), 75: (7, 1), 95: (8, 1), 126: (9, 1),
    22: (0, 2), 31: (1, 2), 11: (2, 2), 2: (3, 2), 210: (4, 2),
    251: (5, 2), 254: (6, 2), 106: (7, 2), 250: (8, 2), 218: (9, 2),
    122: (10, 2),
    16: (0, 3), 24: (1, 3), 8: (2, 3), 0: (3, 3), 18: (4, 3), 27: (5, 3),
    30: (6, 3), 10: (7, 3), 26: (8, 3), 94: (9, 3), 91: (10, 3),
    82: (4, 4), 123: (5, 4), 222: (6, 4), 74: (7, 4), 90: (8, 4),
}


def canonical(mask8: int) -> int:
    """Drop corner bits whose two sides are not both set."""
    for c, a, b in ((TL, TOP, LEFT), (TR, TOP, RIGHT),
                    (BL, BOT, LEFT), (BR, BOT, RIGHT)):
        if mask8 & c and not (mask8 & a and mask8 & b):
            mask8 &= ~c
    return mask8


def from_kit_mask(m: int) -> int:
    """Region edge mask (art.N/E/S_/W sides and NE/SE/SW/NW corners set
    where the neighbour is *different*) -> mask8 (bits where it is the
    same). The region only sets a corner when both its sides are the
    same, so the conversion is exact."""
    same = 0
    if not m & art.N:
        same |= TOP
    if not m & art.E:
        same |= RIGHT
    if not m & art.S_:
        same |= BOT
    if not m & art.W:
        same |= LEFT
    for bit, corner, a, b in ((TL, art.NW, TOP, LEFT), (TR, art.NE, TOP, RIGHT),
                              (BL, art.SW, BOT, LEFT), (BR, art.SE, BOT, RIGHT)):
        if same & a and same & b and not m & corner:
            same |= bit
    return same


class Sheets:
    """Sheets in one folder, loaded once each. Paths are relative to
    `root` (absolute paths work too)."""

    def __init__(self, root: str):
        self.root = root
        self._img: dict = {}

    # ── pixels ───────────────────────────────────────────────────────
    def image(self, sheet: str) -> pygame.Surface:
        if sheet not in self._img:
            path = sheet if os.path.isabs(sheet) else os.path.join(self.root, sheet)
            img = pygame.image.load(path)
            # keep per-pixel alpha without needing a display
            out = pygame.Surface(img.get_size(), pygame.SRCALPHA)
            out.blit(img, (0, 0))
            self._img[sheet] = out
        return self._img[sheet]

    def recolor(self, sheet, name, mapping: dict) -> str:
        """Register `name` as a copy of `sheet` with exact colours swapped
        ({(r, g, b): (r, g, b)}), e.g. a dirt road block turned to gravel
        so it keeps the sheet's autotile edges. Returns `name`."""
        src = self.image(sheet)
        out = src.copy()
        w, h = out.get_size()
        for y in range(h):
            for x in range(w):
                c = out.get_at((x, y))
                new = mapping.get((c.r, c.g, c.b))
                if new is not None:
                    out.set_at((x, y), (*new, c.a))
        self._img[name] = out
        return name

    def add(self, name, surface: pygame.Surface) -> str:
        """Register a surface built in code as sheet `name` (e.g. a block
        with missing pieces drawn in). Returns `name`."""
        self._img[name] = surface
        return name

    def cell(self, sheet, col, row, w=1, h=1) -> pygame.Surface:
        """A copy of the w x h cell block at (col, row)."""
        return self.image(sheet).subsurface((col * T, row * T, w * T, h * T)).copy()

    def strip(self, sheet, n, row=0, col=0):
        """n frames laid out left to right."""
        return [self.cell(sheet, col + i, row) for i in range(n)]

    # ── painters ─────────────────────────────────────────────────────
    def fill(self, sheet, col, row):
        """Ground painter: the cell, opaque."""
        img = self.cell(sheet, col, row)
        return lambda s: s.blit(img, (0, 0))

    def prop(self, sheet, col, row, dx=0, dy=0):
        """Look.tiles painter: the map's ground, then the cell over it."""
        img = self.cell(sheet, col, row)

        def paint(s, ground, phase=0):
            ground(s)
            s.blit(img, (dx, dy))
        return paint

    def prop_frames(self, sheet, n, row=0, col=0):
        """Animated Look.tiles painter from a strip (phase picks the frame)."""
        frames = self.strip(sheet, n, row, col)

        def paint(s, ground, phase=0):
            ground(s)
            s.blit(frames[phase % n], (0, 0))
        return paint

    def blob(self, sheet, col, row, layout=BLOB_47, over=None):
        """Autotile painter(s, mask8, phase) for the blob block whose top
        left is (col, row). `over(s, phase)`, if given, is drawn on top
        (e.g. a water shimmer)."""
        cells = {m: self.cell(sheet, col + c, row + r)
                 for m, (c, r) in layout.items()}

        def paint(s, mask8, phase=0):
            m = canonical(mask8)
            s.blit(cells.get(m, cells.get(255)), (0, 0))
            if over is not None:
                over(s, phase)
        return paint

    def quad(self, sheet, col, row, under=None, inner=(3, 1)):
        """Autotile painter(s, mask8, phase) for an RPG Maker style block:
        a 3x3 patch at (col, row) (corners, sides, centre) and a 2x2 of
        inner corners at (col, row) + `inner` (the hole where its four
        cells meet). Each 8x8 quarter of the result is picked from its
        two sides and corner, so 47 shapes come from 13 cells. The patch
        edges are see-through: `under(s)` paints what shows (the outer
        ground)."""
        c = {(dc, dr): self.cell(sheet, col + dc, row + dr)
             for dc in range(3) for dr in range(3)}
        ic, ir = inner
        hole = {"tl": self.cell(sheet, col + ic + 1, row + ir + 1),
                "tr": self.cell(sheet, col + ic, row + ir + 1),
                "bl": self.cell(sheet, col + ic + 1, row + ir),
                "br": self.cell(sheet, col + ic, row + ir)}
        h = T // 2
        # quarter -> (x, y, side_v, side_h, corner, outer cell, v-edge
        # cell, h-edge cell); side_v is the vertical neighbour (T/B)
        quarters = (
            ("tl", 0, 0, TOP, LEFT, TL, (0, 0), (0, 1), (1, 0)),
            ("tr", h, 0, TOP, RIGHT, TR, (2, 0), (2, 1), (1, 0)),
            ("bl", 0, h, BOT, LEFT, BL, (0, 2), (0, 1), (1, 2)),
            ("br", h, h, BOT, RIGHT, BR, (2, 2), (2, 1), (1, 2)),
        )
        cache: dict = {}

        def build(m):
            out = pygame.Surface((T, T), pygame.SRCALPHA)
            for name, x, y, v, hz, corner, outer, vedge, hedge in quarters:
                if m & v and m & hz:
                    src = c[(1, 1)] if m & corner else hole[name]
                elif m & v:              # neighbour above/below: a side edge
                    src = c[vedge]
                elif m & hz:             # neighbour left/right: a top/bottom edge
                    src = c[hedge]
                else:
                    src = c[outer]
                out.blit(src, (x, y), (x, y, h, h))
            return out

        def paint(s, mask8, phase=0):
            m = canonical(mask8)
            if m not in cache:
                cache[m] = build(m)
            if under is not None:
                under(s)
            s.blit(cache[m], (0, 0))
        paint.piece = lambda m: (cache.setdefault(canonical(m), build(canonical(m))))
        return paint

    def quad_tile(self, sheet, col, row, inner=(3, 1)):
        """Look.autotiles painter(s, ground, mask8): a quad() block drawn
        over the map's ground."""
        q = self.quad(sheet, col, row, inner=inner)

        def paint(s, ground, mask8):
            ground(s)
            s.blit(q.piece(mask8), (0, 0))
        return paint

    def tree(self, sheet, col, row, w=2, h=2, small=None, lift=6):
        """A big tree for Look.trees: the w x h block (trimmed to its
        pixels), and optionally a one-tile tree (sheet, col, row) for
        forest cells no big tree covers (by default, the big one halved).
        `lift`: how far a tall tree is raised into the row behind."""
        big = self.cell(sheet, col, row, w, h)
        r = big.get_bounding_rect()
        big = big.subsurface((0, r.y, big.get_width(), r.h)).copy()
        one = self.cell(*small) if small else None
        return TreeArt(big, one, lift=lift)

    def parts(self, sheet, col, row, table: dict):
        """Building painter(s, part) for the kit's part names (roof_tl,
        roof_t, roof_tr, roof_bl, roof_b, roof_br, wall_l, wall,
        window, door, wall_r, door_l, door_r): `table` maps each to a
        (col, row) offset from (col, row). Missing names fall back:
        door_l/door_r -> door, wall -> window."""
        cells = {k: self.cell(sheet, col + c, row + r) for k, (c, r) in table.items()}
        alias = {"door_l": "door", "door_r": "door", "wall": "window",
                 "window": "wall"}

        def paint(s, part):
            img = cells.get(part)
            if img is None:
                img = cells.get(alias.get(part, ""))
            if img is None:
                raise KeyError(f"no sheet cell for building part {part!r}")
            s.blit(img, (0, 0))
        return paint

    def grid(self, sheet, col, row, w, h):
        """Building painter(s, part) for grid buildings: part r{r}c{c}."""
        def paint(s, part):
            r, c = part[1:].split("c")
            s.blit(self.cell(sheet, col + int(c), row + int(r)), (0, 0))
        return paint

    @staticmethod
    def buildings(styles: dict, fallback=None):
        """Look.building: sheet styles by name, anything else to
        `fallback(s, style, part)` (e.g. looks.building)."""
        def paint(s, style, part):
            if style in styles:
                styles[style](s, part)
            elif fallback is not None:
                fallback(s, style, part)
            else:
                raise KeyError(f"no building style {style!r}")
        return paint


def animated(base, frames):
    """Water painter(s, phase): `base(s)` then frames[phase % n]."""
    def paint(s, phase=0):
        base(s)
        f = frames[phase % len(frames)]
        if f is not None:
            s.blit(f, (0, 0))
    return paint


def halve(img: pygame.Surface) -> pygame.Surface:
    """A half-size copy keeping the outline: each 2x2 block becomes its
    darkest opaque pixel when any is outline-dark, else its top-left."""
    w, h = img.get_width() // 2, img.get_height() // 2
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    for y in range(h):
        for x in range(w):
            px = [img.get_at((2 * x + dx, 2 * y + dy)) for dy in (0, 1) for dx in (0, 1)]
            solid = [p for p in px if p.a > 0]
            if len(solid) < 2:
                continue
            dark = min(solid, key=lambda p: p.r + p.g + p.b)
            out.set_at((x, y), dark if dark.r + dark.g + dark.b < 120 else solid[0])
    return out


class TreeArt:
    """A sheet tree, in the shape pkmn/kit/forest.py draws: sprite(tall)
    is 32x40 (tall: lifted to overlap the row behind) or 32x32, and
    small() is the one-tile version. `shade` darkens the forest floor
    under big trees, as the code-painted styles do."""

    def __init__(self, big: pygame.Surface, one: pygame.Surface | None = None,
                 shade: bool = False, lift: int = 6):
        self.big = big
        self.lift = lift
        # a tree wider than its 2x2 box hangs over the boxes beside it
        # (region.py draws it there too): dx is how far left it starts
        self.dx = min(0, (32 - big.get_width()) // 2)
        self.one = one
        self.shade = shade
        self._spr: dict = {}

    def sprite(self, tall: bool) -> pygame.Surface:
        """32 wide; 40 (tall) or 32 high, or taller when the sheet tree
        is: forest.paint_cell lines the bottom up with the tree's box,
        so up to 16px more reach into the row behind."""
        if tall not in self._spr:
            bw, bh = self.big.get_size()
            lift = self.lift if tall else 0
            H = max(40 if tall else 32, bh + lift)
            W = max(32, bw)
            s = pygame.Surface((W, H), pygame.SRCALPHA)
            s.blit(self.big, ((W - bw) // 2, H - bh - lift))
            self._spr[tall] = s
        return self._spr[tall]

    def small(self) -> pygame.Surface:
        if self.one is None:
            self.one = halve(self.big)
        return self.one
