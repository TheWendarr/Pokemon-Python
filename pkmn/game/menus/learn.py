"""Learning a move: straight away with a free slot, else choosing which
old one to forget. Used by battles, TMs, evolution, Rare Candy and move
tutors."""
from __future__ import annotations

import pygame

from ...core.pokemon import MoveSlot
from ..battle_timing import YES_NO
from ..config import (A, B, DOWN, LEFT, LOGICAL_H, LOGICAL_W, RIGHT,
                      SCALE as S, UP)
from ..dialog import (BOX_BORDER, PANEL_DARK, PANEL_MID, TEXT, TYPE_PALETTE,
                      DialogScene, draw_box, draw_panel, draw_type_badge,
                      fit_text, wrap_text)
from ..scene import Scene
from ..ui import draw_backdrop, draw_cursor
from .choice import ask as ask_choice

NEW = (232, 160, 64)                 # what marks the move not learned yet


# ── what is said around it ───────────────────────────────────────────
def offer_words(mon, move) -> list[str]:
    return [f"{mon.name} wants to learn {move.name}!",
            "Should it forget a move to learn it?"]


def give_up_words(move) -> str:
    return f"Give up on learning {move.name}?"


def outcome_words(mon, move, old=None) -> list[str]:
    """`old` is the move that made room, None if `move` was given up."""
    if old is None:
        return [f"{mon.name} did not learn {move.name}."]
    return ["1, 2, and... poof!", f"{mon.name} forgot {old.name}.",
            f"And... {mon.name} learned {move.name}!"]


def teach(game, mon, move_id: str, done=None, ask: bool = False) -> bool:
    """Have `mon` learn a move. `done(learned)` is called when the player
    has read or decided everything. With `ask` the player is first asked
    whether to forget a move for it. Returns False if it already knows it."""
    done = done or (lambda learned: None)
    move = game.data.move(move_id)
    if mon.move_slot(move_id) is not None:
        game.push(DialogScene(game, [f"{mon.name} already knows "
                                     f"{move.name}."],
                              on_close=lambda: done(False)))
        return False
    if len(mon.moves) < 4:
        mon.moves.append(MoveSlot(move.id, move.pp, move.pp))
        game.audio.play_sfx("confirm")
        game.push(DialogScene(game, [f"{mon.name} learned {move.name}!"],
                              on_close=lambda: done(True)))
        return True

    def picked(index):
        old = None
        if index is not None:
            old = game.data.move(mon.moves[index].move_id)
            mon.moves[index] = MoveSlot(move.id, move.pp, move.pp)
            game.audio.play_sfx("confirm")
        game.push(DialogScene(game, outcome_words(mon, move, old),
                              on_close=lambda: done(old is not None)))

    def choose():
        game.push(LearnMoveScene(game, mon, move_id, picked))

    def offer():
        ask_choice(game, " ".join(offer_words(mon, move)), YES_NO,
                   lambda i: give_up() if i else choose())

    def give_up():
        ask_choice(game, give_up_words(move), YES_NO,
                   lambda i: offer() if i else picked(None))
    (offer if ask else choose)()
    return True


class LearnMoveScene(Scene):
    """The known moves and the new one as cards, like the party, with the
    details of the one under the cursor. A on a known move forgets it for
    the new one; A on the new one, or B, gives that up. Either is asked
    about first. `on_pick` gets the index to forget, or None."""
    translucent = False
    ROWS = 3

    def __init__(self, game, mon, move_id: str, on_pick, moves=None):
        """`moves`: the MoveSlots to choose from, by default the ones
        `mon` has."""
        super().__init__(game)
        self.mon, self.move, self.on_pick = mon, game.data.move(move_id), on_pick
        self.slots = list(mon.moves if moves is None else moves)
        self.cursor = 0
        self.sure: int | None = None     # YES/NO cursor (None: not asked)
        self.t = 0

    @property
    def on_new(self) -> bool:
        return self.cursor == len(self.slots)

    def shown(self, i: int):
        """(move, PP left, PP in all) of card `i`."""
        if i == len(self.slots):
            return self.move, self.move.pp, self.move.pp
        slot = self.slots[i]
        return self.game.data.move(slot.move_id), slot.pp, slot.pp_max

    def update(self) -> None:
        self.t += 1

    def handle(self, inp) -> None:
        sfx = self.game.audio.play_sfx
        if self.sure is not None:
            if inp.pressed & {UP, DOWN}:
                self.sure = 1 - self.sure
                sfx("menu_move")
            if B in inp.pressed or (A in inp.pressed and self.sure):
                self.sure = None
                sfx("menu_back")
            elif A in inp.pressed:
                self.game.pop()
                self.on_pick(None if self.on_new else self.cursor)
            return
        last = len(self.slots)
        for key, step in ((LEFT, -1), (RIGHT, 1), (UP, -2), (DOWN, 2)):
            if key in inp.pressed:
                to = self.cursor + step
                if key == DOWN and self.cursor // 2 < last // 2:
                    to = min(to, last)       # the last row is half full
                if 0 <= to <= last:
                    self.cursor = to
                    sfx("menu_move")
                break
        if B in inp.pressed:
            self.cursor = last
        if A in inp.pressed or B in inp.pressed:
            self.sure = 0
            sfx("confirm")

    # ── drawing ──────────────────────────────────────────────────────
    def draw(self, surf) -> None:
        font = self.game.assets.font
        fh = font.get_height()
        draw_backdrop(surf, self.t)
        M, GAP, foot_h, card_h = 6 * S, 4 * S, 26 * S, 27 * S
        col_w = (LOGICAL_W - 2 * M - GAP) // 2
        cells = [pygame.Rect(M + i % 2 * (col_w + GAP),
                             M + i // 2 * (card_h + GAP), col_w, card_h)
                 for i in range(2 * self.ROWS)]
        for i in range(len(self.slots) + 1):
            self._draw_card(surf, cells[i], i)
        self._draw_mon(surf, cells[-1])

        foot = pygame.Rect(M, LOGICAL_H - M - foot_h, LOGICAL_W - 2 * M, foot_h)
        top = cells[-1].bottom + GAP
        self._draw_details(surf, pygame.Rect(M, top, foot.w,
                                             foot.y - GAP - top))
        draw_panel(surf, foot, PANEL_DARK, BOX_BORDER)
        name = self.shown(self.cursor)[0].name
        if self.sure is None:
            hint, keys = "Forget which move?", "A: select   B: stop"
        else:
            hint, keys = (give_up_words(self.move) if self.on_new else
                          f"Forget {name} for {self.move.name}?"), "A: OK"
        kw = font.size(keys)[0]
        surf.blit(font.render(fit_text(font, hint, foot.w - kw - 24 * S), True,
                              (235, 242, 255)),
                  (foot.x + 8 * S, foot.centery - fh // 2))
        surf.blit(font.render(keys, True, (150, 170, 205)),
                  (foot.right - kw - 8 * S, foot.centery - fh // 2))
        if self.sure is not None:
            self._draw_sure(surf, foot)

    def _draw_card(self, surf, card, i: int) -> None:
        font = self.game.assets.font
        fh = font.get_height()
        move, pp, pp_max = self.shown(i)
        new, on = i == len(self.slots), i == self.cursor
        draw_panel(surf, card, (52, 72, 118) if on else PANEL_MID,
                   (248, 248, 255) if on else NEW if new else BOX_BORDER)
        x, right = card.x + 6 * S, card.right - 6 * S
        y = card.y + 2 * S
        if new:
            tag = font.render("NEW", True, NEW)
            surf.blit(tag, (right - tag.get_width(), y))
            room = right - tag.get_width() - 4 * S - x
        else:
            room = right - x
        surf.blit(font.render(fit_text(font, move.name, room), True,
                              (255, 255, 255)), (x, y))
        y += fh
        draw_type_badge(surf, font, move.type, x, y)
        low = (240, 80, 64) if not pp else (240, 200, 64) \
            if pp <= pp_max // 4 else (225, 242, 255)
        t = font.render(f"PP {pp}/{pp_max}", True, low)
        surf.blit(t, (right - t.get_width(), y + S))

    def _draw_mon(self, surf, card) -> None:
        """Who is learning, as on its party card."""
        font, mon, sp = self.game.assets.font, self.mon, self.mon.species
        draw_panel(surf, card, PANEL_DARK, None)
        accent = TYPE_PALETTE.get(sp.types[0], TYPE_PALETTE["normal"])[0]
        box = pygame.Rect(card.x + 3 * S, card.y + 3 * S,
                          card.h - 6 * S, card.h - 6 * S)
        draw_panel(surf, box, tuple(c // 3 for c in accent), accent,
                   radius=2 * S)
        icon = self.game.assets.icon(mon.species_id, mon.name, box.h - 2 * S,
                                     dex=getattr(sp, "dex", None))
        surf.blit(icon, icon.get_rect(center=box.center))
        x, y = box.right + 6 * S, card.y + 2 * S
        surf.blit(font.render(fit_text(font, mon.name, card.right - 6 * S - x),
                              True, (255, 255, 255)), (x, y))
        surf.blit(font.render(f"Lv{mon.level}", True, (220, 236, 255)),
                  (x, y + font.get_height() + S))

    def _draw_details(self, surf, rect) -> None:
        font = self.game.assets.font
        draw_panel(surf, rect, PANEL_DARK, BOX_BORDER)
        move = self.shown(self.cursor)[0]
        y = rect.y + 5 * S
        for at, label, value in (
                (8, "Power", move.power or "--"),
                (70, "Accuracy", f"{move.accuracy}%" if move.accuracy
                 else "--"),
                (154, "Kind", str(move.category).title())):
            t = font.render(label, True, (150, 170, 205))
            surf.blit(t, (rect.x + at * S, y))
            surf.blit(font.render(str(value), True, (255, 255, 255)),
                      (rect.x + at * S + t.get_width() + 4 * S, y))
        for line in wrap_text(font, move.short_effect or "No description.",
                              rect.w - 16 * S)[:3]:
            y += font.get_height() + S
            surf.blit(font.render(line, True, (235, 242, 255)),
                      (rect.x + 8 * S, y + S))

    def _draw_sure(self, surf, foot) -> None:
        font = self.game.assets.font
        row = 14 * S
        box = pygame.Rect(foot.right - 52 * S, foot.y - 4 * S - 36 * S,
                          52 * S, 36 * S)
        draw_box(surf, box)
        for i, label in enumerate(YES_NO):
            y = box.y + 4 * S + i * row
            surf.blit(font.render(label, True, TEXT),
                      (box.x + 14 * S, y + (row - font.get_height()) // 2))
            if i == self.sure:
                draw_cursor(surf, box.x + 10 * S, y + row // 2, TEXT, self.t)
