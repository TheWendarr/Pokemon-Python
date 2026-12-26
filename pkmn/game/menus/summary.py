"""The creature summary: info, stats, moves, and its ribbons if any."""
from __future__ import annotations

import zlib

import pygame

from .. import ribbons
from ..config import (A, B, DOWN, LEFT, LOGICAL_H, LOGICAL_W, RIGHT,
                      SCALE as S, UP)
from ..dialog import (BOX_BORDER, draw_hp_bar, draw_panel, draw_stat_bar,
                      draw_type_badge, wrap_text,
                      PANEL_DARK, PANEL_MID, TYPE_PALETTE)
from ..scene import Scene
from .common import dex_place


_NATURE_MODS: dict[str, tuple] = {
    "hardy":   (None, None),     "lonely":   ("attack",          "defense"),
    "brave":   ("attack",        "speed"),    "adamant":  ("attack",          "special_attack"),
    "naughty": ("attack",        "special_defense"),
    "bold":    ("defense",       "attack"),   "docile":   (None, None),
    "relaxed": ("defense",       "speed"),    "impish":   ("defense",         "special_attack"),
    "lax":     ("defense",       "special_defense"),
    "timid":   ("speed",         "attack"),   "hasty":    ("speed",           "defense"),
    "serious": (None, None),                 "jolly":    ("speed",           "special_attack"),
    "naive":   ("speed",         "special_defense"),
    "modest":  ("special_attack","attack"),   "mild":     ("special_attack",  "defense"),
    "quiet":   ("special_attack","speed"),    "bashful":  (None, None),
    "rash":    ("special_attack","special_defense"),
    "calm":    ("special_defense","attack"),  "gentle":   ("special_defense", "defense"),
    "sassy":   ("special_defense","speed"),   "careful":  ("special_defense", "special_attack"),
    "quirky":  (None, None),
}


RIBBON_COLS = 11


class SummaryScene(Scene):
    translucent = True
    _PAGES = ("INFO", "STATS", "MOVES")

    def __init__(self, game, mon):
        super().__init__(game)
        self.mon = mon
        self.page = 0
        self.ribbon = 0                      # the one its page describes
        if mon.ribbons:
            self._PAGES = (*self._PAGES, "RIBBONS")

    def handle(self, inp) -> None:
        if LEFT in inp.pressed:
            self.page = (self.page - 1) % len(self._PAGES)
            self.game.audio.play_sfx("menu_move")
        elif RIGHT in inp.pressed:
            self.page = (self.page + 1) % len(self._PAGES)
            self.game.audio.play_sfx("menu_move")
        if self.page == 3 and inp.pressed & {UP, DOWN}:
            self.ribbon = (self.ribbon + (1 if DOWN in inp.pressed else -1)) \
                % len(self.mon.ribbons)
            self.game.audio.play_sfx("menu_move")
        if A in inp.pressed or B in inp.pressed:
            self.game.pop()

    def owner(self) -> list[tuple[str, str]]:
        """Its first trainer and their ID No. A traded one's trainer has a
        number too, the same every time."""
        st, ot = self.game.state, self.mon.ot
        if not ot:
            return [("OT", st.player_name or "PLAYER"), ("ID", st.id_no)]
        return [("OT", ot), ("ID", f"{zlib.crc32(ot.encode()) % 65536:05d}")]

    # ── shared header ──────────────────────────────────────────────────
    def _draw_header(self, surf, font, big, m, sp, rect) -> None:
        draw_panel(surf, rect, PANEL_DARK, BOX_BORDER, radius=6 * S)
        # page tabs
        tx = rect.x + 6 * S
        for ti, tab in enumerate(self._PAGES):
            tab_w = max(38 * S, font.size(tab)[0] + 6 * S)
            ty = rect.y + 3 * S
            bg = (60, 90, 150) if ti == self.page else (30, 38, 58)
            draw_panel(surf, pygame.Rect(tx, ty, tab_w, 14 * S), bg, None, radius=3 * S)
            surf.blit(font.render(tab, True,
                                  (255, 255, 255) if ti == self.page
                                  else (120, 140, 170)),
                      (tx + (tab_w - font.size(tab)[0]) // 2,
                       ty + (14 * S - font.get_height()) // 2))
            tx += tab_w + 2 * S
        # name + level
        name = m.nickname or sp.name
        surf.blit(big.render(f"{name}  Lv{m.level}", True, (255, 255, 255)),
                  (rect.x + 8 * S, rect.y + 20 * S))
        # type badges
        bx = rect.x + 8 * S
        for t in sp.types:
            r = draw_type_badge(surf, font, t, bx, rect.y + 36 * S)
            bx = r.right + 4 * S
        # shiny / gender / status
        extras = []
        if m.shiny:
            extras.append(("★ SHINY", (255, 220, 64)))
        gmap = {"male": ("♂", (100, 148, 240)), "female": ("♀", (240, 100, 160))}
        if m.gender in gmap:
            extras.append(gmap[m.gender])
        if m.status:
            from ..dialog import STATUS_COLORS, STATUS_LABELS, _status_key
            sk = _status_key(m.status)
            sl = STATUS_LABELS.get(sk, "")
            sc = STATUS_COLORS.get(sk, (128, 128, 128))
            if sl:
                extras.append((sl, sc))
        if m.pokerus:                    # bright while it lasts, then grey
            extras.append(("PKRS", (240, 120, 200) if m.pokerus[1] > 0
                           else (140, 150, 176)))
        ex = rect.right - 6 * S
        for lbl, col in reversed(extras):
            w = font.size(lbl)[0] + 6 * S
            ex -= w
            surf.blit(font.render(lbl, True, col), (ex, rect.y + 22 * S))

    # ── page 0 : INFO ──────────────────────────────────────────────────
    def _draw_info(self, surf, font, big, m, sp, body) -> None:
        from ...core.experience import exp_total
        img = self.game.assets.battler_fit(
            m.species_id, m.nickname or sp.name, (64 * S, 60 * S),
            dex=getattr(sp, "dex", None))
        surf.blit(img, (body.right - 40 * S - img.get_width() // 2,
                        body.y + 66 * S - img.get_height()))
        for i, (lbl, val) in enumerate(self.owner()):
            y = body.y + (70 + 11 * i) * S
            surf.blit(font.render(lbl, True, (210, 228, 252)),
                      (body.right - 76 * S, y))
            surf.blit(font.render(val, True, (230, 240, 255)),
                      (body.right - 56 * S, y))
        y = body.y + 8 * S
        x = body.x + 8 * S
        # metadata lines
        ab = m.ability.replace("-", " ").title() if m.ability else "—"
        lines = [
            ("Dex No.",    dex_place(self.game, m.species_id)[1]),
            ("Species",    sp.name),
            ("Nature",     m.nature.title() if m.nature else "—"),
            ("Ability",    ab),
            ("Friendship", str(m.friendship)),
        ]
        if m.held_item:
            hit = self.game.data.item(m.held_item)
            lines.append(("Held Item", hit.name if hit else m.held_item))
        for lbl, val in lines:
            surf.blit(font.render(lbl, True, (210, 228, 252)), (x, y))
            surf.blit(font.render(val, True, (230, 240, 255)),
                      (x + 48 * S, y))
            y += 14 * S
        # EXP
        y += 4 * S
        nxt = exp_total(sp.growth_rate, m.level + 1) if m.level < 100 else m.exp
        surf.blit(font.render(f"EXP  {m.exp}   To next: {max(0, nxt - m.exp)}",
                              True, (210, 228, 252)), (x, y))
        y += 14 * S
        exp_frac = (max(0, m.exp - exp_total(sp.growth_rate, m.level))
                    / max(1, nxt - exp_total(sp.growth_rate, m.level))
                    if m.level < 100 else 1.0)
        from ..dialog import draw_stat_bar
        draw_stat_bar(surf, pygame.Rect(x, y, 100 * S, 5 * S),
                      int(exp_frac * 255), color=(72, 136, 220))

    # ── page 1 : STATS ─────────────────────────────────────────────────
    def _draw_stats(self, surf, font, big, m, sp, body) -> None:
        boosted, lowered = _NATURE_MODS.get(
            (m.nature or "").lower(), (None, None))
        STAT_KEYS = ("hp", "attack", "defense", "special_attack",
                     "special_defense", "speed")
        STAT_LABELS = {
            "hp": "HP", "attack": "Atk", "defense": "Def",
            "special_attack": "SpAtk", "special_defense": "SpDef", "speed": "Spd",
        }
        # Max reference values for bar scaling (roughly base stat ceiling)
        MAX_VALS = {
            "hp": 714, "attack": 565, "defense": 545,
            "special_attack": 565, "special_defense": 545, "speed": 540,
        }
        # three columns that never overlap: label | value (right-aligned)
        # | bar, sized from the widest label and value actually drawn
        x = body.x + 10 * S
        y = body.y + 6 * S
        values = {k: (f"{max(0, m.current_hp)}/{m.max_hp}" if k == "hp"
                      else str(m.stats.get(k, 0))) for k in STAT_KEYS}
        label_w = max(font.size(STAT_LABELS[k] + " +")[0] for k in STAT_KEYS)
        value_w = max(font.size(v)[0] for v in values.values())
        value_right = x + label_w + 6 * S + value_w
        bar_x = value_right + 8 * S
        bar_w = body.right - 10 * S - bar_x
        FH = font.get_height()
        for key in STAT_KEYS:
            label = STAT_LABELS[key]
            if key == boosted:
                lcol, label = (240, 100, 100), label + " +"
            elif key == lowered:
                lcol, label = (100, 130, 240), label + " -"
            else:
                lcol = (160, 185, 220)
            surf.blit(font.render(label, True, lcol), (x, y))
            v = font.render(values[key], True, (230, 245, 255))
            surf.blit(v, (value_right - v.get_width(), y))
            bar_rect = pygame.Rect(bar_x, y + (FH - 7 * S) // 2, bar_w, 7 * S)
            if key == "hp":                       # current HP, coloured
                draw_hp_bar(surf, bar_rect,
                            max(0, m.current_hp) / max(1, m.max_hp))
            else:
                draw_stat_bar(surf, bar_rect, m.stats.get(key, 1),
                              MAX_VALS.get(key, 400))
            y += 18 * S

    # ── page 2 : MOVES ─────────────────────────────────────────────────
    def _draw_moves(self, surf, font, big, m, sp, body) -> None:
        cols, rows = 2, 2
        cw = body.width // cols
        ch = (body.height - 4 * S) // rows
        for i, slot in enumerate(m.moves[:4]):
            col, row = i % cols, i // cols
            cx = body.x + col * cw + 4 * S
            cy = body.y + row * ch + 4 * S
            cell = pygame.Rect(cx, cy, cw - 8 * S, ch - 8 * S)
            mv = self.game.data.move(slot.move_id)
            mtype = mv.type if mv else "typeless"
            bg = TYPE_PALETTE.get(mtype, TYPE_PALETTE["typeless"])[0]
            # Dimmed bg for the cell
            bg_dim = tuple(max(0, int(c * 0.55 + 15)) for c in bg)
            draw_panel(surf, cell, bg_dim,
                       tuple(min(255, c + 40) for c in bg_dim), radius=4 * S)
            # type badge top-left
            badge = draw_type_badge(surf, font, mtype,
                                    cell.x + 5 * S, cell.y + 5 * S)
            # move name
            mv_name = mv.name if mv else slot.move_id.replace("-", " ").title()
            surf.blit(font.render(mv_name, True, (255, 255, 255)),
                      (cell.x + 5 * S, badge.bottom + 4 * S))
            # PP
            pp_txt = f"PP {slot.pp}/{slot.pp_max}"
            surf.blit(font.render(pp_txt, True,
                                  (200, 220, 245) if slot.pp > 0
                                  else (216, 72, 64)),
                      (cell.x + 5 * S, cell.bottom - font.get_height() - 4 * S))

    # ── page 3 : RIBBONS ───────────────────────────────────────────────
    def _draw_ribbons(self, surf, font, big, m, body) -> None:
        table = ribbons.known(self.game.manifest)
        top = max(0, self.ribbon // RIBBON_COLS - 2) * RIBBON_COLS
        for i, rid in enumerate(m.ribbons[top:top + RIBBON_COLS * 3], top):
            cx = body.x + (14 + i % RIBBON_COLS * 21) * S
            cy = body.y + (14 + (i - top) // RIBBON_COLS * 22) * S
            if i == self.ribbon:
                pygame.draw.circle(surf, (255, 255, 255), (cx, cy), 9 * S, S)
            ribbons.draw(surf, cx, cy, table.get(rid, {}).get(
                "color", ribbons.PLAIN))
        one = table.get(m.ribbons[self.ribbon], {})
        y = body.y + 78 * S
        surf.blit(font.render(one.get("name", m.ribbons[self.ribbon]), True,
                              (255, 255, 255)), (body.x + 8 * S, y))
        for i, ln in enumerate(wrap_text(font, one.get("text", ""),
                                         body.width - 16 * S)[:2]):
            surf.blit(font.render(ln, True, (210, 228, 252)),
                      (body.x + 8 * S, y + (13 + 11 * i) * S))

    def _draw_egg(self, surf, font, big, m) -> None:
        from ..raising import egg_image, egg_words
        rect = pygame.Rect(6 * S, 6 * S, LOGICAL_W - 12 * S, LOGICAL_H - 12 * S)
        draw_panel(surf, rect, PANEL_DARK, BOX_BORDER, radius=6 * S)
        surf.blit(big.render(m.name, True, (255, 255, 255)),
                  (rect.x + 8 * S, rect.y + 6 * S))
        img = egg_image(self.game, 56 * S)
        surf.blit(img, img.get_rect(center=(rect.centerx, rect.y + 62 * S)))
        for i, ln in enumerate(wrap_text(font, egg_words(m),
                                         rect.width - 24 * S)):
            surf.blit(font.render(ln, True, (230, 240, 255)),
                      (rect.x + 12 * S, rect.y + 108 * S + i * 14 * S))

    def draw(self, surf) -> None:
        m, font, big = self.mon, self.game.assets.font, self.game.assets.font_big
        if m.egg:
            self._draw_egg(surf, font, big, m)
            return
        sp = m.species
        HDR_H = 52 * S
        rect = pygame.Rect(6 * S, 6 * S, LOGICAL_W - 12 * S, LOGICAL_H - 12 * S)
        header = pygame.Rect(rect.x, rect.y, rect.width, HDR_H)
        body   = pygame.Rect(rect.x, rect.y + HDR_H + 2 * S,
                             rect.width, rect.height - HDR_H - 2 * S)
        self._draw_header(surf, font, big, m, sp, header)
        draw_panel(surf, body, PANEL_MID, BOX_BORDER, radius=6 * S)
        if self.page == 0:
            self._draw_info(surf, font, big, m, sp, body)
        elif self.page == 1:
            self._draw_stats(surf, font, big, m, sp, body)
        elif self.page == 2:
            self._draw_moves(surf, font, big, m, sp, body)
        else:
            self._draw_ribbons(surf, font, big, m, body)
        # navigation hint
        hint = "< / > to switch pages   A/B: back"
        hw = font.size(hint)[0] + 12 * S
        hx = rect.x + (rect.width - hw) // 2
        hy = body.bottom - 18 * S
        surf.blit(font.render(hint, True, (205, 225, 252)), (hx, hy))
