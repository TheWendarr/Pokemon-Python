"""The full-screen party grid and the held-item picker."""
from __future__ import annotations

import pygame

from ..config import (A, B, DOWN, LEFT, LOGICAL_H, LOGICAL_W, RIGHT,
                      SCALE as S, UP)
from ..dialog import (BOX_BORDER, draw_box, draw_hp_bar, draw_panel,
                      draw_status_badge, fit_text, PANEL_DARK, PANEL_MID,
                      status_badge_width,
                      TEXT, TYPE_PALETTE)
from ..raising import egg_image
from ..scene import Scene
from ..ui import draw_backdrop, draw_cursor
from .common import nav_list
from .summary import SummaryScene


class PartyScene(Scene):
    """Party grid. A on a slot opens a small menu — SUMMARY, MOVE, CANCEL.
    Choosing MOVE picks the mon up; pick another slot to swap them into
    place. B backs out (cancelling a move-in-progress first).

    Full-screen layout: a 2 x 3 grid in reading order (lead top-left,
    second top-right). LEFT/RIGHT step one slot, UP/DOWN one row.

    `purpose` reuses the same screen elsewhere:

    * "field"  -- the pause-menu party (default).
    * "switch" -- in battle: SHIFT / SUMMARY / CANCEL. `on_pick(index)`
      returns an error string to show, or None once the switch is made.
      `can_cancel=False` for a forced replacement after a faint.
    * "item"   -- choosing who an item is used on: A calls `on_pick(index)`
      straight away. It returns None (done, close), a string (show it and
      stay) or ("done", text) (show the result, close on the next press).

    `tag(mon)` may return (text, colour) for a per-card tag such as
    ABLE / NOT ABLE for TMs; `active` marks the battler already out."""
    translucent = False
    ACTIONS = ("SUMMARY", "MOVE", "ITEM", "CANCEL")
    SWITCH_ACTIONS = ("SHIFT", "SUMMARY", "CANCEL")
    ROWS = 3

    def __init__(self, game, *, purpose: str = "field", on_pick=None,
                 prompt: str | None = None, can_cancel: bool = True,
                 tag=None, active: int | None = None):
        super().__init__(game)
        self.cursor = 0
        self.held: int | None = None      # slot being moved
        self.menu: int | None = None      # action-menu cursor (None = closed)
        self.note = ""
        self.t = 0                         # frame counter (cursor bob)
        self.purpose = purpose
        self.on_pick = on_pick
        self.prompt = prompt
        self.can_cancel = can_cancel
        self.tag = tag
        self.active = active
        self.finished = False             # item used: next press closes
        self.disp: dict[int, float] = {}  # displayed HP per mon (tweened)
        if active is not None:
            self.cursor = active

    @property
    def actions(self) -> tuple:
        if self.purpose == "switch":
            return self.SWITCH_ACTIONS
        party = self.game.state.party
        if self.cursor < len(party) and party[self.cursor].egg:
            return tuple(a for a in self.ACTIONS if a != "ITEM")
        return self.ACTIONS

    def _close(self) -> None:
        if self.game.top is self:
            self.game.pop()

    def _pick(self, idx: int) -> None:
        """Hand the chosen slot to the caller (switch / item purposes)."""
        res = self.on_pick(idx) if self.on_pick else None
        if res is None:
            self._close()
        elif isinstance(res, tuple):
            self.note = res[1]
            self.finished = True
        else:
            self.note = res
            self.game.audio.play_sfx("menu_back")

    def handle(self, inp) -> None:
        party = self.game.state.party
        if self.finished:
            if A in inp.pressed or B in inp.pressed:
                self._close()
            return
        if self.menu is not None:                     # action menu is open
            acts = self.actions
            before = self.menu
            if UP in inp.pressed:
                self.menu = max(0, self.menu - 1)
            if DOWN in inp.pressed:
                self.menu = min(len(acts) - 1, self.menu + 1)
            if self.menu != before:
                self.game.audio.play_sfx("menu_move")
            if B in inp.pressed:
                self.menu = None
            elif A in inp.pressed:
                act = acts[self.menu]
                self.menu = None
                if act == "SUMMARY":
                    self.game.push(SummaryScene(self.game, party[self.cursor]))
                elif act == "MOVE":
                    self.held = self.cursor
                elif act == "ITEM":
                    self._toggle_item(party[self.cursor])
                elif act == "SHIFT":
                    self._pick(self.cursor)
            return
        for key, step in ((LEFT, -1), (RIGHT, 1), (UP, -2), (DOWN, 2)):
            if key in inp.pressed:
                dest = self.cursor + step
                if 0 <= dest < len(party):
                    self.cursor = dest
                    self.note = ""
                    self.game.audio.play_sfx("menu_move")
                break
        if B in inp.pressed:
            if self.held is not None:
                self.held = None                      # cancel the move
            elif self.can_cancel:
                self.game.audio.play_sfx("menu_back")
                self.game.pop()
        elif A in inp.pressed:
            if self.held is not None:                 # drop -> swap into place
                if self.held != self.cursor:
                    party[self.held], party[self.cursor] = \
                        party[self.cursor], party[self.held]
                self.held = None
            elif self.purpose == "item":
                self._pick(self.cursor)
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
        for p in self.game.state.party:               # HP bars slide
            k, hp = id(p), max(0, p.current_hp)
            cur = self.disp.get(k, float(hp))
            step = max(0.5, p.max_hp / 50)
            if abs(cur - hp) <= step:
                cur = float(hp)
            else:
                cur += step if hp > cur else -step
            self.disp[k] = cur

    def draw(self, surf) -> None:
        party = self.game.state.party
        font = self.game.assets.font
        FH = font.get_height()
        draw_backdrop(surf, self.t)

        # narrow at the sides: a card has to hold a name of ten letters and
        # the level beside its picture
        SIDE, M, GAP = 4 * S, 6 * S, 4 * S
        foot_h = 26 * S
        col_w = (LOGICAL_W - 2 * SIDE - GAP) // 2
        card_h = (LOGICAL_H - 2 * M - foot_h - GAP - (self.ROWS - 1) * GAP) // self.ROWS
        for i in range(2 * self.ROWS):
            row, col = divmod(i, 2)
            card = pygame.Rect(SIDE + col * (col_w + GAP),
                               M + row * (card_h + GAP), col_w, card_h)
            if i < len(party):
                self._draw_card(surf, card, party[i], i)
            else:
                draw_panel(surf, card, (30, 36, 52), (44, 52, 72), radius=2 * S)

        foot = pygame.Rect(SIDE, LOGICAL_H - M - foot_h,
                           LOGICAL_W - 2 * SIDE, foot_h)
        draw_panel(surf, foot, PANEL_DARK, BOX_BORDER)
        hint = (self.note or
                ("Choose a slot to swap with." if self.held is not None
                 else self.prompt or "Choose a POKEMON."))
        keys = ("A: OK" if self.finished
                else "B: back" if self.purpose == "item"
                else "A: select" + ("   B: back" if self.can_cancel else ""))
        kw = font.size(keys)[0]
        surf.blit(font.render(fit_text(font, hint, foot.width - kw - 24 * S),
                              True, (235, 242, 255)),
                  (foot.x + 8 * S, foot.centery - FH // 2))
        surf.blit(font.render(keys, True, (150, 170, 205)),
                  (foot.right - kw - 8 * S, foot.centery - FH // 2))

        if self.menu is not None:                     # action menu popup
            acts = self.actions
            row_h = 14 * S
            mw = 64 * S
            mh = row_h * len(acts) + 8 * S
            mr = pygame.Rect(LOGICAL_W - SIDE - mw, foot.y - GAP - mh, mw, mh)
            draw_box(surf, mr)
            for i, act in enumerate(acts):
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
        fainted = p.current_hp <= 0 and not p.egg
        bg = ((92, 44, 52) if fainted else (52, 72, 118) if is_sel
              else (44, 56, 90) if is_held else PANEL_MID)
        border = ((248, 248, 255) if is_sel else (232, 160, 64) if is_held
                  else BOX_BORDER)
        draw_panel(surf, card, bg, border)
        if p.egg:
            icon = egg_image(self.game, card.height - 14 * S)
            surf.blit(icon, icon.get_rect(center=(card.x + card.height // 2,
                                                  card.centery)))
            surf.blit(font.render(p.name, True, (255, 255, 255)),
                      (card.x + card.height + 2 * S, card.centery - FH // 2))
            return

        sp = self.game.data.species(p.species_id)
        ptype = sp.types[0] if sp and sp.types else "normal"
        accent = TYPE_PALETTE.get(ptype, TYPE_PALETTE["normal"])[0]
        icon_box = pygame.Rect(card.x + 4 * S, card.y + 4 * S,
                               card.height - 12 * S, card.height - 8 * S)
        draw_panel(surf, icon_box, tuple(c // 3 for c in accent), accent,
                   radius=2 * S)
        name = p.nickname or (sp.name if sp else p.species_id.title())
        lv_w = font.size(f"Lv{p.level}")[0]
        icon = self.game.assets.icon(p.species_id, name, icon_box.height - 8 * S,
                                     dex=getattr(sp, "dex", None))
        bob = -S if is_sel and (self.t // 15) % 2 else 0   # selected hops
        surf.blit(icon, icon.get_rect(center=(icon_box.centerx,
                                              icon_box.centery + bob)))

        tx = icon_box.right + 4 * S
        right = card.right - 4 * S
        ty = card.y + 5 * S
        surf.blit(font.render(fit_text(font, name, right - lv_w - 2 * S - tx),
                              True, (255, 255, 255)), (tx, ty))
        lv = font.render(f"Lv{p.level}", True, (220, 236, 255))
        surf.blit(lv, (right - lv.get_width(), ty))
        if p.held_item:                                # held-item tag
            tag = pygame.Rect(icon_box.right - 7 * S, icon_box.bottom - 7 * S,
                              6 * S, 6 * S)
            draw_panel(surf, tag, (240, 176, 64), (60, 40, 20), radius=0)

        bar_y = ty + FH + 3 * S
        bar = pygame.Rect(tx, bar_y, right - tx, 5 * S)
        shown = self.disp.get(id(p), float(max(0, p.current_hp)))
        frac = max(0.0, min(1.0, shown / max(1, p.max_hp)))
        draw_hp_bar(surf, bar, frac)
        line_y = bar.bottom + 2 * S
        # bottom line: a tag (ABLE / NOT ABLE) takes all of it; otherwise
        # [status badge | held item] ... [HP]
        tag = self.tag(p) if self.tag else None
        if tag is not None:
            text, col = tag
            t = font.render(fit_text(font, text, right - tx), True, col)
            surf.blit(t, (right - t.get_width(), line_y))
        else:
            t = font.render(f"{int(round(shown))}/{p.max_hp}", True,
                            (225, 242, 255))
            surf.blit(t, (right - t.get_width(), line_y))
            room = right - t.get_width() - 4 * S - tx
            badge = "fainted" if fainted else p.status
            if badge and status_badge_width(font, badge):
                draw_status_badge(surf, font, badge, tx, line_y)
            elif p.held_item:
                it = self.game.data.item(p.held_item)
                iname = it.name if it else p.held_item.replace("-", " ").title()
                surf.blit(font.render(fit_text(font, iname, room), True,
                                      (240, 200, 120)), (tx, line_y))
        if self.active == i:                           # the one in battle
            from .item_icons import item_icon
            ball = item_icon(self.game.data, "poke-ball", 8 * S)
            surf.blit(ball, (icon_box.x - 2 * S, icon_box.y - 2 * S))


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
