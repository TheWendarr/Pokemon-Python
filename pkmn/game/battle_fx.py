"""Battle presentation art: painted backdrops, battler platforms and
move effects.

Backdrops are painted at art resolution (256x192, one unit = SCALE screen
pixels) and scaled up with nearest-neighbour, so they share the pixel grid
of the tiles, sprites and UI. Each biome gets a sky, a horizon layer
(hills, tree line, dunes, peaks, cave rock, open water or an indoor wall)
and a banded ground. A game can replace any biome with its own picture:

    battle/<biome>.png     e.g. battle/forest.png (256x192 or 1024x768)

and add versions of one for other places: `battle_bg: field-dry` shows
battle/field-dry.png. Where a picture is transparent, the sky above is
painted and follows the weather. The platforms take the picture's own
ground colour.

Move effects follow docs/ANIMATIONS.md. They are drawn from the sprite
sheets in pkmn/game/fx/ (rendered by tools/make_battle_fx.js with
codixel): physical moves burst on the target at the lunge's contact
frame; special moves charge on the user, then fly a projectile (or fire
a beam: water, ice, dragon, electric) and burst on the target; status
moves ring the user (or the target) with sparkles. Status conditions,
stat changes and heals have their own sheets (see `draw_sheet`). If the
sheets are missing, the procedural fallbacks below are drawn instead.
"""
from __future__ import annotations

import json
import math
import os
import random

import pygame

from .battle_timing import _BACKDROPS
from .config import LOGICAL_H, LOGICAL_W, SCALE as S
from .contract import battle_bg_base

AW, AH = LOGICAL_W // S, LOGICAL_H // S      # art resolution (256 x 192)
HORIZON = 70                                  # art-pixel row of the horizon

# Platform centres and sizes in art pixels: (cx, cy, w, h). The foe's sits
# on the far ground, the player's near the bottom (partly behind the box).
PLATFORM = {"foe": (190, 84, 104, 22), "player": (66, 136, 140, 30)}
# Double battles: two smaller platforms per side, slot 0 first. On the
# player's side the left battler (slot 0) stands further back and the
# right one (slot 1) in front.
DOUBLE_PLATFORMS = {"foe": [(222, 80, 76, 16), (164, 86, 76, 16)],
                    "player": [(48, 128, 92, 20), (112, 136, 100, 22)]}

_WATER = _BACKDROPS["water"][1]
FX_DUR = 30                                   # frames of a move effect

_cache: dict[tuple, pygame.Surface] = {}


def shade(c, k: float) -> tuple:
    """Lighten (k > 0) or darken (k < 0) a colour by fraction k."""
    if k >= 0:
        return tuple(int(v + (255 - v) * k) for v in c[:3])
    return tuple(int(v * (1 + k)) for v in c[:3])


def mix(a, b, k: float) -> tuple:
    return tuple(int(a[i] + (b[i] - a[i]) * k) for i in range(3))


# ── backdrops ────────────────────────────────────────────────────────

def backdrop(biome: str, sky, ground, *, game_dir: str | None = None,
             platforms: str | None = "single") -> pygame.Surface:
    """Full-canvas backdrop for `biome` (cached). `sky`/`ground` are the
    palette colours (weather has already recoloured the sky); `platforms`
    is "single", "double" or None."""
    key = (biome, tuple(sky), tuple(ground), game_dir, platforms)
    hit = _cache.get(key)
    if hit is not None:
        return hit
    custom = _picture(game_dir, biome)
    biome = battle_bg_base(biome)
    if custom is not None:
        out = pygame.Surface((LOGICAL_W, LOGICAL_H))
        if custom.get_at((LOGICAL_W // 2, 0))[3] < 255:    # its sky is open
            art = pygame.Surface((AW, AH))
            _open_sky(art, biome, tuple(sky), random.Random(biome))
            out.blit(pygame.transform.scale(art, (LOGICAL_W, LOGICAL_H)),
                     (0, 0))
        out.blit(custom, (0, 0))
        if platforms:
            art = pygame.Surface((AW, AH), pygame.SRCALPHA)
            _platforms(art, biome, ground, platforms)
            out.blit(pygame.transform.scale(art, (LOGICAL_W, LOGICAL_H)),
                     (0, 0))
    else:
        art = pygame.Surface((AW, AH))
        _paint(art, biome, tuple(sky), tuple(ground))
        if platforms:
            _platforms(art, biome, ground, platforms)
        out = pygame.transform.scale(art, (LOGICAL_W, LOGICAL_H))
    if len(_cache) > 32:
        _cache.clear()
    _cache[key] = out
    return out


_pictures: dict[tuple, pygame.Surface | None] = {}


def _picture(game_dir, biome):
    """The game's own picture of a backdrop at screen size, or None. A
    version without one ("field-dry") has the plain backdrop's."""
    if not game_dir:
        return None
    key = (game_dir, biome)
    if key not in _pictures:
        img = None
        for name in dict.fromkeys((biome, battle_bg_base(biome))):
            path = os.path.join(game_dir, "battle", f"{name}.png")
            if os.path.exists(path):
                try:
                    img = pygame.transform.scale(
                        pygame.image.load(path), (LOGICAL_W, LOGICAL_H))
                    break
                except pygame.error:
                    pass
        _pictures[key] = img
    return _pictures[key]


_grounds: dict[tuple, tuple] = {}


def picture_ground(biome: str, game_dir) -> tuple | None:
    """The ground colour of the game's own picture where the platforms
    stand, or None when the backdrop is painted here."""
    img = _picture(game_dir, biome)
    if img is None:
        return None
    key = (game_dir, biome)
    if key not in _grounds:
        spots = []
        for cx, cy, w, h in PLATFORM.values():
            r = pygame.Rect(0, 0, w * S // 2, h * S // 2)
            r.center = (cx * S, cy * S)
            spots.append(pygame.transform.average_color(
                img, r.clip(img.get_rect()))[:3])
        _grounds[key] = mix(*spots, 0.5)
    return _grounds[key]


def _paint(s, biome, sky, ground) -> None:
    rng = random.Random(biome)
    if biome == "cave":
        _cave(s, sky, ground, rng)
        return
    if biome == "indoor":
        _indoor(s, sky, ground)
        return
    _open_sky(s, biome, sky, rng)
    horizon = {"field": _hills, "forest": _treeline, "sand": _dunes,
               "beach": _shore, "snow": _peaks, "mountain": _peaks, "water": _sea}
    horizon.get(biome, _hills)(s, sky, ground, rng)
    if biome != "water":
        _ground(s, ground, rng, tufts=biome in ("field", "forest"))


def _open_sky(s, biome, sky, rng) -> None:
    _sky(s, sky)
    _clouds(s, sky, rng, few=biome == "sand")


def _sky(s, sky) -> None:
    """Stepped vertical gradient: deeper at the top, paler at the horizon."""
    top = shade(sky, -0.18)
    bands = 6
    for i in range(bands):
        y0 = HORIZON * i // bands
        y1 = HORIZON * (i + 1) // bands
        s.fill(mix(top, shade(sky, 0.25), i / (bands - 1)), (0, y0, AW, y1 - y0))


def _clouds(s, sky, rng, *, few=False) -> None:
    white, under = shade(sky, 0.7), shade(sky, 0.35)
    for _ in range(2 if few else 4):
        cx, cy = rng.randrange(10, AW - 30), rng.randrange(6, HORIZON - 30)
        w = rng.randrange(18, 34)
        for k in range(3):
            r = rng.randrange(4, 7)
            x = cx + k * w // 3
            pygame.draw.circle(s, white, (x, cy), r)
        s.fill(under, (cx - 4, cy + 3, w + 6, 2))
        s.fill(white, (cx - 4, cy, w + 6, 3))


def _ridge(s, color, base_y, amp, period, phase, rng, *, jag=0) -> None:
    """Fill below a wavy ridge line from x=0..AW."""
    for x in range(AW):
        y = base_y - amp * (0.5 + 0.5 * math.sin(2 * math.pi * x / period
                                                  + phase))
        if jag:
            y -= (x * 7 + int(phase * 10)) % jag
        s.fill(color, (x, int(y), 1, AH - int(y)))


def _hills(s, sky, ground, rng) -> None:
    far = mix(shade(ground, -0.05), sky, 0.45)
    near = shade(ground, -0.12)
    _ridge(s, far, HORIZON - 4, 10, 96, 0.8, rng)
    _ridge(s, near, HORIZON + 2, 6, 64, 2.1, rng)
    for _ in range(6):                                 # distant trees
        x = rng.randrange(4, AW - 4)
        y = HORIZON - rng.randrange(0, 6)
        pygame.draw.circle(s, shade(near, -0.2), (x, y), 3)


def _treeline(s, sky, ground, rng) -> None:
    far = mix(shade(ground, -0.35), sky, 0.35)
    near = shade(ground, -0.42)
    for color, base, r0 in ((far, HORIZON - 10, 9), (near, HORIZON - 2, 7)):
        x = -4
        while x < AW + 8:
            r = r0 + rng.randrange(-2, 3)
            pygame.draw.circle(s, color, (x, base), r)
            s.fill(color, (x - r, base, 2 * r, AH - base))
            x += r + rng.randrange(2, 6)


def _dunes(s, sky, ground, rng) -> None:
    far = mix(shade(ground, -0.04), sky, 0.4)
    _ridge(s, far, HORIZON - 2, 8, 120, 1.3, rng)
    for x0, w, h in ((30, 26, 16), (170, 34, 20)):     # distant mesas
        col = mix(shade(ground, -0.25), sky, 0.35)
        s.fill(col, (x0, HORIZON - h, w, h + 4))
        s.fill(shade(col, 0.12), (x0, HORIZON - h, w, 2))
    _ridge(s, shade(ground, -0.08), HORIZON + 3, 5, 80, 0.2, rng)


def _shore(s, sky, ground, rng) -> None:
    """The sea along the horizon, breaking on the near sand."""
    water, top = _WATER, HORIZON - 6
    s.fill(shade(sky, 0.4), (0, top, AW, 1))
    s.fill(water, (0, top + 1, AW, 10))
    s.fill(shade(water, 0.25), (0, top + 6, AW, 4))
    for _ in range(26):
        x, y = rng.randrange(AW), top + rng.randrange(2, 7)
        s.fill(shade(water, 0.45), (x, y, rng.randrange(3, 8), 1))
    s.fill((244, 252, 252), (0, top + 9, AW, 1))
    s.fill(shade(ground, -0.14), (0, top + 10, AW, 4))


def _peaks(s, sky, ground, rng) -> None:
    rock = mix((120, 120, 134), sky, 0.35)
    snow = shade(sky, 0.75)
    for cx, h, w in ((40, 34, 46), (120, 44, 60), (210, 30, 44)):
        pts = [(cx - w, HORIZON + 2), (cx, HORIZON - h), (cx + w, HORIZON + 2)]
        pygame.draw.polygon(s, rock, pts)
        cap = [(cx - w * 0.3, HORIZON - h * 0.7), (cx, HORIZON - h),
               (cx + w * 0.3, HORIZON - h * 0.7)]
        pygame.draw.polygon(s, snow, cap)
    _ridge(s, shade(ground, -0.1), HORIZON + 2, 4, 70, 1.0, rng)


def _sea(s, sky, water, rng) -> None:
    """Open water from the horizon down, with drifting wave dashes."""
    deep, light = shade(water, -0.18), shade(water, 0.35)
    for y in range(HORIZON, AH):
        k = (y - HORIZON) / (AH - HORIZON)
        s.fill(mix(shade(water, 0.15), deep, k), (0, y, AW, 1))
    s.fill(shade(sky, 0.4), (0, HORIZON, AW, 1))
    y, gap = HORIZON + 4, 3
    while y < AH:
        for _ in range(AW // 24):
            x = rng.randrange(0, AW)
            ln = 2 + gap
            s.fill(light, (x, y, ln, 1))
        y += gap
        gap += 1


def _ground(s, ground, rng, *, tufts=False) -> None:
    """Banded ground: rows get taller towards the viewer (perspective)."""
    y, h, i = HORIZON + 4, 2, 0
    while y < AH:
        col = shade(ground, -0.06) if i % 2 else ground
        s.fill(col, (0, y, AW, h))
        y += h
        h += 1
        i += 1
    if tufts:
        dark = shade(ground, -0.22)
        for _ in range(40):
            x, yy = rng.randrange(AW), rng.randrange(HORIZON + 8, AH)
            s.fill(dark, (x, yy, 1, 2))
            s.fill(dark, (x + 2, yy + 1, 1, 1))


def _cave(s, sky, ground, rng) -> None:
    wall, dark = shade(sky, 0.1), shade(sky, -0.35)
    s.fill(dark)
    _ridge(s, wall, HORIZON - 30, 14, 50, 0.4, rng, jag=5)
    for _ in range(12):                                # stalactites
        x = rng.randrange(AW)
        ln = rng.randrange(6, 20)
        pygame.draw.polygon(s, wall, [(x - 3, 0), (x + 3, 0), (x, ln)])
    _ground(s, ground, rng)
    for _ in range(14):                                # rubble
        x, y = rng.randrange(AW), rng.randrange(HORIZON + 6, AH)
        pygame.draw.circle(s, shade(ground, -0.25), (x, y), 2)


def _indoor(s, wall, floor) -> None:
    s.fill(wall, (0, 0, AW, HORIZON + 6))
    for x in range(0, AW, 32):                         # wall panels
        s.fill(shade(wall, -0.12), (x, 8, 1, HORIZON - 8))
    s.fill(shade(wall, 0.2), (0, 6, AW, 2))
    s.fill(shade(wall, -0.3), (0, HORIZON + 2, AW, 4))  # skirting
    _ground(s, floor, random.Random(0))
    for x in range(0, AW, 24):                         # floor boards
        s.fill(shade(floor, -0.1), (x, HORIZON + 6, 1, AH))


def platform_rects(layout: str) -> list:
    """(cx, cy, w, h) of every platform in a layout, far ones first."""
    if layout == "double":
        rects = DOUBLE_PLATFORMS["foe"] + DOUBLE_PLATFORMS["player"]
    else:
        rects = [PLATFORM["foe"], PLATFORM["player"]]
    return sorted(rects, key=lambda r: r[1])


_layer_cache: dict = {}


def platform_layer(biome: str, ground, layout: str, side: str) -> pygame.Surface:
    """One side's platforms ("foe" or "player") on a clear full-canvas
    layer, for the intro slide (1.1). Cached."""
    key = (biome, tuple(ground), layout, side)
    hit = _layer_cache.get(key)
    if hit is None:
        art = pygame.Surface((AW, AH), pygame.SRCALPHA)
        rects = (DOUBLE_PLATFORMS[side] if layout == "double"
                 else [PLATFORM[side]])
        _platforms(art, biome, ground, layout, only=rects)
        hit = _layer_cache[key] = pygame.transform.scale(
            art, (LOGICAL_W, LOGICAL_H))
    return hit


def _platforms(s, biome, ground, layout="single", only=None) -> None:
    for cx, cy, w, h in (only or platform_rects(layout)):
        r = pygame.Rect(0, 0, w, h)
        r.center = (cx, cy)
        if biome == "water":                           # foam ring on water
            pygame.draw.ellipse(s, (232, 244, 252), r)
            pygame.draw.ellipse(s, shade(ground, 0.2), r.inflate(-6, -4))
            continue
        top = shade(ground, 0.16)
        edge = shade(ground, -0.32)
        under = r.move(0, 3)
        pygame.draw.ellipse(s, edge, under)            # side / shadow
        pygame.draw.ellipse(s, edge, r)
        pygame.draw.ellipse(s, top, r.inflate(-2, -2))
        pygame.draw.ellipse(s, shade(ground, 0.04), r.inflate(-w // 3, -h // 3))


# ── effect sheets (pkmn/game/fx) ─────────────────────────────────────

FX_DIR = os.path.join(os.path.dirname(__file__), "fx")
BEAM_TYPES = ("water", "ice", "dragon", "electric")
CHARGE = 12          # special moves: frames the user charges up
TRAVEL = 16          # ...and frames the projectile flies


class Sheets:
    """Lazily loaded effect sheets. Frames are cut from the PNG strips the
    manifest (fx.json) describes, scaled up to the S grid and cached."""

    def __init__(self, folder: str = FX_DIR):
        self.folder = folder
        self.anims: dict | None = None
        self._img: dict[str, pygame.Surface] = {}
        self._frames: dict[tuple, tuple] = {}

    def _manifest(self) -> dict:
        if self.anims is None:
            try:
                with open(os.path.join(self.folder, "fx.json")) as f:
                    self.anims = json.load(f)["anims"]
            except (OSError, ValueError, KeyError):
                self.anims = {}
        return self.anims

    def has(self, name: str) -> bool:
        return name in self._manifest()

    def meta(self, name: str) -> dict:
        return self._manifest()[name]

    def length(self, name: str) -> int:
        """Game frames one pass of the animation takes."""
        a = self.meta(name)
        return a["frames"] * a["rate"]

    def frame(self, name: str, i: int, flip: tuple = (False, False)):
        """(surface, offset) of sheet frame i: the surface is cropped to its
        visible pixels and scaled by S; offset is where its top-left sits
        relative to the animation's anchor, in screen pixels."""
        key = (name, i, flip)
        hit = self._frames.get(key)
        if hit is not None:
            return hit
        a = self.meta(name)
        img = self._img.get(a["file"])
        if img is None:
            img = pygame.image.load(os.path.join(self.folder, a["file"]))
            if pygame.display.get_init() and pygame.display.get_surface():
                img = img.convert_alpha()
            self._img[a["file"]] = img
        w, h = a["w"], a["h"]
        sub = img.subsurface((a["x"] + i * w, a["y"], w, h))
        if flip[0] or flip[1]:
            sub = pygame.transform.flip(sub, *flip)
        box = sub.get_bounding_rect()
        ax, ay = a["anchor"]
        if flip[0]:
            ax = w - 1 - ax
        if flip[1]:
            ay = h - 1 - ay
        if box.w == 0:
            out = (None, (0, 0))
        else:
            crop = sub.subsurface(box)
            out = (pygame.transform.scale(crop, (box.w * S, box.h * S)),
                   ((box.x - ax) * S, (box.y - ay) * S))
        self._frames[key] = out
        return out


_sheets = Sheets()


def sheets() -> Sheets:
    return _sheets


def draw_sheet(surf, name: str, t: int, at, *, flip=(False, False),
               loop: bool = False) -> bool:
    """Draw game frame `t` of sheet animation `name` with its anchor on the
    screen point `at`. Returns False once a non-looping animation is over
    (or when the sheet is missing)."""
    sh = _sheets
    if t < 0 or not sh.has(name):
        return False
    a = sh.meta(name)
    i = t // a["rate"]
    if i >= a["frames"]:
        if not loop:
            return False
        i %= a["frames"]
    img, (ox, oy) = sh.frame(name, i, tuple(flip))
    if img is not None:
        surf.blit(img, (int(at[0]) // S * S + ox, int(at[1]) // S * S + oy))
    return True


MULTI_HIT_GAP = 10   # frames between the hits of a multi-hit move (2.4)
MISS_PAST = 16       # px past the target a missed move's burst lands


def sheet_name(fx: dict, part: str) -> str:
    """The sheet for one part of a move effect: the move's own override
    (move data `fx`, 2.5) or the type's default. Beams name the prefix;
    `_up` / `_down` is added when drawn."""
    own = (fx.get("sheets") or {}).get(part)
    if own:
        return own
    t = fx.get("type", "normal")
    return {"impact": f"impact_{t}", "charge": f"charge_{t}",
            "projectile": f"proj_{t}", "beam": f"beam_{t}"}.get(part, "")


def _uses_beam(fx: dict) -> bool:
    own = (fx.get("sheets") or {}).get("beam")
    if fx.get("category") != "special" or not fx.get("beam", True):
        return False
    if not own and fx.get("type") not in BEAM_TYPES:
        return False
    return _sheets.has(sheet_name(fx, "beam") + "_up")


def fx_timing(fx: dict) -> tuple[int, int]:
    """(duration, impact frame) of a move effect, in game frames counted
    from the lunge's contact frame. Without sheets this is the procedural
    effect's FX_DUR."""
    impact = sheet_name(fx, "impact")
    extra = (max(1, fx.get("nhits", 1)) - 1) * MULTI_HIT_GAP
    if not _sheets.has(impact):
        return FX_DUR + extra, FX_DUR // 3
    imp = _sheets.length(impact)
    cat = fx.get("category", "physical")
    if cat == "status" or fx.get("self"):
        return FX_DUR, -1
    if cat == "special":
        if _uses_beam(fx):
            name = sheet_name(fx, "beam") + "_up"
            hit = CHARGE + _sheets.meta(name)["impact"] * _sheets.meta(name)["rate"]
            return max(CHARGE + _sheets.length(name), hit + imp + extra), hit
        hit = CHARGE + TRAVEL
        return hit + imp + extra, hit
    return imp + 4 + extra, 0


# ── move effects ─────────────────────────────────────────────────────

def type_color(type_id: str) -> tuple:
    from .dialog import TYPE_PALETTE
    return TYPE_PALETTE.get(type_id or "normal", TYPE_PALETTE["normal"])[0]


def _dot(surf, color, x, y, size, alpha=255) -> None:
    """A square art pixel (or `size` of them), on the S grid."""
    px = max(1, size) * S
    x, y = int(x) // S * S, int(y) // S * S
    if alpha >= 255:
        surf.fill(color, (x - px // 2, y - px // 2, px, px))
    else:
        d = pygame.Surface((px, px), pygame.SRCALPHA)
        d.fill((*color[:3], max(0, alpha)))
        surf.blit(d, (x - px // 2, y - px // 2))


def _star(surf, color, x, y, r, alpha=255) -> None:
    """A plus-shaped sparkle with arms `r` art pixels long."""
    for i in range(-r, r + 1):
        size = 2 if i == 0 else 1
        _dot(surf, color, x + i * S, y, size, alpha)
        _dot(surf, color, x, y + i * S, size, alpha)


def _orb(surf, col, hi, x, y, r) -> None:
    """A round projectile on the pixel grid: dark rim, colour, bright core."""
    x, y = int(x) // S * S, int(y) // S * S
    pygame.draw.circle(surf, shade(col, -0.4), (x, y), (r + 1) * S)
    pygame.draw.circle(surf, col, (x, y), r * S)
    pygame.draw.circle(surf, hi, (x - S, y - S), max(1, r - 2) * S)


def draw_move_fx(surf, fx: dict, t: int, src, dst) -> None:
    """Draw frame `t` (0..fx_timing(fx)[0]) of a move effect from the
    user's centre `src` to the target's centre `dst`.
    fx = {type, category, self, miss?, beam?}."""
    cat = fx.get("category", "physical")
    if cat == "status" or fx.get("self"):
        if fx.get("kind"):
            _status_move_fx(surf, fx, t, src, dst)
        else:
            _procedural_move_fx(surf, fx, t, src, dst)
        return
    if not _sheets.has(sheet_name(fx, "impact")):
        _procedural_move_fx(surf, fx, t, src, dst)
    elif fx.get("immune"):                 # no effect: faded, and it fizzles
        layer = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        _sheet_move_fx(layer, fx, t, src, dst)
        layer.set_alpha(128)
        surf.blit(layer, (0, 0))
    else:
        _sheet_move_fx(surf, fx, t, src, dst)


def _sheet_move_fx(surf, fx, t, src, dst) -> None:
    cat = fx.get("category", "physical")
    leftward = dst[0] < src[0]          # the foe attacking the player
    _dur, hit = fx_timing(fx)
    if cat == "special":
        draw_sheet(surf, sheet_name(fx, "charge"), t, src)
        if _uses_beam(fx):
            name = sheet_name(fx, "beam") + ("_down" if leftward else "_up")
            if t >= CHARGE:
                draw_sheet(surf, name, t - CHARGE, src)
        elif CHARGE <= t < hit + (8 if fx.get("miss") else 0):
            k = (t - CHARGE) / TRAVEL   # > 1 on a miss: flies on past
            x = src[0] + (dst[0] - src[0]) * k
            y = src[1] + (dst[1] - src[1]) * k - math.sin(math.pi * min(1, k)) * 10 * S
            draw_sheet(surf, sheet_name(fx, "projectile"), t - CHARGE, (x, y),
                       flip=(leftward, leftward), loop=True)
    impact = sheet_name(fx, "impact")
    if fx.get("miss"):                  # the burst lands past the target
        past = (-1 if leftward else 1) * MISS_PAST * S
        draw_sheet(surf, impact, t - hit, (dst[0] + past, dst[1] - 4 * S),
                   flip=(leftward, False))
        return
    for i in range(max(1, fx.get("nhits", 1))):     # once per hit (2.4)
        since = t - hit - i * MULTI_HIT_GAP
        at = dst
        if fx.get("immune"):            # no effect: the burst drops away
            at = (dst[0], dst[1] + max(0, since) * S)
        draw_sheet(surf, impact, since, at, flip=(leftward, False))


def _procedural_move_fx(surf, fx: dict, t: int, src, dst) -> None:
    col = type_color(fx.get("type", "normal"))
    hi = shade(col, 0.55)
    k = t / FX_DUR
    rng = random.Random(fx.get("seed", 0))
    cat = fx.get("category", "physical")
    if cat == "status" or fx.get("self"):
        cx, cy = src if fx.get("self") else dst
        alpha = int(255 * min(1.0, 2.5 * (1 - k)))
        for i in range(8):                             # rising sparkles
            a = 2 * math.pi * i / 8 + k * 4
            rad = (20 + 8 * math.sin(k * math.pi)) * S
            y = cy + 16 * S - k * 36 * S - (i % 3) * 5 * S
            x = cx + math.cos(a) * rad
            if (i + t // 3) % 2:
                _star(surf, hi, x, y + math.sin(a) * 5 * S, 2, alpha)
            else:
                _dot(surf, col, x, y + math.sin(a) * 5 * S, 2, alpha)
        return
    if cat == "special":                               # projectile + trail
        travel = min(1.0, k / 0.6)
        for i in range(8, 0, -1):                      # trail, oldest first
            p = travel - i * 0.05
            if 0 <= p <= 1 and travel < 1:
                x = src[0] + (dst[0] - src[0]) * p
                y = (src[1] + (dst[1] - src[1]) * p
                     - math.sin(math.pi * p) * 16 * S)
                j = rng.randrange(-2, 3) * S
                _dot(surf, col if i % 2 else hi, x + j, y - j,
                     3 if i < 4 else 2, 255 - i * 20)
        if travel < 1:
            x = src[0] + (dst[0] - src[0]) * travel
            y = (src[1] + (dst[1] - src[1]) * travel
                 - math.sin(math.pi * travel) * 16 * S)
            _orb(surf, col, hi, x, y, 4)
        else:                                          # splash on arrival
            _burst(surf, dst, (k - 0.6) / 0.4, col, hi, rng)
        return
    if k < 0.45:                                       # physical: slashes
        _slashes(surf, dst, k / 0.45, col)
    if k > 0.3:                                        # ...then the impact
        _burst(surf, dst, (k - 0.3) / 0.7, col, hi, rng)


_CLOUDS = {"sleep": "cloud_spore", "paralysis": "cloud_spore",
           "poison": "cloud_poison", "toxic": "cloud_poison"}


def _status_move_fx(surf, fx: dict, t: int, src, dst) -> None:
    """2.3: a status move's effect by what it does. The outline pulses
    (boost, heal) and the target's droop (drop) are drawn on the battler
    itself; the sky crossfade of a weather move by the backdrop."""
    kind = fx["kind"]
    col = type_color(fx.get("type", "normal"))
    on_user = kind in ("boost", "heal", "protect", "weather")
    cx, cy = src if on_user or fx.get("self") else dst
    if kind in ("boost", "drop"):
        name = "stat_up" if kind == "boost" else "stat_down"
        for dx, dt in ((-14, 0), (0, 6), (14, 3)):
            draw_sheet(surf, name, t + dt, (cx + dx * S, cy + 14 * S), loop=True)
    elif kind == "inflict":
        status = fx.get("status") or ""
        cloud = _CLOUDS.get(status, "cloud_dark")
        if fx.get("type") == "poison":
            cloud = "cloud_poison"
        elif fx.get("type") in ("grass", "bug"):
            cloud = "cloud_spore"
        cloud = (fx.get("sheets") or {}).get("status") or cloud
        if not draw_sheet(surf, cloud, t, (cx, cy - 6 * S)):
            _procedural_move_fx(surf, {**fx, "kind": None}, t, src, dst)
    elif kind == "heal":
        draw_sheet(surf, "heal", t, (cx, cy + 18 * S))
        for i in range(6):                         # green-white spiral
            u = (t - i * 3) / 24
            if 0 <= u < 1:
                a = u * 2 * math.pi * 1.5 + i * math.pi / 3
                x = cx + math.cos(a) * (18 - 6 * u) * S
                y = cy + (16 - 40 * u) * S
                _star(surf, (220, 255, 220) if i % 2 else (120, 230, 140),
                      x, y, 1 if u > 0.6 else 2)
    elif kind == "protect":
        _hex_bubble(surf, (cx, cy), t, shade(col, 0.5))
    elif kind == "weather":
        return


def _hex_bubble(surf, c, t, col) -> None:
    """Protect: a hex bubble expands (0-6), holds (6-14) and breaks into
    sparkles (14-20)."""
    if t >= 20:
        return
    r = 30 * S * (min(1.0, t / 6) ** 0.5)
    if t < 14:
        pts = [(c[0] + math.cos(math.pi / 3 * i + math.pi / 6) * r,
                c[1] + math.sin(math.pi / 3 * i + math.pi / 6) * r)
               for i in range(6)]
        layer = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
        pygame.draw.polygon(layer, (*col, 60), pts)
        pygame.draw.polygon(layer, (*col, 220), pts, S)
        for i in range(6):                          # the inner hex lines
            pygame.draw.line(layer, (*col, 110), c, pts[i], max(1, S // 2))
        surf.blit(layer, (0, 0))
        return
    for i in range(6):
        a = math.pi / 3 * i + math.pi / 6
        arm = max(0, 3 - (t - 14) // 2)
        if arm:
            _star(surf, (255, 255, 255), c[0] + math.cos(a) * r,
                  c[1] + math.sin(a) * r, arm)


def _slashes(surf, c, k, col) -> None:
    """Three diagonal streaks drawn across the target, then fading."""
    alpha = 255 if k < 0.6 else int(255 * (1 - (k - 0.6) / 0.4))
    n = int(9 * min(1.0, k / 0.6))
    for off in (-12, 0, 12):
        for j in range(n):
            x = c[0] + (off + j * 3 - 12) * S
            y = c[1] + (j * 3 - 12 - off // 2) * S
            _dot(surf, shade(col, -0.3), x + S, y + S, 2, alpha)
            _dot(surf, (255, 255, 255) if j % 3 else shade(col, 0.6),
                 x, y, 2, alpha)


def _burst(surf, c, k, col, hi, rng) -> None:
    """An impact star: rays shoot out and fade, with a bright core."""
    alpha = int(255 * min(1.0, 1.6 * (1 - k)))
    n = 8
    for i in range(n):
        a = 2 * math.pi * i / n + rng.random() * 0.3
        for step in range(3):
            r = (8 + 24 * k + step * 5) * S
            x, y = c[0] + math.cos(a) * r, c[1] + math.sin(a) * r
            _dot(surf, shade(col, -0.35), x + S, y + S, 3 - step, alpha)
            _dot(surf, hi if step == 0 else col, x, y, 3 - step, alpha)
    if k < 0.4:                                        # bright core
        r = int((1 - k / 0.4) * 5) + 2
        _star(surf, hi, c[0], c[1], r + 1, 220)
        _star(surf, (255, 255, 255), c[0], c[1], r, 255)
