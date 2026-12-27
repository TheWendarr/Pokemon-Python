"""Pixel-art UI skin: frames, cursor and bars on the art's pixel grid.

Every window, panel and button in the game is drawn through `draw_frame`
(via `dialog.draw_box` / `dialog.draw_panel`), so the whole UI shares one
look. Frames are built at art resolution (1 unit = SCALE screen pixels)
with stepped corners, an outline and a bevel, then scaled up with
nearest-neighbour so they sit on the same grid as the tiles and sprites.

A game can replace the two main frames with its own art by adding 9-slice
PNGs to its folder:

    ui/box.png     light text box (dialog, signs, shop, PC)
    ui/panel.png   dark panel (menus, battle boxes)

Coloured panels (battle buttons, type badges, the selected row) keep
their own colour with either file. A game that lets the player choose a
text box (text_boxes.py) has a set for each in ui/boxes/<id>/.

A 9-slice image is split into a 3x3 grid of equal cells: corners are
drawn as-is, edges and the centre are tiled to fill the frame. Draw it at
art scale (e.g. 24x24 with 8px cells); it is upscaled by SCALE.
"""
from __future__ import annotations

import os

import pygame

from .config import SCALE as S

# Theme tokens (pkmn/game/theme.py rebinds these from game.json).
CORNER_STEP = 2          # frame corners: 0 square, 1 or 2 pixel steps
BEVEL = True             # light/dark edge inside dark panels
ACCENT = (255, 255, 255)  # the ▶ cursor on dark panels
CURSOR_NUDGE = True      # the cursor nudges every half second
PANEL_DARK = (22, 27, 40)  # the dark panel, the one ui/panel.png replaces


def opaque(size) -> pygame.Surface:
    """A surface to draw the screen on, with nowhere to keep transparency.

    `pygame.Surface(size)` copies the window's pixel format, and on a Mac
    that has room for alpha. See-through pictures drawn on it, such as the
    night wash, then leave it marked as clear, and the next faded picture
    (`set_alpha`) replaces what is there: a black box."""
    return pygame.Surface(size, 0, 32, (0xff0000, 0xff00, 0xff, 0))


class Unfold:
    """docs/ANIMATIONS.md 5.3: a panel opens with a 6 f vertical unfold
    from 8 px. `rect(full)` is the frame to draw this frame; draw the
    contents only once `shown` is true. Call `tick()` once a frame.
    Panels close at once: a scene leaves the stack on the frame it is
    dismissed, which scripted input relies on."""

    def __init__(self):
        self.t = 0

    def tick(self) -> None:
        self.t += 1

    @property
    def shown(self) -> bool:
        from . import anim
        return anim.unfold(self.t) >= 1

    def rect(self, full: pygame.Rect) -> pygame.Rect:
        from . import anim
        h = anim.unfold_height(full.height, anim.unfold(self.t),
                               anim.MENU_MIN_H * S)
        return pygame.Rect(full.x, full.y + (full.height - h) // 2,
                           full.width, h)


def _shade(color, d: int) -> tuple:
    return tuple(max(0, min(255, c + d)) for c in color[:3])


def _notched(surf, color, rect: pygame.Rect, step: int) -> None:
    """Fill `rect` with its corners stepped in by `step` (0, 1 or 2)."""
    if rect.width <= 0 or rect.height <= 0:
        return
    layer = pygame.Surface(rect.size, pygame.SRCALPHA)
    layer.fill(color)
    w, h = rect.size
    cut = {0: (), 1: (1,), 2: (2, 1)}.get(step, (2, 1))
    for row, n in enumerate(cut):            # trim this layer's corners only
        for x0 in (0, w - n):
            for y in (row, h - 1 - row):
                layer.fill((0, 0, 0, 0), (x0, y, n, 1))
    surf.blit(layer, rect.topleft)


class Skin:
    """Frame renderer with an optional per-game 9-slice override."""

    def __init__(self, game_dir: str | None = None, box: str = ""):
        """`box`: the text box whose own art comes before the game's."""
        self._cache: dict[tuple, pygame.Surface] = {}
        own = os.path.join("boxes", box) if box else ""
        self.box_img, self.panel_img = (
            (own and self._load(game_dir, os.path.join(own, name)))
            or self._load(game_dir, name) for name in ("box.png", "panel.png"))

    @staticmethod
    def _load(game_dir, name):
        if not game_dir:
            return None
        path = os.path.join(game_dir, "ui", name)
        if not os.path.exists(path):
            return None
        try:
            img = pygame.image.load(path)
            if pygame.display.get_surface() is not None:
                img = img.convert_alpha()
            w, h = img.get_size()
            if w < 3 or h < 3:
                return None
            return pygame.transform.scale(img, (w * S, h * S))
        except pygame.error:
            return None

    # ── frames ───────────────────────────────────────────────────────
    def frame(self, size, bg, border=None, *, step: int = 2,
              light: bool = False) -> pygame.Surface:
        """A frame surface of exactly `size` screen pixels."""
        w, h = int(size[0]), int(size[1])
        key = (w, h, tuple(bg[:3]), tuple(border[:3]) if border else None,
               step, light, BEVEL)
        hit = self._cache.get(key)
        if hit is not None:
            return hit
        img = self.box_img if light else (
            self.panel_img if border is not None
            and tuple(bg[:3]) == tuple(PANEL_DARK[:3]) else None)
        if img is not None:
            out = self._nine_slice(img, w, h)
        else:
            out = self._procedural(w, h, bg, border, step, light)
        if len(self._cache) > 512:
            self._cache.clear()
        self._cache[key] = out
        return out

    @staticmethod
    def _procedural(w, h, bg, border, step, light) -> pygame.Surface:
        aw, ah = max(1, -(-w // S)), max(1, -(-h // S))   # art pixels
        art = pygame.Surface((aw, ah), pygame.SRCALPHA)
        r = pygame.Rect(0, 0, aw, ah)
        if border is not None:
            _notched(art, border, r, step)               # outline
            r = r.inflate(-2, -2)
            if light:                                    # white inner rule,
                _notched(art, (255, 255, 255), r, max(0, step - 1))
                r = r.inflate(-2, -2)                    # then the paper
                _notched(art, bg, r, max(0, step - 1))
                return pygame.transform.scale(art, (aw * S, ah * S)).subsurface(
                    (0, 0, w, h)).copy()
            step = max(0, step - 1)
        _notched(art, bg, r, step)
        if BEVEL and r.width > 2 and r.height > 2:       # bevel
            hi, lo = _shade(bg, 22), _shade(bg, -18)
            art.fill(hi, (r.left + step, r.top, r.width - 2 * step, 1))
            art.fill(hi, (r.left, r.top + step, 1, r.height - 2 * step))
            art.fill(lo, (r.left + step, r.bottom - 1, r.width - 2 * step, 1))
            art.fill(lo, (r.right - 1, r.top + step, 1, r.height - 2 * step))
        big = pygame.transform.scale(art, (aw * S, ah * S))
        return big.subsurface((0, 0, w, h)).copy()

    @staticmethod
    def _nine_slice(img, w, h) -> pygame.Surface:
        iw, ih = img.get_size()
        cw, ch = iw // 3, ih // 3
        out = pygame.Surface((w, h), pygame.SRCALPHA)
        cw, ch = min(cw, w // 2), min(ch, h // 2)

        def cell(cx, cy):
            return img.subsurface((cx * (iw // 3), cy * (ih // 3), cw, ch))

        mid_w, mid_h = max(0, w - 2 * cw), max(0, h - 2 * ch)
        for cy, y, hh in ((0, 0, ch), (1, ch, mid_h), (2, h - ch, ch)):
            for cx, x, ww in ((0, 0, cw), (1, cw, mid_w), (2, w - cw, cw)):
                if ww <= 0 or hh <= 0:
                    continue
                piece = cell(cx, cy)
                if (ww, hh) != piece.get_size():
                    for ty in range(y, y + hh, ch):          # tile, crisp
                        for tx in range(x, x + ww, cw):
                            out.blit(piece, (tx, ty),
                                     (0, 0, min(cw, x + ww - tx),
                                      min(ch, y + hh - ty)))
                else:
                    out.blit(piece, (x, y))
        return out


_skin = Skin()


def set_skin(skin: Skin) -> None:
    """Install the skin for the running game (Game does this on load)."""
    global _skin
    _skin = skin


def skin() -> Skin:
    return _skin


def radius_step(radius) -> int:
    """Map a legacy border radius (screen px) to a pixel corner step."""
    if radius is None:
        return CORNER_STEP
    return 0 if radius <= 0 else min(CORNER_STEP, 1 if radius < 3 * S else 2)


def draw_frame(surf, rect, bg, border=None, *, radius=None,
               light: bool = False) -> None:
    rect = pygame.Rect(rect)
    if rect.width <= 0 or rect.height <= 0:
        return
    surf.blit(_skin.frame(rect.size, bg, border, step=radius_step(radius),
                          light=light), rect.topleft)


# ── cursor and bars ──────────────────────────────────────────────────
_ARROW = ["#...", "##..", "###.", "####", "###.", "##..", "#..."]


def draw_cursor(surf, x: int, cy: int, color=None,
                t: int | None = None, *, left: bool = False) -> None:
    """Pixel ▶ pointer with its tip at x, vertically centred on cy (◀ with
    left=True). With a frame counter `t` it nudges every half second."""
    color = ACCENT if color is None else color
    if CURSOR_NUDGE and t is not None and (t // 30) % 2:
        x += -S if left else S
    h = len(_ARROW)
    top = cy - (h * S) // 2
    shadow = _shade(color, -150)
    rows = [r[::-1] for r in _ARROW] if left else _ARROW
    x0 = x if left else x - 4 * S
    for off, col in ((S, shadow), (0, color)):
        for yy, row in enumerate(rows):
            for xx, c in enumerate(row):
                if c == "#":
                    surf.fill(col, (x0 + xx * S + off, top + yy * S + off, S, S))


def draw_bar(surf, rect, frac: float, color, track=(40, 46, 62),
             outline=(24, 26, 36)) -> None:
    """Square pixel gauge: outline, dark track, two-tone fill."""
    rect = pygame.Rect(rect)
    surf.fill(outline, rect)
    inner = rect.inflate(-2 * S, -2 * S) if rect.height > 2 * S else rect
    surf.fill(track, inner)
    frac = max(0.0, min(1.0, frac))
    if frac <= 0 or inner.width <= 0:
        return
    fill = inner.copy()
    fill.width = max(S, int(inner.width * frac))
    surf.fill(color, fill)
    hi = fill.copy()
    hi.height = max(1, min(S, fill.height // 2))
    surf.fill(_shade(color, 40), hi)                 # top highlight


def draw_backdrop(surf, t: int = 0, base=(26, 32, 48)) -> None:
    """Full-screen menu background: dark base with slowly drifting
    diagonal pixel stripes (a light, non-distracting texture)."""
    surf.fill(base)
    w, h = surf.get_size()
    stripe = _shade(base, 8)
    band, period = 6 * S, 16 * S
    off = (t // 4) % period
    for x0 in range(-h - period + off, w + period, period):
        pygame.draw.polygon(surf, stripe, [(x0, h), (x0 + band, h),
                                           (x0 + band + h, 0), (x0 + h, 0)])
