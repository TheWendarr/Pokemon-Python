"""A yes/no (or any short list) choice box."""
from __future__ import annotations

import pygame

from ..config import A, B, LOGICAL_H, LOGICAL_W, SCALE as S
from ..dialog import draw_box, TEXT, wrap_text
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
        self.t = 0                       # frame counter (cursor nudge)
        self.unfold = Unfold()           # the options unfold (5.3)

    def update(self) -> None:
        self.t += 1
        self.unfold.tick()

    def handle(self, inp) -> None:
        nav_list(self, inp, len(self.labels))
        if B in inp.pressed:
            self.cursor = len(self.labels) - 1   # B = last option (decline)
        if A in inp.pressed or B in inp.pressed:
            self.game.last_choice = self.cursor
            self.game.pop()

    def draw(self, surf) -> None:
        font = self.game.assets.font
        rect = pygame.Rect(4 * S, LOGICAL_H - 52 * S, LOGICAL_W - 8 * S, 48 * S)
        draw_box(surf, rect)
        for i, line in enumerate(wrap_text(font, self.prompt,
                                           rect.width - 16 * S)[:2]):
            surf.blit(font.render(line, True, TEXT),
                      (rect.x + 8 * S, rect.y + 6 * S + i * 12 * S))
        orect = pygame.Rect(LOGICAL_W - 86 * S,
                            rect.y - 14 * S * len(self.labels) - 14 * S,
                            80 * S, 14 * S * len(self.labels) + 10 * S)
        draw_box(surf, self.unfold.rect(orect))
        if not self.unfold.shown:
            return
        for i, label in enumerate(self.labels):
            y = orect.y + 5 * S + i * 14 * S
            if i == self.cursor:
                draw_cursor(surf, orect.x + 10 * S, y + font.get_height() // 2,
                            TEXT, self.t)
            surf.blit(font.render(label, True, TEXT), (orect.x + 13 * S, y))
