"""The Poketch: a watch with apps, given and filled by scripts.

`{"poketch": "pedometer"}` (or a list of apps) adds apps; the first ones
come with the watch itself. SELECT opens it unless a key item is
registered, and POKETCH in the pause menu does too. In it SELECT goes to
the next app, B closes it, and the arrows and A work the app on show.

`GameState.poketch` holds what the watch remembers: {} without one, else
`apps`, `at` (the app last on show) and whatever the apps keep.
"""
from __future__ import annotations

import calendar
import math
import random
from datetime import datetime

import pygame

from ..core import berries, breeding
from .config import A, B, DOWN, LEFT, LOGICAL_H, LOGICAL_W, RIGHT, SCALE as S, UP
from .dialog import DialogScene, fit_text
from .keybinds import SELECT
from .scene import Scene

LATE = 10
WAYS = {UP: (0, -1), DOWN: (0, 1), LEFT: (-1, 0), RIGHT: (1, 0)}
# (paper, light, dark, ink) of the liquid crystal, by the Color Changer
COLORS = ((120, 176, 104), (184, 176, 96), (200, 144, 88), (200, 120, 128),
          (160, 128, 192), (112, 144, 200), (96, 176, 176), (176, 176, 176))
LCD = pygame.Rect(14 * S, 14 * S, LOGICAL_W - 28 * S, LOGICAL_H - 42 * S)


def tones(color) -> tuple:
    return tuple(tuple(int(c * k) for c in color) for k in (1, 0.78, 0.5, 0.2))


# ── the watch ────────────────────────────────────────────────────────
def give(st, apps) -> list[str]:
    """Add apps to the watch; returns the ones that are new."""
    apps = [apps] if isinstance(apps, str) else list(apps or [])
    own = st.poketch.setdefault("apps", [])
    new = [a for a in apps if a in APPS and a not in own]
    if not own and "digital-watch" not in new:
        new.insert(0, "digital-watch")
    own += new
    own.sort(key=list(APPS).index)               # the order of the real thing
    return new


def has(st) -> bool:
    return bool(st.poketch.get("apps"))


def clock(game) -> datetime:
    return datetime.fromtimestamp(game.now() * 3600)


def alarm_age(game, al: dict) -> int:
    """Minutes since the alarm's time today."""
    now = clock(game)
    return now.hour * 60 + now.minute - al["h"] * 60 - al["m"]


def ringing(game) -> str:
    """What the watch has to say while it is put away: the alarm (up
    to LATE minutes late, for whoever is busy), the kitchen timer when it runs out. Each rings once."""
    p = game.state.poketch
    if p.get("timer_end") and game.state.playtime >= p["timer_end"]:
        p["timer_end"] = 0
        return "Beep-beep! The kitchen timer has run out!"
    al = p.get("alarm")
    if al and al["on"] and al.get("rang") != str(clock(game).date()) \
            and 0 <= alarm_age(game, al) < LATE:
        al["rang"] = str(clock(game).date())
        return f"Beep-beep! It's {al['h']:02d}:{al['m']:02d}!"
    return ""


def tick(ow) -> None:
    """Called while the player stands about: let the watch ring."""
    if has(ow.game.state):
        words = ringing(ow.game)
        if words:
            ow.game.audio.play_sfx("alert")
            ow.game.push(DialogScene(ow.game, [words]))


class PoketchScene(Scene):
    def __init__(self, game):
        super().__init__(game)
        self.mem = game.state.poketch
        self.t = 0
        self._show(self.mem.get("at"))

    def _show(self, app) -> None:
        apps = self.mem["apps"]
        self.mem["at"] = app if app in apps else apps[0]
        self.app = APPS[self.mem["at"]](self)

    def update(self) -> None:
        self.t += 1
        self.app.update()
        words = ringing(self.game)
        if words:
            self.game.audio.play_sfx("alert")
            self.game.push(DialogScene(self.game, [words]))

    def handle(self, inp) -> None:
        if B in inp.pressed:
            self.game.audio.play_sfx("menu_back")
            self.game.pop()
        elif SELECT in inp.pressed:
            apps = self.mem["apps"]
            self.game.audio.play_sfx("menu_move")
            self._show(apps[(apps.index(self.mem["at"]) + 1) % len(apps)])
        else:
            for k in (UP, DOWN, LEFT, RIGHT, A):
                if k in inp.pressed:
                    self.app.key(k)

    def draw(self, surf) -> None:
        font = self.game.assets.font
        surf.fill((36, 40, 56))
        pygame.draw.rect(surf, (72, 84, 120), LCD.inflate(12 * S, 12 * S),
                         border_radius=6 * S)
        pygame.draw.rect(surf, (20, 24, 32), LCD.inflate(4 * S, 4 * S))
        face = pygame.Surface(LCD.size)
        self.app.colors = tones(COLORS[self.mem.get("color", 0) % len(COLORS)])
        face.fill(self.app.colors[0])
        self.app.draw(face)
        surf.blit(face, LCD)
        apps = self.mem["apps"]
        text = f"{self.app.name}  {apps.index(self.mem['at']) + 1}/{len(apps)}"
        y = LOGICAL_H - 19 * S
        surf.blit(font.render(text, True, (240, 244, 255)), (10 * S, y))
        img = font.render("SELECT: next", True, (168, 180, 208))
        surf.blit(img, (LOGICAL_W - 10 * S - img.get_width(), y))


# ── apps ─────────────────────────────────────────────────────────────
class App:
    name = ""
    W, H = LCD.size

    def __init__(self, scene):
        self.scene, self.game, self.mem = scene, scene.game, scene.mem
        self.st = scene.game.state
        self.colors = tones(COLORS[0])

    def update(self) -> None: ...
    def key(self, k: str) -> None: ...
    def draw(self, surf) -> None: ...

    def sfx(self, name: str = "menu_select") -> None:
        self.game.audio.play_sfx(name)

    def text(self, surf, words, x, y, *, center=True, tone=3, k=1) -> None:
        """Text on the display, in one of its four tones, `k` times big."""
        img = self.game.assets.font.render(str(words), False, self.colors[tone])
        if k != 1:
            img = pygame.transform.scale(
                img, (int(img.get_width() * k), int(img.get_height() * k)))
        surf.blit(img, img.get_rect(center=(x, y)) if center else (x, y))

    def picture(self, img) -> pygame.Surface:
        """An image in the display's tones."""
        out = pygame.transform.grayscale(img)
        out.fill((*self.colors[0], 255), special_flags=pygame.BLEND_RGBA_MULT)
        return out

    def mon_icon(self, mon, size) -> pygame.Surface:
        if mon.egg:
            from .raising import egg_image
            img = egg_image(self.game, size)
        else:
            sp = mon.species
            img = self.game.assets.icon(mon.species_id, sp.name, size, dex=sp.dex)
        return self.picture(img)

    def button(self, surf, words, rect, on=False) -> None:
        pygame.draw.rect(surf, self.colors[2 if on else 1], rect)
        pygame.draw.rect(surf, self.colors[3], rect, S)
        self.text(surf, words, *rect.center, tone=0 if on else 3)


class DigitalWatch(App):
    name = "Digital Watch"
    DIGITS = ("1110111", "0010010", "1011101", "1011011", "0111010",
              "1101011", "1101111", "1010010", "1111111", "1111011")

    def digit(self, surf, n: str, x, y, w, h) -> None:
        t = 5 * S
        m = h // 2
        bars = ((x, y, w, t), (x, y, t, m), (x + w - t, y, t, m),
                (x, y + m - t // 2, w, t), (x, y + m, t, m),
                (x + w - t, y + m, t, m), (x, y + h - t, w, t))
        for on, r in zip(self.DIGITS[int(n)], bars):
            if on == "1":
                surf.fill(self.colors[3], r)

    def draw(self, surf) -> None:
        now, w, h = clock(self.game), 34 * S, 70 * S
        y = (self.H - h) // 2
        for i, n in enumerate(now.strftime("%H%M")):
            x = self.W // 2 + (i - 2) * 46 * S + 6 * S \
                + (6 if i > 1 else -6) * S
            self.digit(surf, n, x, y, w, h)
        if now.second % 2 == 0:
            for dy in (-14, 10):
                surf.fill(self.colors[3], (self.W // 2 - 2 * S,
                                           self.H // 2 + dy * S, 5 * S, 5 * S))


class Calculator(App):
    name = "Calculator"
    GRID = ("7", "8", "9", "/", "4", "5", "6", "*", "1", "2", "3", "-",
            "0", ".", "C", "+")

    def __init__(self, scene):
        super().__init__(scene)
        self.at, self.shown = 5, "0"
        self.left, self.op, self.fresh = None, "", True

    def key(self, k) -> None:
        if k in WAYS:
            dx, dy = WAYS[k]
            if self.at == 16:                    # the wide "=" at the foot
                self.at = 13 if dy < 0 else 16
            elif self.at // 4 + dy > 3:
                self.at = 16
            else:
                self.at = (self.at // 4 + max(dy, -(self.at // 4))) * 4 \
                    + (self.at % 4 + dx) % 4
            return
        self.sfx()
        self.press("=" if self.at == 16 else self.GRID[self.at])

    def press(self, c: str) -> None:
        if c == "C":
            self.shown, self.left, self.op, self.fresh = "0", None, "", True
        elif c in "0123456789.":
            if self.fresh:
                self.shown, self.fresh = "0", False
            if c == "." and "." in self.shown or len(self.shown) >= 10:
                return
            self.shown = c if self.shown == "0" and c != "." else self.shown + c
        else:
            if self.op and not self.fresh and self.shown != "ERROR":
                self.shown = self._work(self.left, self.op, float(self.shown))
            self.op = "" if c == "=" else c
            if self.shown == "ERROR":
                self.op = ""
            else:
                self.left = float(self.shown)
            self.fresh = True

    @staticmethod
    def _work(a, op, b) -> str:
        if op == "/" and b == 0:
            return "ERROR"
        v = {"+": a + b, "-": a - b, "*": a * b, "/": b and a / b}[op]
        text = f"{v:.0f}" if v == int(v) else f"{v:.9f}"[:10].rstrip("0")
        return text if len(text) <= 10 else "ERROR"

    def draw(self, surf) -> None:
        pygame.draw.rect(surf, self.colors[1], (8 * S, 6 * S, self.W - 16 * S,
                                                28 * S))
        img = self.game.assets.font_big.render(self.shown, False, self.colors[3])
        surf.blit(img, (self.W - 14 * S - img.get_width(), 12 * S))
        self.text(surf, self.op, 18 * S, 20 * S)
        w, h = (self.W - 16 * S) // 4, 21 * S
        for i, c in enumerate(self.GRID):
            self.button(surf, c, pygame.Rect(
                8 * S + i % 4 * w, 38 * S + i // 4 * h, w - 2 * S, h - 2 * S),
                i == self.at)
        self.button(surf, "=", pygame.Rect(8 * S, 38 * S + 4 * h,
                                           4 * w - 2 * S, 20 * S), self.at == 16)


class Pixels(App):
    """A grid to draw on: A changes the dot under the cursor."""
    COLS, ROWS, SHADES = 24, 15, 2

    def __init__(self, scene):
        super().__init__(scene)
        self.at = [self.COLS // 2, self.ROWS // 2]
        self.dots = self.load()

    def load(self) -> dict:
        return {}

    def changed(self) -> None: ...

    def key(self, k) -> None:
        if k == A:
            spot = f"{self.at[0]},{self.at[1]}"
            self.dots[spot] = (self.dots.get(spot, 0) + 1) % self.SHADES
            if not self.dots[spot]:
                del self.dots[spot]
            self.changed()
            self.sfx()
        else:
            dx, dy = WAYS[k]
            self.at = [(self.at[0] + dx) % self.COLS,
                       (self.at[1] + dy) % self.ROWS]

    def draw(self, surf) -> None:
        c = min(self.W // self.COLS, self.H // self.ROWS)
        ox, oy = (self.W - c * self.COLS) // 2, (self.H - c * self.ROWS) // 2
        pygame.draw.rect(surf, self.colors[1], (ox - S, oy - S, c * self.COLS
                                                + 2 * S, c * self.ROWS + 2 * S), S)
        for spot, v in self.dots.items():
            x, y = map(int, spot.split(","))
            surf.fill(self.colors[3 if self.SHADES == 2 else v],
                      (ox + x * c, oy + y * c, c, c))
        x, y = self.at
        pygame.draw.rect(surf, self.colors[2], (ox + x * c, oy + y * c, c, c), S)


class MemoPad(Pixels):
    name = "Memo Pad"           # wiped when another app is shown


class DotArtist(Pixels):
    name = "Dot Artist"
    SHADES = 4

    def load(self) -> dict:
        return self.mem.setdefault("art", {})


class Pedometer(App):
    name = "Pedometer"

    def key(self, k) -> None:
        if k == A:
            self.mem["steps0"] = self.st.steps
            self.sfx()

    def count(self) -> int:
        return (self.st.steps - self.mem.get("steps0", 0)) % 100000

    def draw(self, surf) -> None:
        self.text(surf, f"{self.count():05d}", self.W // 2, 56 * S, k=4)
        self.button(surf, "A: start from 0", pygame.Rect(
            self.W // 2 - 56 * S, 108 * S, 112 * S, 22 * S))


class Party(App):
    name = "Pokemon List"

    def draw(self, surf) -> None:
        for i, m in enumerate(self.st.party):
            x = (i % 3) * self.W // 3 + self.W // 6
            y = (i // 3) * self.H // 2 + 8 * S
            img = self.mon_icon(m, 36 * S)
            surf.blit(img, img.get_rect(midtop=(x, y)))
            if m.egg:
                continue
            w = 48 * S
            pygame.draw.rect(surf, self.colors[3], (x - w // 2, y + 44 * S, w,
                                                    7 * S), S)
            surf.fill(self.colors[2], (x - w // 2 + S, y + 45 * S, int(
                (w - 2 * S) * m.current_hp / max(1, m.max_hp)), 5 * S))
            note = "FNT" if m.current_hp <= 0 else (m.status or "")[:3].upper()
            self.text(surf, note, x, y + 57 * S)
            if m.held_item:
                surf.fill(self.colors[3], (x + w // 2 - 4 * S, y + 34 * S,
                                           5 * S, 5 * S))


def heart(surf, color, cx, cy, r) -> None:
    pygame.draw.circle(surf, color, (cx - r // 2, cy - r // 4), int(r * .58))
    pygame.draw.circle(surf, color, (cx + r // 2, cy - r // 4), int(r * .58))
    pygame.draw.polygon(surf, color, [(cx - r, cy), (cx + r, cy), (cx, cy + r)])


class Friendship(App):
    name = "Friendship Checker"
    LEVELS = (70, 150, 220, 255)            # one more heart from each on

    def __init__(self, scene):
        super().__init__(scene)
        self.at = 0
        self.mons = [m for m in self.st.party if not m.egg]

    def hearts(self, mon) -> int:
        return sum(mon.friendship >= least for least in self.LEVELS)

    def key(self, k) -> None:
        if k in (LEFT, RIGHT) and self.mons:
            self.at = (self.at + WAYS[k][0]) % len(self.mons)
        elif k == A and self.mons:
            self.game.audio.play_cry(self.mons[self.at].species.dex)

    def draw(self, surf) -> None:
        if not self.mons:
            return self.text(surf, "Nobody is here.", self.W // 2, self.H // 2)
        m = self.mons[self.at]
        n, t = self.hearts(m), self.scene.t
        hop = int(abs(math.sin(t / 10)) * n * 2) * S      # glad to see you
        img = self.mon_icon(m, 72 * S)
        surf.blit(img, img.get_rect(midbottom=(self.W // 2, 104 * S - hop)))
        for i in range(n):
            heart(surf, self.colors[3], self.W // 2 + (2 * i - n + 1) * 15 * S,
                  18 * S, 9 * S)
        self.text(surf, f"< {m.name} >", self.W // 2, 124 * S)


class Dowsing(App):
    name = "Dowsing Machine"
    COLS, ROWS = 15, 11

    def __init__(self, scene):
        super().__init__(scene)
        self.found, self.ping = None, 0

    def key(self, k) -> None:
        if k != A:
            return
        from .people import HiddenItem
        ow = self.game.overworld()
        x, y = self.st.tile
        self.found = [(n.tile[0] - x, n.tile[1] - y) for n in ow.npcs
                      if isinstance(n, HiddenItem) and not n.hidden
                      and abs(n.tile[0] - x) <= self.COLS // 2
                      and abs(n.tile[1] - y) <= self.ROWS // 2]
        self.ping = self.scene.t
        self.sfx("confirm" if self.found else "menu_select")

    def draw(self, surf) -> None:
        c = min(self.W // self.COLS, self.H // self.ROWS)
        cx, cy = self.W // 2, self.H // 2
        for i in range(-(self.COLS // 2), self.COLS // 2 + 1):
            for j in range(-(self.ROWS // 2), self.ROWS // 2 + 1):
                surf.fill(self.colors[1], (cx + i * c - S, cy + j * c - S,
                                           2 * S, 2 * S))
        pygame.draw.circle(surf, self.colors[3], (cx, cy), 4 * S)
        if self.found is None:
            return self.text(surf, "A: search", cx, self.H - 9 * S)
        age = self.scene.t - self.ping
        if age < 40:
            pygame.draw.circle(surf, self.colors[2], (cx, cy),
                               4 * S + age * 2 * S, S)
        for dx, dy in self.found:
            if age // 12 % 2 == 0:
                pygame.draw.circle(surf, self.colors[3],
                                   (cx + dx * c, cy + dy * c), 5 * S, 2 * S)
        if not self.found and age >= 40:
            self.text(surf, "No response", cx, self.H - 9 * S)


class BerrySearcher(App):
    name = "Berry Searcher"
    ROWS = 7

    def __init__(self, scene):
        super().__init__(scene)
        self.top, self.lines = 0, self.look()

    def look(self) -> list:
        """(place, berry, stage) of every plot the player has tended."""
        out, world = [], self.game.overworld().world
        for key, plot in self.st.plots.items():
            info = self.st.data.berry(plot.get("berry", ""))
            g = berries.grown(plot, info, self.game.now()) if info else None
            tm = world._try(key.split(":")[0])
            if g is None or tm is None:
                continue
            place = tm.props.get("place") or tm.props.get("fly_name") \
                or tm.id.replace("_", " ").title()
            item = self.st.data.item(plot["berry"])
            out.append((str(place), item.name if item else plot["berry"],
                        g.stage))
        return sorted(out, key=lambda q: (-q[2], q[0]))

    def key(self, k) -> None:
        if k in (UP, DOWN):
            self.top = max(0, min(len(self.lines) - self.ROWS,
                                  self.top + WAYS[k][1]))

    def draw(self, surf) -> None:
        if not self.lines:
            return self.text(surf, "Nothing is growing.", self.W // 2,
                             self.H // 2)
        font = self.game.assets.font
        for i, (place, berry, stage) in enumerate(
                self.lines[self.top:self.top + self.ROWS]):
            y = (8 + i * 20) * S
            self.text(surf, fit_text(font, place, 88 * S), 8 * S, y,
                      center=False)
            self.text(surf, fit_text(font, berry, 74 * S), 100 * S, y,
                      center=False)
            for n in range(berries.RIPE):
                r = (self.W - (36 - n * 8) * S, y + 3 * S, 6 * S, 8 * S)
                pygame.draw.rect(surf, self.colors[3], r,
                                 0 if n < stage else S)


class DayCare(App):
    name = "Day-Care Checker"
    SIGN = {"male": "M", "female": "F"}

    def draw(self, surf) -> None:
        from .raising import level_now
        mons = self.st.daycare
        if not mons:
            return self.text(surf, "Nobody is there.", self.W // 2, self.H // 2)
        for i, m in enumerate(mons):
            x = self.W * (2 * i + 1) // (2 * len(mons))
            img = self.mon_icon(m, 56 * S)
            surf.blit(img, img.get_rect(midbottom=(x, 80 * S)))
            self.text(surf, f"Lv{level_now(m)} {self.SIGN.get(m.gender, '')}",
                      x, 96 * S)
        if self.st.nursery.get("egg") is not None:
            pygame.draw.ellipse(surf, self.colors[3], pygame.Rect(
                self.W // 2 - 9 * S, 108 * S, 18 * S, 24 * S))
            pygame.draw.ellipse(surf, self.colors[1], pygame.Rect(
                self.W // 2 - 7 * S, 110 * S, 14 * S, 20 * S))


class History(App):
    name = "Pokemon History"

    def __init__(self, scene):
        super().__init__(scene)
        self.at = 0
        self.past = [s for s in reversed(self.mem.get("history", []))]

    def key(self, k) -> None:
        if not self.past:
            return
        if k == A:
            self.game.audio.play_cry(self.st.data.species(
                self.past[self.at]).dex)
        else:
            dx, dy = WAYS[k]
            self.at = max(0, min(len(self.past) - 1, self.at + dx + 4 * dy))

    def draw(self, surf) -> None:
        w, h = self.W // 4, self.H // 3
        for i, s in enumerate(self.past):
            sp = self.st.data.species(s)
            img = self.picture(self.game.assets.icon(s, sp.name, 40 * S,
                                                     dex=sp.dex))
            r = pygame.Rect(i % 4 * w, i // 4 * h, w, h)
            surf.blit(img, img.get_rect(center=r.center))
            if i == self.at:
                pygame.draw.rect(surf, self.colors[3], r.inflate(-2 * S, -2 * S),
                                 S)


class Counter(App):
    name = "Counter"

    def key(self, k) -> None:
        n = self.mem.get("count", 0)
        n = n + 1 if k in (A, UP) else max(0, n - 1) if k == DOWN else 0
        self.mem["count"] = n % 10000
        self.sfx()

    def draw(self, surf) -> None:
        self.text(surf, f"{self.mem.get('count', 0):04d}", self.W // 2, 56 * S,
                  k=4)
        self.text(surf, "A: +1   DOWN: -1   LEFT: 0", self.W // 2, 120 * S)


class AnalogWatch(App):
    name = "Analog Watch"

    def draw(self, surf) -> None:
        cx, cy, r = self.W // 2, self.H // 2, 66 * S
        pygame.draw.circle(surf, self.colors[3], (cx, cy), r, 2 * S)
        for i in range(12):
            a = math.tau * i / 12
            for k in range(84, 95, 2):
                pygame.draw.circle(surf, self.colors[3], (
                    int(cx + r * k / 100 * math.sin(a)),
                    int(cy - r * k / 100 * math.cos(a))), S if i % 3 else 2 * S)
        now = clock(self.game)
        for turn, k, w in ((now.hour % 12 / 12 + now.minute / 720, .5, 5),
                           (now.minute / 60, .76, 3)):
            a = math.tau * turn
            pygame.draw.line(surf, self.colors[3], (cx, cy), (
                int(cx + r * k * math.sin(a)), int(cy - r * k * math.cos(a))),
                w * S)
        pygame.draw.circle(surf, self.colors[3], (cx, cy), 5 * S)


class MarkingMap(App):
    name = "Marking Map"
    MARKS = 6
    STEP = 1 / 40

    def __init__(self, scene):
        super().__init__(scene)
        from . import regionmap
        ow = self.game.overworld()
        self.region, self.img, self.here, self.roaming = None, None, None, []
        self.at, self.held = [0.5, 0.5], None
        self.marks = self.mem.setdefault(
            "marks", [[0.1 + 0.16 * i, 0.94] for i in range(self.MARKS)])
        found = regionmap.for_game(self.game, ow.world, self.st.map_id)
        if not found:
            return
        self.region = r = found[0]
        img = regionmap.picture(r, ow.world, self.st.visited_maps)
        k = min(self.W / img.get_width(), self.H / img.get_height())
        fit = pygame.transform.scale if k >= 1 else pygame.transform.smoothscale
        self.img = fit(
            img.convert_alpha(), (max(1, int(img.get_width() * k)),
                                  max(1, int(img.get_height() * k))))

        def middle(area):
            x, y, w, h = area
            return (x + w / 2) / r.size[0], (y + h / 2) / r.size[1]
        home = regionmap.through_doors(ow.world, self.st.map_id, r.areas)
        if home:
            self.here = middle(r.areas[home])
        self.roaming = [middle(r.areas[s["map"]]) for _, s in ow.wild.roamers()
                        if s.get("seen") and s["map"] in r.areas]

    def key(self, k) -> None:
        if k in WAYS:
            for i, d in enumerate(WAYS[k]):
                self.at[i] = min(1.0, max(0.0, self.at[i] + d * self.STEP * 1.5))
            if self.held is not None:
                self.marks[self.held] = [round(v, 3) for v in self.at]
            return
        self.sfx()
        if self.held is not None:
            self.held = None
            return
        far = [math.dist(m, self.at) for m in self.marks]
        if min(far) < 0.07:
            self.held = far.index(min(far))
            self.at = list(self.marks[self.held])

    def draw(self, surf) -> None:
        if self.img is None:
            return self.text(surf, "There is no map.", self.W // 2, self.H // 2)
        pic = self.picture(self.img)
        box = surf.blit(pic, pic.get_rect(center=(self.W // 2, self.H // 2)))

        def px(p):
            return int(box.x + p[0] * box.w), int(box.y + p[1] * box.h)
        for p in self.roaming:
            pygame.draw.circle(surf, self.colors[3], px(p), 6 * S, 2 * S)
        if self.here and self.scene.t // 20 % 2 == 0:
            pygame.draw.circle(surf, self.colors[3], px(self.here), 4 * S)
        for i, p in enumerate(self.marks):
            x, y = px(p)
            r = pygame.Rect(0, 0, 11 * S, 11 * S)
            r.center = x, y
            pygame.draw.rect(surf, self.colors[3], r)
            self.text(surf, "ABCDEF"[i], x, y, tone=0)
        x, y = px(self.at)
        pygame.draw.circle(surf, self.colors[3], (x, y), 9 * S, 3 * S)
        pygame.draw.circle(surf, self.colors[0], (x, y), 8 * S, S)


class CoinToss(App):
    name = "Coin Toss"

    def __init__(self, scene):
        super().__init__(scene)
        self.heads, self.since = True, 40

    def key(self, k) -> None:
        if k == A and self.since >= 40:
            self.heads, self.since = random.random() < 0.5, 0
            self.sfx("ball_throw")

    def update(self) -> None:
        self.since += 1

    def draw(self, surf) -> None:
        u = min(1.0, self.since / 40)
        y = 96 * S - int(4 * u * (1 - u) * 66 * S)
        flat = abs(math.cos(u * math.pi * 6)) if u < 1 else 1
        r = pygame.Rect(0, 0, 46 * S, max(4 * S, int(46 * S * flat)))
        r.center = (self.W // 2, y)
        pygame.draw.ellipse(surf, self.colors[3], r)
        pygame.draw.ellipse(surf, self.colors[1], r.inflate(-4 * S, -4 * S)
                            if r.h > 8 * S else r)
        if u == 1:
            if self.heads:                       # a ball on one side
                pygame.draw.circle(surf, self.colors[3], r.center, 11 * S, 2 * S)
                surf.fill(self.colors[3], (r.centerx - 11 * S, y - S, 22 * S,
                                           2 * S))
            else:
                self.text(surf, "X", *r.center, k=2)
            self.text(surf, "Heads" if self.heads else "Tails", self.W // 2,
                      133 * S)


class MoveTester(App):
    name = "Move Tester"

    def __init__(self, scene):
        super().__init__(scene)
        self.types = list(self.st.data.type_chart)
        self.pick, self.at = [0, 0, -1], 0

    def key(self, k) -> None:
        if k in (UP, DOWN):
            self.at = (self.at + WAYS[k][1]) % 3
        else:
            d = -1 if k == LEFT else 1
            low = -1 if self.at == 2 else 0          # no second type
            n = len(self.types) - low
            self.pick[self.at] = (self.pick[self.at] - low + d) % n + low

    def result(self) -> float:
        move, a, b = self.pick
        foe = {self.types[a]} | ({self.types[b]} if b >= 0 else set())
        return self.st.data.effectiveness(self.types[move], sorted(foe))

    def draw(self, surf) -> None:
        for i, label in enumerate(("MOVE", "FOE", "FOE")):
            y = (12 + i * 24) * S
            self.text(surf, label, 12 * S, y + 4 * S, center=False)
            p = self.pick[i]
            word = self.types[p].upper() if p >= 0 else "---"
            self.button(surf, f"< {word} >", pygame.Rect(
                64 * S, y, 128 * S, 20 * S), i == self.at)
        k = self.result()
        words = "No effect" if k == 0 else "Not very effective" if k < 1 \
            else "Regular effectiveness" if k == 1 else "Super effective"
        self.text(surf, "!" * {0: 0, .25: 1, .5: 2, 1: 3, 2: 4, 4: 5}.get(k, 3),
                  self.W // 2, 102 * S, k=2)
        self.text(surf, f"{words} (x{k:g})", self.W // 2, 128 * S)


class Calendar(App):
    name = "Calendar"

    def __init__(self, scene):
        super().__init__(scene)
        self.now = clock(self.game)
        month = self.now.strftime("%Y-%m")
        if self.mem.get("month") != month:           # a new page, no marks
            self.mem["month"], self.mem["days"] = month, []
        self.day = self.now.day
        self.last = calendar.monthrange(self.now.year, self.now.month)[1]

    def key(self, k) -> None:
        if k == A:
            days = self.mem["days"]
            days.remove(self.day) if self.day in days else days.append(self.day)
            self.sfx()
        else:
            dx, dy = WAYS[k]
            self.day = max(1, min(self.last, self.day + dx + 7 * dy))

    def draw(self, surf) -> None:
        self.text(surf, self.now.strftime("%B %Y"), self.W // 2, 10 * S)
        w, h = self.W // 7, 18 * S
        for i, d in enumerate("SMTWTFS"):
            self.text(surf, d, i * w + w // 2, 25 * S, tone=2)
        first = (calendar.weekday(self.now.year, self.now.month, 1) + 1) % 7
        for d in range(1, self.last + 1):
            i = first + d - 1
            r = pygame.Rect(i % 7 * w + 2 * S, 34 * S + i // 7 * h, w - 4 * S,
                            h - 2 * S)
            if d in self.mem["days"]:
                pygame.draw.rect(surf, self.colors[1], r)
            if d == self.now.day:
                pygame.draw.rect(surf, self.colors[2], r)
            if d == self.day:
                pygame.draw.rect(surf, self.colors[3], r, S)
            self.text(surf, d, *r.center, tone=0 if d == self.now.day else 3)


class Roulette(App):
    name = "Roulette"
    SLICES = 8

    def __init__(self, scene):
        super().__init__(scene)
        self.turn, self.speed, self.slowing = 0.0, 0.0, False

    def key(self, k) -> None:
        if k != A:
            return
        if self.speed == 0:
            self.speed, self.slowing = 0.02 + random.random() * 0.01, False
        else:
            self.slowing = True
        self.sfx()

    def update(self) -> None:
        self.turn = (self.turn + self.speed) % 1
        if self.slowing:
            self.speed = 0.0 if self.speed < 0.0006 else self.speed * 0.97

    def draw(self, surf) -> None:
        cx, cy, r = self.W // 2, self.H // 2 - 2 * S, 60 * S
        pygame.draw.circle(surf, self.colors[1], (cx, cy), r)
        pygame.draw.circle(surf, self.colors[3], (cx, cy), r, 2 * S)
        for i in range(self.SLICES):
            a = math.tau * i / self.SLICES
            pygame.draw.line(surf, self.colors[3], (cx, cy), (
                int(cx + r * math.sin(a)), int(cy - r * math.cos(a))), S)
            a += math.pi / self.SLICES
            self.text(surf, i + 1, int(cx + r * .75 * math.sin(a)),
                      int(cy - r * .75 * math.cos(a)))
        a = math.tau * self.turn
        tip = (int(cx + r * .6 * math.sin(a)), int(cy - r * .6 * math.cos(a)))
        pygame.draw.line(surf, self.colors[3], (cx, cy), tip, 4 * S)
        pygame.draw.circle(surf, self.colors[3], (cx, cy), 6 * S)
        if self.speed == 0:
            self.text(surf, "A: spin", self.W - 30 * S, self.H - 9 * S)


class ChainCounter(App):
    name = "Trainer Counter"        # the chain of the Poke Radar

    def draw(self, surf) -> None:
        chain = self.game.overworld().wild.chain
        rows = [("NOW", chain and (chain["species"], chain["n"])),
                ("BEST", self.mem.get("chain"))]
        for i, (label, c) in enumerate(rows):
            y = (38 + 70 * i) * S
            self.text(surf, label, 12 * S, y - 7 * S, center=False)
            if not c:
                self.text(surf, "---", 128 * S, y)
                continue
            sp = self.st.data.species(c[0])
            img = self.picture(self.game.assets.icon(c[0], sp.name, 56 * S,
                                                     dex=sp.dex))
            surf.blit(img, img.get_rect(center=(100 * S, y)))
            self.text(surf, c[1], 176 * S, y, k=3)


class KitchenTimer(App):
    name = "Kitchen Timer"

    def __init__(self, scene):
        super().__init__(scene)
        self.at = 1

    def left(self) -> int:
        """Seconds to go, running or set."""
        end = self.mem.get("timer_end")
        return max(0, math.ceil(end - self.st.playtime)) if end \
            else self.mem.get("timer", 180)

    def key(self, k) -> None:
        running = self.mem.get("timer_end")
        if k == A:
            self.mem["timer"] = self.left()
            self.mem["timer_end"] = 0 if running or not self.left() \
                else self.st.playtime + self.left()
            self.sfx()
        elif not running and k in (LEFT, RIGHT):
            self.at = (self.at + WAYS[k][0]) % 4
        elif not running:
            unit = (600, 60, 10, 1)[self.at]
            self.mem["timer"] = max(0, min(
                99 * 60 + 59, self.left() - WAYS[k][1] * unit))

    def draw(self, surf) -> None:
        m, s = divmod(self.left(), 60)
        self.text(surf, f"{m:02d}:{s:02d}", self.W // 2, 56 * S, k=4)
        run = bool(self.mem.get("timer_end"))
        if not run:
            w = self.game.assets.font.size("0")[0] * 4
            x = self.W // 2 + (self.at * 2 - 3) * w // 2 \
                + (1 if self.at > 1 else -1) * w // 3
            surf.fill(self.colors[3], (x - w // 2 + 2 * S, 84 * S, w - 4 * S,
                                       3 * S))
        self.button(surf, "A: stop" if run else "A: start", pygame.Rect(
            self.W // 2 - 40 * S, 106 * S, 80 * S, 22 * S), run)


class ColorChanger(App):
    name = "Color Changer"

    def key(self, k) -> None:
        d = -1 if k in (LEFT, UP) else 1
        self.mem["color"] = (self.mem.get("color", 0) + d) % len(COLORS)
        self.sfx("menu_move")

    def draw(self, surf) -> None:
        w = self.W // len(COLORS)
        for i, c in enumerate(COLORS):
            on = i == self.mem.get("color", 0)
            r = pygame.Rect(i * w + 3 * S, (40 if on else 50) * S, w - 6 * S,
                            50 * S)
            pygame.draw.rect(surf, c, r)
            pygame.draw.rect(surf, self.colors[3], r, (2 if on else 1) * S)
        self.text(surf, "< change the color >", self.W // 2, 120 * S)


class Matchup(App):
    name = "Matchup Checker"

    def __init__(self, scene):
        super().__init__(scene)
        self.mons = [m for m in self.st.party if not m.egg]
        self.pick, self.at = [0, min(1, len(self.mons) - 1)], 0

    def key(self, k) -> None:
        if k in (LEFT, RIGHT):
            self.at = 1 - self.at
        elif k in (UP, DOWN) and self.mons:
            self.pick[self.at] = (self.pick[self.at] + WAYS[k][1]) \
                % len(self.mons)

    def hearts(self) -> int:
        a, b = (self.mons[i] for i in self.pick)
        if a is b:
            return 0
        chance = breeding.compatibility(a, b)
        return sum(chance >= least for least in (1, 50, 70))

    def draw(self, surf) -> None:
        if len(self.mons) < 2:
            return self.text(surf, "It takes two.", self.W // 2, self.H // 2)
        for i, x in enumerate((self.W // 4, self.W * 3 // 4)):
            img = self.mon_icon(self.mons[self.pick[i]], 60 * S)
            r = surf.blit(img, img.get_rect(midbottom=(x, 100 * S)))
            if i == self.at:
                pygame.draw.rect(surf, self.colors[3], r.inflate(6 * S, 6 * S),
                                 S)
        n = self.hearts()
        for i in range(n):
            heart(surf, self.colors[3], self.W // 2 + (2 * i - n + 1) * 14 * S,
                  22 * S, 9 * S)
        if not n:
            self.text(surf, "...", self.W // 2, 22 * S)
        self.text(surf, "They get along!" if n else "Nothing in common.",
                  self.W // 2, 124 * S)


class Stopwatch(App):
    name = "Stopwatch"

    def __init__(self, scene):
        super().__init__(scene)
        self.frames, self.on = 0, False

    def update(self) -> None:
        self.frames += self.on

    def key(self, k) -> None:
        if k == A:
            self.on = not self.on
            self.sfx()
        elif not self.on:
            self.frames = 0

    def draw(self, surf) -> None:
        s, f = divmod(self.frames, 60)
        self.text(surf, f"{s // 60 % 100:02d}:{s % 60:02d}.{f * 100 // 60:02d}",
                  self.W // 2, 56 * S, k=3)
        self.text(surf, "A: stop" if self.on else "A: start   LEFT: 0",
                  self.W // 2, 116 * S)


class AlarmClock(App):
    name = "Alarm Clock"

    def __init__(self, scene):
        super().__init__(scene)
        self.at = 0
        self.al = self.mem.setdefault("alarm", {"h": 7, "m": 0, "on": False})

    def key(self, k) -> None:
        if k == A:
            self.al["on"] = not self.al["on"]
            self.sfx()
        elif k in (LEFT, RIGHT):
            self.at = 1 - self.at
        else:
            unit, n = (("h", 24), ("m", 60))[self.at]
            self.al[unit] = (self.al[unit] - WAYS[k][1]) % n
        past = alarm_age(self.game, self.al) >= 0        # not before tomorrow
        self.al["rang"] = str(clock(self.game).date()) if past else ""

    def draw(self, surf) -> None:
        self.text(surf, clock(self.game).strftime("%H:%M"), self.W // 2, 14 * S)
        self.text(surf, f"{self.al['h']:02d}:{self.al['m']:02d}", self.W // 2,
                  58 * S, k=4)
        x = self.W // 2 + (self.at * 2 - 1) * 34 * S
        surf.fill(self.colors[3], (x - 20 * S, 86 * S, 40 * S, 3 * S))
        self.button(surf, "ALARM ON" if self.al["on"] else "ALARM OFF",
                    pygame.Rect(self.W // 2 - 44 * S, 106 * S, 88 * S, 22 * S),
                    self.al["on"])


APPS: dict[str, type] = {
    "digital-watch": DigitalWatch, "calculator": Calculator,
    "memo-pad": MemoPad, "pedometer": Pedometer, "party": Party,
    "friendship": Friendship, "dowsing": Dowsing, "berries": BerrySearcher,
    "daycare": DayCare, "history": History, "counter": Counter,
    "analog-watch": AnalogWatch, "marking-map": MarkingMap,
    "coin-toss": CoinToss, "move-tester": MoveTester, "calendar": Calendar,
    "dot-artist": DotArtist, "roulette": Roulette, "chain": ChainCounter,
    "kitchen-timer": KitchenTimer, "color-changer": ColorChanger,
    "matchup": Matchup, "stopwatch": Stopwatch, "alarm-clock": AlarmClock,
}
