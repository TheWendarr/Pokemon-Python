"""The save slot picker, opened from the title screen.

    SlotsScene(game, "load", on_pick)   CONTINUE: choose a saved game
    SlotsScene(game, "new", on_pick)    NEW GAME: choose where it saves;
                                        a used slot asks before overwriting

Each slot is a card: the hero's sprite, name and party, where they are,
time played and when it was saved. Empty slots say so; a slot whose
file can't be used shows why. on_pick(n) runs after the picker closes.
"""
from __future__ import annotations

import pygame

from ..config import A, B, LEFT, LOGICAL_H, LOGICAL_W, RIGHT, SCALE as S
from ..dialog import (BOX_BORDER, PANEL_DARK, PANEL_MID, TEXT, draw_box,
                      draw_panel, fit_text)
from ..save import format_playtime
from ..scene import Scene
from ..ui import draw_backdrop, draw_cursor
from .common import nav_list


BADGE = (224, 160, 64)          # the colour of BADGES in the pause menu


class SlotsScene(Scene):
    counts_playtime = False

    def __init__(self, game, mode: str, on_pick):
        super().__init__(game)
        self.mode = mode                   # "load" | "new"
        self.on_pick = on_pick
        self.cursor = 0
        self.t = 0
        self.confirm = None                # slot awaiting "overwrite?" (YES=0)
        self.confirm_cursor = 1            # default NO
        if mode == "load":                 # start on the first saved game
            self.cursor = next((i for i, sl in enumerate(game.slots)
                                if not sl.empty), 0)

    def _usable(self, i: int) -> bool:
        sl = self.game.slots[i]
        return not sl.empty if self.mode == "load" else True

    def update(self) -> None:
        self.t += 1

    def handle(self, inp) -> None:
        if self.confirm is not None:
            if LEFT in inp.pressed or RIGHT in inp.pressed:
                self.confirm_cursor ^= 1
                self.game.audio.play_sfx("menu_move")
            if B in inp.pressed or (A in inp.pressed and self.confirm_cursor == 1):
                self.confirm = None
                self.game.audio.play_sfx("menu_back")
            elif A in inp.pressed:
                self._pick(self.confirm)
            return
        nav_list(self, inp, len(self.game.slots))
        if B in inp.pressed:
            self.game.audio.play_sfx("menu_back")
            self.game.pop()
            return
        if A in inp.pressed:
            if not self._usable(self.cursor):
                self.game.audio.play_sfx("bump")
                return
            sl = self.game.slots[self.cursor]
            if self.mode == "new" and not (sl.empty and not sl.error):
                self.confirm, self.confirm_cursor = self.cursor, 1
                self.game.audio.play_sfx("menu_select")
                return
            self._pick(self.cursor)

    def _pick(self, i: int) -> None:
        self.game.audio.play_sfx("confirm")
        self.game.pop()
        self.on_pick(i + 1)

    # ── drawing ──────────────────────────────────────────────────────
    def draw(self, surf) -> None:
        font = self.game.assets.font
        FH = font.get_height()
        draw_backdrop(surf, self.t)
        M, GAP = 6 * S, 4 * S
        head_h, foot_h = 20 * S, 22 * S
        head = pygame.Rect(M, M, LOGICAL_W - 2 * M, head_h)
        draw_panel(surf, head, PANEL_DARK, BOX_BORDER)
        title = "CONTINUE: choose a saved game" if self.mode == "load" \
            else "NEW GAME: choose a slot to save in"
        surf.blit(font.render(title, True, (235, 242, 255)),
                  (head.x + 8 * S, head.centery - FH // 2))
        n = len(self.game.slots)
        top = head.bottom + GAP
        avail = LOGICAL_H - top - M - foot_h - GAP
        card_h = (avail - (n - 1) * GAP) // max(1, n)
        for i, sl in enumerate(self.game.slots):
            card = pygame.Rect(M, top + i * (card_h + GAP), LOGICAL_W - 2 * M, card_h)
            self._draw_card(surf, card, sl, i)
        foot = pygame.Rect(M, LOGICAL_H - M - foot_h, LOGICAL_W - 2 * M, foot_h)
        draw_panel(surf, foot, PANEL_DARK, BOX_BORDER)
        keys = "A: choose   B: back"
        surf.blit(font.render(keys, True, (150, 170, 205)),
                  (foot.right - font.size(keys)[0] - 8 * S, foot.centery - FH // 2))
        if self.confirm is not None:
            self._draw_confirm(surf)

    def _draw_card(self, surf, card, sl, i) -> None:
        font = self.game.assets.font
        FH = font.get_height()
        sel = i == self.cursor
        dim = not self._usable(i)
        bg = (52, 72, 118) if sel else PANEL_MID
        border = (248, 248, 255) if sel else BOX_BORDER
        if dim:
            bg, border = (30, 36, 52), (44, 52, 72)
        draw_panel(surf, card, bg, border)
        if sel:
            draw_cursor(surf, card.x + 6 * S, card.centery, (235, 242, 255), self.t)
        x0 = card.x + 14 * S
        label = f"SLOT {sl.n}"
        surf.blit(font.render(label, True, (150, 170, 205)), (x0, card.y + 4 * S))
        if sl.empty:
            msg = sl.error or "Empty"
            col = (232, 160, 64) if sl.error else (120, 132, 160)
            surf.blit(font.render(fit_text(font, msg, card.width - 30 * S), True, col),
                      (x0, card.centery - FH // 2))
            return
        sm = sl.summary
        # hero sprite, standing facing the camera
        frames, fh = self._hero(sm.get("player_sprite", ""))
        img = frames["down"][0]
        lw = font.size(label)[0]
        hx = x0 + max(0, (lw - img.get_width()) // 2)  # under the label
        surf.blit(img, (hx, card.bottom - 4 * S - img.get_height()))
        tx = x0 + max(lw, img.get_width()) + 10 * S
        time, badges = format_playtime(sl.playtime), sm.get("badges")
        meta = f"TIME {time}" + (f"   BADGES {badges}" if badges else "")
        texts = [(sm.get("player_name") or "PLAYER", (255, 255, 255)),
                 (sm.get("place") or "", (220, 228, 245)),
                 (meta, (150, 170, 205))]
        need = tx + max(font.size(t)[0] for t, _ in texts)
        left = self._draw_party(surf, card, sm.get("party") or [], need)
        if badges and tx + font.size(meta)[0] > left - 4 * S:
            text, color = texts.pop()
            self._draw_short_meta(surf, tx, card.y + 4 * S + 2 * (FH + 2 * S),
                                  left - 4 * S - tx, time, badges, color)
        for k, (text, color) in enumerate(texts):
            surf.blit(font.render(fit_text(font, text, left - 4 * S - tx),
                                  True, color),
                      (tx, card.y + 4 * S + k * (FH + 2 * S)))

    def _draw_short_meta(self, surf, x, y, room, time, badges, color) -> None:
        """The time and a badge with the count beside it, for a card whose
        party leaves no room to spell both out."""
        font = self.game.assets.font
        count = font.render(f"{badges}", True, color)
        gap, side = 6 * S, 9 * S
        words = f"TIME {time}"
        if font.size(words)[0] + gap + side + 2 * S + count.get_width() > room:
            words = time
        label = font.render(words, True, color)
        surf.blit(label, (x, y))
        x += label.get_width() + gap
        gem = pygame.Surface((9, 9), pygame.SRCALPHA)     # as on the card
        pts = [(4, 0), (8, 4), (4, 8), (0, 4)]
        pygame.draw.polygon(gem, BADGE, pts)
        pygame.draw.polygon(gem, (248, 250, 255), pts, 1)
        surf.blit(pygame.transform.scale(gem, (side, side)),
                  (x, y + (font.get_height() - side) // 2))
        surf.blit(count, (x + side + 2 * S, y))

    def _draw_party(self, surf, card, party, need: int) -> int:
        """The party at the right of a card: in one row with the levels
        below, or in two rows with the levels beside them where one row
        would reach the text, which ends at `need`. Returns where the
        party begins."""
        font = self.game.assets.font
        FH = font.get_height()
        end = card.right - 6 * S
        icon = min(card.height - 10 * S, 22 * S)
        w, h, cols = icon + 2 * S, card.height, max(1, len(party))
        two = len(party) > 1 and end - len(party) * w < need + 4 * S
        if two:
            icon = min((card.height - 6 * S) // 2, icon)
            w = icon + 4 * S + max(font.size(f"{lv}")[0] for _, lv in party)
            h, cols = icon, (len(party) + 1) // 2
        left = end - (cols if party else 0) * w
        for k, (sid, lv) in enumerate(party):
            x, y = left + k % cols * w, card.y + k // cols * h
            try:
                sp = self.game.data.species(sid)
            except Exception:                    # not in this game's data
                sp = None
            try:
                img = self.game.assets.icon(sid, getattr(sp, "name", sid), icon,
                                            dex=getattr(sp, "dex", None))
            except Exception:
                continue
            lt = font.render(f"{lv}", True, (220, 228, 245))
            if two:
                y += 3 * S
                surf.blit(img, (x, y))
                surf.blit(lt, (x + icon + S, y + icon - FH))
            else:
                surf.blit(img, (x, y + 5 * S))
                surf.blit(lt, (x + icon - lt.get_width(),
                               card.bottom - FH - 3 * S))
        return left

    def _hero(self, sprite: str):
        assets = self.game.assets
        if sprite:
            return assets.character(sprite)
        return getattr(assets, "_default_player", (assets.player, assets.player_h))

    def _draw_confirm(self, surf) -> None:
        font = self.game.assets.font
        FH = font.get_height()
        w, h = 150 * S, 44 * S
        r = pygame.Rect(LOGICAL_W // 2 - w // 2, LOGICAL_H // 2 - h // 2, w, h)
        draw_box(surf, r)
        q = f"Overwrite slot {self.confirm + 1}?"
        surf.blit(font.render(q, True, TEXT), (r.x + 10 * S, r.y + 6 * S))
        for k, label in enumerate(("YES", "NO")):
            lx = r.x + 30 * S + k * 60 * S
            ly = r.bottom - FH - 8 * S
            surf.blit(font.render(label, True, TEXT), (lx, ly))
            if k == self.confirm_cursor:
                draw_cursor(surf, lx - 5 * S, ly + FH // 2, TEXT, self.t)
