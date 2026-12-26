"""Text box UI: the dialog overlay scene plus drawing helpers shared
with the battle scene."""
from __future__ import annotations

import pygame

from .config import A, B, LOGICAL_H, LOGICAL_W, SCALE as S
from ..core.ids import Status, status_id
from . import ui
from .scene import Scene

BOX_BG = (248, 248, 240)
BOX_BORDER = (60, 70, 90)
TEXT = (40, 44, 52)

# UI theme colours
GREEN      = (88,  200,  96)
YELLOW     = (232, 200,  64)
RED        = (216,  72,  64)
PANEL_DARK = (22,  27,  40)   # main dark panel background
PANEL_MID  = (34,  42,  60)   # slightly lighter panel
PANEL_SEL  = (48,  70, 110)   # selected-row highlight

# Gen-5 type palette: (background, text)
TYPE_PALETTE: dict[str, tuple] = {
    "normal":   ((168, 168, 120), (255, 255, 255)),
    "fire":     ((240, 128,  48), (255, 255, 255)),
    "water":    (( 96, 144, 240), (255, 255, 255)),
    "electric": ((248, 208,  48), ( 40,  40,  40)),
    "grass":    ((120, 200,  80), (255, 255, 255)),
    "ice":      ((152, 216, 216), ( 40,  40,  40)),
    "fighting": ((192,  48,  40), (255, 255, 255)),
    "poison":   ((160,  64, 160), (255, 255, 255)),
    "ground":   ((224, 192, 104), ( 40,  40,  40)),
    "flying":   ((168, 144, 240), (255, 255, 255)),
    "psychic":  ((248,  88, 136), (255, 255, 255)),
    "bug":      ((168, 184,  32), (255, 255, 255)),
    "rock":     ((184, 160,  56), (255, 255, 255)),
    "ghost":    ((112,  88, 152), (255, 255, 255)),
    "dragon":   ((112,  56, 248), (255, 255, 255)),
    "dark":     ((112,  88,  72), (255, 255, 255)),
    "steel":    ((184, 184, 208), ( 40,  40,  40)),
    "fairy":    ((238, 153, 172), ( 40,  40,  40)),
    "typeless": ((104, 104, 104), (255, 255, 255)),
}



def register_type_colors(colors: dict) -> None:
    """Add badge colours for types a game's type packs bring in
    ({type: (bg, text)}). Built-in entries are never replaced."""
    for t, pair in (colors or {}).items():
        TYPE_PALETTE.setdefault(t, (tuple(pair[0]), tuple(pair[1])))


# Status tags, keyed by the shared ids (pkmn.core.ids). "fainted" is a
# UI-only pseudo-status for the party and summary screens.
FAINTED = "fainted"
STATUS_COLORS = {
    Status.POISON:    (160,  64, 160),
    Status.TOXIC:     (112,   0, 128),
    Status.BURN:      (240,  80,  48),
    Status.PARALYSIS: (200, 168,   0),
    Status.SLEEP:     (120, 120, 130),
    Status.FREEZE:    ( 80, 200, 220),
    FAINTED:          (168,  48,  56),
}
STATUS_LABELS = {
    Status.POISON: "PSN", Status.TOXIC: "TOX", Status.BURN: "BRN",
    Status.PARALYSIS: "PAR", Status.SLEEP: "SLP", Status.FREEZE: "FRZ",
    FAINTED: "FNT",
}


def _status_key(status):
    """Canonical table key for any spelling of a status (or "fainted")."""
    if status == FAINTED:
        return FAINTED
    return status_id(status)


def draw_box(surf, rect) -> None:
    """Light text box (dialog, signs, shop): skinned pixel frame."""
    ui.draw_frame(surf, rect, BOX_BG, BOX_BORDER, light=True)


def draw_panel(surf, rect, bg, border=None, *, radius=None) -> None:
    """Filled panel in `bg`, outlined in `border` if given (pixel frame)."""
    ui.draw_frame(surf, rect, bg, border, radius=radius)


def draw_type_badge(surf, font, type_id: str, x: int, y: int) -> pygame.Rect:
    """Coloured type pill; returns its bounding rect."""
    key = (type_id or "").lower()
    bg, fg = TYPE_PALETTE.get(key, TYPE_PALETTE["typeless"])
    label = (type_id or "???").upper()
    tw, th = font.size(label)
    pw, ph = 5 * S, S
    r = pygame.Rect(x, y, tw + pw * 2, th + ph * 2)
    ui.draw_frame(surf, r, bg, tuple(c // 2 for c in bg), radius=2 * S)
    surf.blit(font.render(label, True, fg), (x + pw, y + ph))
    return r


def hp_color(frac: float) -> tuple:
    return GREEN if frac > 0.5 else YELLOW if frac > 0.2 else RED


def draw_hp_bar(surf, rect: pygame.Rect, frac: float) -> None:
    """HP gauge coloured green/yellow/red by fraction."""
    ui.draw_bar(surf, rect, frac, hp_color(frac))


def draw_stat_bar(surf, rect: pygame.Rect, value: int,
                  max_val: int = 255, color=(72, 136, 220)) -> None:
    """Stat fill bar (blue by default)."""
    ui.draw_bar(surf, rect, value / max(1, max_val), color)


def status_badge_width(font, status: str) -> int:
    """Width of the tag draw_status_badge draws (0 if none)."""
    key = _status_key(status)
    label = STATUS_LABELS.get(key)
    if not (label and STATUS_COLORS.get(key)):
        return 0
    return font.size(label)[0] + 8 * S


def draw_status_badge(surf, font, status: str, x: int, y: int) -> None:
    """Coloured status condition tag (PSN / BRN / etc.)."""
    key = _status_key(status)
    color = STATUS_COLORS.get(key)
    label = STATUS_LABELS.get(key)
    if not (color and label):
        return
    tw, th = font.size(label)
    pw, ph = 4 * S, S
    r = pygame.Rect(x, y, tw + pw * 2, th + ph * 2)
    ui.draw_frame(surf, r, color, tuple(c // 2 for c in color), radius=2 * S)
    surf.blit(font.render(label, True, (255, 255, 255)), (x + pw, y + ph))


def fit_text(font, text: str, width: int) -> str:
    """`text`, cut with an ellipsis if needed to fit `width` pixels."""
    if font.size(text)[0] <= width:
        return text
    while text and font.size(text + "…")[0] > width:
        text = text[:-1]
    return text.rstrip() + "…" if text else ""


def wrap_text(font, text, width) -> list:
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if font.size(trial)[0] <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines or [""]


def fill_text(game, text: str) -> str:
    """Substitute {player} with the player's name (ask_name, set_player),
    {trainer_id} with their ID number, and {rival} or any other key with the
    name an `ask_name` step stored. {swarm} and {swarm_place} are today's
    swarm."""
    if "{" not in text:
        return text
    st = getattr(game, "state", None)
    name = (getattr(st, "player_name", "") or "you") if st else "you"
    if name == "you" and text.startswith("{player}"):
        text = "You" + text[len("{player}"):]
    text = text.replace("{player}", name)
    if st:
        text = text.replace("{trainer_id}", st.id_no)
    for key, value in (getattr(st, "names", None) or {}).items():
        text = text.replace("{" + key + "}", value)
    if "{swarm" in text and game.overworld() is not None:
        for key, value in game.overworld().wild.words().items():
            text = text.replace("{" + key + "}", value)
    return text


class DialogScene(Scene):
    """Modal message box. A advances; closes after the last page."""
    translucent = True

    def __init__(self, game, lines, on_close=None):
        super().__init__(game)
        self.pages: list = []
        font = game.assets.font
        lines = [fill_text(game, line) for line in lines]
        for line in lines:
            self.pages.extend(wrap_chunks(font, line, LOGICAL_W - 28 * S))
        self.idx = 0
        self.on_close = on_close
        self.reveal = TextReveal()
        self.rate = text_speed(game)
        self._fast = False

    def handle(self, inp) -> None:
        held = getattr(inp, "held", ())
        self._fast = A in held or B in held       # hold to speed the reveal
        if A in inp.pressed or B in inp.pressed:
            if not self.reveal.done:              # first press: show the page
                self.reveal.finish()
                return
            self.game.audio.play_sfx("menu_move")   # advance through text
            self.idx += 1
            if self.idx >= len(self.pages):
                self.game.pop()
                if self.on_close:
                    self.on_close()

    def update(self) -> None:
        if self.idx < len(self.pages):
            self.reveal.sync(self.pages[self.idx])
            self.reveal.tick(self.rate * (3 if self._fast else 1))

    def draw(self, surf) -> None:
        rect = pygame.Rect(4 * S, LOGICAL_H - 52 * S, LOGICAL_W - 8 * S, 48 * S)
        draw_box(surf, rect)
        font = self.game.assets.font
        if self.idx >= len(self.pages):
            return
        self.reveal.sync(self.pages[self.idx])
        for i, line in enumerate(self.reveal.visible()):
            if line:
                surf.blit(font.render(line, True, TEXT),
                          (rect.x + 8 * S, rect.y + 7 * S + i * 14 * S))
        if self.reveal.marker_on():
            draw_more_marker(surf, rect, BOX_BORDER)


# Characters revealed per frame (60 fps) for settings.text_speed.
TEXT_SPEEDS = {"slow": 0.75, "mid": 1.5, "fast": 3.0, "instant": float("inf")}
DEFAULT_TEXT_SPEED = "mid"


def text_speed(game) -> float:
    """Reveal rate for the manifest's text_speed setting (default mid)."""
    return TEXT_SPEEDS.get(str(game.setting("text_speed", DEFAULT_TEXT_SPEED)),
                           TEXT_SPEEDS[DEFAULT_TEXT_SPEED])


class TextReveal:
    """Letter-by-letter reveal of a page of lines.

    `sync(lines)` restarts the reveal whenever a different page is shown
    (compared by identity and content), `tick(rate)` advances it, and
    `visible()` returns the lines cut to what has been revealed so far."""

    def __init__(self):
        self.lines: list = []
        self._key = None
        self.shown = 0.0
        self.total = 0
        self.blink = 0

    def sync(self, lines) -> None:
        key = (id(lines), tuple(lines or ()))
        if key != self._key:
            self._key = key
            self.lines = list(lines or ())
            self.total = sum(len(s) for s in self.lines)
            self.shown = 0.0

    def tick(self, rate: float) -> None:
        self.blink += 1
        if self.shown < self.total:
            self.shown = min(float(self.total), self.shown + rate)

    def finish(self) -> None:
        self.shown = float(self.total)

    @property
    def done(self) -> bool:
        return self.shown >= self.total

    def visible(self) -> list:
        left, out = int(self.shown), []
        for line in self.lines:
            out.append(line[:max(0, left)])
            left -= len(line)
        return out

    def marker_on(self) -> bool:
        """The 'more text' arrow blinks once the page is fully shown."""
        return self.done and (self.blink // 20) % 2 == 0


def draw_more_marker(surf, rect, color) -> None:
    """Small downward triangle in the box's bottom-right corner."""
    cx, cy = rect.right - 12 * S, rect.bottom - 10 * S
    pygame.draw.polygon(surf, color, [(cx - 3 * S, cy - 2 * S),
                                      (cx + 3 * S, cy - 2 * S),
                                      (cx, cy + 2 * S)])


def wrap_chunks(font, text, width, per_page: int = 2) -> list:
    lines = wrap_text(font, text, width)
    return [lines[i:i + per_page] for i in range(0, len(lines), per_page)]
