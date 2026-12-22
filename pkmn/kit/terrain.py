"""Outdoor terrain painted with codixel (pkmn/kit/pixel.py).

Velmire was the first game drawn with these; the ramps below are the
kit's defaults, and a game can add its own to RAMPS / ROCK.

Every surface is a small palette ramp shaded from a scalar field and
quantized through the Bayer matrix: grounds from tileable fbm, rock
faces from a height profile plus stretched strata noise, foliage from
stacked dithered blobs lit from the upper left.

Elevation pieces (see pkmn/kit/region.py, Map.resolve, for the autotiling):
    face        the drop on a plateau's south side (1 or 2 rows tall)
    rim         the plateau's back (north) and side edges
    notch       a small inner corner where two edges meet diagonally
    stairs      steps cut through a face or rim, natural or masonry
    shadow      the lower ground at a cliff's foot
Rock comes in styles: granite, salt, earth (peat banks), mossrock, and
masonry (cut-stone retaining walls for the terraced towns).

Painters take a 16x16 surface and fill it completely.
"""
from __future__ import annotations

import math

import pygame

from . import pixel as C

T = 16
P = 4                      # noise lattice cells per tile (tileable fbm)

# ── palettes ─────────────────────────────────────────────────────────
RAMPS = {
    "grass": [(40, 86, 58), (62, 120, 66), (94, 152, 78), (136, 184, 96),
              (184, 214, 128)],
    "moss": [(24, 52, 54), (38, 76, 70), (56, 102, 86), (82, 132, 104),
             (122, 166, 124)],
    "peat": [(46, 36, 38), (70, 54, 48), (96, 76, 60), (122, 100, 76),
             (148, 126, 94)],
    "salt": [(168, 162, 160), (200, 194, 188), (224, 220, 212),
             (240, 238, 230), (254, 252, 246)],
    "sand": [(150, 124, 90), (184, 158, 114), (210, 188, 144),
             (230, 212, 168), (244, 232, 198)],
    "dirt": [(96, 72, 56), (128, 98, 72), (160, 128, 94), (190, 160, 120),
             (214, 190, 148)],
    "cobble": [(72, 68, 74), (104, 100, 104), (138, 134, 134),
               (170, 166, 160), (200, 196, 188)],
    "stone": [(84, 82, 92), (112, 110, 120), (140, 138, 146),
              (168, 166, 170), (196, 194, 194)],
}
ROCK = {
    "granite": [(40, 32, 36), (68, 56, 54), (100, 86, 76), (134, 118, 100),
                (168, 152, 128), (202, 190, 164)],
    "salt": [(112, 104, 104), (150, 142, 138), (186, 180, 172),
             (214, 210, 202), (236, 234, 228), (252, 250, 244)],
    "earth": [(36, 26, 28), (58, 42, 38), (84, 64, 50), (112, 88, 66),
              (140, 114, 86), (166, 140, 106)],
    "mossrock": [(26, 34, 38), (50, 62, 62), (80, 96, 88), (112, 128, 112),
                 (146, 162, 136), (184, 196, 160)],
    "masonry": [(48, 44, 52), (74, 70, 78), (104, 100, 104), (136, 130, 130),
                (168, 162, 156), (200, 194, 184)],
    "basalt": [(22, 24, 32), (38, 40, 52), (58, 60, 74), (82, 84, 96),
               (110, 112, 120), (140, 142, 146)],
}
OUTLINE = (30, 26, 34)


def _buf(s):
    return C.Buf(s)


def tfbm(x, y, s=0, oct=3, period=P):
    """Tileable fbm over tile pixel coords (repeats every 16px)."""
    return C.fbm(x * period / T, y * period / T, oct, s, period)


def ground_field(s, ramp, seed, lo=0.25, hi=0.75, oct=3, period=P):
    b = _buf(s)
    pal = [C.col(c) for c in ramp]
    b.field(lambda x, y: lo + (hi - lo) * tfbm(x, y, seed, oct, period), pal)


def tint(s, level):
    """Higher terraces catch more light: lift every pixel a little."""
    if not level:
        return
    k = 0.04 * min(level, 6)
    for y in range(T):
        for x in range(T):
            c = s.get_at((x, y))
            s.set_at((x, y), (*C.col(C.mix(c[:3], (255, 246, 222), k)), c[3]))


# ── grounds ──────────────────────────────────────────────────────────

def grass(s, seed=13):
    ground_field(s, RAMPS["grass"], seed, 0.3, 0.68)
    b = _buf(s)
    hi, lo = C.col(RAMPS["grass"][3]), C.col(RAMPS["grass"][1])
    for i in range(7):                          # blade tufts
        x = int(C.hash(i, 3, seed) * T)
        y = int(C.hash(i, 7, seed) * (T - 2)) + 1
        b.pset(x, y, hi)
        b.pset(x, y + 1, lo)
        if C.hash(i, 9, seed) < 0.5:
            b.pset((x + 1) % T, y + 1, hi)


def moss(s, seed=12):
    ground_field(s, RAMPS["moss"], seed, 0.28, 0.66)
    b = _buf(s)
    for i in range(4):                          # tiny pale specks
        x, y = int(C.hash(i, 1, seed) * T), int(C.hash(i, 2, seed) * T)
        b.pset(x, y, (150, 214, 176) if i % 2 else C.col(RAMPS["moss"][3]))


def peat(s, seed=11):
    ground_field(s, RAMPS["peat"], seed, 0.25, 0.7, oct=3)
    b = _buf(s)
    for i in range(3):                          # wet sheen
        x, y = int(C.hash(i, 4, seed) * (T - 2)), int(C.hash(i, 5, seed) * T)
        b.pset(x, y, (150, 140, 130))
        b.pset(x + 1, y, (122, 112, 104))


def salt(s, seed=14):
    ground_field(s, RAMPS["salt"], seed, 0.45, 0.85)
    b = _buf(s)
    crack = C.col(RAMPS["salt"][1])
    # polygonal crust: cracks along cell borders of a jittered lattice
    pts = [((i + C.hash(i, j, seed)) * 8, (j + C.hash(j, i, seed + 1)) * 8)
           for i in range(-1, 3) for j in range(-1, 3)]
    for y in range(T):
        for x in range(T):
            d = sorted(((x - px) ** 2 + (y - py) ** 2) for px, py in pts)
            if math.sqrt(d[1]) - math.sqrt(d[0]) < 0.9:
                b.pset(x, y, crack)


def sand(s, seed=15):
    ground_field(s, RAMPS["sand"], seed, 0.35, 0.72)
    b = _buf(s)
    for y in (4, 11):                           # wind ripples
        for x in range(T):
            if (x + y) % 5 < 3:
                yy = y + round(math.sin(x * 2 * math.pi / T + y) * 1.2)
                b.pset(x, yy, C.col(RAMPS["sand"][1]))
                b.pset(x, yy - 1, C.col(RAMPS["sand"][3]))


def dirt(s, seed=17):
    ground_field(s, RAMPS["dirt"], seed, 0.35, 0.7)
    b = _buf(s)
    for i in range(4):                          # pebbles
        x, y = int(C.hash(i, 6, seed) * (T - 1)), int(C.hash(i, 8, seed) * (T - 1))
        b.pset(x, y, C.col(RAMPS["dirt"][3]))
        b.pset(x, y + 1, C.col(RAMPS["dirt"][0]))


def cobble(s, seed=16):
    """Rounded setts in offset rows, each shaded as a little dome."""
    pal = [C.col(c) for c in RAMPS["cobble"]]
    s.fill(pal[0])
    b = _buf(s)
    for row in range(4):
        y0 = row * 4
        off = 2 if row % 2 else 0
        for k in range(-1, 4):
            x0 = k * 5 + off + int(C.hash(k, row, seed) * 2)
            cx, cy = x0 + 2.2, y0 + 1.8
            for y in range(y0, y0 + 4):
                for x in range(x0, x0 + 5):
                    if not (0 <= x < T):
                        continue
                    dx, dy = (x + 0.5 - cx) / 2.4, (y + 0.5 - cy) / 1.9
                    d = dx * dx + dy * dy
                    if d > 1.0:
                        continue
                    v = 0.85 - 0.5 * d - 0.18 * (dx + dy)
                    v += 0.12 * (C.hash(k, row, seed + 3) - 0.5)
                    b.pset(x, y, pal[1 + C.dither_index(C.clamp(v), 4, x, y)])


def stone_floor(s, seed=20):
    ground_field(s, RAMPS["stone"], seed, 0.35, 0.65)
    b = _buf(s)
    for x in range(T):
        b.pset(x, 0, C.col(RAMPS["stone"][1]))
    for y in range(T):
        b.pset(0, y, C.col(RAMPS["stone"][1]))


def cave_floor(s, seed=18):
    ground_field(s, [(52, 46, 56), (72, 66, 74), (96, 88, 96), (120, 112, 116)],
                 seed, 0.3, 0.7)


GROUND_RAMP = {"grass": "grass", "moss": "moss", "peat": "peat",
               "salt": "salt", "sand": "sand", "dirt": "dirt",
               "cobble": "cobble"}


def base_color(name):
    r = RAMPS.get(GROUND_RAMP.get(name, ""), RAMPS["dirt"])
    return r[2]


# ── elevation ────────────────────────────────────────────────────────

def _lip(s, ground, rows, ragged=True, seed=5):
    """The upper terrace's ground spilling over the top `rows` pixels of
    a face, with a ragged hanging edge and a dark undercut."""
    g = pygame.Surface((T, T))
    ground(g)
    for x in range(T):
        drop = rows + (round(C.noise(x * 4 / T, 0.5, seed, 4) * 2) if ragged else 0)
        for y in range(drop):
            s.set_at((x, y), g.get_at((x, y)))
        s.set_at((x, drop), OUTLINE)


def _rock_field(b, ramp, top, bottom, seed, x0=0, x1=T, light=0.0):
    """Chunky rock: a course of rounded masses per row band, each lit
    from the upper left like a little cylinder, with dark seams between
    them. Mass widths come from a per-band hash and wrap every 16px, so
    neighbouring face tiles join."""
    pal = [C.col(c) for c in ramp]
    n = len(pal)
    band_h = 7
    for band, by in enumerate(range(top - 3, bottom, band_h)):
        # cut points across the 16px period for this band
        cuts, x = [], int(C.hash(band, 1, seed) * 5)
        while x < T + 8:
            cuts.append(x)
            x += 5 + int(C.hash(x, band, seed) * 4)
        for i in range(len(cuts) - 1):
            a, w = cuts[i], cuts[i + 1] - cuts[i]
            crown = by + int(C.hash(a, band, seed + 3) * 2)
            for xx in range(a, a + w):
                px = xx % T
                if not (x0 <= px < x1):
                    continue
                u = (xx - a + 0.5) / w
                for py in range(max(top, crown), min(bottom, by + band_h)):
                    v = (py - crown) / band_h
                    edge = abs(u - 0.5) * 2
                    if edge > 0.86 or (v > 0.93 and edge > 0.3):
                        b.pset(px, py, pal[0])
                        continue
                    lit = 0.98 - 0.45 * u - 0.32 * v - 0.2 * edge * edge
                    lit += 0.18 * (C.noise(px * .9, py * .9, seed + band) - .5)
                    lit += light - 0.1 * (py - top) / max(1, bottom - top)
                    b.pset(px, py, pal[C.dither_index(C.clamp(lit), n, px, py, .35)])
                if crown > top and crown < bottom:
                    b.pset(px, crown, pal[min(n - 1, 4)] if u < .6 else pal[3])


def _cracks(b, ramp, seed, top, bottom):
    return


def _slabs(b, ramp, top, bottom, seed, light=0.0):
    """A natural cliff face: rounded vertical slabs of rock lit from the
    upper left, dark seams between them, darker toward the foot. Slab
    widths come from a hash and wrap every 16px, so neighbouring face
    tiles join into one continuous wall."""
    pal = [C.col(c) for c in ramp]
    n = len(pal)
    cuts, x = [], int(C.hash(0, 1, seed) * 4)
    while x < T + 8:
        cuts.append(x)
        x += 4 + int(C.hash(x, 2, seed) * 3)
    for i in range(len(cuts) - 1):
        a, w = cuts[i], cuts[i + 1] - cuts[i]
        crown = top + int(C.hash(a, 5, seed) * 3)       # rounded slab tops
        crack = top + 4 + int(C.hash(a, 7, seed) * max(1, bottom - top - 6))
        for xx in range(a, a + w):
            px = xx % T
            u = (xx - a + 0.5) / w
            edge = abs(u - 0.5) * 2
            for py in range(top, bottom):
                if py < crown and (edge > 0.35 or py < crown - 1):
                    b.pset(px, py, pal[1])                # gap behind tops
                    continue
                if u > 0.84:
                    b.pset(px, py, pal[0])                # seam
                    continue
                v = (py - top) / max(1, bottom - top)
                lit = 0.92 - 0.62 * u - 0.42 * v + light
                lit += 0.16 * (C.noise(px * 0.8, py * 0.5, seed + i) - 0.5)
                if py == crown:
                    lit += 0.25
                if py == crack and 0.15 < u < 0.8:
                    lit -= 0.45
                b.pset(px, py, pal[C.dither_index(C.clamp(lit), n, px, py, .35)])


def _masonry(b, ramp, top, bottom, seed):
    """Cut-stone blocks in running bond, each with a lit top edge."""
    pal = [C.col(c) for c in ramp]
    for y in range(top, bottom):
        row = (y - top) // 4
        yy = (y - top) % 4
        off = 4 if row % 2 else 0
        for x in range(T):
            xx = (x + off) % 8
            if yy == 3 or xx == 7:
                b.pset(x, y, pal[1])
                continue
            v = 0.62 - 0.08 * yy + 0.14 * (C.hash((x + off) // 8, row, seed) - 0.5)
            if yy == 0:
                v += 0.22
            b.pset(x, y, pal[2 + C.dither_index(C.clamp(v), 3, x, y)])


def face(s, ground, style="granite", part="face", side="", lip=True,
         seed=34, base=None):
    """A cliff face. part: 'face' (bottom row, dark foot) or 'face_top'
    (upper row of a two-row cliff). side: 'l', 'r', 'lr' or '' rounds the
    ends where the plateau turns a corner. `base` paints the lower ground
    showing through rounded corners."""
    ramp = ROCK[style]
    if base:
        base(s)
    else:
        s.fill(ramp[1])
    b = _buf(s)
    top = 4 if lip else 0
    bottom = 15 if part == "face" else T
    if style == "masonry":
        _masonry(b, ramp, top, bottom, seed)
    else:
        _slabs(b, ramp, top, bottom, seed,
               light=0.12 if part == "face_top" else 0.0)
    if part == "face":
        for x in range(T):
            b.pset(x, 15, OUTLINE)
            b.pset(x, 14, C.col(ramp[0]))
    if lip:
        _lip(s, ground, 3, ragged=style != "masonry", seed=seed)
    # rounded ends: the face curls back where the plateau's side begins
    edge_dark, edge_lit = C.col(ramp[0]), C.col(ramp[4])
    if "l" in side:
        for y in range(T):
            b.pset(0, y, OUTLINE)
            b.pset(1, y, edge_lit if y < 6 else edge_dark)
    if "r" in side:
        for y in range(T):
            b.pset(T - 1, y, OUTLINE)
            b.pset(T - 2, y, edge_dark)


def rim(s, ground, style="granite", n=False, w=False, e=False, seed=36,
        walls=False):
    """A terrace's back/side edge seen from above: ground with a rock
    lip on each side that drops away (blocked). `walls`: the sides get a
    short rock wall in the face's colours instead of a thin lip."""
    ground(s)
    ramp = ROCK[style]
    b = _buf(s)
    hi, mid, lo = C.col(ramp[4]), C.col(ramp[2]), C.col(ramp[0])
    if n:
        for x in range(T):
            j = round(C.noise(x * 4 / T, 1.5, seed, 4))
            b.pset(x, 0, lo)
            b.pset(x, 1, mid)
            b.pset(x, 2 + j, hi)
    if walls:
        _side_walls(b, ramp, w, e, seed)
        return
    if w:
        for y in range(T):
            j = round(C.noise(1.5, y * 4 / T, seed + 1, 4))
            b.pset(0, y, lo)
            b.pset(1, y, mid)
            b.pset(2 + j, y, hi)
    if e:
        for y in range(T):
            j = round(C.noise(2.5, y * 4 / T, seed + 2, 4))
            b.pset(T - 1, y, lo)
            b.pset(T - 2, y, mid)
            b.pset(T - 3 - j, y, OUTLINE if y % 4 == 0 else lo)


def _side_walls(b, ramp, w, e, seed):
    """A terrace's side drop as a short rock wall (outline, slab, seams,
    lit lip), for Look.side_walls."""
    hi, mid, lo = C.col(ramp[4]), C.col(ramp[2]), C.col(ramp[0])
    for on, east, xs in ((w, 0, range(5)), (e, 1, range(T - 1, T - 6, -1))):
        if not on:
            continue
        xs = list(xs)                    # outermost first
        for y in range(T):
            j = round(C.noise(1.5 + east, y * 4 / T, seed + 1, 4))
            seam = (y + 3 * east) % 6 == 0
            b.pset(xs[0], y, OUTLINE)
            b.pset(xs[1], y, lo if seam else C.col(ramp[1]))
            b.pset(xs[2], y, lo if seam else mid)
            b.pset(xs[3], y, C.col(ramp[3]) if not seam else mid)
            b.pset(xs[4], y, hi if j >= 0 else C.col(ramp[3]))


def notch(s, ground, style="granite", corner="nw"):
    """Inner corner: walkable ground with a little rock corner showing
    where two edges meet diagonally."""
    ground(s)
    ramp = ROCK[style]
    b = _buf(s)
    cx = 0 if "w" in corner else T - 1
    cy = 0 if "n" in corner else T - 1
    for y in range(T):
        for x in range(T):
            d = abs(x - cx) + abs(y - cy)
            if d < 2:
                b.pset(x, y, C.col(ramp[0]))
            elif d == 2:
                b.pset(x, y, C.col(ramp[3]))


def shadow(s, ground, depth=4, style="granite"):
    """Lower ground at the foot of a face: a dithered cast shadow."""
    ground(s)
    b = _buf(s)
    for y in range(depth + 2):
        k = 1.0 - y / (depth + 2)
        for x in range(T):
            if C.bt(x, y) < k * 0.9:
                c = s.get_at((x, y))[:3]
                b.pset(x, y, C.shade(c, -0.28))


def stairs(s, ground, style="granite", kind="face", left=True, right=True,
           wood=False, lip=False, seed=40):
    """Steps through a face (kind 'face'/'face_top'), a back rim ('back')
    or a side rim ('side'). left/right draw the stone cheek walls at the
    flight's edges."""
    ramp = ([(70, 46, 32), (98, 66, 44), (128, 90, 58), (160, 118, 78),
             (190, 150, 104), (214, 180, 132)] if wood else ROCK[style])
    if style == "masonry" and not wood:
        ramp = ROCK["masonry"]
    pal = [C.col(c) for c in ramp]
    s.fill(pal[1])
    b = _buf(s)
    if kind in ("face", "face_top", "back"):
        n = 4
        for y in range(T):
            k = y % n
            # tread (lit) on top of each step, riser below it
            v = 0.95 if k == 0 else 0.7 if k == 1 else 0.45 if k == 2 else 0.2
            if kind == "back":
                v = 1.0 - v * 0.8
            for x in range(T):
                b.pset(x, y, pal[C.dither_index(C.clamp(v), len(pal), x, y, 0.3)])
        if wood:
            for y in range(T):
                for x in (5, 10):
                    if y % 4 in (1, 2):
                        b.pset(x, y, pal[0])
    else:                                       # side stairs run east-west
        for x in range(T):
            k = x % 4
            v = 0.95 if k == 0 else 0.7 if k == 1 else 0.45 if k == 2 else 0.2
            for y in range(T):
                b.pset(x, y, pal[C.dither_index(C.clamp(v), len(pal), x, y, 0.3)])
    cheek = pal[0] if wood else pal[2]
    if left:
        for y in range(T):
            b.pset(0, y, OUTLINE)
            b.pset(1, y, cheek)
            b.pset(2, y, pal[4])
    if right:
        for y in range(T):
            b.pset(T - 1, y, OUTLINE)
            b.pset(T - 2, y, cheek)
            b.pset(T - 3, y, pal[1])
    if lip:
        _lip(s, ground, 2, ragged=False)


def ledge(s, ground, direction="down", style="granite"):
    """A one-way hop: a low stone kerb on the drop side."""
    ground(s)
    ramp = ROCK[style]
    b = _buf(s)
    hi, mid, lo = C.col(ramp[4]), C.col(ramp[2]), C.col(ramp[0])
    if direction == "down":
        for x in range(T):
            b.pset(x, 10, hi)
            b.pset(x, 11, mid)
            b.pset(x, 12, mid if (x // 4) % 2 else C.col(ramp[3]))
            b.pset(x, 13, lo)
            if C.bt(x, 14) < 0.5:
                b.pset(x, 14, C.shade(s.get_at((x, 14))[:3], -0.3))
    else:
        xs = (2, 3, 4, 5) if direction == "left" else (13, 12, 11, 10)
        for y in range(T):
            b.pset(xs[0], y, lo)
            b.pset(xs[1], y, mid)
            b.pset(xs[2], y, mid if (y // 4) % 2 else C.col(ramp[3]))
            b.pset(xs[3], y, hi)


# ── flora ────────────────────────────────────────────────────────────

def _leaf_mass(b, cx, cy, r, ramp, seed, sy=1.0):
    """A clump of foliage: dithered disc shaded from upper-left light
    with noisy lobes."""
    pal = [C.col(c) for c in ramp]

    def f(x, y):
        dx, dy = (x + 0.5 - cx) / r, (y + 0.5 - cy) / (r * sy)
        d = math.sqrt(dx * dx + dy * dy)
        lobe = 0.22 * (C.noise(x * 0.7, y * 0.7, seed) - 0.5)
        if d > 1.0 + lobe:
            return None
        light = 0.6 - 0.45 * (dx + dy) / 1.4 - 0.25 * d
        return C.clamp(light + 0.25 * (C.noise(x * 1.3, y * 1.3, seed + 5) - 0.5)) + 1e-3
    b.field(f, pal, 0.38)


def conifer(s, ground, ramp=None, seed=27):
    ground(s)
    ramp = ramp or [(14, 36, 40), (24, 58, 54), (36, 86, 66), (60, 118, 80),
                    (100, 152, 98)]
    pal = [C.col(c) for c in ramp]
    b = _buf(s)
    # ground shadow
    for x in range(3, 14):
        b.pset(x, 15, C.shade(s.get_at((x, 15))[:3], -0.35))
    b.rect(7, 12, 9, 16, (84, 56, 40))
    b.pset(7, 15, (60, 40, 30))
    for tier, (top, bot, half) in enumerate(((0, 6, 3.5), (3, 10, 5.5), (6, 14, 7.2))):
        for y in range(top, bot):
            u = (y - top) / max(1, bot - top - 1)
            w = 1 + half * u
            for x in range(T):
                dx = x + 0.5 - 8
                if abs(dx) > w:
                    continue
                v = 0.62 - 0.4 * dx / (w + 1) - 0.35 * u + 0.15 * (tier == 0)
                v += 0.2 * (C.hash(x, y, seed + tier) - 0.5)
                b.pset(x, y, pal[C.dither_index(C.clamp(v), len(pal), x, y)])
        for x in range(T):                      # tier's dark underside
            dx = abs(x + 0.5 - 8)
            if dx <= half and C.bt(x, bot) < 0.7:
                b.pset(x, bot - 1, pal[0])


def broadleaf(s, ground, ramp=None, seed=28):
    ground(s)
    ramp = ramp or [(22, 52, 36), (36, 82, 50), (58, 116, 64), (94, 154, 80),
                    (146, 196, 108)]
    b = _buf(s)
    for x in range(2, 15):
        b.pset(x, 15, C.shade(s.get_at((x, 15))[:3], -0.35))
    b.rect(7, 11, 10, 16, (92, 62, 44))
    b.pset(9, 12, (64, 44, 32))
    _leaf_mass(b, 5.5, 6.5, 4.6, ramp, seed)
    _leaf_mass(b, 10.5, 6.0, 4.8, ramp, seed + 1)
    _leaf_mass(b, 8.0, 4.0, 5.2, ramp, seed + 2)


def tall_blades(s, ramp, seed, tip=None, base_dark=None):
    """Encounter grass: two rows of dithered blades over a dark base."""
    pal = [C.col(c) for c in ramp]
    s.fill(base_dark or pal[0])
    b = _buf(s)
    for row, y0 in enumerate((2, 9)):
        for k in range(5):
            x0 = k * 4 - row * 2 + int(C.hash(k, row, seed) * 2)
            for dy in range(7):
                for dx in range(-2, 3):
                    x = x0 + dx + (1 if dy < 3 else 0)
                    if not (0 <= x < T):
                        continue
                    w = 2.2 * (dy / 6)
                    if abs(dx) > w + 0.3:
                        continue
                    v = 0.35 + 0.6 * (1 - dy / 6) - 0.2 * dx / 3
                    b.pset(x, y0 + dy, pal[C.dither_index(C.clamp(v), len(pal), x, y0 + dy)])
            if tip:
                b.pset(x0 + 1, y0, tip)


def tall(s, seed=25):
    tall_blades(s, [(24, 64, 40), (44, 104, 56), (76, 142, 70), (120, 180, 92),
                    (170, 212, 120)], seed)


def sedge(s, seed=21):
    tall_blades(s, [(36, 40, 30), (62, 74, 46), (94, 108, 60), (132, 140, 80),
                    (172, 172, 108)], seed, base_dark=(46, 38, 34))


def glowgrass(s, seed=22):
    tall_blades(s, [(16, 40, 46), (28, 72, 70), (44, 108, 92), (84, 156, 120),
                    (130, 206, 160)], seed, tip=(190, 255, 214),
                base_dark=(20, 42, 44))


def saltgrass(s, seed=23):
    tall_blades(s, [(96, 108, 90), (130, 144, 116), (164, 174, 140),
                    (200, 204, 172), (232, 232, 208)], seed,
                base_dark=(150, 146, 140))


def beachgrass(s, seed=24):
    tall_blades(s, [(98, 104, 60), (134, 140, 76), (172, 170, 96),
                    (206, 198, 126), (232, 222, 160)], seed,
                base_dark=(168, 146, 104))


def boulder(s, ground, style="granite"):
    ground(s)
    b = _buf(s)
    for x in range(2, 15):
        if C.bt(x, 14) < 0.8:
            b.pset(x, 14, C.shade(s.get_at((x, 14))[:3], -0.35))
    pal = [C.col(c) for c in ROCK[style]]

    def f(x, y):
        dx, dy = (x + 0.5 - 8) / 6.2, (y + 0.5 - 8.5) / 5.4
        d = dx * dx + dy * dy
        if d > 1:
            return None
        return C.clamp(0.85 - 0.5 * d - 0.3 * (dx + dy) + 0.15 * (C.noise(x * .8, y * .8, 9) - .5)) + 1e-3
    b.field(f, pal)


def flowers(s, ground, petal=(226, 136, 170), seed=31):
    ground(s)
    b = _buf(s)
    for i in range(5):
        x = 2 + int(C.hash(i, 1, seed) * 11)
        y = 2 + int(C.hash(i, 2, seed) * 11)
        b.pset(x, y + 1, (52, 102, 58))
        for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 0)):
            b.pset(x + dx, y + dy, petal if (dx, dy) != (0, 0) else (250, 228, 120))


def glow_specks(s, ground, seed=33):
    """Ground with a few luminous spores (Glowcap Wood paths)."""
    ground(s)
    b = _buf(s)
    for i in range(3):
        x, y = int(C.hash(i, 1, seed) * T), int(C.hash(i, 2, seed) * T)
        b.pset(x, y, (170, 255, 214))


# ── water ────────────────────────────────────────────────────────────

WATER_RAMPS = {
    "sea": [(28, 58, 104), (40, 82, 136), (58, 110, 164), (96, 148, 196),
            (170, 210, 236)],
    "bog": [(26, 40, 38), (38, 58, 52), (54, 80, 68), (80, 108, 88),
            (124, 146, 118)],
    "flood": [(20, 30, 50), (30, 46, 72), (44, 68, 98), (70, 100, 130),
              (130, 164, 190)],
}


def water(s, phase=0, kind="sea", seed=4):
    """Animated in 3 frames: the tileable field slides one third of its
    period each frame, so the loop is seamless."""
    pal = [C.col(c) for c in WATER_RAMPS[kind]]
    b = _buf(s)
    shift = phase * P / 3

    def f(x, y):
        u = x * P / T + shift
        v = y * P / T
        w = C.fbm(u, v * 1.5, 2, 7, P)
        return C.clamp(0.3 + 0.38 * w) + 1e-3
    b.field(f, pal, 0.3)
    # glints: short dashes riding the swell, shifted with the phase
    hi = pal[3]
    for i, (gx, gy) in enumerate(((2, 3), (9, 7), (5, 12), (13, 14))):
        x = (gx + phase * 2 + (i % 2) * phase) % T
        if C.hash(i, gy, seed + phase) < 0.85:
            for k in range(3):
                b.pset((x + k) % T, gy, hi if k != 1 else pal[4])


def crag(s, style="granite", seed=44):
    """Impassable broken rock seen from above (mountain tops, sea
    stacks): two courses of lit rock masses."""
    ramp = ROCK[style]
    s.fill(ramp[0])
    _rock_field(_buf(s), ramp, 0, T, seed, light=0.18)


def ledge_lip(s, style="granite"):
    """Marks a face you can hop down: a pale kerb along its top."""
    ramp = ROCK[style]
    b = _buf(s)
    for x in range(T):
        b.pset(x, 4, C.col(ramp[5]))
        b.pset(x, 5, C.col(ramp[4]) if x % 4 else C.col(ramp[2]))
