"""Velmire's outdoor map layouts, drawn with a tiny canvas API instead
of hand-counted ASCII so shapes can be irregular without misaligned rows.

Each map function returns (rows, heights) for velmire_maps.Map:
`rows` use the OUTDOOR legend (velmire_maps.py), `heights` the terrace
levels (velmire_maps.Map.level: digits natural rock, a-t masonry).

The shapes are deliberately organic: woods bulge and thin, terraces step
back along crooked cliff lines, paths bend around trees and ponds.
"""
from __future__ import annotations

import math


def _hash(a, b, s=0):
    h = (a * 374761393 + b * 668265263 + s * 2246822519) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFFFFFF) / 4294967296


class Canvas:
    def __init__(self, w, h, fill="."):
        self.w, self.h = w, h
        self.g = [[fill] * w for _ in range(h)]

    # ── primitives ──
    def set(self, x, y, ch):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.g[y][x] = ch

    def put(self, x, y, s):
        """Write string `s` from (x, y) rightwards; ' ' leaves a cell."""
        for i, ch in enumerate(s):
            if ch != " ":
                self.set(x + i, y, ch)

    def block(self, x, y, lines):
        for j, s in enumerate(lines):
            self.put(x, y + j, s)

    def rect(self, x0, y0, x1, y1, ch):
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.set(x, y, ch)

    def edges(self, spans, ch="T", top=0):
        """Fill each row's left `l` and right `r` cells: spans is a list
        of (l, r) from row `top` down."""
        for j, (l, r) in enumerate(spans):
            y = top + j
            for x in range(l):
                self.set(x, y, ch)
            for x in range(self.w - r, self.w):
                self.set(x, y, ch)

    def path(self, pts, ch=":", width=2):
        """Orthogonal polyline through `pts`, `width` cells thick (the
        extra cells go right of vertical runs, below horizontal ones)."""
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 == x1:
                for y in range(min(y0, y1), max(y0, y1) + 1):
                    for k in range(width):
                        self.set(x0 + k, y, ch)
            elif y0 == y1:
                for x in range(min(x0, x1), max(x0, x1) + 1):
                    for k in range(width):
                        self.set(x, y0 + k, ch)
            else:
                raise ValueError(f"diagonal path {(x0, y0)}->{(x1, y1)}")

    def house(self, x, y, w=5, h=3, door=None, mk="m"):
        """A building footprint with its door marker (default: bottom
        middle)."""
        self.rect(x, y, x + w - 1, y + h - 1, "%")
        dx = door if door is not None else w // 2
        self.set(x + dx, y + h - 1, mk)

    def blob(self, cx, cy, rx, ry, ch, seed=1, wobble=0.22, only=None):
        """A noisy ellipse (islands, clearings, ponds, meadows). `only`
        restricts it to cells currently holding one of those chars."""
        for y in range(int(cy - ry) - 2, int(cy + ry) + 3):
            for x in range(int(cx - rx) - 2, int(cx + rx) + 3):
                dx, dy = (x - cx) / rx, (y - cy) / ry
                a = math.atan2(dy, dx)
                k = 1 + wobble * (math.sin(3 * a + seed) * 0.6
                                  + math.sin(5 * a + 2 * seed) * 0.4)
                if dx * dx + dy * dy <= k * k:
                    if 0 <= x < self.w and 0 <= y < self.h and (
                            only is None or self.g[y][x] in only):
                        self.set(x, y, ch)

    def sprinkle(self, x0, y0, x1, y1, ch, p, seed=1, only="."):
        """Scatter `ch` over a box with probability p (deterministic)."""
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                if 0 <= x < self.w and 0 <= y < self.h and \
                        self.g[y][x] in only and _hash(x, y, seed) < p:
                    self.g[y][x] = ch

    def scatter(self, cells, ch):
        for x, y in cells:
            self.set(x, y, ch)

    def rows(self):
        return ["".join(r) for r in self.g]


class Heights(Canvas):
    def band(self, y0, y1, level, x0=0, x1=None):
        x1 = self.w - 1 if x1 is None else x1
        self.rect(x0, y0, x1, y1, str(level))

    def step(self, level, bounds, x0=0, until=None):
        """A crooked terrace edge: column x0+i drops to `level` from row
        bounds[i] down (to `until`, exclusive). bounds may be given as
        runs [(count, row), ...]."""
        if bounds and isinstance(bounds[0], tuple):
            bounds = [r for n, r in bounds for _ in range(n)]
        for i, b in enumerate(bounds):
            for y in range(b, self.h if until is None else until):
                self.set(x0 + i, y, str(level))

    def cols(self, y, spec):
        """Set row y from a spec like [(0, 8, '4'), (9, 31, '3')]."""
        for x0, x1, ch in spec:
            self.rect(x0, y, x1, y, ch)


# ── 1. Ferrow's Landing ──────────────────────────────────────────────

def ferrows_landing():
    """A harbour town climbing from the quay on three crooked terraces,
    the Causeway gate at the top; woods crowd both headlands. Each step
    is a two-row cliff (levels 6, 4, 2), the quay a low stone wall."""
    W, H = 32, 30
    c, h = Canvas(W, H), Heights(W, H, "6")
    # terraces: upper town (6), middle (4), lower (2), quay (b=1), sea
    h.step(4, [(9, 12), (2, 11), (11, 10), (4, 11), (3, 12), (3, 11)])
    h.step(2, [(3, 17), (10, 18), (2, 19), (2, 18), (7, 18), (8, 19)])
    h.band(23, 25, "b")
    h.band(26, 29, 0)
    # woods: thick on the headlands, thinning toward the harbour
    c.edges([(14, 14), (14, 14), (9, 9), (6, 6), (4, 2), (4, 2), (2, 2),
             (2, 4), (2, 4), (4, 4), (4, 2), (4, 2), (2, 4), (2, 4),
             (2, 2), (2, 2), (2, 2), (4, 2), (2, 2), (2, 2), (2, 2),
             (3, 2), (2, 2)])
    for y in (0, 1):
        c.put(14, y, "X")
        c.put(17, y, "X")
    # roads
    c.path([(15, 0), (15, 7)])                       # gate to the square
    c.path([(8, 7), (27, 7)], width=1)               # the square's street
    c.block(15, 8, ["//", "//"])                     # down to the middle
    c.path([(15, 10), (15, 15)])
    c.path([(5, 15), (24, 15)], width=1)             # middle street
    c.block(15, 16, ["//", "//"])                    # down to the lower town
    c.block(27, 17, ["[", "["])                      # wooden steps, east
    c.path([(27, 19), (27, 20)], width=1)
    c.path([(5, 21), (27, 21)], width=1)             # lower street
    c.path([(15, 18), (15, 20)])
    c.put(15, 22, "//")                              # down to the quay
    c.path([(3, 23), (28, 23)], width=1)             # quay
    c.put(15, 25, "[[")
    # buildings
    c.house(7, 4, mk="b")                            # Bureau post
    c.house(25, 4, mk="c")                           # house
    c.house(3, 12, mk="d")                           # clinic
    c.house(22, 12, mk="e")                          # market
    c.house(3, 18, mk="f")                           # marsh house
    c.house(9, 18, w=4, door=2, mk="g")              # cottage
    c.house(20, 18, w=4, door=2, mk="h")             # eel shack
    # gate, square and people
    c.put(15, 2, "11")
    c.set(14, 3, "k")
    c.set(12, 3, "n")
    c.set(15, 5, "z")
    c.set(11, 11, "p")
    c.set(12, 6, "w")
    c.set(18, 19, "q")
    c.set(20, 23, "s")
    c.set(6, 23, "t")
    c.set(14, 23, "y")
    c.set(13, 24, "v")
    # pier and harbour
    c.rect(0, 26, W - 1, H - 1, "~")
    c.path([(15, 26), (15, 28)], ch="=")
    c.set(16, 26, "i")
    c.set(17, 27, "P")
    c.scatter([(3, 27), (27, 26), (24, 28), (8, 29)], "Q")
    c.scatter([(2, 24), (25, 24), (26, 24)], "J")
    c.scatter([(8, 24), (22, 24)], "C")
    c.scatter([(9, 24), (29, 23)], "U")
    # lamps, flowers, trees in the open
    c.scatter([(12, 2), (19, 2), (5, 6), (24, 6), (2, 14), (18, 13)], "L")
    c.scatter([(8, 20), (25, 20), (28, 24)], "L")
    c.scatter([(4, 8), (20, 5), (21, 5), (6, 3), (22, 3), (5, 9),
               (19, 12), (20, 12), (8, 13), (17, 20), (16, 13)], "?")
    c.scatter([(3, 5), (20, 3), (13, 11), (28, 12), (7, 9), (25, 19)], "*")
    c.scatter([(9, 2), (22, 2), (10, 13), (11, 13), (29, 14), (12, 11)],
              "T")
    return c.rows(), h.rows()


# ── 2. Peatwater Causeway ────────────────────────────────────────────

def causeway():
    """A drowned bog between the Landing's ridge (south) and the bank
    under Mossgrave (north). Peat islands of sedge and cattail are tied
    together by crooked boardwalks; the only dry way north."""
    W, H = 28, 40
    c, h = Canvas(W, H, "~"), Heights(W, H, "0")
    h.band(0, 6, 2)                                  # north bank
    h.band(33, H - 1, 2)                             # the Landing's ridge
    c.rect(0, 0, W - 1, 6, ".")
    c.rect(0, 33, W - 1, H - 1, ".")
    # islands
    c.blob(6, 11, 4.5, 3, ".", seed=1)
    c.blob(21, 14, 5, 3.2, ".", seed=2)
    c.blob(9, 21, 6.5, 4.2, ".", seed=3)
    c.blob(20, 27, 5, 3, ".", seed=4)
    c.blob(4, 29, 3, 2.4, ".", seed=5)
    c.blob(24, 21, 2.2, 1.6, ".", seed=6)
    # woods on both shores, crowding the banks
    c.edges([(12, 14), (6, 8), (4, 6), (3, 4), (2, 3), (2, 2), (2, 2)])
    c.edges([(2, 2), (2, 2), (3, 2), (2, 4), (4, 4), (6, 6), (12, 14)],
            top=33)
    c.blob(3, 3, 2, 1.5, "T", seed=7)
    c.blob(23, 4, 3, 1.6, "T", seed=8)
    # tall sedge and cattails on the islands
    for (x, y, rx, ry, sd) in ((5, 11, 2.5, 1.6, 11), (22, 14, 2.6, 1.5, 12),
                               (6, 21, 2.6, 2.2, 13), (13, 22, 1.6, 1.4, 14),
                               (21, 27, 2.4, 1.5, 15), (4, 29, 1.8, 1.2, 16)):
        c.blob(x, y, rx, ry, ",", seed=sd, only=".")
    c.sprinkle(0, 7, W - 1, 32, "I", 0.05, seed=16)
    c.sprinkle(0, 7, W - 1, 32, "O", 0.05, seed=17, only="~")
    c.blob(9, 21, 2.2, 1.4, ",", seed=18)
    # the north bank: Mossgrave's road comes down a stair
    c.path([(12, 0), (12, 4)])
    c.block(12, 5, ["//", "//"])
    c.put(12, 1, "uu")
    c.blob(17, 3, 3, 1.4, ",", seed=19, only=".")
    c.blob(7, 3, 2, 1.2, ",", seed=21, only=".")
    c.blob(21, 3, 1.5, 1.5, "T", seed=22)
    c.scatter([(6, 4), (19, 4), (10, 2)], "I")
    # boardwalks, wandering from island to island
    c.path([(12, 7), (12, 9)], ch="=")
    c.path([(12, 9), (10, 9)], ch="-")
    c.path([(9, 9), (9, 10)], ch="=")
    c.path([(10, 13), (10, 16)], ch="=")
    c.path([(11, 12), (16, 12)], ch="-", width=1)
    c.path([(10, 25), (10, 27)], ch="=")
    c.path([(10, 27), (15, 27)], ch="-", width=1)
    c.path([(14, 21), (21, 21)], ch="-", width=1)
    c.path([(19, 30), (19, 31)], ch="=")
    c.path([(12, 31), (19, 31)], ch="-")
    c.path([(12, 31), (12, 32)], ch="=")
    c.path([(5, 27), (9, 27)], ch="-", width=1)
    # dry paths over the islands
    c.path([(9, 10), (9, 12), (10, 12)], ch=":")
    c.path([(10, 17), (10, 24)], ch=":")
    c.path([(16, 27), (19, 27), (19, 29)], ch=":")
    # the ridge: steps up off the boards, then the road to the Landing
    c.put(12, 33, "//")
    c.path([(12, 34), (12, H - 1)])
    c.blob(6, 36, 2.6, 1.6, ",", seed=20, only=".")
    c.blob(19, 35, 3, 1.4, ",", seed=23, only=".")
    c.blob(4, 37, 2, 1.5, "T", seed=24)
    c.blob(22, 38, 2.5, 1.5, "T", seed=25)
    c.scatter([(9, 35), (16, 37)], "*")
    # people
    c.set(7, 11, "d")
    c.set(23, 15, "c")
    c.set(6, 20, "f")
    c.set(15, 19, "k")
    c.set(15, 20, "*")
    c.set(14, 23, "g")
    c.set(22, 26, "e")
    c.set(17, 31, "h")
    c.set(8, 24, "n")
    return c.rows(), h.rows()


# ── 3. Mossgrave ─────────────────────────────────────────────────────

def mossgrave():
    """A village on three mossy terraces: the chapel crowns the top,
    glowcaps light the stairs, and the green at the bottom opens onto
    the Causeway. The north road is choked with bramble."""
    W, H = 30, 26
    c, h = Canvas(W, H), Heights(W, H, "6")
    h.step(4, [(4, 10), (5, 11), (4, 11), (4, 11), (4, 10), (5, 12), (4, 11)])
    h.step(2, [(3, 17), (6, 18), (4, 19), (4, 18), (6, 18), (4, 17), (3, 18)])
    c.edges([(14, 14), (5, 8), (3, 3), (2, 4), (2, 3), (2, 2), (3, 2),
             (2, 2), (3, 2), (2, 3), (4, 4), (2, 4), (2, 2), (2, 2),
             (3, 2), (2, 3), (2, 2), (2, 4), (4, 4), (2, 2), (2, 2),
             (2, 3), (4, 2), (5, 6), (8, 10), (14, 14)])
    c.blob(25, 2, 3, 2, "T", seed=3)
    c.blob(4, 22, 2.5, 2, "T", seed=4)
    c.blob(25, 22, 2.5, 2.4, "T", seed=5)
    # roads
    c.path([(14, 0), (14, 8)])
    c.put(14, 1, "BB")
    c.path([(6, 7), (13, 7)], width=1)
    c.path([(16, 7), (22, 7)], width=1)
    c.block(14, 9, ["//", "//"])
    c.path([(14, 11), (14, 15)])
    c.path([(5, 15), (21, 15)], width=1)
    c.block(14, 16, ["//", "//"])
    c.path([(14, 18), (14, H - 1)])
    c.blob(14.5, 21, 4, 1.8, ":", seed=6)
    # buildings
    c.house(4, 3, w=6, h=4, door=2, mk="c")          # chapel
    c.house(20, 4, w=4, door=2, mk="b")              # Thorne's house
    c.house(3, 12, mk="d")                           # clinic
    c.house(19, 12, w=5, door=2, mk="e")             # cottage
    # people
    c.set(14, 2, "a")
    c.set(15, 2, "G")
    c.set(17, 4, "r")
    c.set(11, 13, "k")
    c.set(10, 13, "Y")
    c.set(8, 14, "n")
    c.set(7, 20, "s")
    c.set(6, 20, "G")
    c.set(21, 20, "v")
    # glowcaps, small caps, spores and lamps
    c.scatter([(12, 3), (17, 6), (25, 7), (3, 7), (13, 12), (16, 13),
               (17, 12), (2, 14), (9, 20), (19, 22), (23, 19), (11, 24)], "G")
    c.scatter([(11, 4), (18, 3), (24, 6), (7, 11), (10, 11), (26, 13),
               (17, 19), (8, 23), (21, 23)], "A")
    c.scatter([(11, 5), (19, 10), (12, 12), (25, 13), (5, 19), (20, 24)], "'")
    c.scatter([(12, 6), (18, 6), (13, 14), (16, 14), (12, 19), (17, 23)],
              "L")
    c.blob(9, 22, 2, 1.2, ",", seed=7, only=".")
    c.blob(25, 13, 1.6, 1.2, "*", seed=8, only=".")
    return c.rows(), h.rows()


# ── 4. Glowcap Wood ──────────────────────────────────────────────────

def glowcap_wood():
    """Dense wood carved into glades. The trail climbs from Mossgrave's
    hollow (3) up a mossy step (4) and a tall ridge of old stone (6)
    where the Bureau stacks its crates; a ledge on the west side drops
    back down, and a bramble hides a spore glade in the east."""
    W, H = 30, 32
    c, h = Canvas(W, H, "T"), Heights(W, H, "6")
    h.step(4, [(6, 13), (7, 14), (5, 15), (6, 14), (6, 13)])
    h.step(3, [(13, 24), (6, 25), (11, 24)])
    # glades
    c.blob(15, 27, 6.5, 3.2, ".", seed=1)
    c.blob(5, 25, 3, 2.2, ".", seed=2)
    c.blob(23, 28, 3, 2, ".", seed=3)
    c.blob(13, 19, 9, 3.4, ".", seed=4)
    c.blob(5, 20, 3.2, 2.6, ".", seed=5)
    c.blob(19, 8, 6.5, 3.6, ".", seed=6)
    c.blob(9, 6, 4, 3, ".", seed=7)
    c.blob(25, 4, 2.6, 2.2, ".", seed=8)
    c.blob(15, 2, 3, 2, ".", seed=9)
    # the trail
    c.path([(15, 25), (15, H - 1)])
    c.path([(9, 24), (9, 25)])
    c.path([(9, 25), (16, 25)])
    c.put(9, 23, "//")
    c.path([(9, 21), (9, 22)])
    c.path([(9, 21), (21, 21)])
    c.path([(20, 14), (20, 22)])
    c.block(20, 12, ["//", "//"])
    c.path([(20, 9), (20, 11)])
    c.path([(15, 9), (21, 9)])
    c.path([(15, 0), (15, 10)])
    # one-way drop back down on the west, bramble to the spore glade
    c.put(3, 23, "VVV")
    c.path([(23, 6), (24, 6)], width=1)
    c.set(22, 6, "B")
    # glowgrass and caps
    for x, y, rx, ry, sd in ((12, 28, 2.6, 1.5, 11), (19, 29, 2.2, 1.4, 12),
                             (5, 26, 2, 1.4, 13), (6, 19, 2.2, 1.8, 14),
                             (14, 17, 3, 1.3, 15), (24, 19, 1.6, 1.4, 16),
                             (18, 6, 2.2, 1.3, 17), (10, 4, 1.8, 1.2, 18)):
        c.blob(x, y, rx, ry, ",", seed=sd, only=".")
    c.scatter([(10, 20), (23, 21), (17, 7), (3, 19), (25, 2), (13, 30),
               (21, 26)], "G")
    c.scatter([(7, 17), (12, 28), (24, 9), (6, 5), (18, 26)], "A")
    c.scatter([(26, 4), (25, 3), (24, 5), (12, 19), (19, 27)], "'")
    c.scatter([(17, 18), (10, 9), (22, 28)], "Y")
    c.scatter([(8, 6), (9, 6), (8, 7)], "C")
    c.scatter([(6, 3), (7, 3), (13, 6)], "@")
    # people
    c.set(9, 7, "f")
    c.set(20, 4, "d")
    c.set(24, 10, "c")
    c.set(16, 17, "b")
    c.set(5, 21, "a")
    c.set(13, 29, "e")
    return c.rows(), h.rows()


# ── 5. Saltreach ─────────────────────────────────────────────────────

def saltreach():
    """Cut into the white cliffs: the Bureau's headquarters glowers from
    the high terrace by the barricaded road north, the salt pans and the
    pens fill the basin, the old mine gapes at the foot of the west
    cliff, and Glowcap's road climbs in from the south."""
    W, H = 34, 28
    c, h = Canvas(W, H), Heights(W, H, "6")
    h.step(4, [(7, 12), (6, 11), (3, 12), (2, 12), (8, 11), (8, 12)])
    h.step(2, [(9, 23), (6, 22), (4, 22), (7, 21), (8, 23)])
    c.edges([(15, 15), (15, 15), (16, 16), (3, 2), (2, 2), (2, 3), (2, 2),
             (3, 2), (2, 2), (2, 2), (3, 3), (2, 2), (2, 2), (2, 2), (3, 2),
             (2, 2), (2, 3), (2, 2), (2, 2), (3, 2), (2, 2), (3, 3), (5, 4),
             (6, 6), (9, 8), (11, 11), (13, 13), (16, 16)], ch="$")
    c.blob(30, 4, 2.5, 1.8, "$", seed=3)
    c.blob(3, 25, 3, 2, "$", seed=4)
    for y in (0, 1):
        c.put(15, y, "X")
        c.put(18, y, "X")
    # roads
    c.path([(16, 0), (16, 9)])
    c.path([(6, 8), (24, 8)], width=1)
    c.path([(24, 7), (24, 8)], width=1)
    c.block(16, 10, ["//", "//"])
    c.path([(16, 12), (16, 19)])
    c.path([(7, 17), (31, 17)], width=1)
    c.path([(11, 15), (11, 17)], width=1)
    c.path([(29, 15), (29, 17)], width=1)
    c.path([(4, 20), (7, 20)], width=1)
    c.path([(7, 17), (7, 20)], width=1)
    c.block(16, 20, ["//", "//"])
    c.path([(16, 22), (16, H - 1)])
    c.blob(16.5, 25, 3.5, 1.4, ":", seed=5)
    # buildings
    c.house(3, 4, w=7, h=4, door=3, mk="b")          # Bureau HQ
    c.house(22, 4, mk="c")                           # Rusk's office
    c.house(9, 12, mk="e")                           # market
    c.house(27, 12, mk="d")                          # clinic
    c.house(3, 17, w=4, door=1, mk="g")              # salt house
    # the pens
    c.rect(19, 12, 24, 15, "F")
    c.rect(20, 13, 23, 14, ".")
    c.set(21, 15, "a")
    c.set(21, 13, "h")
    c.set(23, 13, "y")
    c.set(22, 16, "j")
    # the old mine, behind rubble at the cliff's foot
    c.put(2, 12, "$x$")
    c.put(2, 13, "SRS")
    c.set(5, 14, "n")
    # the barricade and the people of Saltreach
    c.set(16, 2, "o")
    c.set(17, 2, "q")
    c.set(14, 7, "w")
    c.set(11, 6, "m")
    c.set(31, 17, "k")
    c.set(28, 19, "u")
    c.set(19, 24, "z")
    # salt heaps, lamps, crates and the odd hardy flower
    c.scatter([(28, 6), (13, 4), (4, 9), (26, 9), (13, 19), (24, 18),
               (6, 23), (25, 24), (30, 9), (20, 5)], "S")
    c.scatter([(10, 3), (20, 3), (13, 9), (19, 7), (5, 15), (26, 15),
               (14, 18), (20, 18), (14, 24), (20, 23)], "L")
    c.scatter([(8, 19), (9, 19), (10, 19)], "C")
    c.scatter([(25, 13), (12, 2)], "U")
    c.blob(28, 8, 1.8, 0.8, "*", seed=6, only=".")
    c.blob(9, 25, 2, 1.2, "*", seed=7, only=".")
    c.blob(22, 26, 2.2, 1.2, "*", seed=8, only=".")
    return c.rows(), h.rows()


# ── 6. Brinewhite Flats ──────────────────────────────────────────────

def brinewhite_flats():
    """Salt terraces stepping down from Lamplight (north) to Saltreach:
    every crooked kerb is a ledge you can hop down, broken by outcrops;
    the way back up zigzags between three stairs. Brine pools glint on
    the terraces."""
    W, H = 30, 26
    c, h = Canvas(W, H), Heights(W, H, "8")
    drops = (
        (7, [(6, 7), (5, 6), (4, 7), (5, 8), (5, 7), (5, 6)]),
        (6, [(4, 13), (6, 12), (5, 13), (5, 14), (4, 13), (6, 12)]),
        (5, [(5, 19), (5, 18), (5, 19), (5, 20), (5, 19), (5, 18)]),
    )
    c.edges([(13, 15), (3, 3), (2, 2), (2, 3), (2, 2), (3, 2), (2, 2),
             (2, 2), (3, 2), (2, 3), (2, 2), (2, 2), (3, 2), (2, 2), (2, 2),
             (2, 3), (3, 2), (2, 2), (2, 2), (2, 2), (2, 3), (3, 2), (4, 4),
             (6, 7), (9, 10), (13, 15)], ch="$")
    for level, runs in drops:
        h.step(level, runs)
        bounds = [r for n, r in runs for _ in range(n)]
        for x, b in enumerate(bounds):
            if c.g[b - 1][x] == ".":
                c.set(x, b - 1, "V")
    # outcrops break the kerbs
    c.scatter([(5, 6), (6, 5), (19, 7), (25, 5), (9, 11), (17, 13),
               (26, 11), (4, 18), (21, 19), (22, 19)], "$")
    # the way up
    c.path([(13, 19), (13, H - 1)])
    c.put(13, 18, "//")
    c.path([(13, 15), (13, 17)])
    c.path([(13, 15), (21, 15)])
    c.path([(20, 13), (20, 15)])
    c.put(20, 12, "//")
    c.path([(20, 9), (20, 11)])
    c.path([(13, 9), (21, 9)])
    c.path([(13, 7), (13, 9)])
    c.put(13, 6, "//")
    c.path([(13, 0), (13, 5)])
    # brine pools and salt grass
    c.blob(6, 3, 2.6, 1.9, "~", seed=1, wobble=0.08)
    c.blob(24, 9, 2.2, 1.8, "~", seed=2, wobble=0.08)
    c.blob(6.5, 15, 2.4, 1.8, "~", seed=3, wobble=0.08)
    c.blob(24, 22, 2.6, 1.8, "~", seed=4, wobble=0.08)
    for x, y, rx, ry, sd in ((19, 3, 3, 1.4, 11), (4, 9, 2.4, 1.5, 12),
                             (16, 11, 2, 1, 13), (25, 16, 2.4, 1.5, 14),
                             (4, 21, 2.4, 1.6, 15), (18, 22, 2.6, 1.5, 16),
                             (9, 16, 1.6, 1.2, 17)):
        c.blob(x, y, rx, ry, ",", seed=sd, only=".")
    c.scatter([(9, 2), (23, 3), (3, 10), (17, 17), (8, 21), (26, 20),
               (10, 23)], "S")
    # people
    c.set(18, 4, "a")
    c.set(8, 10, "b")
    c.set(24, 14, "c")
    return c.rows(), h.rows()


# ── 8. Lamplight Point ───────────────────────────────────────────────

def lamplight_point():
    """The headland: the lighthouse on a rocky crown, the village on the
    terrace below, meadows running south to the Flats, and a sea cliff
    with a wooden stair down to Bram's jetty. The old mine tunnel opens
    at the foot of the village wall."""
    W, H = 32, 28
    c, h = Canvas(W, H), Heights(W, H, "C")
    h.step("A", [(6, 0), (2, 3), (2, 6), (8, 9), (2, 6), (2, 3), (10, 0)])
    h.step(8, [(2, 15), (8, 16), (5, 17), (7, 16), (10, 16)])
    # the sea, biting into the headland from the east
    coast = [26, 26, 25, 25, 24, 24, 24, 25, 25, 24, 24, 24, 25, 25, 25,
             26, 26, 25, 24, 24, 24, 24, 24, 22, 20, 18, 17, 16]
    for y, x0 in enumerate(coast):
        c.rect(x0, y, W - 1, y, "~")
    # Bram's jetty, down the sea cliff
    h.rect(19, 20, 23, 23, "b")
    c.rect(19, 20, 23, 23, ".")
    c.block(21, 18, ["[", "["])
    c.set(21, 23, "[")
    c.path([(21, 24), (21, 26)], ch="=", width=1)
    c.set(21, 26, "p")
    c.set(22, 26, "P")
    c.set(19, 20, "C")
    c.set(23, 20, "U")
    c.set(19, 22, "k")
    for y in range(H):
        for x in range(W):
            if c.g[y][x] in "~=pP":
                h.set(x, y, "0")
    # woods on the landward side
    c.edges([(6, 0), (5, 0), (4, 0), (3, 0), (2, 0), (2, 0), (3, 0), (2, 0),
             (2, 0), (2, 0), (2, 0), (3, 0), (2, 0), (2, 0), (2, 0), (2, 0),
             (2, 0), (3, 0), (2, 0), (2, 0), (2, 0), (3, 0), (4, 0), (6, 0),
             (8, 0), (10, 0), (12, 0), (12, 0)])
    c.blob(4, 22, 2.4, 2, "T", seed=3)
    c.blob(17, 25, 2.5, 1.6, "T", seed=4)
    # the crown and its light
    c.rect(11, 1, 12, 5, "%")
    c.set(12, 5, "a")
    c.set(14, 3, "l")
    c.scatter([(9, 2), (16, 5), (15, 1), (17, 2)], "K")
    # roads
    c.path([(12, 6), (12, 6)])
    c.block(12, 7, ["//", "//"])
    c.path([(12, 9), (12, 14)])
    c.path([(5, 13), (19, 13)], width=1)
    c.block(12, 15, ["//", "//"])
    c.path([(12, 17), (12, H - 1)])
    c.path([(14, 17), (21, 17)], width=1)
    # village
    c.house(3, 10, mk="b")                           # clinic
    c.house(17, 10, mk="c")                          # Bram's cottage
    c.set(19, 7, "n")
    c.scatter([(9, 10), (16, 9), (8, 11), (21, 7)], "L")
    c.scatter([(9, 12), (10, 11), (15, 10), (23, 12)], "*")
    # the mine tunnel and the meadows
    c.set(3, 16, "$")
    c.set(4, 16, "x")
    c.set(6, 17, "e")
    c.set(10, 18, "v")
    for x, y, rx, ry, sd in ((6, 20, 2.6, 1.6, 11), (8, 25, 3, 1.6, 12),
                             (16, 22, 1.8, 1.4, 13), (21, 4, 1.6, 1.4, 14)):
        c.blob(x, y, rx, ry, ",", seed=sd, only=".")
    c.scatter([(3, 4), (16, 18), (9, 22), (15, 26)], "*")
    c.scatter([(28, 2), (29, 9), (27, 15), (26, 22), (30, 19)], "Q")
    return c.rows(), h.rows()
