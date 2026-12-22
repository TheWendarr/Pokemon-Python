"""Seals and Ball Capsules: stickers that burst out of the ball when a
Pokemon is sent into battle.

`GameState.seals` is {} until the player is given some, then
{"case": {seal id: how many are left}, "capsules": [[[id, x, y], ...] x 12]}
with x and y from -1 to 1 across the ball. `PokemonState.capsule` is the
number of the capsule its ball wears, 1 to 12, or 0.
"""
from __future__ import annotations

import math
import random

import pygame

from .config import A, B, DOWN, LEFT, LOGICAL_H, LOGICAL_W, RIGHT, SCALE as S, UP
from .dialog import BOX_BORDER, PANEL_DARK, draw_panel
from .scene import Scene
from .ui import ACCENT, draw_cursor

CAPSULES, PLACES = 12, 8
LIFE = 56                       # frames a burst lasts

COLORS = {"red": (232, 72, 64), "pink": (248, 144, 184),
          "blue": (80, 144, 240), "yellow": (248, 216, 72),
          "green": (96, 200, 104), "purple": (168, 112, 224),
          "white": (248, 248, 252), "black": (56, 56, 72)}
# shape: (its colours, price, pieces per seal)
SHAPES = {
    "heart": (("red", "pink", "blue", "black"), 50, 4),
    "star": (("yellow", "blue", "red", "white"), 50, 6),
    "line": (("yellow", "blue", "red", "green"), 100, 6),
    "smoke": (("white", "black", "blue", "pink"), 50, 5),
    "spark": (("yellow", "blue", "purple"), 100, 5),
    "bubble": (("blue", "pink", "white"), 50, 7),
    "flame": (("red", "blue", "purple"), 100, 6),
    "confetti": (("red", "blue", "yellow", "green"), 100, 9),
    "petal": (("pink", "yellow", "white", "red"), 50, 6),
    "note": (("red", "blue", "green", "black"), 50, 3),
}
LETTERS = "abcdefghijklmnopqrstuvwxyz"
SIGNS = {"exclamation": "!", "question": "?"}
LETTER_PRICE = 50
ART = {
    "heart": (".##.##.", "#######", "#######", ".#####.", "..###..", "...#..."),
    "star": ("...#...", "...#...", "#######", ".#####.", ".##.##.", ".#...#."),
    "spark": ("..##", ".##.", "####", ".##.", "##..", "#..."),
    "flame": ("..#..", ".##..", ".###.", "#####", "#####", ".###."),
    "petal": (".##.", "####", "###.", ".#.."),
    "note": ("..###", "..#.#", "..#..", "###..", "###.."),
    "confetti": ("##", "##", "##"),
}


def _catalogue() -> dict:
    out = {f"{shape}-{c}": {"name": f"{c.title()} {shape.title()} Seal",
                            "shape": shape, "color": COLORS[c], "price": price}
           for shape, (colors, price, _n) in SHAPES.items() for c in colors}
    for key, sign in (*((c, c.upper()) for c in LETTERS), *SIGNS.items()):
        out[f"letter-{key}"] = {"name": f"{sign} Seal", "shape": "letter",
                                "color": COLORS["white"], "text": sign,
                                "price": LETTER_PRICE}
    return out


SEALS: dict[str, dict] = _catalogue()


# ── the case ─────────────────────────────────────────────────────────
def give(st, spec) -> None:
    """The `give_seals` command: {id: how many} or a list of ids."""
    if not st.seals:
        st.seals = {"case": {}, "capsules": [[] for _ in range(CAPSULES)]}
    counts = spec if isinstance(spec, dict) else {i: 1 for i in spec or ()}
    for sid, n in counts.items():
        if sid in SEALS:
            st.seals["case"][sid] = min(
                99, st.seals["case"].get(sid, 0) + int(n))


def ids_of(spec) -> list:
    """The seal ids a `give_seals` step names, for the linter."""
    return list(spec) if isinstance(spec, (dict, list)) else [spec]


def on_ball(st, mon) -> list:
    """What bursts out when `mon` is sent in: [[id, x, y], ...]."""
    n = mon.capsule
    return st.seals["capsules"][n - 1] \
        if st.seals and 0 < n <= CAPSULES else []


# ── drawing ──────────────────────────────────────────────────────────
_ICONS: dict = {}


def icon(seal: dict, font=None) -> pygame.Surface:
    """One seal, or one piece of its burst."""
    key = (seal["shape"], tuple(seal["color"]), seal.get("text"), S)
    if key in _ICONS:
        return _ICONS[key]
    shape, color = seal["shape"], pygame.Color(*seal["color"])
    if shape in ART:
        rows = ART[shape]
        img = pygame.Surface((len(rows[0]) * S, len(rows) * S), pygame.SRCALPHA)
        for y, row in enumerate(rows):
            for x, ch in enumerate(row):
                if ch == "#":
                    img.fill(color.lerp((255, 255, 255), 0.35)
                             if y < len(rows) // 3 else color,
                             (x * S, y * S, S, S))
    elif shape == "letter":
        if font is None:
            return pygame.Surface((7 * S, 7 * S), pygame.SRCALPHA)
        face = font.render(seal["text"], True, color)
        edge = font.render(seal["text"], True, (40, 48, 72))
        img = pygame.Surface((face.get_width() + 2 * S,
                              face.get_height() + 2 * S), pygame.SRCALPHA)
        for dx, dy in ((0, 1), (2, 1), (1, 0), (1, 2)):
            img.blit(edge, (dx * S, dy * S))
        img.blit(face, (S, S))
    else:                                   # line, smoke and bubble
        img = pygame.Surface((7 * S, 7 * S), pygame.SRCALPHA)
        mid = (3 * S + S // 2, 3 * S + S // 2)
        if shape == "line":
            pygame.draw.line(img, color, (S, 6 * S), (6 * S, S), 2 * S)
        elif shape == "smoke":
            pygame.draw.circle(img, (*color[:3], 170), mid, 3 * S)
        else:
            pygame.draw.circle(img, (*color[:3], 90), mid, 3 * S)
            pygame.draw.circle(img, color, mid, 3 * S, S)
            img.fill((255, 255, 255), (2 * S, 2 * S, S, S))
    _ICONS[key] = img
    return img


def sticker(seal: dict, font=None) -> pygame.Surface:
    """A seal with a white rim, to tell it from the ball it is on."""
    img = icon(seal, font)
    rim = pygame.mask.from_surface(img, 60).to_surface(
        setcolor=(255, 255, 255), unsetcolor=(0, 0, 0, 0))
    out = pygame.Surface((img.get_width() + 2 * S, img.get_height() + 2 * S),
                         pygame.SRCALPHA)
    for dx, dy in ((0, 1), (2, 1), (1, 0), (1, 2)):
        out.blit(rim, (dx * S, dy * S))
    out.blit(img, (S, S))
    return out


class Burst:
    """The seals of one ball going off around `center`, after `delay`
    frames. `reach` is how far from it a seal at the rim sits."""

    def __init__(self, placed: list, *, delay: int = 0, reach: int = 30 * S,
                 font=None):
        self.t, self.font, rng = -delay, font, random.Random(len(placed))
        self.pieces = []
        for sid, x, y in placed:
            seal = SEALS.get(sid)
            if seal is None:
                continue
            n = SHAPES[seal["shape"]][2] if seal["shape"] in SHAPES else 1
            for i in range(n):
                self.pieces.append((seal, x * reach, y * reach,
                                    2 * math.pi * (i + rng.random() / 2) / n,
                                    rng.uniform(0.7, 1.3), rng.randrange(6)))

    @property
    def done(self) -> bool:
        return self.t >= LIFE + 6 or not self.pieces

    def update(self) -> None:
        self.t += 1

    @staticmethod
    def _path(shape: str, t: int, turn: float, k: float) -> tuple:
        """How far a piece has gone after `t` frames, in small pixels."""
        out = 1 - (1 - min(1, t / 24)) ** 2           # fast, then slower
        dx, dy = math.cos(turn), math.sin(turn)
        sway = math.sin(t / 7 + turn * 3)
        if shape in ("star", "line"):
            r = 34 * k * (out if shape == "star" else t / LIFE * 2)
            return dx * r, dy * r
        if shape == "spark":
            return (dx * 12 * k + (t // 3 % 3 - 1) * 2,
                    dy * 12 * k + (t // 4 % 3 - 1) * 2)
        if shape == "confetti":
            return dx * 30 * k * out, -34 * k * out + 0.022 * t * t
        if shape == "petal":
            return dx * 22 * k * out + sway * 4, dy * 8 + 0.6 * k * t - 10 * out
        if shape == "letter":
            return 0.0, -4 * abs(math.sin(min(t, 24) / 24 * math.pi))
        rise = {"heart": 0.45, "bubble": 0.55, "flame": 0.8, "smoke": 0.3,
                "note": 0.5}[shape]
        wide = {"flame": 5, "smoke": 16}.get(shape, 11)
        lift = abs(math.sin(t / 8)) * 4 if shape == "note" else 0
        return dx * wide * k * out + sway * 2, dy * 5 - rise * k * t - lift

    def draw(self, surf, center) -> None:
        for seal, x, y, turn, k, late in self.pieces:
            t = self.t - late
            if not 0 <= t < LIFE:
                continue
            shape = seal["shape"]
            img = icon(seal, self.font)
            px, py = self._path(shape, t, turn, k)
            if shape == "line":
                img = pygame.transform.rotate(img, -math.degrees(turn) - 45)
            elif shape == "smoke":
                w = int(img.get_width() * (1 + t / 24))
                img = pygame.transform.scale(img, (w, w))
            fade = min(1.0, (LIFE - t) / 14)
            if fade < 1:
                img = img.copy()
                img.fill((255, 255, 255, int(255 * fade)),
                         special_flags=pygame.BLEND_RGBA_MULT)
            surf.blit(img, img.get_rect(center=(center[0] + x + px * S,
                                                center[1] + y + py * S)))


# ── the scene ────────────────────────────────────────────────────────
class SealScene(Scene):
    """Twelve capsules to decorate, attach to a ball and try out."""
    SPEED = 0.035               # of the ball's radius, per frame

    def __init__(self, game):
        super().__init__(game)
        give(game.state, {})
        self.mode = "capsules"      # | "case" | "ball"
        self.at = 0                 # the capsule on show
        self.cursor = 0
        self.held = None            # seal id in hand
        self.hand = [0.0, 0.0]
        self.burst = None
        self.t = 0

    @property
    def data(self) -> dict:
        return self.game.state.seals

    @property
    def placed(self) -> list:
        return self.data["capsules"][self.at]

    def case(self) -> list:
        order = list(SEALS)
        return sorted(((i, n) for i, n in self.data["case"].items()
                       if n > 0 and i in SEALS), key=lambda p: order.index(p[0]))

    def wearer(self, n: int):
        return next((m for m in self.game.state.party if m.capsule == n + 1),
                    None)

    def update(self) -> None:
        self.t += 1
        if self.burst is not None:
            self.burst.update()
            if self.burst.done:
                self.burst = None

    def handle(self, inp) -> None:
        getattr(self, "_in_" + self.mode)(inp)

    def _move(self, inp, n: int, at: int) -> int:
        new = at + (DOWN in inp.pressed) - (UP in inp.pressed)
        new = max(0, min(n - 1, new))
        if new != at:
            self.game.audio.play_sfx("menu_move")
        return new

    def _in_capsules(self, inp) -> None:
        self.at = self._move(inp, CAPSULES, self.at)
        if B in inp.pressed:
            self.game.audio.play_sfx("menu_back")
            self.game.pop()
        elif A in inp.pressed:
            from .menus.choice import ask
            worn = self.wearer(self.at)
            does = {"DECORATE": self._decorate, "TRY": self._try,
                    "ATTACH": self._attach,
                    **({"TAKE OFF": self._take_off} if worn else {}),
                    "BACK": lambda: None}
            names = list(does)
            ask(self.game, f"Capsule {self.at + 1}: what now?", names,
                lambda i: does[names[i]]())

    def _decorate(self) -> None:
        self.mode, self.cursor, self.held = "case", 0, None

    def _try(self) -> None:
        self.burst = Burst(self.placed, reach=44 * S,
                           font=self.game.assets.font_big)

    def _take_off(self) -> None:
        for m in self.game.state.party:
            if m.capsule == self.at + 1:
                m.capsule = 0

    def _attach(self) -> None:
        from .menus.party import PartyScene
        st = self.game.state

        def pick(i):
            if st.party[i].egg:
                return "An EGG has no ball."
            for m in (*st.party, *st.pc):      # one capsule, one ball
                if m.capsule == self.at + 1:
                    m.capsule = 0
            st.party[i].capsule = self.at + 1
            self.game.audio.play_sfx("confirm")
            self.game.pop_quietly()
            return ""
        self.game.push(PartyScene(self.game, purpose="item", on_pick=pick,
                                  prompt="Attach it to whose ball?"))

    def _in_case(self, inp) -> None:
        case = self.case()
        self.cursor = self._move(inp, max(1, len(case)),
                                 min(self.cursor, max(0, len(case) - 1)))
        if B in inp.pressed:
            self.mode = "capsules"
        elif A in inp.pressed and case and len(self.placed) < PLACES:
            self.held, self.mode = case[self.cursor][0], "ball"
        elif RIGHT in inp.pressed and self.placed:
            self.held, self.mode = None, "ball"

    def _in_ball(self, inp) -> None:
        held = set(getattr(inp, "held", ())) | set(inp.pressed)
        dx = (RIGHT in held) - (LEFT in held)
        dy = (DOWN in held) - (UP in held)
        x, y = self.hand[0] + dx * self.SPEED, self.hand[1] + dy * self.SPEED
        far = max(1.0, math.hypot(x, y))
        self.hand = [x / far, y / far]
        if B in inp.pressed:
            self.mode, self.held = "case", None
        elif A in inp.pressed:
            if self.held:
                self._stick()
            else:
                self._peel()

    def _stick(self) -> None:
        case = self.data["case"]
        case[self.held] -= 1
        self.placed.append([self.held, round(self.hand[0], 3),
                            round(self.hand[1], 3)])
        self.game.audio.play_sfx("confirm")
        if case[self.held] <= 0:
            del case[self.held]
        if self.held not in case or len(self.placed) >= PLACES:
            self.mode, self.held = "case", None

    def _peel(self) -> None:
        near = min(self.placed, default=None, key=lambda p: math.hypot(
            p[1] - self.hand[0], p[2] - self.hand[1]))
        if near is None or math.hypot(near[1] - self.hand[0],
                                      near[2] - self.hand[1]) > 0.2:
            self.game.audio.play_sfx("bump")
            return
        self.placed.remove(near)
        give(self.game.state, {near[0]: 1})
        self.game.audio.play_sfx("menu_back")
        if not self.placed:
            self.mode = "case"

    HINTS = {"capsules": "A: choose   B: back",
             "case": "A: pick a seal   Right: move to the ball   B: done"}

    def draw(self, surf) -> None:
        font, big = self.game.assets.font, self.game.assets.font_big
        surf.fill((30, 38, 60))
        left = pygame.Rect(6 * S, 6 * S, 104 * S, LOGICAL_H - 34 * S)
        draw_panel(surf, left, PANEL_DARK, BOX_BORDER, radius=5 * S)
        listing = self.mode == "capsules"
        if listing:
            rows = [(i + 1, self.wearer(i).name if self.wearer(i) else
                     "decorated" if self.data["capsules"][i] else "-")
                    for i in range(CAPSULES)]
            at = self.at
        else:
            rows = [(i, f"{SEALS[i]['name'].removesuffix(' Seal')} x{n}")
                    for i, n in self.case()] or [(None, "No seals left.")]
            at = min(self.cursor, len(rows) - 1)
        fit = 12
        top = max(0, min(at - fit // 2, len(rows) - fit))
        for k, (sid, text) in enumerate(rows[top:top + fit]):
            y = left.y + 5 * S + k * 12 * S
            if listing:
                num = font.render(str(sid), True, (160, 176, 208))
                surf.blit(num, (left.x + 22 * S - num.get_width(), y))
            elif sid:
                img = icon(SEALS[sid], font)
                surf.blit(img, img.get_rect(center=(left.x + 16 * S,
                                                    y + 5 * S)))
            surf.blit(font.render(text, True, (240, 246, 255)),
                      (left.x + (27 if sid else 12) * S, y))
            if top + k == at and self.mode != "ball":
                draw_cursor(surf, left.x + 9 * S, y + font.get_height() // 2,
                            ACCENT)
        cx, cy, r = 184 * S, 84 * S, 50 * S
        pygame.draw.circle(surf, (20, 24, 36), (cx, cy + 2 * S), r + 3 * S)
        pygame.draw.circle(surf, (236, 240, 248), (cx, cy), r)
        pygame.draw.circle(surf, (216, 72, 72), (cx, cy), r,
                           draw_top_left=True, draw_top_right=True)
        pygame.draw.rect(surf, (40, 44, 60), (cx - r, cy - 2 * S, 2 * r, 4 * S))
        pygame.draw.circle(surf, (40, 44, 60), (cx, cy), 9 * S)
        pygame.draw.circle(surf, (236, 240, 248), (cx, cy), 6 * S)
        pygame.draw.circle(surf, (150, 190, 240, 60), (cx, cy), r + S, S)
        reach = r - 6 * S
        for sid, x, y in self.placed:
            img = sticker(SEALS.get(sid) or SEALS["star-yellow"], big)
            surf.blit(img, img.get_rect(center=(cx + x * reach,
                                                cy + y * reach)))
        if self.mode == "ball":
            hx, hy = cx + self.hand[0] * reach, cy + self.hand[1] * reach
            if self.held:
                img = sticker(SEALS[self.held], big)
                surf.blit(img, img.get_rect(center=(hx, hy)))
            d = (8 + self.t // 12 % 2) * S
            for sx in (-1, 1):
                for sy in (-1, 1):
                    x, y = int(hx + sx * d), int(hy + sy * d)
                    pygame.draw.line(surf, ACCENT, (x, y),
                                     (x - sx * 4 * S, y), S)
                    pygame.draw.line(surf, ACCENT, (x, y),
                                     (x, y - sy * 4 * S), S)
        if self.burst is not None:
            self.burst.draw(surf, (cx, cy))
        label = f"Capsule {self.at + 1}   {len(self.placed)}/{PLACES}"
        img = font.render(label, True, (240, 246, 255))
        surf.blit(img, (cx - img.get_width() // 2, cy + r + 10 * S))
        hint = self.HINTS.get(self.mode) or (
            "Arrows: move   A: stick   B: back" if self.held
            else "Arrows: move   A: peel off   B: back")
        bar = pygame.Rect(6 * S, LOGICAL_H - 24 * S, LOGICAL_W - 12 * S, 18 * S)
        draw_panel(surf, bar, PANEL_DARK, BOX_BORDER, radius=4 * S)
        surf.blit(font.render(hint, True, (205, 225, 252)),
                  (bar.x + 8 * S, bar.y + (bar.height - font.get_height()) // 2))
