"""Learning a move: straight away with a free slot, else choosing which
old one to forget. Used by TMs, evolution, Rare Candy and move tutors."""
from __future__ import annotations

import pygame

from ...core.pokemon import MoveSlot
from ..config import A, B, LOGICAL_H, LOGICAL_W, SCALE as S
from ..dialog import (BOX_BORDER, PANEL_DARK, PANEL_MID, PANEL_SEL,
                      DialogScene, draw_box, draw_panel, draw_type_badge, TEXT,
                      wrap_text)
from ..scene import Scene
from ..ui import draw_backdrop
from .common import nav_list


def teach(game, mon, move_id: str, done=None) -> bool:
    """Have `mon` learn a move. `done(learned)` is called when the player
    has read or decided everything. Returns False if it already knows it."""
    done = done or (lambda learned: None)
    if mon.move_slot(move_id) is not None:
        game.push(DialogScene(game, [f"{mon.name} already knows "
                                     f"{game.data.move(move_id).name}."],
                              on_close=lambda: done(False)))
        return False
    move = game.data.move(move_id)
    if len(mon.moves) < 4:
        mon.moves.append(MoveSlot(move.id, move.pp, move.pp))
        game.audio.play_sfx("confirm")
        game.push(DialogScene(game, [f"{mon.name} learned {move.name}!"],
                              on_close=lambda: done(True)))
    else:
        game.push(LearnMoveScene(game, mon, move_id, done))
    return True


class LearnMoveScene(Scene):
    """Four known moves and the new one: pick the one to forget."""
    translucent = False

    def __init__(self, game, mon, move_id: str, done):
        super().__init__(game)
        self.mon, self.move, self.done = mon, game.data.move(move_id), done
        self.cursor = 0
        self.t = 0

    def update(self) -> None:
        self.t += 1

    def handle(self, inp) -> None:
        nav_list(self, inp, len(self.mon.moves) + 1)
        if A in inp.pressed or B in inp.pressed:
            keep = B in inp.pressed or self.cursor == len(self.mon.moves)
            self.game.pop()
            if keep:
                lines = [f"{self.mon.name} did not learn {self.move.name}."]
            else:
                old = self.game.data.move(self.mon.moves[self.cursor].move_id)
                self.mon.moves[self.cursor] = MoveSlot(
                    self.move.id, self.move.pp, self.move.pp)
                lines = ["1, 2, and... poof!",
                         f"{self.mon.name} forgot {old.name}.",
                         f"And... {self.mon.name} learned {self.move.name}!"]
                self.game.audio.play_sfx("confirm")
            self.game.push(DialogScene(self.game, lines,
                                       on_close=lambda: self.done(not keep)))

    def draw(self, surf) -> None:
        font = self.game.assets.font
        fh = font.get_height()
        draw_backdrop(surf, self.t)
        rows = [self.game.data.move(m.move_id) for m in self.mon.moves]
        rows.append(self.move)
        M, rh = 6 * S, 21 * S
        for i, mv in enumerate(rows):
            r = pygame.Rect(M, M + i * (rh + 2 * S) + (4 * S if i == 4 else 0),
                            LOGICAL_W - 2 * M, rh)
            on = i == self.cursor
            draw_panel(surf, r, PANEL_SEL if on else
                       PANEL_DARK if mv is self.move else PANEL_MID,
                       (248, 248, 255) if on else BOX_BORDER)
            badge = draw_type_badge(surf, font, mv.type, r.x + 6 * S,
                                    r.centery - fh // 2 - S)
            surf.blit(font.render(mv.name, True, (245, 248, 255)),
                      (max(badge.right + 6 * S, r.x + 70 * S),
                       r.centery - fh // 2))
            tail = "NEW" if mv is self.move else \
                f"PP {self.mon.moves[i].pp}/{self.mon.moves[i].pp_max}"
            g = font.render(tail, True, (180, 200, 236))
            surf.blit(g, (r.right - g.get_width() - 8 * S, r.centery - fh // 2))
        foot = pygame.Rect(M, LOGICAL_H - M - 50 * S, LOGICAL_W - 2 * M, 50 * S)
        draw_box(surf, foot)
        mv = rows[self.cursor]
        power = mv.power or "--"
        acc = f"{mv.accuracy}%" if mv.accuracy else "--"
        lines = [f"Power {power}   Accuracy {acc}   {str(mv.category).title()}"]
        lines += wrap_text(font, "A: don't learn it" if mv is self.move else
                           f"A: forget {mv.name}   B: don't learn "
                           f"{self.move.name}", foot.w - 16 * S)
        for i, line in enumerate(lines[:3]):
            surf.blit(font.render(line, True, TEXT),
                      (foot.x + 8 * S, foot.y + 7 * S + i * 13 * S))
