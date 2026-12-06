"""The full-screen party grid and the held-item picker."""
from __future__ import annotations

import pygame

from ..config import (A, B, DOWN, LEFT, LOGICAL_H, LOGICAL_W, RIGHT,
                      SCALE as S, UP)
from ..dialog import (BOX_BORDER, draw_box, draw_hp_bar, draw_panel,
                      draw_status_badge, fit_text, PANEL_DARK, PANEL_MID,
                      TEXT, TYPE_PALETTE)
from ..scene import Scene
from ..ui import draw_backdrop, draw_cursor
from .common import nav_list
from .summary import SummaryScene


class PartyScene(Scene):
    """Party list. A on a slot opens a small menu — SUMMARY, MOVE, CANCEL.
    Choosing MOVE picks the mon up; pick another slot to swap them into
    place. B backs out (cancelling a move-in-progress first).

    Full-screen layout: a 2 x 3 grid in reading order (lead top-left,
    second top-right). LEFT/RIGHT step one slot, UP/DOWN one row."""
    translucent = False
    ACTIONS = ("SUMMARY", "MOVE", "ITEM", "CANCEL")
    ROWS = 3

    def __init__(self, game):
        super().__init__(game)
        self.cursor = 0
        self.held: int | None = None      # slot being moved
        self.menu: int | None = None      # action-menu cursor (None = closed)
        self.note = ""
        self.t = 0                         # frame counter (cursor bob)

    def handle(self, inp) -> None:
        party = self.game.state.party
        if self.menu is not None:                     # action menu is open
            before = self.menu
            if UP in inp.pressed:
                self.menu = max(0, self.menu - 1)
            if DOWN in inp.pressed:
                self.menu = min(len(self.ACTIONS) - 1, self.menu + 1)
            if self.menu != before:
                self.game.audio.play_sfx("menu_move")
            if B in inp.pressed:
                self.menu = None
            elif A in inp.pressed:
                act = self.ACTIONS[self.menu]
                self.menu = None
                if act == "SUMMARY":
                    self.game.push(SummaryScene(self.game, party[self.cursor]))
                elif act == "MOVE":
                    self.held = self.cursor
                elif act == "ITEM":
                    self._toggle_item(party[self.cursor])
            return
        for key, step in ((LEFT, -1), (RIGHT, 1), (UP, -2), (DOWN, 2)):
            if key in inp.pressed:
                dest = self.cursor + step
                if 0 <= dest < len(party):
                    self.cursor = dest
                    self.game.audio.play_sfx("menu_move")
                break
        if B in inp.pressed:
            if self.held is not None:
                self.held = None                      # cancel the move
            else:
                self.game.pop()
        elif A in inp.pressed:
            if self.held is not None:                 # drop -> swap into place
                if self.held != self.cursor:
                    party[self.held], party[self.cursor] = \
                        party[self.cursor], party[self.held]
                self.held = None
            else:
                self.menu = 0                         # open the action menu

    def _toggle_item(self, mon) -> None:
        st = self.game.state
        if mon.held_item:                              # take it back
            it = self.game.data.item(mon.held_item)
            st.bag[mon.held_item] = st.bag.get(mon.held_item, 0) + 1
            self.note = f"Took the {it.name if it else mon.held_item}."
            mon.held_item = None
            self.game.audio.play_sfx("confirm")
        else:
            self.game.push(HeldItemPicker(self.game, mon))

    def update(self) -> None:
        self.t += 1

    def draw(self, surf) -> None:
        party = self.game.state.party
        font = self.game.assets.font
        FH = font.get_height()
        draw_backdrop(surf, self.t)

        M, GAP = 6 * S, 4 * S
        foot_h = 26 * S
        col_w = (LOGICAL_W - 2 * M - GAP) // 2
        card_h = (LOGICAL_H - 2 * M - foot_h - GAP - (self.ROWS - 1) * GAP) // self.ROWS
        for i in range(2 * self.ROWS):
            row, col = divmod(i, 2)
            card = pygame.Rect(M + col * (col_w + GAP),
                               M + row * (card_h + GAP), col_w, card_h)
            if i < len(party):
                self._draw_card(surf, card, party[i], i)
            else:
                draw_panel(surf, card, (30, 36, 52), (44, 52, 72), radius=2 * S)

        foot = pygame.Rect(M, LOGICAL_H - M - foot_h, LOGICAL_W - 2 * M, foot_h)
        draw_panel(surf, foot, PANEL_DARK, BOX_BORDER)
        hint = (self.note or
                ("Choose a slot to swap with." if self.held is not None
                 else "Choose a POKEMON."))
        surf.blit(font.render(hint, True, (235, 242, 255)),
                  (foot.x + 8 * S, foot.centery - FH // 2))
        keys = "A: select   B: back"
        kw = font.size(keys)[0]
        surf.blit(font.render(keys, True, (150, 170, 205)),
                  (foot.right - kw - 8 * S, foot.centery - FH // 2))

        if self.menu is not None:                     # action menu popup
            row_h = 14 * S
            mw = 64 * S
            mh = row_h * len(self.ACTIONS) + 8 * S
            mr = pygame.Rect(LOGICAL_W - M - mw, foot.y - GAP - mh, mw, mh)
            draw_box(surf, mr)
            for i, act in enumerate(self.ACTIONS):
                yy = mr.y + 4 * S + i * row_h
                surf.blit(font.render(act, True, TEXT),
                          (mr.x + 14 * S, yy + (row_h - FH) // 2))
                if i == self.menu:
                    draw_cursor(surf, mr.x + 10 * S, yy + row_h // 2,
                                TEXT, self.t)

    def _draw_card(self, surf, card, p, i) -> None:
        font = self.game.assets.font
        FH = font.get_height()
        is_sel, is_held = i == self.cursor, i == self.held
        fainted = p.current_hp <= 0
        bg = ((92, 44, 52) if fainted else (52, 72, 118) if is_sel
              else (44, 56, 90) if is_held else PANEL_MID)
        border = ((248, 248, 255) if is_sel else (232, 160, 64) if is_held
                  else BOX_BORDER)
        draw_panel(surf, card, bg, border)

        sp = self.game.data.species(p.species_id)
        ptype = sp.types[0] if sp and sp.types else "normal"
        accent = TYPE_PALETTE.get(ptype, TYPE_PALETTE["normal"])[0]
        icon_box = pygame.Rect(card.x + 4 * S, card.y + 4 * S,
                               card.height - 8 * S, card.height - 8 * S)
        draw_panel(surf, icon_box, tuple(c // 3 for c in accent), accent,
                   radius=2 * S)
        name = p.nickname or (sp.name if sp else p.species_id.title())
        lv_w = font.size(f"Lv{p.level}")[0]
        icon = self.game.assets.icon(p.species_id, name, icon_box.height - 8 * S,
                                     dex=getattr(sp, "dex", None))
        bob = -S if is_sel and (self.t // 15) % 2 else 0   # selected hops
        surf.blit(icon, icon.get_rect(center=(icon_box.centerx,
                                              icon_box.centery + bob)))

        tx = icon_box.right + 6 * S
        right = card.right - 6 * S
        ty = card.y + 5 * S
        surf.blit(font.render(fit_text(font, name, right - lv_w - 4 * S - tx),
                              True, (255, 255, 255)), (tx, ty))
        lv = font.render(f"Lv{p.level}", True, (220, 236, 255))
        surf.blit(lv, (right - lv.get_width(), ty))
        if p.held_item:                                # held-item tag
            tag = pygame.Rect(icon_box.right - 7 * S, icon_box.bottom - 7 * S,
                              6 * S, 6 * S)
            draw_panel(surf, tag, (240, 176, 64), (60, 40, 20), radius=0)

        bar_y = ty + FH + 3 * S
        bar = pygame.Rect(tx, bar_y, right - tx, 5 * S)
        frac = max(0.0, min(1.0, p.current_hp / max(1, p.max_hp)))
        draw_hp_bar(surf, bar, frac)
        line_y = bar.bottom + 2 * S
        hp = font.render(f"{max(0, p.current_hp)}/{p.max_hp}", True,
                         (225, 242, 255))
        surf.blit(hp, (right - hp.get_width(), line_y))
        room = right - hp.get_width() - 4 * S - tx     # left of the HP text
        if fainted:
            draw_status_badge(surf, font, "fainted", tx, line_y)
        elif p.status:
            draw_status_badge(surf, font, p.status, tx, line_y)
        elif p.held_item:
            it = self.game.data.item(p.held_item)
            iname = it.name if it else p.held_item.replace("-", " ").title()
            surf.blit(font.render(fit_text(font, iname, room), True,
                                  (240, 200, 120)), (tx, line_y))


class HeldItemPicker(Scene):
    """Choose a holdable bag item for `mon` to hold; swaps any current item."""
    translucent = True

    def __init__(self, game, mon):
        super().__init__(game)
        self.mon = mon
        self.cursor = 0

    def items(self):
        out = []
        for iid, qty in sorted(self.game.state.bag.items()):
            it = self.game.data.item(iid)
            if qty > 0 and it and it.holdable and not it.is_ball:
                out.append((iid, it.name, qty))
        return out

    def handle(self, inp) -> None:
        items = self.items()
        nav_list(self, inp, len(items))
        if B in inp.pressed:
            self.game.audio.play_sfx("menu_back")
            self.game.pop()
            return
        if A in inp.pressed and items:
            iid, name, _ = items[min(self.cursor, len(items) - 1)]
            st = self.game.state
            if self.mon.held_item:                     # return the old one
                st.bag[self.mon.held_item] = \
                    st.bag.get(self.mon.held_item, 0) + 1
            st.bag[iid] = st.bag.get(iid, 0) - 1
            if st.bag[iid] <= 0:
                del st.bag[iid]
            self.mon.held_item = iid
            self.game.audio.play_sfx("confirm")
            self.game.pop()

    def draw(self, surf) -> None:
        font = self.game.assets.font
        items = self.items()
        rect = pygame.Rect(8 * S, 8 * S, 200 * S,
                           14 * S * max(1, len(items)) + 46 * S)
        draw_box(surf, rect)
        who = self.mon.nickname or self.mon.species_id.title()
        surf.blit(font.render(f"Give to {who}:", True, TEXT),
                  (rect.x + 8 * S, rect.y + 6 * S))
        if not items:
            surf.blit(font.render("(no holdable items)", True, TEXT),
                      (rect.x + 14 * S, rect.y + 24 * S))
        for i, (iid, name, qty) in enumerate(items):
            y = rect.y + 24 * S + i * 14 * S
            if i == self.cursor:
                draw_cursor(surf, rect.x + 5 * S + 7 * S, y + font.get_height() // 2, TEXT)
            surf.blit(font.render(f"{name}  x{qty}", True, TEXT),
                      (rect.x + 14 * S, y))
        surf.blit(font.render("A: give   B: cancel", True, BOX_BORDER),
                  (rect.x + 8 * S, rect.bottom - 18 * S))
