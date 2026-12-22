"""Mart shopping."""
from __future__ import annotations

import pygame

from ..config import A, B, SCALE as S
from ..dialog import BOX_BORDER, draw_box, TEXT
from ..scene import Scene
from ..seals import SEALS, give
from ..ui import draw_cursor
from .common import nav_list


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
            if iid in SEALS:                # goes into the seal case
                seal = SEALS[iid]
                self.buy_rows.append((iid, seal["name"], int(
                    (prices or {}).get(iid, seal["price"]))))
                continue
            if it is None:
                continue
            price = int((prices or {}).get(iid, it.cost or 100))
            self.buy_rows.append((iid, it.name, price))
        self.mode = "menu"            # menu | buy | sell
        self.cursor = 0
        self.note = "Welcome! What'll it be?"

    def _owned(self, iid) -> int:
        st = self.game.state
        return st.seals.get("case", {}).get(iid, 0) if iid in SEALS \
            else st.bag.get(iid, 0)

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
                    if iid in SEALS:
                        give(st, {iid: 1})
                    else:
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
            rows = [f"{n:<14} ${p}  (x{self._owned(i)})"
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
