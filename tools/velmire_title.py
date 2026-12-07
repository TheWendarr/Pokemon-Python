"""Velmire's animated title scene, painted with the codixel port.

    python tools/velmire_title.py      # writes examples/velmire/title/*.png

Night, rain. Terraced cliffs climb out of the sea on the left, stairs
zig-zagging between lit cottages; a drowned bell tower stands in the
water; on the right headland the lighthouse sweeps its beam across the
clouds. Lantern boats bob on the swell. The layers (and the order the
title screen stacks them in) are listed in LAYERS, which
tools/velmire_story.py puts in game.json.
"""
from __future__ import annotations

import math
import os
import sys

import numpy as np
import pygame

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pkmn.kit import pixel as C  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "examples", "velmire", "title")
W, H = 256, 192
SEA_Y = 140                       # top of the sea layer
LAMP = (222, 53)                  # lighthouse lamp centre
BEAM_FRAMES = 24

SKY = [(6, 8, 22), (12, 16, 38), (20, 28, 56), (30, 44, 74), (46, 64, 92),
       (64, 84, 108)]
CLOUD = [(22, 28, 48), (34, 42, 64), (50, 60, 84), (70, 80, 104),
         (98, 106, 128)]
ROCK = [(14, 16, 28), (22, 26, 42), (32, 38, 56), (46, 52, 72), (62, 70, 90),
        (82, 90, 108)]
MOSS = [(18, 32, 38), (26, 46, 50), (38, 62, 62), (54, 82, 76)]
SEA = [(6, 10, 22), (10, 18, 34), (16, 28, 48), (24, 40, 62), (36, 56, 80),
       (56, 78, 100)]
WARM = (255, 196, 108)
WARM_DIM = (196, 128, 64)
BRONZE = [(255, 236, 170), (244, 202, 112), (214, 154, 72), (160, 100, 48),
          (104, 60, 34)]
INK = (10, 8, 16)

LAYERS = [
    {"image": "title/sky.png"},
    {"image": "title/clouds.png", "scroll": [0.12, 0]},
    {"image": "title/beam.png", "frames": BEAM_FRAMES, "fps": 10,
     "blend": "add"},
    {"image": "title/land.png"},
    {"image": "title/lights.png", "frames": 4, "fps": 3},
    {"image": "title/sea.png", "frames": 4, "fps": 5, "y": SEA_Y},
    {"image": "title/boats.png", "frames": 4, "fps": 3, "y": SEA_Y},
    {"rain": {"count": 90, "speed": 3.6, "slant": 1.1,
              "color": [120, 140, 180]}},
    {"flash": {"every": 540, "frames": 10, "color": [210, 220, 255],
               "alpha": 120}},
    {"image": "title/logo.png", "y": 10, "fade_in": 60, "bob": [1, 160]},
]


def rgba(w, h):
    s = pygame.Surface((w, h), pygame.SRCALPHA)
    s.fill((0, 0, 0, 0))
    return s


# ── sky and clouds ───────────────────────────────────────────────────
def sky():
    s = pygame.Surface((W, H))
    b = C.Buf(s)
    moon = (36, 22)

    def f(x, y):
        v = (y / 150) ** 1.1 * 0.85
        d = math.hypot(x - moon[0], (y - moon[1]) * 1.2)
        v += 0.35 * math.exp(-d / 26)
        v += 0.05 * (C.fbm(x / 40, y / 24, 3, 2) - 0.5)
        return C.clamp(v, 0.001, 1)
    b.field(f, [C.col(c) for c in SKY], 0.5)
    r = C.rng(11)
    for _ in range(50):                      # a few stars between clouds
        x, y = int(r() * W), int(r() * 90)
        if math.hypot(x - moon[0], y - moon[1]) > 22:
            b.pset(x, y, (110, 120, 150) if r() < 0.7 else (180, 186, 210))
    b.blob(moon[0], moon[1], 7, (212, 216, 226))
    b.blob(moon[0] - 2, moon[1] - 2, 4, (236, 238, 244))
    b.blob(moon[0] + 3, moon[1] + 1, 2, (176, 182, 198))
    return s


def clouds():
    cw, ch = 512, 110
    s = rgba(cw, ch)
    pal = [C.col(c) for c in CLOUD]
    for y in range(ch):
        for x in range(cw):
            # period in lattice units so the strip wraps horizontally
            v = C.fbm(x / 64, y / 26, 4, 5, period=8)
            band = math.exp(-((y - 56) / 30) ** 2)
            v = (v - 0.42) * 2.4 * band
            if v <= 0.05:
                continue
            k = C.dither_index(C.clamp(v * 0.9 + (1 - y / ch) * 0.15),
                               len(pal), x, y, 0.5)
            a = 255 if v > 0.25 else (200 if C.bt(x, y) < v * 4 else 0)
            if a:
                s.set_at((x, y), (*pal[k], a))
    return s


# ── the land: terraces, stairs, cottages, the drowned tower, lighthouse
TIERS = [  # (left x, right x, top y, face bottom y)
    (0, 124, 126, 150),
    (0, 94, 102, 126),
    (0, 62, 78, 102),
    (0, 32, 58, 78),
]
STAIRS = [(102, 126, 150), (72, 102, 126), (42, 78, 102)]   # x, top, bottom
HOUSES = [  # (x, ground y, width, height, roof colour)
    (14, 126, 20, 12, (56, 40, 46)), (48, 126, 16, 11, (34, 42, 66)),
    (84, 126, 14, 10, (52, 54, 70)),
    (8, 102, 18, 12, (40, 46, 70)), (52, 102, 16, 10, (58, 42, 44)),
    (10, 78, 16, 11, (46, 48, 66)),
]


def _rock_face(b, x0, x1, y0, y1, seed):
    pal = [C.col(c) for c in ROCK]

    def f(x, y):
        if not (x0 <= x < x1 and y0 <= y < y1):
            return None
        u = (y - y0) / max(1, y1 - y0)
        v = 0.62 - 0.45 * u + 0.35 * (C.fbm(x / 7, y / 5, 3, seed) - 0.5)
        if (x - x0) < 2:
            v -= 0.25                         # rounded shoulder
        if int(y - y0 + C.noise(x / 6, 0, seed) * 3) % 7 == 0:
            v -= 0.2                          # rock courses
        return C.clamp(v, 0.02, 1)
    b.field(f, pal, 0.4)


def land():
    s = rgba(W, H)
    b = C.Buf(s)
    moss = [C.col(c) for c in MOSS]
    # far ridge silhouette behind the terraces
    for x in range(0, 120):
        top = 46 + int(10 * C.fbm(x / 30, 0, 3, 21)) + int(x * 0.35)
        for y in range(top, 80):
            b.pset(x, y, (16, 20, 34))
    # terraces, top tier first so lower tiers overlap
    for i, (x0, x1, top, bot) in reversed(list(enumerate(TIERS))):
        _rock_face(b, x0, x1, top + 3, bot, 31 + i)
        b.field(lambda x, y, x0=x0, x1=x1, top=top:
                (0.35 + 0.4 * C.fbm(x / 5, y / 3, 2, 40)
                 if x0 <= x < x1 and top <= y < top + 4 else None), moss, 0.5)
        for y in range(top, bot):           # lit right-hand edge
            b.pset(x1 - 1, y, C.col(ROCK[4]) if y < top + 4 else C.col(ROCK[2]))
            b.pset(x1, y, INK)
    # stairs cut into each face, with a little rail post
    for x, top, bot in STAIRS:
        for y in range(top, bot):
            k = (y - top) % 3
            col = (96, 98, 116) if k == 0 else (60, 62, 80) if k == 1 else (30, 32, 48)
            for xx in range(x, x + 8):
                b.pset(xx, y, col)
            b.pset(x - 1, y, INK)
            b.pset(x + 8, y, INK)
        b.pset(x - 1, top - 2, WARM_DIM)          # stair lamp
        b.pset(x - 1, top - 1, (60, 50, 50))
    # pines on the top tier and ridge
    for x, y in ((6, 58), (14, 56), (24, 58), (40, 76), (30, 62)):
        for k in range(10):
            w = max(1, (k + 2) // 3)
            for xx in range(x - w, x + w + 1):
                b.pset(xx, y - 10 + k, (14, 28, 32) if xx < x else (20, 38, 40))
    # cottages
    for x, gy, w, h, roof in HOUSES:
        b.rect(x, gy - h, x + w, gy, (44, 44, 58))
        b.rect(x, gy - h, x + 1, gy, (30, 30, 44))
        for k in range(5):                      # pitched roof
            b.rect(x - 1 + k, gy - h - k, x + w + 1 - k, gy - h - k + 1, roof)
        b.rect(x + w // 2 - 1, gy - 5, x + w // 2 + 2, gy, (26, 22, 30))   # door
        b.rect(x + w - 4, gy - h - 6, x + w - 2, gy - h - 2, (40, 36, 44))  # chimney
    # the drowned bell tower
    tx = 150
    b.rect(tx - 8, 100, tx + 8, 152, (40, 46, 60))
    b.rect(tx - 8, 100, tx - 6, 152, (28, 32, 46))
    b.rect(tx + 6, 100, tx + 8, 152, (52, 60, 76))
    for y in range(104, 152, 6):
        for x in range(tx - 8, tx + 8):
            b.pset(x, y, (30, 34, 48))
    b.rect(tx - 5, 104, tx + 5, 120, (10, 12, 20))          # belfry arch
    b.blob(tx, 104, 5, (10, 12, 20))
    b.blob(tx, 112, 4, (150, 108, 56))                       # the bell
    b.rect(tx - 4, 112, tx + 4, 117, (150, 108, 56))
    b.rect(tx - 5, 116, tx + 5, 118, (110, 76, 40))
    b.pset(tx - 2, 110, (214, 170, 96))
    b.poly([(tx - 10, 100), (tx, 72), (tx + 10, 100)], (34, 40, 58))
    b.poly([(tx, 72), (tx + 10, 100), (tx + 4, 100)], (48, 56, 74))
    b.line(tx, 64, tx, 72, (70, 74, 92))
    b.line(tx - 2, 67, tx + 2, 67, (70, 74, 92))
    for x, y in ((tx - 8, 132), (tx + 6, 126), (tx - 6, 140), (tx + 5, 144)):
        b.blob(x, y, 2, (30, 52, 50))                        # weed and moss
    # the lighthouse headland
    for x in range(184, W):
        top = 112 - int(6 * C.fbm(x / 14, 0, 2, 9)) - (4 if x > 200 else 0)
        _rock_face(b, x, x + 1, top + 2, 152, 50)
        for y in range(top, top + 3):
            b.pset(x, y, C.col(MOSS[2]))
    lx = LAMP[0]
    for y in range(60, 108):
        half = 5 + (y - 60) // 16
        band = ((y - 60) // 10) % 2
        for x in range(lx - half, lx + half + 1):
            shade = (x - (lx - half)) / (2 * half)
            base = (130, 48, 52) if band else (176, 182, 198)
            b.pset(x, y, C.shade(base, -0.55 * (1 - shade) + 0.05))
    b.rect(lx - 8, 58, lx + 9, 60, (40, 40, 52))               # gallery
    b.rect(lx - 4, 47, lx + 5, 58, (40, 36, 44))               # lamp room
    b.rect(lx - 3, 49, lx + 4, 57, (255, 226, 150))
    b.poly([(lx - 6, 47), (lx + 0.5, 40), (lx + 7, 47)], (90, 40, 44))
    b.rect(lx - 2, 92, lx + 3, 100, (26, 22, 30))              # door
    return s


def lights():
    """Lit windows that flicker, one strip of 4 frames."""
    n = 4
    s = rgba(W * n, H)
    windows = []
    for x, gy, w, h, _ in HOUSES:
        windows.append((x + 2, gy - h + 3))
        if w > 14:
            windows.append((x + w - 5, gy - h + 3))
    windows += [(222, 70), (221, 84)]          # lighthouse slits
    r = C.rng(5)
    for f in range(n):
        b = C.Buf(s.subsurface((f * W, 0, W, H)))
        for i, (x, y) in enumerate(windows):
            on = r() > 0.12 or i % 3
            c = WARM if on else WARM_DIM
            for dy in range(3):
                for dx in range(3):
                    b.pset(x + dx, y + dy, c)
            glow = rgba(9, 9)
            pygame.draw.circle(glow, (*WARM, 40 if on else 18), (4, 4), 4)
            s.blit(glow, (f * W + x - 3, y - 3))
        # lamp halo pulses with the beam
        k = 0.6 + 0.4 * math.sin(f / n * 2 * math.pi)
        halo = rgba(30, 30)
        pygame.draw.circle(halo, (255, 230, 160, int(60 * k)), (15, 15), 14)
        pygame.draw.circle(halo, (255, 240, 200, int(90 * k)), (15, 15), 8)
        s.blit(halo, (f * W + LAMP[0] - 14, LAMP[1] - 15))
    return s


# ── the beam ─────────────────────────────────────────────────────────
def beam():
    s = pygame.Surface((W * BEAM_FRAMES, H))
    s.fill((0, 0, 0))
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    dx, dy = xx - LAMP[0], yy - LAMP[1]
    dist = np.hypot(dx, dy) + 1e-6
    bayer = np.array([[C.bt(x, y) for x in range(W)] for y in range(H)])
    levels = np.array([(0, 0, 0), (26, 22, 10), (52, 44, 20), (86, 72, 34),
                       (130, 112, 60)], float)
    for f in range(BEAM_FRAMES):
        th = 2 * math.pi * f / BEAM_FRAMES
        reach = math.cos(th)                 # + right, - left
        toward = math.sin(th)                # + toward the viewer
        side = 1 if reach >= 0 else -1
        length = 30 + 230 * abs(reach)
        ang = np.arctan2(dy, dx * side)
        spread = 0.06 + 0.12 * (1 - abs(reach))
        inten = np.exp(-(ang / spread) ** 2) * np.clip(1 - dist / length, 0, 1)
        inten *= (dx * side > 0)
        inten *= 0.75 + 0.25 * max(0.0, -toward)
        glow = max(0.0, toward) ** 3
        inten += glow * np.exp(-dist / 18) * 1.2      # facing us: a flare
        inten += 0.25 * np.exp(-dist / 6)
        v = np.clip(inten, 0, 1) * (len(levels) - 1)
        k = np.floor(v)
        k += ((v - k) > bayer)
        k = np.clip(k, 0, len(levels) - 1).astype(int)
        rgb = levels[k]
        arr = pygame.surfarray.pixels3d(s)
        arr[f * W:(f + 1) * W, :, :] = np.transpose(rgb, (1, 0, 2))
        del arr
    return s


# ── sea and boats ────────────────────────────────────────────────────
def sea():
    n, sh = 4, H - SEA_Y
    s = rgba(W * n, sh)
    pal = [C.col(c) for c in SEA]
    reflect = [(LAMP[0], (255, 220, 140), 3), (150, (70, 80, 100), 7)]
    reflect += [(x + 3, WARM_DIM, 2) for x, gy, *_ in HOUSES if gy == 126]
    for f in range(n):
        ph = f / n
        for y in range(sh):
            depth = y / sh
            for x in range(W):
                v = 0.25 + 0.45 * depth
                v += 0.3 * (C.noise(x / 9 + ph * 4, y / 2.2, 3, period=None) - 0.5)
                wave = math.sin(x / 7 + y * 1.7 + ph * 2 * math.pi)
                if wave > 0.92 - depth * 0.2:
                    v += 0.18
                k = C.dither_index(C.clamp(v), len(pal), x, y, 0.45)
                s.set_at((f * W + x, y), (*pal[k], 255))
        b = C.Buf(s.subsurface((f * W, 0, W, sh)))
        for rx, col, w in reflect:            # broken reflections
            for y in range(1, sh, 2):
                wob = round(2 * math.sin(y / 3 + ph * 2 * math.pi + rx))
                span = max(1, w - y // 10)
                if C.hash(rx, y + f, 9) < 0.75 - y / sh * 0.5:
                    b.rect(rx + wob - span // 2, y, rx + wob + span // 2 + 1,
                           y + 1, col)
        for x in range(W):                    # foam where water meets rock
            if x < 126 or 140 <= x <= 160 or x >= 186:
                if C.hash(x, f, 3) < 0.6:
                    b.pset(x, 0, (120, 140, 160))
                    if C.hash(x, f, 4) < 0.3:
                        b.pset(x, 1, (80, 98, 120))
    return s


def boats():
    n, sh = 4, H - SEA_Y
    s = rgba(W * n, sh)
    for f in range(n):
        b = C.Buf(s.subsurface((f * W, 0, W, sh)))
        for bx, by, ph in ((112, 22, 0), (186, 36, 2)):
            dy = round(math.sin((f + ph) / n * 2 * math.pi))
            y = by + dy
            b.poly([(bx - 9, y), (bx + 9, y), (bx + 6, y + 4), (bx - 6, y + 4)],
                   (44, 30, 30))
            b.line(bx - 9, y, bx + 9, y, (90, 64, 50))
            b.line(bx - 2, y - 12, bx - 2, y, (70, 56, 50))           # mast
            b.line(bx - 2, y - 10, bx + 4, y - 2, (60, 48, 44))       # stay
            b.rect(bx + 4, y - 5, bx + 6, y - 2, WARM)                # lantern
            glow = rgba(9, 9)
            pygame.draw.circle(glow, (*WARM, 26), (4, 4), 4)
            pygame.draw.circle(glow, (*WARM, 34), (4, 4), 2)
            s.blit(glow, (f * W + bx + 1, y - 8))
            for k in range(1, 5):                                     # its reflection
                b.pset(bx + 5 + (k % 2), y + 4 + k * 2, WARM_DIM)
    return s


# ── the logo ─────────────────────────────────────────────────────────
BIG = {
    "V": ["X...X", "X...X", "X...X", "X...X", ".X.X.", ".X.X.", "..X.."],
    "E": ["XXXXX", "X....", "X....", "XXXX.", "X....", "X....", "XXXXX"],
    "L": ["X....", "X....", "X....", "X....", "X....", "X....", "XXXXX"],
    "M": ["X...X", "XX.XX", "X.X.X", "X.X.X", "X...X", "X...X", "X...X"],
    "I": ["XXX", ".X.", ".X.", ".X.", ".X.", ".X.", "XXX"],
    "R": ["XXXX.", "X...X", "X...X", "XXXX.", "X.X..", "X..X.", "X...X"],
}
SMALL = {
    "T": ["XXX", ".X.", ".X.", ".X.", ".X."],
    "H": ["X.X", "X.X", "XXX", "X.X", "X.X"],
    "E": ["XXX", "X..", "XX.", "X..", "XXX"],
    "L": ["X..", "X..", "X..", "X..", "XXX"],
    "O": [".X.", "X.X", "X.X", "X.X", ".X."],
    "N": ["X..X", "XX.X", "X.XX", "X..X", "X..X"],
    "G": [".XX", "X..", "X.X", "X.X", ".XX"],
    "Q": [".X..", "X.X.", "X.X.", "X.X.", ".X.X"],
    "U": ["X.X", "X.X", "X.X", "X.X", "XXX"],
    "I": ["XXX", ".X.", ".X.", ".X.", "XXX"],
    " ": ["..", "..", "..", "..", ".."],
}


def _mask(word, font, scale, gap):
    cols = []
    for i, ch in enumerate(word):
        g = font[ch]
        for c in range(len(g[0])):
            cols.append([g[r][c] == "X" for r in range(len(g))])
        if i < len(word) - 1:
            cols += [[False] * len(g)] * gap
    w, h = len(cols) * scale, len(cols[0]) * scale
    m = np.zeros((w, h), bool)
    for x, col in enumerate(cols):
        for y, on in enumerate(col):
            if on:
                m[x * scale:(x + 1) * scale, y * scale:(y + 1) * scale] = True
    return m


def logo():
    lh = 52
    s = rgba(W, lh)
    big = _mask("VELMIRE", BIG, 3, 1)
    bw, bh = big.shape
    ox, oy = (W - bw) // 2, 4
    pal = [C.col(c) for c in BRONZE]

    def put(m, x0, y0, colf):
        for x in range(m.shape[0]):
            for y in range(m.shape[1]):
                if m[x, y]:
                    s.set_at((x0 + x, y0 + y), colf(x, y))
    # outline + drop shadow, then the bronze face
    outline = np.zeros((bw + 4, bh + 4), bool)
    for dx in range(-1, 2):
        for dy in range(-1, 2):
            outline[1 + dx + 1:1 + dx + 1 + bw, 1 + dy + 1:1 + dy + 1 + bh] |= big
    put(outline, ox - 2 + 2, oy - 2 + 3, lambda x, y: (8, 10, 30, 200))   # shadow
    put(outline, ox - 2, oy - 2, lambda x, y: (*INK, 255))

    def face(x, y):
        v = 0.15 + 0.75 * (y / bh)
        if y % 3 == 0:
            v -= 0.12                         # each pixel-row catches light
        if x > 0 and not big[x - 1, y]:
            v -= 0.15                         # lit left edges
        return (*pal[C.dither_index(C.clamp(v), len(pal), ox + x, oy + y, 0.5)], 255)
    put(big, ox, oy, face)
    # a glint that runs across the top
    for x in range(bw):
        if big[x, 0] and C.hash(x, 0, 8) < 0.35:
            s.set_at((ox + x, oy), (255, 250, 230, 255))
    sub = _mask("THE LONG QUIET", SMALL, 1, 1)
    sw, shh = sub.shape
    sx, sy = (W - sw) // 2, oy + bh + 8
    put(sub, sx + 1, sy + 1, lambda x, y: (8, 10, 30, 230))
    put(sub, sx, sy, lambda x, y: (196, 210, 236, 255))
    for x in range(sx - 22, sx - 6):                  # flourish rules
        s.set_at((x, sy + 2), (120, 130, 160, 255))
    for x in range(sx + sw + 6, sx + sw + 22):
        s.set_at((x, sy + 2), (120, 130, 160, 255))
    return s


def main(out=OUT):
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    pygame.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((1, 1))
    os.makedirs(out, exist_ok=True)
    for name, fn in (("sky", sky), ("clouds", clouds), ("land", land),
                     ("lights", lights), ("beam", beam), ("sea", sea),
                     ("boats", boats), ("logo", logo)):
        pygame.image.save(fn(), os.path.join(out, f"{name}.png"))
        print("wrote", f"title/{name}.png")


if __name__ == "__main__":
    main()
