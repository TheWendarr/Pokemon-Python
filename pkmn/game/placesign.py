"""The sign that names a place when the player arrives there.

A map's `place` is the name on it and its `district`, if it has one, the
part of the region it lies in; an `area` object gives a part of a map its
own (TileMap.where). `settings.place_sign` picks one of two looks:

    "box"    a text box that drops in at the top left (the default)
    "wood"   a signpost that slides in at the left: a board with the
             district hangs from its arm, and one with the place from
             that, swinging until they come to rest

It is moved on by the frames it is drawn in, not by the overworld's
updates, so it goes on its way while a dialog is open and waits while a
battle or a menu hides the map.
"""
from __future__ import annotations

import math
import random

import pygame

from . import dialog
from .anim import ease_in, ease_out
from .config import SCALE as S

# frames at which a sign is fully in, starts to leave, and is gone
TIMES = {"box": (16, 136, 152), "wood": (22, 156, 174)}
SWING, SETTLE = 46, 26          # frames of one swing; how fast it dies down

# outline, shade, wood, light, grain
POST = ((44, 28, 20), (82, 54, 36), (112, 76, 50), (146, 104, 70), (92, 62, 42))
DARK = ((48, 28, 18), (88, 52, 32), (122, 76, 46), (158, 106, 68), (104, 64, 38))
PALE = ((62, 38, 22), (142, 96, 54), (190, 140, 86), (222, 178, 122), (168, 120, 72))
CREAM, CARVED = (250, 236, 200), (66, 38, 20)
ROPE, ROPE_D = (226, 200, 146), (156, 122, 78)
IRON, IRON_L = (58, 58, 66), (150, 152, 162)
LEAF, LEAF_D = (104, 176, 80), (60, 124, 60)

MARGIN = 5                      # art px from the screen's left edge
POST_W, ARM_Y, ARM_H = 8, 6, 5
ROPES = (6, 8)                  # length of the upper and the lower pair


class PlaceSign:
    def __init__(self, place: str, district: str = "", look: str = "box"):
        self.place, self.district = str(place), str(district or "")
        self.look = look if look in TIMES else "box"
        self.t = 0
        self.after = None           # the next place's sign, waiting its turn
        self._art = None

    def then(self, sign: "PlaceSign") -> "PlaceSign":
        """The player is somewhere else already: this sign goes and `sign`
        follows it. Returns the one to show now."""
        into, leave, _ = TIMES[self.look]
        if self.t < into // 2:
            return sign
        self.t = max(self.t, leave)
        self.after = sign
        return self

    def tick(self) -> "PlaceSign | None":
        """A frame has gone by. Returns the sign to show from now on."""
        self.t += 1
        return self if self.t < TIMES[self.look][-1] else self.after

    def shown(self) -> float:
        """How far in the sign is: 0 off the screen, 1 all the way."""
        into, leave, gone = TIMES[self.look]
        if self.t < leave:
            return ease_out(self.t / into)
        return 1 - ease_in((self.t - leave) / (gone - leave))

    def swing(self, late: int = 0) -> float:
        """-1..1: where a board hangs, `late` frames behind the post. It
        trails the post as that slides in, then swings to rest."""
        into, leave, gone = TIMES[self.look]
        t = self.t - late
        if t < 0:
            return -1.0
        if t >= leave:                          # pulled along as it leaves
            return ease_in((t - leave) / (gone - leave))
        return -math.cos(2 * math.pi * t / SWING) * math.exp(-t / SETTLE)

    def draw(self, surf, font) -> None:
        (self._draw_wood if self.look == "wood" else self._draw_box)(surf, font)

    # ── a text box ───────────────────────────────────────────────────
    def _draw_box(self, surf, font) -> None:
        lines = [font.render(s, True, dialog.TEXT)
                 for s in (self.district, self.place) if s]
        w = max(i.get_width() for i in lines)
        h = sum(i.get_height() for i in lines)
        r = pygame.Rect(6 * S, 0, w + 20 * S, h + 12 * S)
        r.y = round((-r.h + (r.h + 6 * S) * self.shown()) / S) * S
        dialog.draw_box(surf, r)
        y = r.y + 6 * S
        for i in lines:
            surf.blit(i, (r.x + (r.w - i.get_width()) // 2, y))
            y += i.get_height()

    # ── a wooden signpost ────────────────────────────────────────────
    def _draw_wood(self, surf, font) -> None:
        if self._art is None:
            self._art = _Signpost(self.district, self.place, font)
        art = self._art
        x = round((art.w + MARGIN) * (self.shown() - 1))
        art.draw(surf, x, round(3 * self.swing(2)), round(6 * self.swing(5)))


class _Signpost:
    """The pieces of a wooden sign, drawn once at art scale."""

    def __init__(self, district: str, place: str, font):
        rows = [(place, PALE, CARVED, PALE[3], 6, 20)]
        if district:
            rows.insert(0, (district, DARK, CREAM, DARK[0], 4, 24))
        words = [_words(font, text, ink, edge) for text, _, ink, edge, _, _ in rows]
        wide = [-(-w.get_width() // S) + row[5] for w, row in zip(words, rows)]
        wide[0] = max(wide[0], wide[-1] * 3 // 5)       # no lonely little board
        wide[-1] = max(wide)
        # half the distance between the ropes above each board
        self.half = [min(wide[max(0, i - 1):i + 1]) // 2 - 6 for i in range(len(rows))]
        self.boards = []                    # (picture, words, y)
        y = ARM_Y + ARM_H
        for i, (img, row) in enumerate(zip(words, rows)):
            y += ROPES[i]
            self.boards.append((_board(wide[i], -(-img.get_height() // S) + 2 * row[4] - 2,
                                       row[1], self.half[i], seed=len(row[0])), img, y))
            y += self.boards[-1][0].get_height()
        self.mid = MARGIN + POST_W + 5 + wide[-1] // 2
        self.arm = self.mid + wide[0] // 2 + 2
        self.w = max(self.arm + 3, self.mid + wide[-1] // 2 + 8)
        self.h = y + 9
        self.post = self._post()

    def _post(self) -> pygame.Surface:
        out = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        line, shade, wood, light, grain = POST
        x, foot = MARGIN, self.h - 3
        # the arm goes through the post, its brace from below
        out.fill(line, (x - 2, ARM_Y - 1, self.arm - x + 3, ARM_H + 2))
        out.fill(wood, (x - 1, ARM_Y, self.arm - x + 1, ARM_H))
        out.fill(light, (x - 1, ARM_Y, self.arm - x + 1, 1))
        out.fill(shade, (x - 1, ARM_Y + ARM_H - 1, self.arm - x + 1, 1))
        for i, gx in enumerate(range(x + POST_W + 3, self.arm - 6, 11)):
            out.fill(grain, (gx, ARM_Y + 1 + i % 3, 6, 1))
        for i in range(5):                              # its brace
            out.fill(line, (x + POST_W + i, ARM_Y + ARM_H + 1, 1, 7 - i))
            out.fill(wood, (x + POST_W + i, ARM_Y + ARM_H + 1, 1, 6 - i))
        # the post, with a cap
        out.fill(line, (x, 3, POST_W, foot - 3))
        out.fill(wood, (x + 1, 4, POST_W - 2, foot - 4))
        out.fill(light, (x + 1, 4, 1, foot - 4))
        out.fill(shade, (x + POST_W - 3, 4, 2, foot - 4))
        for i, gy in enumerate(range(16, foot - 8, 9)):
            out.fill(grain, (x + 2 + i % 3, gy, 1, 6))
        out.fill(line, (x - 1, 1, POST_W + 2, 4))
        out.fill(line, (x + 1, 0, POST_W - 2, 1))
        out.fill(light, (x, 2, POST_W, 1))
        out.fill(wood, (x + 1, 1, POST_W - 2, 1))
        out.fill(shade, (x, 3, POST_W, 1))
        for gx in (x + 2, x + POST_W - 3):              # the arm's bolts
            out.fill(IRON, (gx, ARM_Y + 1, 2, 2))
            out.set_at((gx, ARM_Y + 1), IRON_L)
        # grass at its foot
        out.fill(LEAF_D, (x - 3, foot - 1, POST_W + 7, 3))
        for i, (gx, tall) in enumerate(((-4, 2), (-2, 4), (0, 3), (3, 2), (5, 4),
                                        (7, 5), (9, 3), (11, 2))):
            out.fill(LEAF if i % 2 else LEAF_D, (x + gx, foot + 1 - tall, 1, tall))
            out.fill(LEAF_D if i % 2 else LEAF, (x + gx + 1, foot + 2 - tall, 1, tall))
        return out

    def draw(self, surf, x: int, upper: int, lower: int) -> None:
        """The sign `x` art px from its place, each board swung aside."""
        art = self.post.copy()
        y0, was = ARM_Y + ARM_H - 2, 0
        at = []
        for half, (img, words, y), dx in zip(self.half, self.boards, (upper, lower)):
            left = self.mid - img.get_width() // 2 + dx
            art.blit(img, (left, y))
            for side in (-half, half):
                _rope(art, (self.mid + side + was, y0), (self.mid + side + dx, y + 2))
            at.append((words, left, y, img.get_size()))
            y0, was = y + img.get_height() - 1, dx
        surf.blit(pygame.transform.scale(art, (self.w * S, self.h * S)), (x * S, 2 * S))
        for words, left, y, (w, h) in at:
            surf.blit(words, ((x + left) * S + (w * S - words.get_width()) // 2,
                              (y + 3) * S + (h * S - words.get_height()) // 2))


def _words(font, text: str, ink, edge) -> pygame.Surface:
    """Letters cut into the wood: `edge` shows below them."""
    top, low = font.render(text, True, ink), font.render(text, True, edge)
    out = pygame.Surface((top.get_width(), top.get_height() + S), pygame.SRCALPHA)
    out.blit(low, (0, S))
    out.blit(top, (0, 0))
    return out


def _board(w: int, h: int, wood, half: int, seed: int = 0) -> pygame.Surface:
    """A plank with grain, worn ends and two holes, `half` from its middle,
    for the ropes it hangs from."""
    line, shade, mid, light, grain = wood
    rng = random.Random(seed * 101 + w)
    out = pygame.Surface((w, h), pygame.SRCALPHA)
    ends = [[2, 1] + [rng.randint(0, 1)] * ((h - 4) // 2) for _ in range(4)]
    for y in range(h):
        k, low = (y, 1) if y < h - 1 - y else (h - 1 - y, 0)
        a, b = (e[min(k, len(e) - 1)] for e in (ends[low], ends[2 + low]))
        out.fill(line, (a, y, w - a - b, 1))
        if 0 < y < h - 1:
            tone = light if y == 1 else shade if y == h - 2 else mid
            out.fill(tone, (a + 1, y, w - a - b - 2, 1))
            out.fill(shade, (w - b - 2, y, 1, 1))
    for y in range(3, h - 2, 3):                       # grain
        x = rng.randint(2, 8)
        while x < w - 5:
            n = min(rng.randint(5, 16), w - 4 - x)
            out.fill(grain, (x, y + rng.choice((0, 0, 1)), n, 1))
            x += n + rng.randint(4, 14)
    for x in (w // 2 - half, w // 2 + half):
        out.fill(line, (x - 1, 2, 4, 2))
    return out


def _rope(art, a, b) -> None:
    """Two twisted strands from `a` down to `b`."""
    (x0, y0), (x1, y1) = a, b
    for y in range(y0, y1 + 1):
        x = round(x0 + (x1 - x0) * (y - y0) / max(1, y1 - y0))
        art.fill(ROPE_D if y % 3 == 2 else ROPE, (x, y, 1, 1))
        art.fill(ROPE if y % 3 == 0 else ROPE_D, (x + 1, y, 1, 1))
