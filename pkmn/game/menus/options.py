"""OPTIONS in the pause menu: the text box, and the way to the controls."""
from __future__ import annotations

import pygame

from .. import text_boxes, ui
from ..battle_timing import GRID_TEXT
from ..config import A, B, LEFT, LOGICAL_H, LOGICAL_W, RIGHT, SCALE as S
from ..dialog import (BOX_BORDER, draw_box, draw_panel, PANEL_DARK, PANEL_SEL,
                      TEXT)
from ..scene import Scene
from .common import nav_list


class OptionsScene(Scene):
    """Up/Down choose a row, Left/Right change it. A new text box shows at
    once, in this menu and in the sample under it, and goes into the save."""
    translucent = True
    ROW = 18 * S
    LABELS = {"text_box": "TEXT BOX", "controls": "CONTROLS"}

    def __init__(self, game):
        super().__init__(game)
        self.cursor = 0
        self.t = 0
        self.rows = ["text_box"] if self.wanted(game) else []
        if game.feature("controls", True):
            self.rows.append("controls")

    @staticmethod
    def wanted(game) -> bool:
        """True if the game gives the player something to choose here."""
        return len(text_boxes.listed(game.manifest)) > 1

    def update(self) -> None:
        self.t += 1

    def handle(self, inp) -> None:
        nav_list(self, inp, len(self.rows))
        if B in inp.pressed:
            self.game.audio.play_sfx("menu_back")
            self.game.pop()
            return
        row = self.rows[self.cursor]
        if row == "text_box":
            if inp.pressed & {A, LEFT, RIGHT}:
                text_boxes.choose(self.game, -1 if LEFT in inp.pressed else 1)
                self.game.audio.play_sfx("menu_move")
        elif A in inp.pressed:
            from .pause import ControlsScene
            self.game.push(ControlsScene(self.game))

    def draw(self, surf) -> None:
        font, big = self.game.assets.font, self.game.assets.font_big
        fh = font.get_height()
        rect = pygame.Rect(8 * S, 8 * S, LOGICAL_W - 16 * S,
                           34 * S + self.ROW * len(self.rows))
        draw_panel(surf, rect, PANEL_DARK, BOX_BORDER, radius=6 * S)
        surf.blit(big.render("OPTIONS", True, (255, 255, 255)),
                  (rect.x + 8 * S, rect.y + 7 * S))
        for i, row in enumerate(self.rows):
            r = pygame.Rect(rect.x + 6 * S, rect.y + 28 * S + i * self.ROW,
                            rect.width - 12 * S, self.ROW - 2 * S)
            here = i == self.cursor
            if here:
                draw_panel(surf, r, PANEL_SEL, None, radius=3 * S)
            col = (255, 255, 255) if here else GRID_TEXT
            y = r.y + (r.height - fh) // 2
            surf.blit(font.render(self.LABELS[row], True, col), (r.x + 6 * S, y))
            if row == "text_box":
                self._draw_value(surf, r, y, col, here)
        rect = pygame.Rect(4 * S, LOGICAL_H - 52 * S, LOGICAL_W - 8 * S, 48 * S)
        draw_box(surf, rect)
        change = self.rows[self.cursor] == "text_box"
        for i, (line, col) in enumerate((
                ("People's words will look like this.", TEXT),
                ("Left/Right: change   B: back" if change
                 else "A: open   B: back", BOX_BORDER))):
            surf.blit(font.render(line, True, col),
                      (rect.x + 8 * S, rect.y + (7 + 14 * i) * S))

    def _draw_value(self, surf, r, y, col, here) -> None:
        font = self.game.assets.font
        label = font.render(text_boxes.name(text_boxes.chosen(self.game)),
                            True, col)
        x0, x1 = r.x + 84 * S, r.right - 6 * S        # the two arrows' tips
        surf.blit(label, ((x0 + x1 - label.get_width()) // 2, y))
        if here:
            t = self.t
            ui.draw_cursor(surf, x0, r.centery, ui.ACCENT, t, left=True)
            ui.draw_cursor(surf, x1, r.centery, ui.ACCENT, t)
