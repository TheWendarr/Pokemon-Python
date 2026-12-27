"""Mart shopping."""
from __future__ import annotations

import pygame

from ..config import A, B, LOGICAL_H, SCALE as S
from ..dialog import BOX_BORDER, draw_box, fit_text, TEXT
from ..scene import Scene
from ..seals import SEALS, give
from ..ui import draw_cursor
from .common import draw_more, nav_list, scroll


class ShopScene(Scene):
    """Script `shop`: a Poke Mart with BUY and SELL. Buy prices come from
    the script override, then the item catalog's cost, then 100; items
    sell for half their catalog cost. A list too long for the screen
    scrolls, above the box with the money."""
    translucent = True
    ROW, FOOT_H, WIDTH = 14 * S, 32 * S, 180 * S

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
        self.top = 0                  # first row shown (long lists)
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

    def _rows(self) -> list:
        """What the box lists: (name, price, how many the player has)."""
        if self.mode == "menu":
            return [("BUY", "", ""), ("SELL", "", ""), ("EXIT", "", "")]
        if self.mode == "buy":
            return [(n, f"${p}", f"x{self._owned(i)}")
                    for i, n, p in self.buy_rows]
        return [(n, f"${p}", f"x{q}") for _, n, p, q in self._sell_rows()]

    def visible_rows(self) -> int:
        """Rows that fit between the top of the screen and the money."""
        room = LOGICAL_H - self.FOOT_H - (8 + 4 + 8 + 12) * S
        return room // self.ROW

    def draw(self, surf) -> None:
        font = self.game.assets.font
        rows = self._rows()
        cursor = min(self.cursor, len(rows) - 1)
        n = max(1, min(len(rows), self.visible_rows()))
        self.top = scroll(self.top, cursor, n, len(rows)) if rows else 0
        rect = pygame.Rect(8 * S, 8 * S, self.WIDTH, self.ROW * n + 12 * S)
        draw_box(surf, rect)
        x, own_x, price_x = rect.x + 14 * S, rect.right - 14 * S, \
            rect.right - 44 * S
        if not rows:
            surf.blit(font.render("(nothing to sell)" if self.mode == "sell"
                                  else "(nothing)", True, TEXT),
                      (x, rect.y + 7 * S))
        for j, (name, price, own) in enumerate(rows[self.top:self.top + n]):
            y = rect.y + 7 * S + j * self.ROW
            if self.top + j == cursor:
                draw_cursor(surf, rect.x + 5 * S + 7 * S, y + font.get_height() // 2, TEXT)
            left = price_x - font.size(price)[0]
            surf.blit(font.render(fit_text(font, name, left - x - 4 * S)
                                  if price else name, True, TEXT), (x, y))
            surf.blit(font.render(price, True, TEXT), (left, y))
            surf.blit(font.render(own, True, TEXT),
                      (own_x - font.size(own)[0], y))
        draw_more(surf, rect, TEXT, self.top > 0, self.top + n < len(rows))
        foot = pygame.Rect(8 * S, rect.bottom + 4 * S, self.WIDTH, self.FOOT_H)
        draw_box(surf, foot)
        surf.blit(font.render(f"Money: ${self.game.state.money}", True, TEXT),
                  (foot.x + 6 * S, foot.y + 4 * S))
        surf.blit(font.render(fit_text(font, self.note, foot.w - 12 * S),
                              True, BOX_BORDER),
                  (foot.x + 6 * S, foot.y + 17 * S))
