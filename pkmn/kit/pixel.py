"""A Python port of the core of codixel (tools/vendor/codixel/pixel.js).

codixel is mankidev's pixel-art helper library (MIT; the licence is
shipped beside this file as CODIXEL_LICENSE). Its approach: paint with tiny palette
ramps, shade every surface from a scalar field (value noise / fbm, or a
height profile), and quantize that field onto the ramp through a 4x4
Bayer matrix, so gradients come out as clean ordered dither instead of
smooth blends. The battle effects use the JavaScript original; the tile
painters (pkmn/kit/terrain.py) and the title-screen renderer use
this port, so the toolchain stays Python-only.

Ported 1:1 (same constants, same hash, same dither thresholds): clamp,
lerp, ease, mix, ramp, palette, bt, dither_index, rng, hash, noise, fbm
and Buf (pset/rect/blob/ring/line/poly/field/dither). One addition:
`noise`/`fbm` take an optional `period` so a field tiles seamlessly
across 16x16 map tiles.
"""
from __future__ import annotations

import math

import pygame

M32 = 0xFFFFFFFF


# ── scalar helpers ───────────────────────────────────────────────────

def clamp(v, a=0.0, b=1.0):
    return a if v < a else b if v > b else v


def lerp(a, b, u):
    return a + (b - a) * u


EASE = {
    "io": lambda u: 4 * u * u * u if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2,
    "out": lambda u: 1.0 if u >= 1 else 1 - 2 ** (-10 * u),
    "in": lambda u: 0.0 if u <= 0 else 2 ** (10 * u - 10),
    "sine": lambda u: 0.5 - 0.5 * math.cos(math.pi * u),
    "quad": lambda u: 1 - (1 - u) * (1 - u),
}


# ── colour ───────────────────────────────────────────────────────────

def mix(a, b, u):
    u = clamp(u)
    return (a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u,
            a[2] + (b[2] - a[2]) * u)


def ramp(cols, u):
    u = clamp(u) * (len(cols) - 1)
    i = min(len(cols) - 2, int(math.floor(u)))
    return mix(cols[i], cols[i + 1], u - i)


def col(c):
    return (int(c[0]) & 255, int(c[1]) & 255, int(c[2]) & 255)


def palette(cols, n):
    """`n` evenly spaced colours along the ramp through `cols`."""
    return [col(ramp(cols, i / (n - 1))) for i in range(n)]


def shade(c, amt):
    """Lighten (amt>0) toward white or darken (amt<0) toward black."""
    if amt >= 0:
        return col(mix(c, (255, 255, 255), amt))
    return col(mix(c, (0, 0, 0), -amt))


# ── ordered dither ───────────────────────────────────────────────────

BT = [(v + 0.5) / 16 for v in (0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5)]


def bt(x, y):
    return BT[((int(y) & 3) << 2) | (int(x) & 3)]


def dither_index(v, n, x, y, width=0.35):
    """Quantize v in [0,1] to one of n palette slots; the top `width` of
    each step dithers into the next slot through the Bayer matrix."""
    v = clamp(v, 0, 0.9999) * (n - 1)
    k = int(math.floor(v))
    f = v - k
    if (f - (1 - width)) / width > bt(x, y):
        k += 1
    return min(n - 1, k)


# ── randomness ───────────────────────────────────────────────────────

def _imul(a, b):
    return ((a & M32) * (b & M32)) & M32


def rng(seed):
    """mulberry32, as in codixel: returns a () -> [0,1) generator."""
    state = [seed & M32]

    def nxt():
        state[0] = (state[0] + 0x6D2B79F5) & M32
        t = state[0]
        t = _imul(t ^ (t >> 15), t | 1)
        t ^= (t + _imul(t ^ (t >> 7), t | 61)) & M32
        return ((t ^ (t >> 14)) & M32) / 4294967296
    return nxt


def hash(a, b, s=0):          # noqa: A001 - codixel's name
    h = (_imul(int(a), 374761393) + _imul(int(b), 668265263)
         + _imul(int(s), 2246822519)) & M32
    h = _imul(h ^ (h >> 13), 1274126177)
    return ((h ^ (h >> 16)) & M32) / 4294967296


def noise(x, y, s=0, period=None):
    """Smooth value noise. With `period` the lattice wraps, so the field
    repeats every `period` units in x and y (tileable)."""
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    sx, sy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    if period:
        p = int(period)
        x0, x1, y0, y1 = ix % p, (ix + 1) % p, iy % p, (iy + 1) % p
    else:
        x0, x1, y0, y1 = ix, ix + 1, iy, iy + 1
    a, b = hash(x0, y0, s), hash(x1, y0, s)
    c, d = hash(x0, y1, s), hash(x1, y1, s)
    return a + (b - a) * sx + (c - a) * sy + (a - b - c + d) * sx * sy


def fbm(x, y, oct=4, s=0, period=None):
    v, amp, f, total = 0.0, 0.5, 1.0, 0.0
    for i in range(oct):
        v += noise(x * f, y * f, s + i * 17,
                   period * f if period else None) * amp
        total += amp
        amp *= 0.5
        f *= 2
    return v / total


# ── the pixel buffer ─────────────────────────────────────────────────

class Buf:
    """codixel's Buf over a pygame surface. Colours are RGB tuples;
    `ox`/`oy` offset the buffer in world space so dither and noise
    patterns line up across neighbouring buffers."""

    def __init__(self, surf: pygame.Surface, ox=0, oy=0):
        self.s = surf
        self.w, self.h = surf.get_size()
        self.ox, self.oy = ox, oy

    def put(self, x, y, c):
        self.s.set_at((x, y), col(c))

    def get(self, x, y):
        x, y = round(x) - self.ox, round(y) - self.oy
        if 0 <= x < self.w and 0 <= y < self.h:
            return tuple(self.s.get_at((x, y)))[:3]
        return None

    def pset(self, x, y, c):
        x, y = round(x) - self.ox, round(y) - self.oy
        if 0 <= x < self.w and 0 <= y < self.h:
            self.put(x, y, c)

    def rect(self, x0, y0, x1, y1, c):
        a, b = max(round(x0) - self.ox, 0), min(round(x1) - self.ox, self.w)
        p, q = max(round(y0) - self.oy, 0), min(round(y1) - self.oy, self.h)
        for y in range(p, q):
            for x in range(a, b):
                self.put(x, y, c)

    def blob(self, cx, cy, r, color, dens=1.0, edge=0.0, sy=1.0):
        """A disc (or ellipse, sy) whose edge fades out through the Bayer
        matrix over `edge * r` pixels."""
        if r <= 0 or dens <= 0:
            return
        R = r * (1 + edge)
        x0 = max(math.floor(cx - R) - 1, self.ox)
        x1 = min(math.ceil(cx + R) + 1, self.ox + self.w - 1)
        y0 = max(math.floor(cy - R * sy) - 1, self.oy)
        y1 = min(math.ceil(cy + R * sy) + 1, self.oy + self.h - 1)
        span, lim = R - r + 1e-6, R * R
        for y in range(y0, y1 + 1):
            dy = (y + 0.5 - cy) / sy
            if dy * dy > lim:
                continue
            for x in range(x0, x1 + 1):
                dx = x + 0.5 - cx
                q = dx * dx + dy * dy
                if q > lim:
                    continue
                d = math.sqrt(q)
                den = (dens * clamp((R - d) / span) if edge > 0
                       else (dens if d <= r else 0))
                if bt(x, y) < den:
                    self.put(x - self.ox, y - self.oy, color)

    def ring(self, cx, cy, r, width, color, dens=1.0, sy=1.0):
        R = r + width
        for y in range(max(math.floor(cy - R * sy) - 1, self.oy),
                       min(math.ceil(cy + R * sy) + 1, self.oy + self.h - 1) + 1):
            dy = (y + 0.5 - cy) / sy
            for x in range(max(math.floor(cx - R) - 1, self.ox),
                           min(math.ceil(cx + R) + 1, self.ox + self.w - 1) + 1):
                dx = x + 0.5 - cx
                d = math.sqrt(dx * dx + dy * dy)
                if r <= d <= R and bt(x, y) < dens:
                    self.put(x - self.ox, y - self.oy, color)

    def line(self, x0, y0, x1, y1, color, width=1):
        n = max(1, math.ceil(max(abs(x1 - x0), abs(y1 - y0))))
        h = (width - 1) / 2
        for i in range(n + 1):
            x = x0 + (x1 - x0) * i / n
            y = y0 + (y1 - y0) * i / n
            if width <= 1:
                self.pset(x, y, color)
            else:
                self.rect(x - h, y - h, x + h + 1, y + h + 1, color)

    def poly(self, pts, color):
        y0 = max(math.floor(min(p[1] for p in pts)), self.oy)
        y1 = min(math.ceil(max(p[1] for p in pts)), self.oy + self.h - 1)
        for y in range(y0, y1 + 1):
            sy = y + 0.5
            xs = []
            for i in range(len(pts)):
                a, b = pts[i], pts[(i + 1) % len(pts)]
                if (a[1] <= sy < b[1]) or (b[1] <= sy < a[1]):
                    xs.append(a[0] + (sy - a[1]) / (b[1] - a[1]) * (b[0] - a[0]))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.rect(round(xs[i]), y, round(xs[i + 1]) + 1, y + 1, color)

    def field(self, fn, pal, width=0.35):
        """Shade every pixel from fn(wx, wy) in [0,1] (None/<=0 skips)
        onto the palette `pal`, Bayer-dithered."""
        n = len(pal)
        for y in range(self.h):
            for x in range(self.w):
                wx, wy = x + self.ox, y + self.oy
                v = fn(wx, wy)
                if v is None or v <= 0:
                    continue
                self.put(x, y, pal[dither_index(v, n, wx, wy, width)])

    def dither(self, k, color):
        """Overlay `color` on a Bayer fraction k of the pixels."""
        if k <= 0.02:
            return
        for y in range(self.h):
            for x in range(self.w):
                if bt(x + self.ox, y + self.oy) < k:
                    self.put(x, y, color)


# ── outlines and light (codixel's selout / rimLight / hue shifting) ──
# Added for sprites painted on their own surface (SRCALPHA): a one-pixel
# outline in two colours taken from the sprite's own ramp, rim light on
# the edges that face the light, and hue-shifted ramps (darker steps
# lean cool, lighter steps lean warm) instead of plain lighten/darken.

_N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _solid(s, x, y):
    w, h = s.get_size()
    return 0 <= x < w and 0 <= y < h and s.get_at((x, y))[3] > 0


def selout(surf, lit, shade, light=(-1, -1)):
    """codixel's P.selout: a new surface 2px wider and taller with a
    one-pixel outline, `lit` on the side the light comes from and
    `shade` elsewhere. The sprite moves 1px right and down."""
    w, h = surf.get_size()
    out = pygame.Surface((w + 2, h + 2), pygame.SRCALPHA)
    out.fill((0, 0, 0, 0))
    out.blit(surf, (1, 1))
    for y in range(h + 2):
        for x in range(w + 2):
            if _solid(surf, x - 1, y - 1):
                continue
            best = None
            for dx, dy in _N4:
                if _solid(surf, x - 1 + dx, y - 1 + dy):
                    d = dx * light[0] + dy * light[1]
                    best = d if best is None else max(best, d)
            if best is not None:
                out.set_at((x, y), (*col(lit if best < 0 else shade), 255))
    return out


def rim_light(surf, ramp_cols, light=(-1, -1)):
    """codixel's P.rimLight: edge pixels facing the light step one colour
    lighter along `ramp_cols` (dark to light). Call before selout."""
    w, h = surf.get_size()
    out = surf.copy()
    ramp_cols = [col(c) for c in ramp_cols]
    for y in range(h):
        for x in range(w):
            if not _solid(surf, x, y):
                continue
            if _solid(surf, x + light[0], y) and _solid(surf, x, y + light[1]):
                continue
            c = tuple(surf.get_at((x, y)))
            i = min(range(len(ramp_cols)), key=lambda k: sum(
                (a - b) ** 2 for a, b in zip(ramp_cols[k], c[:3])))
            if i + 1 < len(ramp_cols):
                out.set_at((x, y), (*ramp_cols[i + 1], c[3]))
    return out


def hue_ramp(c, n=5, shift=0.06, light=0.55, sat=0.08):
    """A ramp of `n` colours dark to light around `c`, hue-shifted: each
    darker step turns toward blue (240 deg), each lighter one toward
    yellow (60 deg), by up to `shift` of the colour wheel."""
    import colorsys
    r, g, b = (v / 255 for v in col(c))
    h, l0, s0 = colorsys.rgb_to_hls(r, g, b)

    def toward(h, target, amt):
        d = (target - h + 0.5) % 1.0 - 0.5          # shortest way round
        return (h + max(-amt, min(amt, d))) % 1.0
    out = []
    for i in range(n):
        u = i / (n - 1) - 0.5                       # -0.5 dark .. 0.5 light
        hh = toward(h, 1 / 6 if u > 0 else 2 / 3, shift * abs(u) * 2)
        ll = clamp(l0 + light * u)
        ss = clamp(s0 + sat * (0.5 - abs(u)) * 2)
        rr, gg, bb = colorsys.hls_to_rgb(hh, ll, ss)
        out.append(col((rr * 255, gg * 255, bb * 255)))
    return out
