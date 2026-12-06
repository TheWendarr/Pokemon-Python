"""The Pokedex list and detail panel."""
from __future__ import annotations

import pygame

from ...core.pokemon import PokemonState
from ..config import A, B, LOGICAL_H, LOGICAL_W, SCALE as S
from ..dialog import (BOX_BORDER, draw_panel, draw_type_badge, PANEL_DARK,
                      PANEL_MID, PANEL_SEL)
from ..scene import Scene
from .common import nav_list
from .summary import SummaryScene


class PokedexScene(Scene):
    """Pokedex: the region roster in national-dex order with seen/caught
    status, plus running totals. Owned entries show OWN; merely seen show
    the name; unseen show dashes (as the games do)."""
    translucent = True

    def __init__(self, game):
        super().__init__(game)
        self.cursor = 0
        st = game.state
        ids = set(st.regiondex) | st.seen | st.caught
        self.entries = sorted(ids, key=self._dexno)

    def _dexno(self, sid):
        sp = self.game.data.species(sid)
        return getattr(sp, "dex", 0) or 0

    def handle(self, inp) -> None:
        nav_list(self, inp, len(self.entries))
        if A in inp.pressed:
            sid = self.entries[self.cursor] if self.entries else None
            if sid and sid in self.game.state.seen:
                self.game.push(SummaryScene(
                    self.game, PokemonState.generate(
                        self.game.data, sid, 5, rng=self.game.state.rng)))
        elif B in inp.pressed:
            self.game.pop()

    def draw(self, surf) -> None:
        st = self.game.state
        font, big = self.game.assets.font, self.game.assets.font_big
        FH = font.get_height()
        LIST_W = 118 * S
        DETAIL_X = 8 * S + LIST_W + 4 * S
        DETAIL_W = LOGICAL_W - DETAIL_X - 8 * S
        FULL_H = LOGICAL_H - 16 * S

        # ── left panel: list ──────────────────────────────────────────
        lrect = pygame.Rect(8 * S, 8 * S, LIST_W, FULL_H)
        draw_panel(surf, lrect, PANEL_DARK, BOX_BORDER, radius=6 * S)
        # header
        surf.blit(big.render("POKÉDEX", True, (210, 230, 255)),
                  (lrect.x + 6 * S, lrect.y + 5 * S))
        surf.blit(font.render(f"Seen {len(st.seen)}", True, (120, 190, 240)),
                  (lrect.x + 6 * S, lrect.y + 22 * S))
        surf.blit(font.render(f"Own  {len(st.caught)}", True, (120, 230, 140)),
                  (lrect.x + 6 * S, lrect.y + 34 * S))

        HDR = 46 * S
        ROW_H = 14 * S
        avail_rows = max(1, (lrect.height - HDR - 4 * S) // ROW_H)
        top = (0 if len(self.entries) <= avail_rows
               else max(0, min(self.cursor - avail_rows // 2,
                               len(self.entries) - avail_rows)))
        for ri, idx in enumerate(range(top, min(top + avail_rows,
                                                len(self.entries)))):
            sid = self.entries[idx]
            sp = self.game.data.species(sid)
            no = getattr(sp, "dex", 0) or 0
            ry = lrect.y + HDR + ri * ROW_H
            is_sel = (idx == self.cursor)
            if is_sel:
                hl = pygame.Rect(lrect.x + 2 * S, ry,
                                 lrect.width - 4 * S, ROW_H)
                draw_panel(surf, hl, PANEL_SEL, None, radius=3 * S)
            if sid in st.caught:
                col, txt = (120, 230, 140), f"#{no:03d} {sp.name}"
            elif sid in st.seen:
                col, txt = (238, 248, 255), f"#{no:03d} {sp.name}"
            else:
                col, txt = (188, 205, 228), f"#{no:03d} ----------"
            surf.blit(font.render(txt, True, col),
                      (lrect.x + 5 * S, ry + (ROW_H - FH) // 2))

        # ── right panel: detail ───────────────────────────────────────
        drect = pygame.Rect(DETAIL_X, 8 * S, DETAIL_W, FULL_H)
        draw_panel(surf, drect, PANEL_MID, BOX_BORDER, radius=6 * S)

        if not self.entries:
            return
        sid = self.entries[self.cursor]
        sp = self.game.data.species(sid)
        seen = sid in st.seen
        caught = sid in st.caught
        no = getattr(sp, "dex", 0) or 0

        if seen:
            # Sprite (scaled to fit)
            sprite_size = min(52 * S, DETAIL_W - 12 * S)
            img = self.game.assets.battler_fit(
                sid, sp.name, (DETAIL_W - 12 * S, sprite_size),
                dex=getattr(sp, "dex", None))
            sx = drect.x + (drect.width - img.get_width()) // 2
            surf.blit(img, (sx, drect.y + 6 * S + sprite_size - img.get_height()))
            dy = drect.y + sprite_size + 10 * S
            # Dex # + name
            surf.blit(big.render(f"#{no:03d}  {sp.name}", True, (255, 255, 255)),
                      (drect.x + 8 * S, dy))
            dy += 20 * S
            # Type badges
            bx = drect.x + 8 * S
            for t in sp.types:
                r = draw_type_badge(surf, font, t, bx, dy)
                bx = r.right + 4 * S
            dy += 20 * S
            # Caught / Seen badge
            if caught:
                status_txt, status_col = "CAUGHT", (120, 230, 140)
            else:
                status_txt, status_col = "SEEN", (120, 190, 240)
            surf.blit(font.render(status_txt, True, status_col),
                      (drect.x + 8 * S, dy))
        else:
            # Silhouette placeholder
            cy = drect.y + drect.height // 2
            surf.blit(big.render("?", True, (182, 198, 222)),
                      (drect.x + drect.width // 2 - 10 * S, cy - 12 * S))
            surf.blit(font.render("Not yet encountered", True, (188, 205, 228)),
                      (drect.x + 8 * S, cy + 14 * S))
