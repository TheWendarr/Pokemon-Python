"""Mart shopping and the PC box."""
from __future__ import annotations

import pygame

from ..config import A, B, LEFT, LOGICAL_H, LOGICAL_W, RIGHT, SCALE as S
from ..dialog import BOX_BORDER, draw_box, TEXT
from ..scene import Scene
from ..ui import draw_cursor
from .common import nav_list


class PCScene(Scene):
    """Two-column storage: A moves the selected mon between party/box."""
    translucent = True

    def __init__(self, game):
        super().__init__(game)
        self.col = 0       # 0=party, 1=box
        self.cursor = 0

    def _lists(self):
        return self.game.state.party, self.game.state.pc

    def handle(self, inp) -> None:
        party, box = self._lists()
        cols = (party, box)
        before_col = self.col
        if LEFT in inp.pressed:
            self.col = 0
        if RIGHT in inp.pressed:
            self.col = 1
        if self.col != before_col:
            self.game.audio.play_sfx("menu_move")
        cur = cols[self.col]
        nav_list(self, inp, len(cur))
        self.cursor = min(self.cursor, max(0, len(cur) - 1))
        if B in inp.pressed:
            self.game.pop()
            return
        if A in inp.pressed and cur:
            mon = cur[self.cursor]
            if self.col == 0:
                able = [p for p in party if p.current_hp > 0 and p is not mon]
                if len(party) > 1 and able:        # never strand the player
                    party.remove(mon)
                    box.append(mon)
            else:
                if len(party) < 6:
                    box.remove(mon)
                    party.append(mon)

    def draw(self, surf) -> None:
        font, big = self.game.assets.font, self.game.assets.font_big
        rect = pygame.Rect(8 * S, 8 * S, LOGICAL_W - 16 * S, LOGICAL_H - 40 * S)
        draw_box(surf, rect)
        party, box = self._lists()
        for c, (label, rows) in enumerate((("PARTY", party), ("BOX", box))):
            x = rect.x + 8 * S + c * (rect.width // 2)
            surf.blit(big.render(label, True, TEXT), (x, rect.y + 6 * S))
            for i, p in enumerate(rows[:9]):
                y = rect.y + 24 * S + i * 14 * S
                if c == self.col and i == self.cursor:
                    draw_cursor(surf, x - 8 * S + 7 * S, y + font.get_height() // 2, TEXT)
                surf.blit(font.render(
                    f"{(p.nickname or p.species_id.title())} Lv{p.level}",
                    True, TEXT), (x, y))
        tip = "A: move   LEFT/RIGHT: column   B: close"
        surf.blit(font.render(tip, True, BOX_BORDER),
                  (rect.x + 8 * S, rect.bottom + 6 * S))


class ShopScene(Scene):
    """Script `shop`: a Poke Mart with BUY and SELL. Buy prices come from
    the script override, then the item catalog's cost, then 100; items
    sell for half their catalog cost."""
    translucent = True

    def __init__(self, game, item_ids, prices=None):
        super().__init__(game)
        self.buy_rows = []
        for iid in item_ids:
            it = game.data.item(iid)
            if it is None:
                continue
            price = int((prices or {}).get(iid, it.cost or 100))
            self.buy_rows.append((iid, it.name, price))
        self.mode = "menu"            # menu | buy | sell
        self.cursor = 0
        self.note = "Welcome! What'll it be?"

    def _sell_rows(self):
        rows = []
        for iid, qty in sorted(self.game.state.bag.items()):
            it = self.game.data.item(iid)
            price = (it.cost or 0) // 2 if it else 0
            if qty > 0 and price > 0:
                rows.append((iid, it.name, price, qty))
        return rows

    def handle(self, inp) -> None:
        st = self.game.state
        if self.mode == "menu":
            opts = ("BUY", "SELL", "EXIT")
            nav_list(self, inp, len(opts))
            if B in inp.pressed:
                self.game.pop()
            elif A in inp.pressed:
                pick = opts[self.cursor]
                if pick == "EXIT":
                    self.game.pop()
                else:
                    self.mode, self.cursor = pick.lower(), 0
            return
        if B in inp.pressed:
            self.mode, self.cursor = "menu", 0
            return
        if self.mode == "buy":
            n = len(self.buy_rows)
            nav_list(self, inp, n)
            if A in inp.pressed and self.buy_rows:
                iid, name, price = self.buy_rows[min(self.cursor, n - 1)]
                if st.money >= price:
                    st.money -= price
                    st.bag[iid] = st.bag.get(iid, 0) + 1
                    self.note = f"Bought a {name}!"
                else:
                    self.note = "You can't afford that."
        else:                                       # sell
            rows = self._sell_rows()
            n = len(rows)
            nav_list(self, inp, n)
            if A in inp.pressed and rows:
                iid, name, price, _ = rows[min(self.cursor, n - 1)]
                st.bag[iid] -= 1
                if st.bag[iid] <= 0:
                    del st.bag[iid]
                st.money += price
                self.note = f"Sold a {name} for ${price}."

    def draw(self, surf) -> None:
        font = self.game.assets.font
        if self.mode == "menu":
            rows = ["BUY", "SELL", "EXIT"]
        elif self.mode == "buy":
            rows = [f"{n:<14} ${p}  (x{self.game.state.bag.get(i, 0)})"
                    for i, n, p in self.buy_rows] or ["(nothing)"]
        else:
            rows = [f"{n:<14} ${p}  (x{q})"
                    for _, n, p, q in self._sell_rows()] or ["(nothing to sell)"]
        rect = pygame.Rect(8 * S, 8 * S, 180 * S,
                           14 * S * max(1, len(rows)) + 12 * S)
        draw_box(surf, rect)
        for i, label in enumerate(rows):
            y = rect.y + 7 * S + i * 14 * S
            if i == self.cursor and not label.startswith("("):
                draw_cursor(surf, rect.x + 5 * S + 7 * S, y + font.get_height() // 2, TEXT)
            surf.blit(font.render(label, True, TEXT), (rect.x + 14 * S, y))
        foot = pygame.Rect(8 * S, rect.bottom + 4 * S, 180 * S, 32 * S)
        draw_box(surf, foot)
        surf.blit(font.render(f"Money: ${self.game.state.money}", True, TEXT),
                  (foot.x + 6 * S, foot.y + 4 * S))
        surf.blit(font.render(self.note, True, BOX_BORDER),
                  (foot.x + 6 * S, foot.y + 17 * S))
