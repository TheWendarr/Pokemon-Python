"""Things that stand on a map and are not tiles: trees, houses, lamps,
arches. They are sorted with the people by where they touch the ground, so
whoever is behind a house is hidden by it and whoever is in front is not.

A game lists its pictures in `scenery.json`, cut from one sheet:

    {"image": "scenery.png", "art": {
        "oak":  {"at": [0, 0, 48, 64]},
        "lamp": {"at": [48, 0, 16, 48], "lit": [64, 0],
                 "lights": [[0, -40, 44, "#ffd890", 0.9]]},
        "flag": {"at": [80, 0, 16, 32], "frames": 3, "ms": 160,
                 "order": [0, 1, 2, 1]}}}

    at      x, y, w, h on the sheet, in art pixels; frames lie side by side
    base    the point of the picture that touches the ground (default: the
            middle of the bottom edge)
    flat    true: lies on the ground (a shadow, a rug), under everyone
    frames, ms, order    animation; `order` lists the frames it goes through
    drift   true: pieces of this art are out of step with each other
    lit     x, y on the sheet of the same picture after dark: whatever
            differs from the day picture shines through the night
    lights  [dx, dy, radius, colour, strength] from the ground point: how
            far a lamp lights up the night around it

A map places one with a `scenery` object: a point (in pixels, so off the
tile grid if need be) where the thing touches the ground, and `art`. Being
in the way is not its business: collision stays with the tiles.
"""
from __future__ import annotations

import functools
import json
import os
from dataclasses import dataclass

import numpy as np
import pygame

from .config import BASE_TILE, SCALE, TILE

FILE = "scenery.json"
BUCKET = 128                    # art px: a map's pieces are kept by areas
LIT_PHASES = ("evening", "night")
REACH = 6                       # tiles a piece may hang over the edge of its map
WARMTH = 0.5                    # how much of a lamp's colour is in its light
EMBER = 60                      # and how much red it lays on what has none, or grass turns lime


@dataclass(frozen=True)
class Art:
    name: str
    at: tuple
    base: tuple
    flat: bool = False
    frames: int = 1
    ms: int = 200
    order: tuple = (0,)
    drift: bool = False
    lit: tuple | None = None
    lights: tuple = ()          # (dx, dy, radius, (r, g, b), strength)

    @property
    def size(self) -> tuple:
        return self.at[2], self.at[3]


@dataclass(frozen=True)
class Piece:
    """One thing on one map. `rect` and `foot` are in art pixels."""
    art: Art
    x: int
    y: int
    rect: tuple                 # x0, y0, x1, y1 of its picture
    foot: int                   # who stands above this line is behind it
    z: int = 0
    flip: bool = False
    visible_if: str = ""
    visible_unless: str = ""


def _colour(c) -> tuple:
    return tuple(pygame.Color(c))[:3] if isinstance(c, str) else tuple(c)[:3]


def read_art(name: str, spec: dict) -> Art:
    """One entry of scenery.json. Raises ValueError for one that is wrong."""
    unknown = set(spec) - ART_KEYS
    if unknown:
        raise ValueError(f"{name}: unknown {sorted(unknown)}")
    at = tuple(int(v) for v in spec.get("at") or ())
    if len(at) != 4 or min(at[2:]) < 1 or min(at[:2]) < 0:
        raise ValueError(f"{name}: `at` is not [x, y, w, h]")
    frames = max(1, int(spec.get("frames", 1)))
    order = tuple(int(i) for i in spec.get("order") or range(frames))
    if not all(0 <= i < frames for i in order):
        raise ValueError(f"{name}: `order` names a frame it doesn't have")
    base = spec.get("base") or (at[2] // 2, at[3])
    return Art(name, at, (int(base[0]), int(base[1])), bool(spec.get("flat")),
               frames, max(1, int(spec.get("ms", 200))), order,
               bool(spec.get("drift")),
               tuple(int(v) for v in spec["lit"]) if spec.get("lit") else None,
               tuple((int(dx), int(dy), int(r), _colour(c), float(s))
                     for dx, dy, r, c, s in spec.get("lights") or ()))


ART_KEYS = {"at", "base", "flat", "frames", "ms", "order", "drift", "lit",
            "lights"}


class Atlas:
    """The game's scenery pictures, scaled the first time each is drawn."""

    def __init__(self, root: str):
        with open(os.path.join(root, FILE), encoding="utf-8") as f:
            spec = json.load(f)
        self.path = os.path.join(root, spec.get("image", "scenery.png"))
        self.art = {n: read_art(n, s) for n, s in (spec.get("art") or {}).items()}
        self._sheet = None
        self._cut: dict = {}

    @property
    def sheet(self) -> pygame.Surface:
        if self._sheet is None:
            self._sheet = pygame.image.load(self.path).convert_alpha()
        return self._sheet

    def _pixels(self, art: Art, frame: int, lit: bool) -> pygame.Surface:
        x, y, w, h = art.at
        if lit:
            x, y = art.lit
        return self.sheet.subsurface((x + frame * w, y, w, h))

    def image(self, art: Art, frame: int = 0, flip: bool = False,
              lit: bool = False) -> pygame.Surface:
        """The picture at screen size."""
        key = art.name, frame, flip, lit
        if key not in self._cut:
            self._cut[key] = _fast(_grown(self._pixels(art, frame, lit), flip))
        return self._cut[key]

    def glow(self, art: Art, frame: int = 0, flip: bool = False) -> pygame.Surface:
        """What shines after dark: white where the lit picture differs."""
        key = art.name, frame, flip, "glow"
        if key not in self._cut:
            day, night = (_numbers(self._pixels(art, frame, lit)) for lit in (False, True))
            shines = (day != night).any(axis=-1, keepdims=True)
            self._cut[key] = pygame.transform.flip(
                _picture(np.repeat(shines * 255, 4, axis=-1)), flip, False)
        return self._cut[key]


def _numbers(img: pygame.Surface):
    """A picture as [x][y][red, green, blue, alpha]."""
    return np.dstack([pygame.surfarray.array3d(img), pygame.surfarray.array_alpha(img)])


def _picture(rgba) -> pygame.Surface:
    """[x][y][channel] numbers as a picture at screen size."""
    w, h = rgba.shape[:2]
    data = np.rint(rgba).astype(np.uint8).swapaxes(0, 1).tobytes()
    img = pygame.image.frombuffer(data, (w, h), "RGBA").convert_alpha()
    return pygame.transform.scale(img, (w * SCALE, h * SCALE))


def _grown(img: pygame.Surface, flip: bool) -> pygame.Surface:
    w, h = img.get_size()
    out = pygame.transform.scale(img, (w * SCALE, h * SCALE))
    return pygame.transform.flip(out, True, False) if flip else out


def _fast(img: pygame.Surface) -> pygame.Surface:
    """A picture without half-clear pixels draws faster with a clear colour."""
    alpha = pygame.surfarray.array_alpha(img)
    if ((alpha != 0) & (alpha != 255)).any():
        return img
    key = (255, 0, 254)
    out = pygame.Surface(img.get_size())
    out.fill(key)
    out.blit(img, (0, 0))
    out = out.convert()
    out.set_colorkey(key, pygame.RLEACCEL)
    return out


@functools.lru_cache(maxsize=16)
def _atlas(root: str, stamp: tuple) -> Atlas:
    return Atlas(root)


def atlas(root: str) -> Atlas | None:
    """The game's pictures, or None for a game without scenery.json."""
    if not os.path.isfile(os.path.join(root, FILE)):
        return None
    stamp = [os.stat(p) for f in (FILE, "scenery.png")
             if os.path.isfile(p := os.path.join(root, f))]
    return _atlas(root, tuple((st.st_mtime_ns, st.st_size) for st in stamp))


def place(pictures: Atlas | None, obj) -> Piece:
    """A `scenery` object of a map as a Piece."""
    p = obj.properties
    name = p.get("art", "")
    art = pictures.art.get(name) if pictures else None
    if art is None:
        raise ValueError(f"no scenery art {name!r}")
    x, y, flip = round(obj.x), round(obj.y), bool(p.get("flip"))
    w, h = art.size
    left = x - (w - art.base[0] if flip else art.base[0])
    top = y - art.base[1]
    return Piece(art, x, y, (left, top, left + w, top + h),
                 y + int(p.get("depth", 0) or 0), int(p.get("z", 0) or 0),
                 flip, p.get("visible_if", ""), p.get("visible_unless", ""))


class Stand:
    """The pieces of one map, by area so that a view finds its own fast."""

    def __init__(self, pieces):
        self.pieces = list(pieces)
        self._by: dict = {}
        for p in self.pieces:
            x0, y0, x1, y1 = p.rect
            for a, b, r, *_ in p.art.lights:       # its light reaches further
                x0, y0 = min(x0, p.x + a - r), min(y0, p.y + b - r)
                x1, y1 = max(x1, p.x + a + r), max(y1, p.y + b + r)
            for by in range(y0 // BUCKET, (y1 - 1) // BUCKET + 1):
                for bx in range(x0 // BUCKET, (x1 - 1) // BUCKET + 1):
                    self._by.setdefault((bx, by), []).append(p)

    def within(self, x0: int, y0: int, x1: int, y1: int):
        """The pieces that may show in a rectangle of art pixels."""
        found = {}
        for by in range(y0 // BUCKET, y1 // BUCKET + 1):
            for bx in range(x0 // BUCKET, x1 // BUCKET + 1):
                for p in self._by.get((bx, by), ()):
                    found[id(p)] = p
        return found.values()


def seen(piece: Piece, flags) -> bool:
    return not (piece.visible_if and piece.visible_if not in flags
                or piece.visible_unless and piece.visible_unless in flags)


def frame_of(piece: Piece, now: int) -> int:
    art = piece.art
    if art.frames == 1:
        return 0
    step = now // art.ms + ((piece.x * 7 + piece.y * 13) if art.drift else 0)
    return art.order[step % len(art.order)]


class View:
    """The scenery on screen in one frame: `flat` and `above` are drawn
    before and after everyone, `standing` [(foot, spot)] is sorted in with
    the people. A spot is (image, x, y, its glow after dark or None).
    Screen pixels throughout, `foot` in map pixels.

    `glows` fills up as things are drawn: a lit window shines through the
    night, but not through whoever stands in front of it, so whatever is
    drawn later has to `cover` it."""

    def __init__(self, maps, cam: tuple, size: tuple, flags, *, now: int = 0,
                 player_z: int = 0, dark: bool = False):
        """`maps`: [(TileMap, ox, oy)], the maps in view and the tile each
        one's corner lies at."""
        self.flat, self.above, self.standing = [], [], []
        self.glows, self.lights, self._own = [], [], set()
        cx, cy = cam
        for tm, ox, oy in maps:
            if not tm.scenery.pieces:
                continue
            dx, dy = ox * TILE - cx, oy * TILE - cy
            x0, y0 = -dx // SCALE, -dy // SCALE
            for p in tm.scenery.within(x0, y0, x0 + size[0] // SCALE + 1,
                                       y0 + size[1] // SCALE + 1):
                if (p.visible_if or p.visible_unless) and not seen(p, flags):
                    continue
                self._add(tm.pictures, p, dx, dy, oy, now, player_z, dark, size)

    def _add(self, pictures, p, dx, dy, oy, now, player_z, dark, size):
        art = p.art
        if dark:
            for lx, ly, r, colour, strength in art.lights:
                self.lights.append((dx + (p.x + (-lx if p.flip else lx)) * SCALE,
                                    dy + (p.y + ly) * SCALE, r, colour, strength))
        sx, sy = dx + p.rect[0] * SCALE, dy + p.rect[1] * SCALE
        if sx >= size[0] or sy >= size[1] or dx + p.rect[2] * SCALE <= 0 \
                or dy + p.rect[3] * SCALE <= 0:
            return
        i, lit = frame_of(p, now), dark and art.lit is not None
        spot = (pictures.image(art, i, p.flip, lit), sx, sy,
                pictures.glow(art, i, p.flip) if lit else None)
        if p.z > player_z:                  # a deck or a roof overhead
            self.above.append((p.z, p.foot, spot))
        elif art.flat or p.z < player_z:
            self.flat.append((p.z, p.foot, spot))
        else:
            self.standing.append((oy * TILE + p.foot * SCALE, spot))

    def draw(self, surf, spot: tuple) -> None:
        img, x, y, glow = spot
        surf.blit(img, (x, y))
        self.cover(img, x, y)
        if glow is not None:
            self.glows.append([glow, x, y])

    def draw_flat(self, surf) -> None:
        for *_, spot in sorted(self.flat, key=lambda e: e[:2]):
            self.draw(surf, spot)

    def draw_above(self, surf) -> None:
        for *_, spot in sorted(self.above, key=lambda e: e[:2]):
            self.draw(surf, spot)

    def cover(self, img: pygame.Surface, x: int, y: int) -> None:
        """`img` was drawn at x, y: what shone there is behind it now."""
        if not self.glows:
            return
        box = img.get_rect(topleft=(x, y))
        for i, (glow, gx, gy) in enumerate(self.glows):
            if box.colliderect(glow.get_rect(topleft=(gx, gy))):
                if i not in self._own:            # the picture itself stays whole
                    self._own.add(i)
                    glow = self.glows[i][0] = glow.copy()
                glow.blit(_shade(img), (x - gx, y - gy),
                          special_flags=pygame.BLEND_RGBA_SUB)


# ── the dark, and what lights it ─────────────────────────────────────

@functools.lru_cache(maxsize=256)
def _shade(img: pygame.Surface) -> pygame.Surface:
    """The shape of a picture, in white."""
    return pygame.mask.from_surface(img).to_surface(
        setcolor=(255, 255, 255, 255), unsetcolor=(0, 0, 0, 0))


@functools.lru_cache(maxsize=128)
def _pool(radius: int, colour: tuple, strength: float, tint: tuple) -> tuple:
    """A round pool of light that fades out evenly, on the art's pixel grid:
    (what it takes off the veil of the hour, the colour it leaves things,
    the glow it lays on them)."""
    at = (np.arange(2 * radius) + 0.5 - radius) / radius
    far = np.minimum(1, np.hypot(at[:, None], at[None, :]))
    r, g, b, alpha = tint
    dark = min(1.0, 1.15 - (0.3 * r + 0.59 * g + 0.11 * b) / 222)   # dusk isn't night
    k = (1 - far * far) ** 2 * min(1.0, strength) * dark     # most in the middle
    none = np.zeros_like(k)
    thin = np.stack([none, none, none, k * alpha], axis=-1)
    top = max(colour) or 1
    warm = np.stack([255 - k * WARMTH * 255 * (1 - c / top) for c in colour]
                    + [none + 255], axis=-1)
    low = min(colour)                       # a white lamp has no glow of its own
    glow = np.stack([k * EMBER * (c - low) / (top - low or 1) * (0.6 if i == 1 else 1)
                     for i, c in enumerate(colour)] + [none + 255], axis=-1)
    return _picture(thin), _picture(warm), _picture(glow)


@functools.lru_cache(maxsize=2)
def _sheets(size: tuple) -> tuple:
    """Screen-sized pictures to work on, kept: a new one costs more than all
    that is drawn on it. (the veil of the hour, the warmth, the glow)"""
    return pygame.Surface(size, pygame.SRCALPHA), pygame.Surface(size), pygame.Surface(size)


def darken(surf, tint: tuple, view: View) -> None:
    """The colour of the hour over the whole screen, thinner where a lamp
    or a lit window shines. Light takes the night away and turns what it
    falls on toward its own colour. Ten lamps do no more than one: never
    more blue than by day, and at most EMBER more red."""
    veil, warmth, ember = _sheets(surf.get_size())
    veil.fill(tint)
    pools = [(_pool(r, colour, strength, tuple(tint)), x - r * SCALE, y - r * SCALE)
             for x, y, r, colour, strength in view.lights]
    lit = pygame.Rect(0, 0, 0, 0)
    for (thin, *_), x, y in pools:
        box = veil.blit(thin, (x, y), special_flags=pygame.BLEND_RGBA_SUB)
        lit = lit.union(box) if lit else box
    for img, x, y in view.glows:
        veil.blit(img, (x, y), special_flags=pygame.BLEND_RGBA_SUB)
    surf.blit(veil, (0, 0))
    if not lit:
        return
    warmth.fill((255, 255, 255), lit)
    ember.fill((0, 0, 0), lit)
    for (_, warm, glow), x, y in pools:
        warmth.blit(warm, (x, y), special_flags=pygame.BLEND_RGB_MIN)
        ember.blit(glow, (x, y), special_flags=pygame.BLEND_RGB_MAX)
    for img, x, y in view.glows:                      # has its own colour
        warmth.blit(img, (x, y))
        ember.blit(img, (x, y), special_flags=pygame.BLEND_RGB_SUB)
    surf.blit(warmth, lit, lit, special_flags=pygame.BLEND_RGB_MULT)
    surf.blit(ember, lit, lit, special_flags=pygame.BLEND_RGB_ADD)


def miniature(tm, out: pygame.Surface) -> None:
    """A map's scenery on its picture of one pixel to a tile (regionmap)."""
    for p in sorted(tm.scenery.pieces, key=lambda p: p.foot):
        if p.art.flat or p.visible_if:
            continue
        x0, y0, x1, y1 = p.rect
        r = pygame.Rect(x0 // BASE_TILE, y0 // BASE_TILE, 0, 0)
        r.width = max(1, round((x1 - x0) / BASE_TILE))
        r.height = max(1, round((y1 - y0) / BASE_TILE))
        img = tm.pictures._pixels(p.art, 0, False)
        out.blit(pygame.transform.smoothscale(img.copy(), r.size), r)
