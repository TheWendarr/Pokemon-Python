"""The name-entry keyboard: player, creature and box names."""
from __future__ import annotations

import pygame

from ..config import (A, B, DOWN, LEFT, LOGICAL_H, LOGICAL_W, RIGHT,
                      SCALE as S, START, UP)
from ..dialog import BOX_BORDER, TEXT, draw_box, draw_panel
from ..scene import Scene
from ..ui import draw_backdrop

COLS = 13
PAGES = (
    ("ABCDEFGHIJKLM", "NOPQRSTUVWXYZ", "0123456789.,-", "'!?&:/()+* \u2642\u2640"),
    ("abcdefghijklm", "nopqrstuvwxyz", "0123456789.,-", "'!?&:/()+* \u2642\u2640"),
)
KEYS = ("CASE", "SPACE", "DELETE", "OK")


class NameEntryScene(Scene):
    """Pick letters with the d-pad. A types, B deletes, START jumps to OK.
    `on_done(name)` gets the trimmed name, or `default` if it is blank.
    Without a default OK does nothing until there is a name."""
    translucent = False

    def __init__(self, game, prompt: str, on_done, *, default: str = "",
                 text: str = "", max_len: int = 10):
        super().__init__(game)
        self.prompt, self.on_done = prompt, on_done
        self.default, self.max_len = default, max_len
        self.text = text[:max_len]
        self.page = 0
        self.row = self.col = 0              # row 4 is the KEYS row
        self.t = 0

    def update(self) -> None:
        self.t += 1

    def handle(self, inp) -> None:
        keys_row = len(PAGES[0])
        moved = True
        if UP in inp.pressed:
            self._to_row((self.row - 1) % (keys_row + 1))
        elif DOWN in inp.pressed:
            self._to_row((self.row + 1) % (keys_row + 1))
        elif LEFT in inp.pressed or RIGHT in inp.pressed:
            n = len(KEYS) if self.row == keys_row else COLS
            self.col = (self.col + (1 if RIGHT in inp.pressed else -1)) % n
        elif START in inp.pressed:
            self.row, self.col = keys_row, KEYS.index("OK")
        else:
            moved = False
        if moved:
            self.game.audio.play_sfx("menu_move")
        elif B in inp.pressed:
            self._delete()
        elif A in inp.pressed:
            if self.row < keys_row:
                self._type(PAGES[self.page][self.row][self.col])
            else:
                self._key(KEYS[self.col])

    def _to_row(self, row: int) -> None:
        """Move between rows, keeping the cursor under the same spot."""
        last = len(PAGES[0])
        if row == last and self.row != last:
            self.col = self.col * len(KEYS) // COLS
        elif self.row == last and row != last:
            self.col = self.col * COLS // len(KEYS) + 1
        self.row = row

    def _type(self, ch: str) -> None:
        if len(self.text) >= self.max_len:
            self.game.audio.play_sfx("bump")
            return
        self.text += ch
        self.game.audio.play_sfx("menu_move")
        if self.page == 0 and len(self.text) == 1 and ch.isupper():
            self.page = 1                    # a capital, then small letters

    def _delete(self) -> None:
        self.text = self.text[:-1]
        self.game.audio.play_sfx("menu_back")

    def _key(self, key: str) -> None:
        if key == "CASE":
            self.page = 1 - self.page
        elif key == "SPACE":
            self._type(" ")
        elif key == "DELETE":
            self._delete()
        elif not (self.text.strip() or self.default):
            self.game.audio.play_sfx("bump")
        else:
            self.game.audio.play_sfx("confirm")
            self.on_done(self.text.strip() or self.default)
            self.game.pop()                  # a script goes on: name it first

    def draw(self, surf) -> None:
        font, big = self.game.assets.font, self.game.assets.font_big
        draw_backdrop(surf, self.t)
        top = pygame.Rect(8 * S, 8 * S, LOGICAL_W - 16 * S, 52 * S)
        draw_box(surf, top)
        surf.blit(font.render(self.prompt, True, TEXT),
                  (top.x + 8 * S, top.y + 7 * S))
        cw = 11 * S
        x0 = top.centerx - cw * self.max_len // 2
        for i in range(self.max_len):
            x = x0 + i * cw
            on = i == len(self.text) and (self.t // 20) % 2 == 0
            pygame.draw.rect(surf, TEXT if on else BOX_BORDER,
                             (x + S, top.bottom - 10 * S, cw - 2 * S, S))
            if i < len(self.text):
                g = big.render(self.text[i], True, TEXT)
                surf.blit(g, g.get_rect(midbottom=(x + cw // 2,
                                                   top.bottom - 11 * S)))
        pad = pygame.Rect(8 * S, top.bottom + 6 * S, LOGICAL_W - 16 * S,
                          LOGICAL_H - top.bottom - 14 * S)
        draw_box(surf, pad)
        cw, rh = (pad.w - 16 * S) // COLS, 18 * S
        for r, line in enumerate(PAGES[self.page]):
            for c, ch in enumerate(line):
                cell = pygame.Rect(pad.x + 8 * S + c * cw,
                                   pad.y + 6 * S + r * rh, cw, rh - 2 * S)
                self._cell(surf, font, cell, ch, (self.row, self.col) == (r, c))
        kw = (pad.w - 16 * S) // len(KEYS)
        for c, key in enumerate(KEYS):
            label = ("abc" if self.page == 0 else "ABC") if key == "CASE" else key
            cell = pygame.Rect(pad.x + 8 * S + c * kw + S,
                               pad.bottom - rh - 4 * S, kw - 2 * S, rh)
            self._cell(surf, font, cell, label,
                       self.row == len(PAGES[0]) and self.col == c, button=True)

    @staticmethod
    def _cell(surf, font, cell, label, on, button=False) -> None:
        if on or button:
            draw_panel(surf, cell, (72, 112, 184) if on else (214, 218, 222),
                       (32, 48, 80) if on else None, radius=2 * S)
        g = font.render(label, True, (255, 255, 255) if on else TEXT)
        surf.blit(g, g.get_rect(center=cell.center))
