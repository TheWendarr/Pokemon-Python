"""Big trees for forests, painted with codixel (pkmn/kit/pixel.py).

A forest ('T' cells) is planted on a staggered lattice of 2x2-tile
boxes: boxes in alternate rows shift by one tile, and each tree's crown
reaches 8px up into the row behind it, so canopies overlap the way a
real wood does. A box only grows a big tree when all four of its cells
are forest; leftover forest cells get the one-tile tree instead.

    sprite(style, tall) -> 32x40 (tall) or 32x32 surface
    paint_cell(s, ground_painter, style, own, others) paints one tile

Styles: pine (tiered, round-shouldered conifers), oak (puffy broadleaf
crowns), darkpine (the deep wood's near-black pines), glowpine (pines
with bioluminescent tips, from Velmire's Glowcap Wood). A game can
register more styles in RAMPS.
"""
from __future__ import annotations

import math
from functools import lru_cache

import pygame

from . import pixel as C

T = 16
OUT = (18, 28, 30)

RAMPS = {
    "pine": [(16, 44, 40), (26, 70, 52), (40, 102, 62), (66, 138, 72),
             (110, 176, 92), (168, 214, 124)],
    "oak": [(20, 50, 34), (34, 86, 46), (56, 124, 58), (92, 160, 72),
            (140, 198, 96), (196, 230, 140)],
    "darkpine": [(8, 20, 26), (14, 36, 40), (24, 56, 54), (40, 82, 70),
                 (66, 114, 88), (104, 148, 110)],
    "glowpine": [(10, 26, 34), (18, 46, 52), (30, 72, 70), (48, 104, 90),
                 (80, 140, 116), (130, 190, 160)],
}
TRUNK = [(46, 30, 26), (78, 52, 38), (112, 78, 52), (144, 106, 70)]


def _shape_pine(x, y, H):
    """(inside?, light 0..1) for a tiered conifer in a 32xH box."""
    top = 1
    crown_bot = H - 7
    tiers = 3
    span = crown_bot - top
    cx = 15.5
    best = None
    for k in range(tiers):
        t0 = top + span * k / (tiers + 0.6)
        t1 = top + span * (k + 1.6) / (tiers + 0.6)
        if not (t0 <= y <= t1):
            continue
        u = (y - t0) / (t1 - t0)
        half = 3 + (6.5 + 3.8 * k) * math.sin(min(1.0, u * 1.2) * math.pi / 2)
        # round the tier's lower shoulders
        if u > 0.75:
            half -= (u - 0.75) * 4 * 3.5
        dx = x + 0.5 - cx
        if abs(dx) <= half:
            light = 0.78 - 0.5 * dx / (half + 2) - 0.45 * u + 0.08 * k / tiers
            best = light if best is None else max(best, light - 0.05)
    return best


def _shape_oak(x, y, H):
    k = (H - 8) / 32                      # crown height scale
    puffs = [(9, H - 8 - 12 * k, 8.5), (22.5, H - 8 - 12 * k, 8.5),
             (15.5, H - 8 - 19 * k, 9.5), (8.5, H - 8 - 20 * k, 6.5),
             (23, H - 8 - 21 * k, 6.5), (15.5, H - 8 - 7 * k, 7.5)]
    best = None
    for i, (px, py, r) in enumerate(puffs):
        dx, dy = (x + 0.5 - px) / r, (y + 0.5 - py) / r
        d = math.sqrt(dx * dx + dy * dy)
        lobe = 0.12 * (C.noise(x * 0.6, y * 0.6, 7 + i) - 0.5)
        if d <= 1.0 + lobe:
            light = 0.62 - 0.42 * (dx + dy) / 1.4 - 0.25 * d
            light += 0.06 * (len(puffs) - i) / len(puffs)
            best = light if best is None else max(best, light)
    return best


@lru_cache(maxsize=None)
def sprite(style: str, tall: bool = True) -> pygame.Surface:
    H = 40 if tall else 32
    s = pygame.Surface((32, H), pygame.SRCALPHA)
    ramp = [C.col(c) for c in RAMPS[style]]
    shape = _shape_oak if style == "oak" else _shape_pine
    seed = {"pine": 3, "oak": 5, "darkpine": 9, "glowpine": 11}[style]
    # trunk
    tr = [C.col(c) for c in TRUNK]
    for y in range(H - 9, H - 2):
        for x in range(13, 19):
            v = 0.75 - (x - 13) / 6
            s.set_at((x, y), tr[C.dither_index(C.clamp(v), len(tr), x, y)])
    for x in range(12, 20):
        s.set_at((x, H - 2), OUT)
    for y in range(H - 9, H - 1):
        s.set_at((12, y), OUT)
        s.set_at((19, y), OUT)
    # crown
    inside = {}
    for y in range(H):
        for x in range(32):
            v = shape(x, y, H)
            if v is not None:
                inside[(x, y)] = v
    for (x, y), v in inside.items():
        v += 0.18 * (C.fbm(x * 0.35, y * 0.35, 2, seed) - 0.5)
        # needle/leaf texture: little dark notches
        if C.hash(x, y, seed) < 0.06:
            v -= 0.25
        s.set_at((x, y), ramp[C.dither_index(C.clamp(v), len(ramp), x, y, 0.4)])
    # inner shadow under each crown edge, then the outline
    for (x, y) in inside:
        if (x, y + 1) not in inside and y + 1 < H:
            s.set_at((x, y), ramp[0])
    for (x, y) in list(inside):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q = (x + dx, y + dy)
            if q not in inside and 0 <= q[0] < 32 and 0 <= q[1] < H:
                if s.get_at(q)[3] == 0:
                    s.set_at(q, OUT)
    if style == "glowpine":
        for i in range(9):
            x = 6 + int(C.hash(i, 1, seed) * 20)
            y = 4 + int(C.hash(i, 2, seed) * (H - 14))
            if (x, y) in inside:
                s.set_at((x, y), (150, 240, 220))
    return s


def paint_cell(s, ground, style, own, others, art=None, behind=()):
    """One forest tile. `own` is the (ox, oy, tall) of the tree whose box
    holds this cell, or None when that box has no big tree (a one-tile
    tree stands here instead, painted by the caller); `others` lists the
    overlapping trees from the row in front, drawn last. `art` (e.g. a
    sheets.TreeArt) replaces the code-painted style's sprites."""
    spr = art.sprite if art is not None else (lambda tall: sprite(style, tall))
    dx = getattr(art, "dx", 0)
    ground(s)
    for ox, oy, tall in behind:          # wide trees further back
        img = spr(tall)
        s.blit(img, (ox + dx, oy + (40 if tall else 32) - img.get_height()))
    if own is not None:
        if getattr(art, "shade", True):
            # the forest floor is in deep shade
            dark = pygame.Surface((T, T), pygame.SRCALPHA)
            dark.fill((8, 20, 24, 60))
            s.blit(dark, (0, 0))
        ox, oy, tall = own
        img = spr(tall)
        s.blit(img, (ox + dx, oy + (40 if tall else 32) - img.get_height()))
    for ox, oy, tall in others:
        img = spr(tall)
        s.blit(img, (ox + dx, oy + (40 if tall else 32) - img.get_height()))


def canopy(s, style, art=None):
    """A seamless tile of unbroken treetops: what a wood looks like past
    the edge of the map (the map's border tile). Crowns repeat every
    16px in both directions, so the tile wraps cleanly."""
    s.fill((8, 20, 24))
    spr = art.sprite(True) if art is not None else sprite(style, True)
    crown = spr.subsurface((-getattr(art, "dx", 0), 0, 32, 30))
    for oy in (-22, -6, 10):
        for ox in (-24, -8, 8):
            s.blit(crown, (ox, oy))


@lru_cache(maxsize=None)
def small(style: str) -> pygame.Surface:
    """A one-tile tree in the same style, for forest cells no big tree
    covers: the big tree's silhouette sampled at half resolution and
    re-shaded and outlined at 16px, so it matches its neighbours."""
    s = pygame.Surface((T, T), pygame.SRCALPHA)
    ramp = [C.col(c) for c in RAMPS[style]]
    shape = _shape_oak if style == "oak" else _shape_pine
    seed = {"pine": 3, "oak": 5, "darkpine": 9, "glowpine": 11}[style]
    tr = [C.col(c) for c in TRUNK]
    for y in (13, 14):
        for x in (7, 8):
            s.set_at((x, y), tr[2] if x == 7 else tr[1])
    inside = {}
    for y in range(T):
        for x in range(T):
            v = shape(2 * x + 0.5, 2 * y + 1, 32)
            if v is not None and y < 14:
                inside[(x, y)] = v
    for (x, y), v in inside.items():
        v += 0.14 * (C.fbm(x * 0.7, y * 0.7, 2, seed) - 0.5)
        s.set_at((x, y), ramp[C.dither_index(C.clamp(v), len(ramp), x, y, 0.4)])
    for (x, y) in inside:
        if (x, y + 1) not in inside:
            s.set_at((x, y), ramp[1])
    for (x, y) in list(inside):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            q = (x + dx, y + dy)
            if q not in inside and 0 <= q[0] < T and 0 <= q[1] < T \
                    and s.get_at(q)[3] == 0:
                s.set_at(q, OUT)
    for x in (6, 9):
        s.set_at((x, 14), OUT)
    s.set_at((7, 15), OUT)
    s.set_at((8, 15), OUT)
    return s
