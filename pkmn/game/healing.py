"""The nurse at work: the script command `heal` with someone to do it.

    {"heal": {"by": "Nurse", "machine": [3, 3, 3, 2]}}

The player hands the party over the counter, `by` walks to the machine and
sets the balls on it one at a time, it heals them, and they are brought back.
There is one ball for each creature, in the colours of the ball it was caught
in. The script goes on once the player has them again.

`machine` is the ground the machine stands on, in tiles: x, y, width, height.
`by` goes to the nearest open tile beside it. `balls` lists where the balls
rest, as pixels (16 to a tile) from the machine's top left corner; without it
they lie in two rows in the middle.

When nobody of that name is about, or there is no way to the machine, the
party is healed on the spot, as by `{"heal": true}`.
"""
from __future__ import annotations

import math
from types import SimpleNamespace

import pygame

from .config import BASE_TILE, DIRS, DOWN, LEFT, RIGHT, SCALE as S, UP

KEYS = {"by", "machine", "balls"}
FLIGHT = 14                     # frames a ball is in the air
HANDED, SET_DOWN, PICKED_UP = 5, 13, 4      # frames between one ball and the next
PULSE, PULSES = 26, 4           # the machine's glow
ARC = 9                         # how high a ball is tossed, in art pixels
LIGHT = (120, 200, 255)


class Ball:
    def __init__(self, item_id: str):
        self.img = small_ball(item_id)
        self.at = (0, 0)                # its middle, in art pixels of the map
        self.shown = False


class Healing:
    def __init__(self, ow, spec: dict, runner):
        self.ow, self.spec, self.runner = ow, spec, runner
        self.nurse = ow.find_npc(spec.get("by", ""))
        self.balls = [Ball(m.ball) for m in ow.game.state.party]
        self.glow = 0.0
        self.way, self.toward = self._find_way() if self.nurse else (None, "")
        self._show = self._scene()

    @property
    def possible(self) -> bool:
        return self.way is not None

    # ── one frame ────────────────────────────────────────────────────
    def update(self) -> bool:
        """False once the player has the party back."""
        return next(self._show, "over") != "over"

    def _scene(self):
        nurse, st = self.nurse, self.ow.game.state
        nurse.settle()
        home, facing = nurse.tile, nurse.facing
        player = [_hands(st.tile)] * len(self.balls)
        counter = [_hands(home)] * len(self.balls)
        yield from self._toss(player, counter, HANDED)
        yield from self._walk(self.way)
        nurse.facing = self.toward
        there = [_hands(nurse.tile)] * len(self.balls)
        rest = self._places()
        yield from self._toss(there, rest, SET_DOWN, stay=True)
        yield from self._wait(12)
        st.heal_party()
        self.ow.game.audio.play_sfx("heal")
        for t in range(PULSE * PULSES):
            self.glow = math.sin(math.pi * (t % PULSE) / PULSE) ** 2
            yield
        self.glow = 0.0
        yield from self._wait(8)
        yield from self._toss(rest, there, PICKED_UP)
        yield from self._walk([*self.way[-2::-1], home] if self.way else [])
        nurse.facing = facing
        yield from self._toss(counter, player, HANDED)
        yield from self._wait(6)

    @staticmethod
    def _wait(frames: int):
        for _ in range(frames):
            yield

    def _walk(self, tiles):
        self.nurse.path, self.nurse.move_px = list(tiles), 0
        while self.nurse.path:          # _update_npc_walks moves her
            yield

    def _toss(self, starts, ends, gap: int, stay: bool = False):
        """Every ball from its start to its end, `gap` frames apart. They
        are out of sight once caught, unless they `stay`."""
        for t in range(gap * (len(self.balls) - 1) + FLIGHT + 1):
            for i, (b, a, z) in enumerate(zip(self.balls, starts, ends)):
                k = (t - i * gap) / FLIGHT
                if 0 <= k < 1:
                    b.shown = True
                    b.at = (a[0] + (z[0] - a[0]) * k, a[1] + (z[1] - a[1]) * k
                            - 4 * k * (1 - k) * ARC)
                elif k == 1:
                    b.at, b.shown = z, stay
                    self.ow.game.audio.play_sfx("menu_select" if stay else "menu_move")
            yield

    # ── where things are ─────────────────────────────────────────────
    def _places(self) -> list:
        x, y, w, h = self.spec["machine"]
        spots = self.spec.get("balls") or [
            (w * BASE_TILE / 2 + 9 * (i % 3 - 1), h * BASE_TILE / 2 + 8 * (i // 3) - 4)
            for i in range(6)]
        return [(x * BASE_TILE + sx, y * BASE_TILE + sy) for sx, sy in spots]

    def _find_way(self) -> tuple:
        """(tiles to walk, facing at the machine), or (None, "")."""
        x, y, w, h = self.spec["machine"]
        beside = {**{(x + i, y - 1): DOWN for i in range(w)},
                  **{(x + i, y + h): UP for i in range(w)},
                  **{(x - 1, y + j): RIGHT for j in range(h)},
                  **{(x + w, y + j): LEFT for j in range(h)}}
        start, map_id = self.nurse.tile, self.nurse.map_id
        came, line = {start: None}, [start]
        for tile in line:
            if tile in beside:
                way = []
                while tile != start:
                    way.append(tile)
                    tile = came[tile]
                return way[::-1], beside[way[0] if way else start]
            for d, (dx, dy) in DIRS.items():
                to = (tile[0] + dx, tile[1] + dy)
                if to not in came and self.ow._free_step(
                        SimpleNamespace(map_id=map_id, tile=tile), d,
                        self.ow.game.state.z):
                    came[to] = tile
                    line.append(to)
        return None, ""

    # ── drawing ──────────────────────────────────────────────────────
    def draw(self, surf, cam_x: int, cam_y: int) -> None:
        shown = sorted((b for b in self.balls if b.shown), key=lambda b: b.at[1])
        for b in shown:
            img = b.img
            x, y = (int(b.at[0]) * S - cam_x, int(b.at[1]) * S - cam_y)
            if self.glow:
                halo = _halo().copy()
                halo.fill([int(255 * self.glow)] * 3, special_flags=pygame.BLEND_RGB_MULT)
                surf.blit(halo, halo.get_rect(center=(x, y)),
                          special_flags=pygame.BLEND_RGB_ADD)
                img = img.copy()
                img.fill([int(120 * self.glow)] * 3, special_flags=pygame.BLEND_RGB_ADD)
            surf.blit(img, img.get_rect(center=(x, y)))


def _hands(tile) -> tuple:
    return tile[0] * BASE_TILE + 8, tile[1] * BASE_TILE + 7


BALL = (".oooo.", "ottlto", "otttto", "oowwoo", "owwwwo", ".oooo.")
_art: dict = {}


def small_ball(item_id: str) -> pygame.Surface:
    """A ball as small as it looks next to people: 6 pixels across."""
    from .menus.item_icons import ball_color
    if item_id not in _art:
        top = ball_color(item_id)
        ink = {"o": (40, 40, 52), "t": top, "w": (244, 244, 248),
               "l": tuple(c + (255 - c) * 6 // 10 for c in top)}
        img = pygame.Surface((6, 6), pygame.SRCALPHA)
        for y, row in enumerate(BALL):
            for x, ch in enumerate(row):
                if ch in ink:
                    img.set_at((x, y), ink[ch])
        _art[item_id] = pygame.transform.scale(img, (6 * S, 6 * S))
    return _art[item_id]


def _halo() -> pygame.Surface:
    if "halo" not in _art:
        r = 9
        img = pygame.Surface((2 * r, 2 * r))
        for y in range(2 * r):
            for x in range(2 * r):
                k = max(0.0, 1 - math.hypot(x + .5 - r, y + .5 - r) / r)
                img.set_at((x, y), [int(c * k * 0.45) for c in LIGHT])
        _art["halo"] = pygame.transform.scale(img, (2 * r * S, 2 * r * S))
    return _art["halo"]
