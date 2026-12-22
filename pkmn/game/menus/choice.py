"""A yes/no (or any list) choice box. Lists too long for the screen
scroll: the box shows as many rows as fit above the prompt, with arrows
at the edge that has more."""
from __future__ import annotations

import pygame

from ..config import A, B, LOGICAL_H, LOGICAL_W, SCALE as S
from ..dialog import draw_box, fill_text, TEXT, wrap_text
from ..scene import Scene
from ..ui import Unfold, draw_cursor
from .common import nav_list


class ChoiceScene(Scene):
    """Script `choice`: prompt + options; the pick lands on
    game.last_choice and the runner splices that branch."""
    translucent = True

    def __init__(self, game, prompt, labels):
        super().__init__(game)
        self.prompt = prompt
        self.labels = labels or ["OK"]
        self.cursor = 0
        self.top = 0                     # first visible row (long lists)
        self.t = 0                       # frame counter (cursor nudge)
        self.unfold = Unfold()           # the options unfold (5.3)

    def update(self) -> None:
        self.t += 1
        self.unfold.tick()

    def handle(self, inp) -> None:
        nav_list(self, inp, len(self.labels))
        self._scroll()
        if B in inp.pressed:
            self.cursor = len(self.labels) - 1   # B = last option (decline)
        if A in inp.pressed or B in inp.pressed:
            self.game.last_choice = self.cursor
            self.game.pop()
            if self.on_pick:
                self.on_pick(self.cursor)

    ROW = 14 * S

    on_pick = None                       # see ask()

    def visible_rows(self) -> int:
        """Rows that fit between the screen top and the prompt box."""
        room = (LOGICAL_H - 52 * S) - 14 * S - 10 * S - 4 * S
        return max(1, min(len(self.labels), room // self.ROW))

    def _scroll(self) -> None:
        n = self.visible_rows()
        if self.cursor < self.top:
            self.top = self.cursor
        elif self.cursor >= self.top + n:
            self.top = self.cursor - n + 1
        self.top = max(0, min(self.top, len(self.labels) - n))

    def draw(self, surf) -> None:
        font = self.game.assets.font
        rect = pygame.Rect(4 * S, LOGICAL_H - 52 * S, LOGICAL_W - 8 * S, 48 * S)
        draw_box(surf, rect)
        for i, line in enumerate(wrap_text(font, self.prompt,
                                           rect.width - 16 * S)[:2]):
            surf.blit(font.render(line, True, TEXT),
                      (rect.x + 8 * S, rect.y + 6 * S + i * 12 * S))
        self._scroll()
        n = self.visible_rows()
        w = max(80 * S, 22 * S + max(font.size(x)[0] for x in self.labels))
        orect = pygame.Rect(LOGICAL_W - 6 * S - w,
                            rect.y - self.ROW * n - 14 * S,
                            w, self.ROW * n + 10 * S)
        draw_box(surf, self.unfold.rect(orect))
        if not self.unfold.shown:
            return
        rows = self.labels[self.top:self.top + n]
        for j, label in enumerate(rows):
            i = self.top + j
            y = orect.y + 5 * S + j * self.ROW
            if i == self.cursor:
                draw_cursor(surf, orect.x + 10 * S, y + font.get_height() // 2,
                            TEXT, self.t)
            surf.blit(font.render(label, True, TEXT), (orect.x + 13 * S, y))
        cx = orect.right - 9 * S                  # more-rows arrows
        if self.top > 0:
            pygame.draw.polygon(surf, TEXT, [(cx - 3 * S, orect.y + 6 * S),
                                             (cx + 3 * S, orect.y + 6 * S),
                                             (cx, orect.y + 3 * S)])
        if self.top + n < len(self.labels):
            b = orect.bottom
            pygame.draw.polygon(surf, TEXT, [(cx - 3 * S, b - 6 * S),
                                             (cx + 3 * S, b - 6 * S),
                                             (cx, b - 3 * S)])


def ask(game, prompt: str, labels, on_pick) -> None:
    """Put a question to the player; `on_pick(index)` gets the answer (B
    gives the last one)."""
    sc = ChoiceScene(game, fill_text(game, prompt), list(labels))
    sc.on_pick = on_pick
    game.push(sc)
