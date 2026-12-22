"""The phone's list of numbers: A calls, B hangs up."""
from __future__ import annotations

import pygame

from ..config import A, B, LOGICAL_H, LOGICAL_W, SCALE as S
from ..dialog import BOX_BORDER, draw_box, fit_text, TEXT
from ..scene import Scene
from ..ui import draw_cursor
from .common import nav_list


class PhoneScene(Scene):
    translucent = True
    ROW = 16 * S

    def __init__(self, game):
        super().__init__(game)
        self.phone = game.overworld().phone
        self.cursor = 0
        self.t = 0

    def update(self) -> None:
        self.t += 1

    def handle(self, inp) -> None:
        people = self.phone.contacts()
        nav_list(self, inp, len(people))
        if B in inp.pressed:
            self.game.pop()
        elif A in inp.pressed and people:
            self.phone.dial(people[self.cursor][0])

    def draw(self, surf) -> None:
        font, big = self.game.assets.font, self.game.assets.font_big
        rect = pygame.Rect(8 * S, 8 * S, LOGICAL_W - 16 * S, LOGICAL_H - 16 * S)
        draw_box(surf, rect)
        surf.blit(big.render("PHONE", True, TEXT),
                  (rect.x + 8 * S, rect.y + 6 * S))
        people = self.phone.contacts()
        if not people:
            surf.blit(font.render("No numbers yet.", True, TEXT),
                      (rect.x + 8 * S, rect.y + 32 * S))
            return
        rows = (rect.height - 34 * S) // self.ROW
        top = max(0, min(self.cursor - rows // 2, len(people) - rows))
        for i, (_, c) in enumerate(people[top:top + rows]):
            y = rect.y + 28 * S + i * self.ROW
            if top + i == self.cursor:
                draw_cursor(surf, rect.x + 14 * S, y + 7 * S, TEXT, self.t)
            name = fit_text(font, c.get("name", "?"), 116 * S)
            surf.blit(font.render(name, True, TEXT), (rect.x + 18 * S, y))
            if c.get("map"):
                place = fit_text(font, self.phone.place(c), 88 * S)
                img = font.render(place, True, BOX_BORDER)
                surf.blit(img, (rect.right - 8 * S - img.get_width(), y))
