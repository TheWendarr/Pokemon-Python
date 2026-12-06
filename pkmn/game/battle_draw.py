"""Battle rendering: backdrop, intro wipe, battlers, pokeballs, move
effects, info boxes and the command / move panels."""
from __future__ import annotations

import math

import pygame

from ..battle.state import P1, P2
from . import battle_fx, daytime, ui
from .battle_doubles import side_of
from .battle_timing import (_BACKDROPS, _WEATHER_SKY, BALL_D, CATCH_ABSORB,
                            CATCH_DROP, CATCH_FLY, CRIT_SHAKE, FAINT_DUR,
                            FOE_BOX, GRID_TEXT, HIT_SHAKE, INTRO_CLOSE,
                            INTRO_DUR, INTRO_FLASH, INTRO_OPEN, LUNGE_AMP,
                            LUNGE_DUR, LUNGE_HIT, PLAYER_BOX, THROW_ARC)
from .config import LOGICAL_H, LOGICAL_W, SCALE as S
from .dialog import (BOX_BORDER, draw_more_marker, draw_panel,
                     draw_status_badge, draw_type_badge, fit_text,
                     PANEL_DARK, PANEL_SEL, status_badge_width, TYPE_PALETTE)


def _out(u):
    return 1 - (1 - u) ** 3


def lunge_offset(t: int) -> float:
    """Fraction of LUNGE_AMP an attacker has moved toward its foe at frame
    t: a small wind-up back (0-5), a fast strike (5-9), a short hold at
    contact (9-11), then an eased return (11-20)."""
    if t < 5:
        return -0.25 * _out(t / 5)
    if t < LUNGE_HIT:
        return -0.25 + 1.25 * _out((t - 5) / (LUNGE_HIT - 5))
    if t < 11:
        return 1.0
    if t < LUNGE_DUR:
        u = (t - 11) / (LUNGE_DUR - 11)
        return 1 - (4 * u ** 3 if u < 0.5 else 1 - (-2 * u + 2) ** 3 / 2)
    return 0.0


# Where a status / stat / heal sheet sits on a battler, as fractions of
# the sprite box from its top-left (the sheet's anchor goes there).
_FX_PLACE = {"burn": (0.5, 0.95), "poison_bubbles": (0.5, 0.9),
             "para_sparks": (0.5, 0.5), "sleep_z": (0.7, 0.3),
             "ice_glint": (0.5, 0.5), "confusion": (0.5, 0.05),
             "cloud_dark": (0.5, 0.5), "heal": (0.5, 1.0),
             "stat_up": (0.5, 0.9), "stat_down": (0.5, 0.9)}
_FX_LOOP = {"burn", "confusion", "ice_glint", "para_sparks", "stat_up",
            "stat_down", "poison_bubbles", "sleep_z"}


class DrawMixin:
    """Everything BattleScene draws. Battler positions are keys: a side
    in singles, a (side, slot) pair in doubles."""

    # ── render ───────────────────────────────────────────────────────
    def _draw_backdrop(self, surf) -> None:
        """The painted biome backdrop (battle_fx), sky recoloured by the
        weather, with platforms in singles, under the day/night wash."""
        sky, ground = _BACKDROPS.get(self.backdrop, _BACKDROPS["field"])
        sky = _WEATHER_SKY.get(self.eng.weather, sky)   # weather recolours sky
        biome = self.backdrop if self.backdrop in _BACKDROPS else "field"
        surf.blit(battle_fx.backdrop(
            biome, sky, ground, game_dir=getattr(self.game, "game_dir", None),
            platforms="double" if self.doubles else "single"), (0, 0))
        day = daytime.tint(self.game.time_phase())     # dusk/night wash
        if day[3]:
            dov = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
            dov.fill(day)
            surf.blit(dov, (0, 0))

    def draw(self, surf) -> None:
        t = self.intro_t
        if t < INTRO_FLASH + INTRO_CLOSE:        # flash, then wipe closes
            surf.blit(self._snapshot, (0, 0))
            if t < INTRO_FLASH:
                if (t // 4) % 2 == 0:
                    wash = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
                    wash.fill((255, 255, 255, 170))
                    surf.blit(wash, (0, 0))
            else:
                self._draw_wipe(surf, (t - INTRO_FLASH) / INTRO_CLOSE)
            return
        self._draw_battle(surf)
        if t < INTRO_DUR:                         # wipe opens on the battle
            self._draw_wipe(surf, 1 - (t - INTRO_FLASH - INTRO_CLOSE) / INTRO_OPEN)

    def _draw_wipe(self, surf, k: float) -> None:
        """Cover fraction k (0..1) of the screen in black. Wild battles use
        interleaved shutters sliding in from both sides; trainer battles
        close an iris onto the centre."""
        k = max(0.0, min(1.0, k))
        if k <= 0:
            return
        w, h = surf.get_size()
        if self.wild:
            bands = 8
            bh = -(-h // bands)
            for i in range(bands):
                bw = int(w * k)
                x = 0 if i % 2 == 0 else w - bw
                pygame.draw.rect(surf, (0, 0, 0), (x, i * bh, bw, bh))
        else:
            r_max = int(math.hypot(w, h) / 2) + 1
            veil = pygame.Surface((w, h), pygame.SRCALPHA)
            veil.fill((0, 0, 0, 255))
            r = int(r_max * (1 - k))
            if r > 0:
                pygame.draw.circle(veil, (0, 0, 0, 0), (w // 2, h // 2), r)
            surf.blit(veil, (0, 0))

    def _draw_battle(self, surf) -> None:
        self._draw_backdrop(surf)
        for key in self._draw_order():                # far battlers first
            self._draw_battler(surf, key, self._pos(key))
        self._draw_move_fx(surf)
        self._draw_ball_overlay(surf)
        self._draw_faint_dust(surf)
        self._crit_shake(surf)
        if self.doubles:
            self._draw_doubles_info(surf)
        else:
            self._draw_info(surf, P2, pygame.Rect(6 * S, 6 * S, 110 * S, 30 * S))
            self._draw_info(surf, P1,
                            pygame.Rect(LOGICAL_W - 122 * S, 98 * S,
                                        116 * S, 41 * S), numbers=True)
        rect = pygame.Rect(4 * S, LOGICAL_H - 52 * S, LOGICAL_W - 8 * S, 48 * S)
        draw_panel(surf, rect, PANEL_DARK, BOX_BORDER, radius=5 * S)
        if self.mode in ("anim", "done"):
            self._draw_msg(surf, rect)
        elif self.mode == "menu":
            self._draw_menu_buttons(surf, rect)
        elif self.mode == "moves":
            self._draw_move_slots(surf, rect)
        elif self.mode == "d_target":
            self._draw_target_pick(surf, rect)
        elif self.mode == "party":           # behind the forced-switch screen
            self._draw_msg(surf, rect)
        elif self.mode == "learn":
            mon, _new = self.pending_learns[0]
            labels = ["Forget " + self.game.data.move(s.move_id).name
                      for s in mon.moves] + ["Give up"]
            self._draw_grid(surf, rect, labels, columns=1)

    def _draw_msg(self, surf, rect) -> None:
        font = self.game.assets.font
        self.reveal.sync(self.message or ["..."])
        for i, line in enumerate(self.reveal.visible()):
            if line:
                surf.blit(font.render(line, True, (255, 255, 255)),
                          (rect.x + 8 * S, rect.y + 7 * S + i * 14 * S))
        waiting = self.mode == "done" or (self.cur is not None
                                          and self.cur["kind"] == "text")
        if waiting and self.reveal.marker_on():
            draw_more_marker(surf, rect, (180, 210, 255))

    def _draw_grid(self, surf, rect, labels, *, columns: int) -> None:
        """Generic text grid on the dark panel (bag, party, learn and the
        doubles move / target lists)."""
        font = self.game.assets.font
        FH = font.get_height()
        rows = max(1, -(-len(labels) // columns))
        for i, label in enumerate(labels):
            col, row = i % columns, i // columns
            cw = rect.width // columns
            ch = max(12 * S, (rect.height - 10 * S) // rows)
            x = rect.x + 14 * S + col * cw
            y = rect.y + 6 * S + row * ch
            if i == self.cursor:
                hl = pygame.Rect(rect.x + 2 * S + col * cw, rect.y + 2 * S + row * ch,
                                 cw - 4 * S, ch - 2 * S)
                draw_panel(surf, hl, PANEL_SEL, None, radius=3 * S)
            sel = i == self.cursor
            ty = y + (ch - FH) // 2
            if sel:
                ui.draw_cursor(surf, x - 3 * S, ty + FH // 2, (255, 255, 255),
                               self.t)
            label = fit_text(font, label, cw - 20 * S)
            surf.blit(font.render(label, True,
                                  (255, 255, 255) if sel else GRID_TEXT),
                      (x, ty))

    # ── battle-specific styled grids ─────────────────────────────────
    _MENU_COLORS = {
        "FIGHT":  (185,  38,  38),
        "BAG":    (185, 148,  32),
        "PKMN":   ( 32, 156, 138),
        "RUN":    ( 90, 100, 118),
    }

    def _draw_menu_buttons(self, surf, rect) -> None:
        """Styled 2×2 FIGHT/BAG/PKMN/RUN action buttons."""
        font = self.game.assets.font
        FH = font.get_height()
        items = self._menu_items()
        cols, rows_n = 2, 2
        cw = rect.width // cols
        ch = rect.height // rows_n
        pad = 5 * S
        for i, label in enumerate(items):
            col, row = i % cols, i // cols
            bx = rect.x + col * cw + pad
            by = rect.y + row * ch + pad
            bw, bh = cw - pad * 2, ch - pad * 2
            brect = pygame.Rect(bx, by, bw, bh)
            base_col = self._MENU_COLORS.get(label, (80, 90, 110))
            is_sel = (i == self.cursor)
            btn_col = tuple(min(255, c + 35) for c in base_col) if is_sel else base_col
            edge = (255, 255, 255) if is_sel else tuple(c // 2 for c in base_col)
            draw_panel(surf, brect, btn_col, edge)
            tw, th = font.size(label)
            lx = bx + (bw - tw) // 2
            surf.blit(font.render(label, True, (255, 255, 255)),
                      (lx, by + (bh - FH) // 2))
            if is_sel:
                ui.draw_cursor(surf, lx - 6 * S, brect.centery,
                               (255, 255, 255), self.t)

    def _draw_move_slots(self, surf, rect) -> None:
        """Type-coloured move slots with detail panel on the left."""
        font = self.game.assets.font
        FH = font.get_height()
        acts = self._move_actions()
        bp = self._cmd_mon()

        # Left: selected-move detail panel
        DETAIL_W = 76 * S
        drect = pygame.Rect(rect.x + 4 * S, rect.y + 4 * S,
                            DETAIL_W, rect.height - 8 * S)
        draw_panel(surf, drect, PANEL_DARK, None, radius=4 * S)
        if acts:
            sel = acts[min(self.cursor, len(acts) - 1)]
            mv = self.game.data.move(sel.move_id) if sel.move_id not in (
                "struggle", "recharge") else None
            if mv:
                dy = drect.y + 3 * S
                surf.blit(font.render(fit_text(font, mv.name, drect.width - 10 * S),
                                      True, (250, 252, 255)), (drect.x + 5 * S, dy))
                dy += FH + S
                badge = draw_type_badge(surf, font, mv.type, drect.x + 5 * S, dy)
                dy = badge.bottom + S
                slot = bp.state.move_slot(sel.move_id)
                if slot:
                    pp_col = ((240, 80, 64) if slot.pp == 0
                              else (240, 200, 64) if slot.pp <= slot.pp_max // 4
                              else (180, 220, 255))
                    surf.blit(font.render(f"PP  {slot.pp}/{slot.pp_max}", True, pp_col),
                              (drect.x + 5 * S, dy))

        # Right: 2×2 move slot grid
        GRID_X = rect.x + DETAIL_W + 8 * S
        GRID_W = rect.right - GRID_X - 4 * S
        GRID_H = rect.height
        cols = 2
        n = len(acts)
        rows_n = max(1, -(-n // cols))
        cw = GRID_W // cols
        ch = GRID_H // max(2, rows_n)
        pad = 4 * S
        for i, a in enumerate(acts):
            col, row = i % cols, i // cols
            bx = GRID_X + col * cw + pad
            by = rect.y + row * ch + pad
            bw, bh = cw - pad * 2, ch - pad * 2
            brect = pygame.Rect(bx, by, bw, bh)
            mv = (None if a.move_id in ("struggle", "recharge")
                  else self.game.data.move(a.move_id))
            mtype = mv.type if mv else "typeless"
            bg = TYPE_PALETTE.get(mtype, TYPE_PALETTE["typeless"])[0]
            slot = bp.state.move_slot(a.move_id)
            # Grey out if PP empty
            if slot and slot.pp == 0:
                bg = tuple(int(c * 0.35 + 18) for c in bg)
            else:
                bg = tuple(int(c * 0.55 + 20) for c in bg)
            is_sel = (i == self.cursor)
            border_col = (255, 255, 255) if is_sel else tuple(c // 2 for c in bg)
            draw_panel(surf, brect, bg, border_col)
            if is_sel:
                ui.draw_cursor(surf, bx + 8 * S, brect.centery,
                               (255, 255, 255), self.t)
            mv_name = (a.move_id.title() if a.move_id in ("struggle", "recharge")
                       else (mv.name if mv else a.move_id))
            surf.blit(font.render(fit_text(font, mv_name, bw - 18 * S), True,
                                  (255, 255, 255)),
                      (bx + 12 * S, by + (bh - FH) // 2))

    # ── pokeball helpers (send-out + catch animations) ───────────────
    def _anchor(self, side):
        """Screen point where a battler's feet rest (its platform)."""
        if isinstance(side, tuple):
            return self._doubles_anchor(*side)
        cx, cy, _w, _h = battle_fx.PLATFORM["player" if side == P1 else "foe"]
        return (cx * S, (cy + (4 if side == P1 else 2)) * S)

    def _sprite(self, side):
        """The battler image for `side`, fitted at native pixel scale."""
        bp = self.display_mon.get(side) or self._mon(side)
        if isinstance(side, tuple):
            return self._doubles_sprite(*side, bp=bp)
        dex = getattr(self.game.data.species(bp.state.species_id), "dex", None)
        box = PLAYER_BOX if side == P1 else FOE_BOX
        return self.game.assets.battler_fit(bp.state.species_id, bp.name, box,
                                            dex=dex, back=(side == P1))

    def _pos(self, side):
        """Top-left of a battler's sprite (feet on its platform)."""
        w, h = self._sprite(side).get_size()
        ax, ay = self._anchor(side)
        return (ax - w // 2, ay - h)

    def _battler_center(self, side):
        w, h = self._sprite(side).get_size()
        ax, ay = self._anchor(side)
        return (ax, ay - int(h * 0.45))

    def _throw_origin(self, side):
        """Where a thrown ball starts (the off-screen trainer's hand)."""
        return ((LOGICAL_W * 0.16, LOGICAL_H - 40 * S) if side_of(side) == P1
                else (LOGICAL_W * 0.9, 18 * S))

    def _ball_rest(self):
        """Where a ball settles after sucking the foe in."""
        ax, ay = self._anchor(self._catch_key())
        return (ax - 6 * S, ay - BALL_D // 2)

    def _pokeball(self):
        if self._ball_img is None:
            d = BALL_D
            r = d // 2
            img = pygame.Surface((d, d), pygame.SRCALPHA)
            pygame.draw.circle(img, (244, 244, 244), (r, r), r)     # white base
            top = pygame.Surface((d, r), pygame.SRCALPHA)
            pygame.draw.circle(top, (224, 64, 60), (r, r), r)       # red dome
            img.blit(top, (0, 0))
            band = max(2, d // 6)
            pygame.draw.rect(img, (32, 32, 36), (0, r - band // 2, d, band))
            pygame.draw.circle(img, (32, 32, 36), (r, r), r, max(1, d // 16))
            pygame.draw.circle(img, (32, 32, 36), (r, r), max(2, d // 6))
            pygame.draw.circle(img, (244, 244, 244), (r, r), max(1, d // 11))
            self._ball_img = img
        return self._ball_img

    def _draw_ball(self, surf, cx, cy, *, tilt=0.0, opening=0.0):
        img = self._pokeball()
        d = img.get_width()
        r = d // 2
        cx, cy = int(cx), int(cy)
        if opening > 0:                              # halves split + flash
            sep = int(opening * d * 0.5)
            surf.blit(img.subsurface((0, 0, d, r)), (cx - r, cy - r - sep))
            surf.blit(img.subsurface((0, r, d, d - r)), (cx - r, cy + sep))
            if opening > 0.25:
                fr = int(r * (0.8 + opening))
                fl = pygame.Surface((fr * 2, fr * 2), pygame.SRCALPHA)
                pygame.draw.circle(fl, (255, 255, 255,
                                        int(150 * (1 - opening))), (fr, fr), fr)
                surf.blit(fl, (cx - fr, cy - fr))
            return
        if tilt:
            img = pygame.transform.rotate(img, tilt)
        surf.blit(img, (cx - img.get_width() // 2, cy - img.get_height() // 2))

    @staticmethod
    def _arc(o, t, k, height):
        return (o[0] + (t[0] - o[0]) * k,
                o[1] + (t[1] - o[1]) * k - height * math.sin(math.pi * k))

    def _draw_ball_overlay(self, surf) -> None:
        a = self.anim
        rest = self.ball_pos or self._ball_rest()
        if a and a["type"] == "throw":
            if a["t"] < THROW_ARC:                   # ball still in flight
                x, y = self._arc(self._throw_origin(a["side"]),
                                 self._battler_center(a["side"]),
                                 a["t"] / THROW_ARC, 24 * S)
                self._draw_ball(surf, x, y, tilt=a["t"] * 30)
            else:                                    # ball bursts open
                battle_fx.draw_sheet(surf, "burst_white", a["t"] - THROW_ARC,
                                     self._battler_center(a["side"]))
            return
        if a and a["type"] == "catch_throw":
            t, c = a["t"], self._battler_center(self._catch_key())
            if t < CATCH_FLY:
                x, y = self._arc(self._throw_origin(P1), c,
                                 t / CATCH_FLY, 34 * S)
                self._draw_ball(surf, x, y, tilt=t * 30)
            elif t < CATCH_FLY + CATCH_ABSORB:
                self._draw_ball(surf, c[0], c[1], opening=1.0)
            else:
                k = (t - CATCH_FLY - CATCH_ABSORB) / max(1, CATCH_DROP)
                self._draw_ball(surf, c[0] + (rest[0] - c[0]) * k,
                                c[1] + (rest[1] - c[1]) * k)
            return
        if a and a["type"] == "catch_shake":
            tilt = math.sin(a["t"] / a["dur"] * math.pi * 2) * 16
            self._draw_ball(surf, rest[0], rest[1], tilt=tilt)
            return
        if a and a["type"] == "catch_click":
            self._draw_ball(surf, rest[0], rest[1])
            if a["t"] < 10:                          # a small "click" sparkle
                fr = int(BALL_D * (0.6 + a["t"] * 0.12))
                fl = pygame.Surface((fr * 2, fr * 2), pygame.SRCALPHA)
                pygame.draw.circle(fl, (255, 255, 255, max(0, 150 - a["t"] * 16)),
                                   (fr, fr), fr, max(1, S // 2))
                surf.blit(fl, (int(rest[0]) - fr, int(rest[1]) - fr))
            return
        if a and a["type"] == "catch_break":
            self._draw_ball(surf, rest[0], rest[1], opening=a["t"] / a["dur"])
            return
        if self.foe_absorbed:                        # static (between wobbles)
            self._draw_ball(surf, rest[0], rest[1])

    def _draw_battler(self, surf, side, pos) -> None:
        a = self.anim
        scale, alpha = 1.0, 255
        # send-out: ball in flight (hide) then the creature materialises
        if a and a.get("type") == "throw" and a.get("side") == side:
            if a["t"] < THROW_ARC:
                return
            scale = 0.4 + 0.6 * (a["t"] - THROW_ARC) / max(1, a["dur"] - THROW_ARC)
        # catch: the foe shrinks into the ball, or pops back out, or is gone
        if side == self._catch_key():
            if a and a.get("type") == "catch_throw":
                t = a["t"]
                if t >= CATCH_FLY + CATCH_ABSORB:
                    return                            # absorbed
                if t >= CATCH_FLY:
                    k = (t - CATCH_FLY) / CATCH_ABSORB
                    scale, alpha = max(0.05, 1 - k), int(255 * (1 - k))
            elif a and a.get("type") == "catch_break":
                k = a["t"] / a["dur"]
                scale, alpha = max(0.05, k), int(255 * k)
            elif self.foe_absorbed:
                return

        # faint progress eases from the active faint animation, then sticks
        prog = self.faint[side]
        if a and a.get("type") == "faint" and a.get("side") == side:
            prog = min(1.0, a["t"] / a["dur"])
        if prog >= 1.0:
            return
        if not self.revealed[side]:
            return
        mine = side_of(side) == P1
        img = self._sprite(side)
        sw, sh = img.get_size()
        x, y = pos
        if a and a.get("type") == "lunge":
            fx = a.get("fx") or {}
            if a.get("side") == side and a["t"] < LUNGE_DUR:
                k = 0.35 if fx.get("category") in ("special", "status") else 1
                amp = lunge_offset(a["t"]) * LUNGE_AMP * k
                x += int(amp if mine else -amp)          # toward the opponent
                y += int(-amp * 0.5 if mine else amp * 0.5)
            elif side in fx.get("hits", ()):
                since = a["t"] - LUNGE_HIT - battle_fx.fx_timing(fx)[1]
                if 0 <= since < HIT_SHAKE:           # knocked back, shaking
                    away = 1 if mine else -1
                    x += (away * 3 if since < 3 else
                          (2, -2, 1, -1, 1, 0, 0)[min(6, since - 3)]) * S
        if prog > 0:                                 # sink + fade out
            img = img.copy()
            img.fill((255, 255, 255, int(255 * (1 - prog))),
                     special_flags=pygame.BLEND_RGBA_MULT)
            y += int(prog * sh)
        elif self.flash[side] > 0 and (self.flash[side] // 3) % 2 == 1:
            return                                   # blink off this frame
        elif side == self._aimed_key() and (self.t // 8) % 2 == 1:
            return                                   # the foe being aimed at
        if (mine and self.doubles and side == (P1, self.pick_slot)
                and self.mode in ("menu", "moves", "d_target")):
            y -= S if (self.t // 12) % 2 else 0      # whose command it is
        if scale != 1.0:                             # materialise / absorb
            w, h = max(1, int(sw * scale)), max(1, int(sh * scale))
            img = pygame.transform.scale(img, (w, h))
            x += (sw - w) // 2                        # keep centred
            y += (sh - h)                             # keep feet planted
        if alpha < 255:
            img = img.copy()
            img.fill((255, 255, 255, alpha), special_flags=pygame.BLEND_RGBA_MULT)
        # Level-up glow: blue radial rings that pulse in then out (player only).
        if a and a.get("type") == "levelup" and a.get("key", P1) == side:
            progress = a["t"] / max(1, a["dur"])
            glow_alpha = int(200 * math.sin(math.pi * progress))
            if glow_alpha > 0:
                size = max(sw, sh, 48 * S)
                cx = x + sw // 2
                cy = y + sh // 2
                glow_w = size * 3
                glow = pygame.Surface((glow_w, glow_w), pygame.SRCALPHA)
                gc = glow_w // 2
                for i, r_frac in enumerate((0.65, 0.85, 1.05)):
                    radius = int(size * r_frac)
                    ring_a = max(0, glow_alpha >> i)   # halve alpha each ring out
                    pygame.draw.circle(glow, (80, 150, 255, ring_a),
                                       (gc, gc), radius, max(1, 3 * S))
                surf.blit(glow, (cx - gc, cy - gc))
        surf.blit(img, (x, y))

    def _draw_move_fx(self, surf) -> None:
        """The move effect that starts at the attacker's contact frame, or
        a status / stat / heal animation on one battler."""
        a = self.anim
        if a and a.get("type") == "fx":
            self._draw_fx_step(surf, a)
            return
        if not (a and a.get("type") == "lunge" and a.get("fx")):
            return
        t = a["t"] - LUNGE_HIT
        if not 0 <= t <= battle_fx.fx_timing(a["fx"])[0]:
            return
        user = a["side"]
        fx = a["fx"]
        targets = fx.get("hits") or [fx.get("target") or self._default_foe(user)]
        for foe in targets:
            if foe is None or not (self.revealed.get(user)
                                   and self.revealed.get(foe)):
                continue
            battle_fx.draw_move_fx(surf, fx, t, self._battler_center(user),
                                   self._battler_center(foe))

    def _default_foe(self, user):
        """Who a move with no visible target (a miss) flies at."""
        foe = P2 if side_of(user) == P1 else P1
        if not self.doubles:
            return foe
        live = [k for k in self._keys()
                if k[0] == foe and self.faint.get(k, 0) < 1.0]
        return live[0] if live else None

    def _draw_fx_step(self, surf, a) -> None:
        side, name = a["side"], a["name"]
        if not self.revealed[side] or self.faint[side] >= 1.0:
            return
        x, y = self._pos(side)
        w, h = self._sprite(side).get_size()
        fx_, fy = _FX_PLACE.get(name, (0.5, 0.5))
        at = (x + w * fx_, y + h * fy)
        loop = name in _FX_LOOP
        if name in ("stat_up", "stat_down"):         # a column on each side
            for dx, dt in ((-0.3, 0), (0, 6), (0.3, 3)):
                battle_fx.draw_sheet(surf, name, a["t"] + dt,
                                     (at[0] + w * dx, at[1]), loop=True)
            return
        battle_fx.draw_sheet(surf, name, a["t"], at, loop=loop)

    def _draw_faint_dust(self, surf) -> None:
        """A dust puff where a fainting battler sinks into its platform."""
        a = self.anim
        if a and a.get("type") == "faint" and self.revealed[a["side"]]:
            battle_fx.draw_sheet(surf, "dust_puff", a["t"] - FAINT_DUR // 3,
                                 self._anchor(a["side"]))

    def _crit_shake(self, surf) -> None:
        """Shake the battlefield (not the HUD) when a critical hit lands."""
        a = self.anim
        if not (a and a.get("type") == "lunge" and (a.get("fx") or {}).get("crit")):
            return
        since = a["t"] - LUNGE_HIT - battle_fx.fx_timing(a["fx"])[1]
        if 0 <= since < CRIT_SHAKE:
            amp = int(3 * (1 - since / CRIT_SHAKE) + 0.999)
            dx = (amp if since % 4 < 2 else -amp) * S
            dy = (amp // 2 if since % 3 == 0 else 0) * S
            surf.scroll(dx, dy)

    def _draw_info(self, surf, side, rect, *, numbers: bool = False) -> None:
        if not self.revealed[side]:
            return
        bp = self.display_mon[side]
        draw_panel(surf, rect, PANEL_DARK, BOX_BORDER, radius=4 * S)
        font = self.game.assets.font
        # Name, then the status tag and level on the right of the same row
        # (the row above the HP bar, so the tag never covers the bar).
        lv = f"Lv{bp.level}"
        lw = font.size(lv)[0]
        lx = rect.right - lw - 5 * S
        surf.blit(font.render(lv, True, (220, 236, 255)), (lx, rect.y + 3 * S))
        right = lx - 3 * S
        bw = status_badge_width(font, bp.state.status) if bp.state.status else 0
        if bw:
            right -= bw
            draw_status_badge(surf, font, bp.state.status, right,
                              rect.y + 2 * S)
            right -= 3 * S
        name = fit_text(font, bp.name, right - rect.x - 6 * S)
        surf.blit(font.render(name, True, (250, 252, 255)),
                  (rect.x + 6 * S, rect.y + 3 * S))
        # HP bar
        frac = max(0.0, min(1.0, self.disp_hp[side] / bp.max_hp))
        bar = pygame.Rect(rect.x + 6 * S, rect.y + 18 * S,
                          rect.width - 12 * S, 5 * S)
        from .dialog import draw_hp_bar
        draw_hp_bar(surf, bar, frac)
        if numbers:
            hp_txt = f"{max(0, int(round(self.disp_hp[side])))}/{bp.max_hp}"
            surf.blit(font.render(hp_txt, True, (228, 244, 255)),
                      (rect.x + 6 * S, rect.y + 25 * S))
            # EXP bar
            exp_frac = self.disp_exp_frac
            exp_bar = pygame.Rect(rect.x + 6 * S, rect.y + 38 * S,
                                  rect.width - 12 * S, 3 * S)
            ui.draw_bar(surf, exp_bar, exp_frac, (72, 136, 220))
