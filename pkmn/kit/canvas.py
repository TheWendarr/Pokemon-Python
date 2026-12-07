"""Draw map layouts with a tiny canvas API instead of hand-counted ASCII,
so shapes can be irregular without misaligned rows.

    c = Canvas(30, 20, fill="T")          # a wood...
    c.blob(15, 10, 9, 6, ".", seed=3)     # ...with a clearing
    c.path([(15, 19), (15, 10), (4, 10)]) # a two-wide path through it
    c.house(12, 4, mk="d")                # a building and its door marker
    rows = c.rows()                       # -> pkmn.kit.region.Map(rows=...)

`Heights` is the same canvas for a map's terrace levels (one character
per cell: digits natural rock, a-t masonry; see region.Map.level).
Every random-looking shape is seeded, so a layout is the same on every
build.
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
