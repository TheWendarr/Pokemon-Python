"""Procedural 16x16 pixel-art item icons for the bag and battle menus.

Every icon is drawn from the item's data (ball, medicine, revive, berry,
X item, TM, stone, key item, ...) on a 16x16 grid and scaled up with
nearest-neighbour, so no image files are needed and any item in the
dataset gets a sensible picture."""
from __future__ import annotations

import pygame

from ..dialog import TYPE_PALETTE

OUT = (24, 24, 32)
_cache: dict = {}


def _hue(name: str, s=70, v=90) -> tuple:
    h = sum(ord(c) * (i + 3) for i, c in enumerate(name)) % 360
    c = pygame.Color(0)
    c.hsva = (h, s, v, 100)
    return (c.r, c.g, c.b)


def _dark(c, k=0.6):
    return tuple(int(v * k) for v in c[:3])


def _light(c, k=0.45):
    return tuple(int(v + (255 - v) * k) for v in c[:3])


# ── painters (draw on a 16x16 SRCALPHA surface) ──────────────────────
_BALLS = {
    "poke-ball": ((220, 48, 48), None), "great-ball": ((56, 104, 216), (224, 64, 64)),
    "ultra-ball": ((40, 40, 48), (240, 200, 48)), "master-ball": ((132, 64, 176), (232, 96, 176)),
    "safari-ball": ((112, 152, 72), (200, 176, 96)), "net-ball": ((64, 176, 200), (40, 40, 48)),
    "dive-ball": ((56, 120, 216), (120, 200, 248)), "nest-ball": ((120, 176, 56), (240, 200, 72)),
    "repeat-ball": ((232, 120, 40), (248, 208, 64)), "timer-ball": ((232, 232, 232), (216, 64, 48)),
    "luxury-ball": ((40, 40, 48), (216, 64, 48)), "premier-ball": ((240, 240, 240), (216, 64, 48)),
    "dusk-ball": ((40, 96, 56), (232, 120, 48)), "heal-ball": ((240, 136, 184), (240, 240, 240)),
    "quick-ball": ((72, 152, 224), (248, 216, 64)),
}


def ball_color(item_id) -> tuple:
    """The colour of a ball's upper half."""
    return _BALLS.get(item_id, (_hue(item_id), None))[0]


def _ball(s, item_id):
    top, mark = _BALLS.get(item_id, (_hue(item_id), None))
    pygame.draw.circle(s, OUT, (8, 8), 7)
    pygame.draw.circle(s, (236, 236, 240), (8, 8), 6)
    clip = s.get_clip()
    s.set_clip(pygame.Rect(0, 0, 16, 8))
    pygame.draw.circle(s, top, (8, 8), 6)
    s.set_clip(clip)
    if mark:
        s.set_at((5, 4), mark); s.set_at((6, 4), mark)
        s.set_at((10, 4), mark); s.set_at((11, 4), mark)
    pygame.draw.line(s, OUT, (1, 8), (14, 8))
    pygame.draw.circle(s, OUT, (8, 8), 2)
    s.set_at((8, 8), (250, 250, 250))
    s.set_at((5, 3), _light(top, 0.7))                    # shine


def _bottle(s, body, cap=(150, 160, 176), label=None):
    """Spray bottle: nozzle, cap, rounded body, optional label stripe."""
    pygame.draw.rect(s, OUT, (6, 1, 4, 3))
    pygame.draw.rect(s, cap, (7, 2, 2, 1))
    pygame.draw.rect(s, OUT, (4, 3, 8, 3))
    pygame.draw.rect(s, cap, (5, 4, 6, 1))
    pygame.draw.rect(s, OUT, (3, 5, 10, 10), border_radius=2)
    pygame.draw.rect(s, body, (4, 6, 8, 8), border_radius=1)
    pygame.draw.line(s, _light(body), (5, 7), (5, 12))
    pygame.draw.line(s, _dark(body), (11, 8), (11, 13))
    if label:
        pygame.draw.rect(s, label, (4, 9, 8, 2))


def _medicine(s, item_id, it):
    if it.heal == -1 and it.cures:                         # full restore
        _bottle(s, (64, 184, 112), label=(248, 216, 72))
    elif it.heal == -1:
        _bottle(s, (240, 200, 64), label=(250, 250, 250))
    elif it.heal >= 120:
        _bottle(s, (232, 96, 168), label=(250, 250, 250))
    elif it.heal >= 50:
        _bottle(s, (240, 136, 56), label=(250, 250, 250))
    elif it.heal:
        _bottle(s, (148, 92, 208), label=(250, 250, 250))
    else:                                                   # status cures
        col = {"poison": (120, 200, 72), "paralysis": (240, 208, 64),
               "burn": (232, 96, 64), "freeze": (120, 200, 240),
               "sleep": (160, 128, 216)}
        c = (248, 224, 96) if "all" in it.cures else \
            col.get(it.cures[0] if it.cures else "", (200, 200, 120))
        _bottle(s, c, cap=(232, 232, 236))


def _revive(s, item_id, it):
    big = it.revive >= 1.0
    gold, rim = (248, 216, 72), (176, 120, 24)
    pts = [(8, 1), (14, 8), (8, 15), (2, 8)] if big else \
          [(8, 3), (13, 8), (8, 13), (3, 8)]
    pygame.draw.polygon(s, OUT, pts)
    inner = [(x + (1 if x < 8 else -1 if x > 8 else 0),
              y + (1 if y < 8 else -1 if y > 8 else 0)) for x, y in pts]
    pygame.draw.polygon(s, gold, inner)
    pygame.draw.line(s, rim, (8, inner[0][1] + 1), (8, inner[2][1] - 1))
    s.set_at((7, 6), (255, 250, 220))


def _berry(s, item_id, it):
    c = _hue(item_id, 75, 85)
    pygame.draw.circle(s, OUT, (8, 10), 5)
    pygame.draw.circle(s, c, (8, 10), 4)
    s.set_at((6, 8), _light(c, 0.6))
    pygame.draw.line(s, (40, 96, 40), (8, 5), (8, 3))
    pygame.draw.polygon(s, (72, 168, 72), [(8, 4), (12, 2), (11, 5)])


def _x_item(s, item_id, it):
    c = (64, 136, 216) if it.guard else (232, 176, 56) if it.crit \
        else (216, 72, 64)
    pygame.draw.rect(s, OUT, (3, 2, 10, 13), border_radius=1)
    pygame.draw.rect(s, c, (4, 3, 8, 11))
    pygame.draw.rect(s, (60, 60, 72), (4, 3, 8, 2))
    for i in range(4):                                     # the X
        s.set_at((6 + i, 7 + i), (250, 250, 250))
        s.set_at((9 - i, 7 + i), (250, 250, 250))


def _disc(s, color):
    pygame.draw.circle(s, OUT, (8, 8), 7)
    pygame.draw.circle(s, color, (8, 8), 6)
    pygame.draw.circle(s, _light(color, 0.5), (8, 8), 4, 1)
    pygame.draw.circle(s, OUT, (8, 8), 2)
    pygame.draw.circle(s, (220, 220, 228), (8, 8), 1)
    s.set_at((5, 4), (255, 255, 255))


_STONES = {"fire-stone": (232, 88, 48), "water-stone": (64, 128, 232),
           "thunder-stone": (240, 208, 48), "leaf-stone": (80, 184, 72),
           "moon-stone": (120, 112, 140), "sun-stone": (248, 152, 40),
           "shiny-stone": (232, 232, 248), "dusk-stone": (72, 48, 96),
           "dawn-stone": (120, 200, 200), "oval-stone": (240, 236, 220)}


def _stone(s, item_id):
    c = _STONES.get(item_id, _hue(item_id))
    pts = [(5, 3), (11, 3), (14, 8), (10, 14), (5, 14), (2, 8)]
    pygame.draw.polygon(s, OUT, pts)
    pygame.draw.polygon(s, c, [(6, 4), (10, 4), (13, 8), (9, 13), (6, 13), (3, 8)])
    pygame.draw.line(s, _light(c, 0.6), (6, 5), (4, 8))
    pygame.draw.line(s, _dark(c), (12, 8), (9, 12))


def _rod(s, item_id):
    c = {"old-rod": (150, 104, 56), "good-rod": (72, 120, 200),
         "super-rod": (200, 64, 64)}.get(item_id, (150, 104, 56))
    pygame.draw.line(s, OUT, (2, 14), (13, 2), 3)
    pygame.draw.line(s, c, (2, 14), (13, 2))
    pygame.draw.line(s, (200, 200, 210), (13, 2), (14, 10))
    pygame.draw.circle(s, (232, 64, 48), (14, 11), 1)
    pygame.draw.rect(s, (60, 60, 72), (3, 11, 3, 2))


def _rope(s):
    for r, c in ((6, (120, 80, 40)), (4, (176, 128, 72)), (2, (120, 80, 40))):
        pygame.draw.circle(s, OUT, (8, 9), r + 1, 1)
        pygame.draw.circle(s, c, (8, 9), r, 2)
    pygame.draw.line(s, (176, 128, 72), (8, 3), (12, 1), 2)


def _repel(s, item_id):
    c = {"super-repel": (232, 160, 48), "max-repel": (64, 168, 96)}.get(
        item_id, (176, 96, 200))
    pygame.draw.rect(s, OUT, (4, 4, 8, 11), border_radius=1)
    pygame.draw.rect(s, c, (5, 5, 6, 9))
    pygame.draw.rect(s, OUT, (6, 1, 4, 4))
    pygame.draw.rect(s, (200, 200, 210), (7, 2, 2, 2))
    pygame.draw.line(s, _light(c), (6, 6), (6, 12))


def _key(s):
    gold = (232, 192, 64)
    pygame.draw.circle(s, OUT, (5, 6), 4)
    pygame.draw.circle(s, gold, (5, 6), 3)
    pygame.draw.circle(s, OUT, (5, 6), 1)
    pygame.draw.rect(s, OUT, (8, 5, 7, 3))
    pygame.draw.line(s, gold, (8, 6), (14, 6))
    pygame.draw.rect(s, OUT, (11, 7, 2, 3)); pygame.draw.rect(s, OUT, (13, 7, 2, 2))


def _vitamin(s, item_id):
    c = _hue(item_id, 60, 88)
    pygame.draw.rect(s, OUT, (4, 3, 8, 12), border_radius=2)
    pygame.draw.rect(s, (240, 240, 244), (5, 4, 6, 10))
    pygame.draw.rect(s, c, (5, 8, 6, 6))
    pygame.draw.rect(s, OUT, (5, 1, 6, 3))
    pygame.draw.rect(s, _dark(c), (6, 2, 4, 1))


def _pouch(s, item_id):
    c = _hue(item_id, 45, 80)
    pygame.draw.ellipse(s, OUT, (2, 5, 12, 10))
    pygame.draw.ellipse(s, c, (3, 6, 10, 8))
    pygame.draw.rect(s, OUT, (5, 3, 6, 3))
    pygame.draw.rect(s, _dark(c), (6, 4, 4, 1))
    s.set_at((5, 8), _light(c, 0.6))


def item_icon(data, item_id: str, size: int) -> pygame.Surface:
    """A `size` x `size` icon for `item_id` (cached)."""
    key = (item_id, size)
    hit = _cache.get(key)
    if hit is not None:
        return hit
    it = data.item(item_id) if data is not None else None
    s = pygame.Surface((16, 16), pygame.SRCALPHA)
    if it is None:
        _pouch(s, item_id)
    elif it.is_ball:
        _ball(s, item_id)
    elif it.revive:
        _revive(s, item_id, it)
    elif it.heal or it.cures:
        if it.pocket == "berries":
            _berry(s, item_id, it)
        else:
            _medicine(s, item_id, it)
    elif it.pocket == "berries":
        _berry(s, item_id, it)
    elif it.stages or it.crit or it.guard:
        _x_item(s, item_id, it)
    elif it.pocket == "machines":
        mt = None
        eff = it.short_effect or ""
        if eff.startswith("Teaches "):
            try:
                mv = data.move(eff[8:].split(" to ")[0].lower().replace(" ", "-"))
            except Exception:                  # name not in the move data
                mv = None
            mt = mv.type if mv else None
        _disc(s, TYPE_PALETTE.get(mt or "", TYPE_PALETTE["normal"])[0])
    elif it.category == "evolution" or item_id.endswith("-stone"):
        _stone(s, item_id)
    elif item_id.endswith("-rod"):
        _rod(s, item_id)
    elif item_id == "escape-rope":
        _rope(s)
    elif "repel" in item_id:
        _repel(s, item_id)
    elif it.category in ("vitamins", "pp-recovery") or "pp-" in item_id \
            or item_id in ("hp-up", "protein", "iron", "calcium", "zinc",
                           "carbos", "rare-candy"):
        _vitamin(s, item_id)
    elif it.pocket == "key":
        _key(s)
    else:
        _pouch(s, item_id)
    out = pygame.transform.scale(s, (size, size))
    _cache[key] = out
    return out
