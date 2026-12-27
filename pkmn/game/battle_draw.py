"""Battle rendering: backdrop, intro wipe, battlers, pokeballs, move
effects, info boxes and the command / move panels."""
from __future__ import annotations

import math

import pygame

from ..battle.state import P1, P2
from ..core.ids import Status
from . import anim, battle_fx, daytime, idle, ui
from .battle_doubles import side_of
from .battle_effects import OPEN_AT, outline, silhouette
from .battle_timing import (_BACKDROPS, BALL_D, CATCH_ABSORB,
                            CATCH_DROP, CATCH_FLY, FAINT_DUR, FLASH_DUR,
                            FOE_BOX, GRID_TEXT, INTRO_CLOSE,
                            INTRO_DUR, INTRO_FLASH, INTRO_OPEN, LUNGE_AMP,
                            LUNGE_DUR, LUNGE_HIT, PLAYER_BOX, THROW_ARC,
                            YES_NO)
from .config import LOGICAL_H, LOGICAL_W, SCALE as S
from .contract import battle_bg_base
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


def _floor_shadow(img, lean: float = 0.62, squash: float = 0.24):
    """The shadow a standing figure throws back and to the right: its
    outline laid over the floor, one flat tone on the 1x grid."""
    w, h = img.get_width() // S, img.get_height() // S
    mask = pygame.mask.from_surface(pygame.transform.scale(img, (w, h)))
    row = mask.to_surface(setcolor=(0, 0, 0, 255), unsetcolor=(0, 0, 0, 0))
    out = pygame.Surface((w + int(h * lean) + 1, int(h * squash) + 1),
                         pygame.SRCALPHA)
    for y in range(h):
        up = h - 1 - y
        out.blit(row, (int(up * lean), out.get_height() - 1 - int(up * squash)),
                 (0, y, w, 1))
    out.set_alpha(105)
    return pygame.transform.scale(out, (out.get_width() * S,
                                        out.get_height() * S))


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
    def _platform_slide(self) -> int:
        """px the platforms are still off their spots (1.1: they glide in
        from 60 px out as the wipe opens)."""
        return anim.platform_slide(self.t - OPEN_AT)

    def _draw_backdrop(self, surf) -> None:
        """The painted biome backdrop (battle_fx), sky recoloured by the
        weather, with platforms in singles, under the day/night wash."""
        sky, ground = self._sky_colors(self.sky_weather)
        biome = (self.backdrop if battle_bg_base(self.backdrop) in _BACKDROPS
                 else "field")
        layout = "double" if self.doubles else "single"
        slide = self._platform_slide()
        game_dir = getattr(self.game, "game_dir", None)
        surf.blit(battle_fx.backdrop(biome, sky, ground, game_dir=game_dir,
                                     platforms=None if slide else layout),
                  (0, 0))
        if slide:                                  # the field assembles
            for side, dx in (("foe", -slide), ("player", slide)):
                surf.blit(battle_fx.platform_layer(biome, ground, layout, side),
                          (dx * S, 0))
        else:
            self._draw_sky_fade(surf, biome, layout)  # weather move (2.3)
        day = daytime.tint(self.game.time_phase())     # dusk/night wash
        if day[3]:
            dov = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
            dov.fill(day)
            surf.blit(dov, (0, 0))

    def draw(self, surf) -> None:
        """1.1: two white flashes, the wipe closes (easing in), 4 f of
        black, then the wipe opens (easing out) on the battle."""
        t = self.intro_t
        if t < OPEN_AT:
            surf.blit(self._snapshot, (0, 0))
            if t < INTRO_FLASH:
                if anim.intro_flash_on(t):
                    wash = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
                    wash.fill((255, 255, 255, 170))
                    surf.blit(wash, (0, 0))
            else:
                k = (t - INTRO_FLASH) / INTRO_CLOSE
                self._draw_wipe(surf, anim.shutter(k) if self.wild else k)
            return
        self._draw_battle(surf)
        if t < INTRO_DUR:                         # wipe opens on the battle
            u = (t - OPEN_AT) / INTRO_OPEN
            self._draw_wipe(surf, 1 - anim.ease_out(u))

    TRAINER_RING = (216, 72, 64)   # the iris edge (trainer-class colour)

    def _iris_center(self, w, h):
        """The player's spot on the screen we came from (else the centre)."""
        at = getattr(self, "intro_focus", None)
        return (int(at[0]), int(at[1])) if at else (w // 2, h // 2)

    def _draw_wipe(self, surf, k: float) -> None:
        """Cover fraction k (0..1) of the screen in black. Wild battles use
        interleaved shutters sliding in from both sides, each with a
        lighter leading edge; trainer battles close an iris onto the
        player, ringed in the trainer's colour."""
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
                if 0 < bw < w:                     # the leading edge
                    ex = x + bw - S if i % 2 == 0 else x
                    pygame.draw.rect(surf, (72, 72, 88), (ex, i * bh, S, bh))
        else:
            cx, cy = self._iris_center(w, h)
            r_max = int(max(math.hypot(cx - x, cy - y)
                            for x in (0, w) for y in (0, h))) + 1
            veil = pygame.Surface((w, h), pygame.SRCALPHA)
            veil.fill((0, 0, 0, 255))
            r = int(r_max * (1 - k))
            if r > 0:
                pygame.draw.circle(veil, (0, 0, 0, 0), (cx, cy), r)
            surf.blit(veil, (0, 0))
            if r > S:
                pygame.draw.circle(surf, self.TRAINER_RING, (cx, cy), r, S)

    def _draw_battle(self, surf) -> None:
        self._draw_backdrop(surf)
        self._draw_portrait(surf)
        for key in self._draw_order():                # far battlers first
            self._draw_battler(surf, key, self._pos(key))
        self._draw_move_fx(surf)
        self._draw_ball_overlay(surf)
        self._draw_faint_dust(surf)
        self._draw_weather(surf)
        self._crit_shake(surf)
        self._draw_banners(surf)                     # under the info boxes
        if (getattr(self, "banner_art", None) is not None
                and (self._portrait_slide() < 1.0 or self._banner_open() > 0)):
            pass                                     # the trainer's moment
        elif self.doubles:
            self._draw_doubles_info(surf)
        else:
            self._draw_info(surf, P2, self._info_rect(P2))
            self._draw_info(surf, P1, self._info_rect(P1), numbers=True)
        self._draw_banner_intro(surf)                # over all but the text
        rect = pygame.Rect(4 * S, LOGICAL_H - 52 * S, LOGICAL_W - 8 * S, 48 * S)
        draw_panel(surf, rect, PANEL_DARK, BOX_BORDER, radius=5 * S)
        if self.mode in ("anim", "done"):
            self._draw_msg(surf, rect)
        elif self.mode == "learn":
            self._draw_msg(surf, rect)
            if self.reveal.done:
                self._draw_yes_no(surf, rect)
        elif self.mode == "menu":
            self._draw_menu_buttons(surf, rect)
        elif self.mode == "moves":
            self._draw_move_slots(surf, rect)
        elif self.mode == "d_target":
            self._draw_target_pick(surf, rect)
        elif self.mode == "party":           # behind the forced-switch screen
            self._draw_msg(surf, rect)

    def _draw_portrait(self, surf) -> None:
        """The opposing trainer's art standing on the foe's platform; it
        slides off to the right (portrait_off 0 -> 1) and back."""
        img = getattr(self, "portrait", None)
        if img is None or getattr(self, "banner_art", None) is not None:
            return
        off = self._portrait_slide()
        if off >= 1.0:
            return
        if self.doubles:
            (x0, y0), (x1, y1) = self._anchor((P2, 0)), self._anchor((P2, 1))
            ax, ay = (x0 + x1) // 2, max(y0, y1)
        else:
            ax, ay = self._anchor(P2)
        img = self._trainer_pose(img)
        w, h = img.get_size()
        x = ax - w // 2 + int(off * (LOGICAL_W - ax + w // 2))
        surf.blit(img, (x, ay - h))

    def _portrait_slide(self) -> float:
        """How far the trainer's art is off its spot, 0..1, mid-slide too."""
        a = self.anim
        if a and a.get("type") == "trainer_slide":
            u = min(1.0, a["t"] / max(1, a["dur"]))
            k = anim.ease_out(u) if a["to"] < a["from"] else u * u
            return a["from"] + (a["to"] - a["from"]) * k
        return self.portrait_off

    BANNER_TOP = 8 * S             # field showing above the banner

    def _banner_open(self) -> float:
        """How much of its height the trainer's banner has, 0..1."""
        a = self.anim
        if a and a.get("type") == "banner_size":
            u = anim.ease_out(min(1.0, a["t"] / max(1, a["dur"])))
            return a["from"] + (a["to"] - a["from"]) * u
        return self.banner_size

    def _draw_banner_intro(self, surf) -> None:
        """A trainer with a banner picture: a strip across the top of the
        screen, and the trainer full size in front of it and of the field,
        feet just above the text box. The trainer is swiped off to the
        right, then the banner shrinks to a line and is gone; when they
        lose it opens again and they come back."""
        strip = getattr(self, "banner_art", None)
        if strip is None:
            return
        w, h = strip.get_size()
        tall = round(h * self._banner_open() / S) * S
        if tall > 0:
            if tall != h:
                strip = pygame.transform.scale(strip, (w, tall))
            surf.blit(strip, (0, self.BANNER_TOP + (h - tall) // 2 // S * S))
        off = self._portrait_slide()
        if off >= 1.0:
            return
        img, (w, h) = self.portrait, self.portrait.get_size()
        x = (LOGICAL_W - w) // 2 + int(off * (LOGICAL_W + w) / 2)
        feet = LOGICAL_H - 53 * S
        if self._portrait_shadow is None:
            self._portrait_shadow = _floor_shadow(img)
        shadow = self._portrait_shadow
        surf.blit(shadow, (x, feet - shadow.get_height()))
        img = self._trainer_pose(img)
        surf.blit(img, (x, feet - img.get_height()))

    def _trainer_pose(self, img):
        """The trainer's art, breathing while they stand there."""
        a = self.anim
        if a and a.get("type") == "trainer_slide":
            return img
        return idle.breathe(img, self.t, foe=True, build=idle.PERSON)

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

    def _draw_yes_no(self, surf, rect) -> None:
        """YES and NO in a small panel above the text box."""
        font, row = self.game.assets.font, 14 * S
        w, h = 48 * S, 2 * row + 8 * S
        box = pygame.Rect(rect.right - w, rect.y - h - 2 * S, w, h)
        draw_panel(surf, box, PANEL_DARK, BOX_BORDER)
        for i, label in enumerate(YES_NO):
            y, on = box.y + 4 * S + i * row, i == self.cursor
            if on:
                draw_panel(surf, (box.x + 4 * S, y, w - 8 * S, row),
                           PANEL_SEL, None, radius=3 * S)
            surf.blit(font.render(label, True,
                                  (255, 255, 255) if on else GRID_TEXT),
                      (box.x + 16 * S, y + (row - font.get_height()) // 2))
            if on:
                ui.draw_cursor(surf, box.x + 12 * S, y + row // 2, ui.ACCENT,
                               self.t)

    def _draw_grid(self, surf, rect, labels, *, columns: int) -> None:
        """Generic text grid on the dark panel (whom to aim at in
        doubles)."""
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
                ui.draw_cursor(surf, x - 3 * S, ty + FH // 2, ui.ACCENT,
                               self.t)
            label = fit_text(font, label, cw - 20 * S)
            surf.blit(font.render(label, True,
                                  (255, 255, 255) if sel else GRID_TEXT),
                      (x, ty))

    # ── battle-specific styled grids ─────────────────────────────────
    _MENU_COLORS = {
        "FIGHT":  (185,  38,  38),
        "BAG":    (185, 148,  32),
        "BALL":   (185,  38,  38),
        "BAIT":   (185, 148,  32),
        "MUD":    (134,  96,  60),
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
                               ui.ACCENT, self.t)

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
                               ui.ACCENT, self.t)
            mv_name = (a.move_id.title() if a.move_id in ("struggle", "recharge")
                       else (mv.name if mv else a.move_id))
            surf.blit(font.render(fit_text(font, mv_name, bw - 18 * S), True,
                                  (255, 255, 255)),
                      (bx + 12 * S, by + (bh - FH) // 2))

    # ── pokeball helpers (send-out + catch animations) ───────────────
    def _anchor(self, side):
        """Screen point where a battler's feet rest (its platform)."""
        slide = self._platform_slide() * S * (1 if side_of(side) == P1 else -1)
        if isinstance(side, tuple):
            x, y = self._doubles_anchor(*side)
            return (x + slide, y)
        cx, cy, _w, _h = battle_fx.PLATFORM["player" if side == P1 else "foe"]
        return (cx * S + slide, (cy + (4 if side == P1 else 2)) * S)

    def _sprite(self, side):
        """The battler image for `side`, fitted at native pixel scale."""
        bp = self.display_mon.get(side) or self._mon(side)
        if isinstance(side, tuple):
            return self._doubles_sprite(*side, bp=bp)
        sid, name = self._identity(side, bp)
        dex = getattr(self.game.data.species(sid), "dex", None)
        box = PLAYER_BOX if side == P1 else FOE_BOX
        return self.game.assets.battler_fit(sid, name, box,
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
        if a and a["type"] == "recall":
            self._draw_recall_beam(surf, a)
            return
        if self.foe_absorbed:                        # static (between wobbles)
            self._draw_ball(surf, rest[0], rest[1])

    def _hit_since(self, a):
        """Frames since the latest hit of the lunge's move landed (multi-
        hit moves land every MULTI_HIT_GAP frames), or None before it."""
        fx = a.get("fx") or {}
        base = a["t"] - LUNGE_HIT - battle_fx.fx_timing(fx)[1]
        if base < 0:
            return None
        n = max(1, fx.get("nhits", 1))
        i = min(n - 1, base // battle_fx.MULTI_HIT_GAP)
        return base - i * battle_fx.MULTI_HIT_GAP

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
        if not self.revealed[side] and side not in self.appear:
            return
        mine = side_of(side) == P1
        away = 1 if mine else -1                     # away from the foe
        img = self._sprite(side)
        sw, sh = img.get_size()
        x, y = pos
        squash, white, busy = 0, False, False
        if side in self.appear:                      # 1.3 wild appearance
            img, lift, squash = self._appear_img(side, img)
            y -= lift * S
            busy = self.t - self.appear[side] < anim.WILD_DUR
        elif self.t - self.landed.get(side, -99) < anim.HOP_DUR:
            lift, squash = anim.hop(self.t - self.landed[side])
            y -= lift * S                            # out of the ball: a hop
            busy = True
        if a and a.get("type") == "recall" and a.get("side") == side:
            _beam, k = anim.recall(a["t"])          # 1.9: red, shrinking
            if k <= 0:
                return
            if a["t"] >= 6:
                img = silhouette(img, (232, 64, 64))
            scale, busy = k, True
        if a and a.get("type") == "lunge":
            fx = a.get("fx") or {}
            target = fx.get("target") or self._default_foe(a["side"])
            st = a["t"] - LUNGE_HIT
            if a.get("side") == side and a["t"] < LUNGE_DUR:
                k = 0.35 if fx.get("category") in ("special", "status") else 1
                amp = lunge_offset(a["t"]) * LUNGE_AMP * k
                x += int(amp if mine else -amp)          # toward the opponent
                y += int(-amp * 0.5 if mine else amp * 0.5)
                busy = True
            elif side in fx.get("hits", ()):
                since = self._hit_since(a)           # 1.6 hit reaction
                if since is not None and since < anim.HIT_DUR:
                    x += anim.knockback(since) * away * S
                    white = fx.get("super") and anim.hit_tint(since)
                    busy = True
            elif fx.get("miss") and side == target:  # 2.4: a dodge step
                since = a["t"] - LUNGE_HIT - battle_fx.fx_timing(fx)[1]
                x += anim.dodge(since) * away * S
            if fx.get("kind") == "drop" and side == target and 0 <= st < 30:
                y += S                               # 2.3: droops, darkens
                img = img.copy()
                img.fill((200, 200, 200, 255),
                         special_flags=pygame.BLEND_RGBA_MULT)
        if prog > 0:                                 # sink + fade out
            img = img.copy()
            img.fill((255, 255, 255, int(255 * (1 - prog))),
                     special_flags=pygame.BLEND_RGBA_MULT)
            y += int(prog * sh)
        elif self.flash[side] > 0 and anim.hit_blink(FLASH_DUR - self.flash[side]):
            return                                   # blink off this frame
        elif side == self._aimed_key() and (self.t // 8) % 2 == 1:
            return                                   # the foe being aimed at
        if (mine and self.doubles and side == (P1, self.pick_slot)
                and self.mode in ("menu", "moves", "d_target")):
            y -= S if (self.t // 12) % 2 else 0      # whose command it is
        else:                                        # 1.4 idle
            bp = self.display_mon.get(side) or self._mon(side)
            asleep = bp.state.status == Status.SLEEP
            if idle.floats(self._identity(side, bp)[0]):
                lift = anim.hover(self.t, foe=not mine, asleep=asleep)
                if scale == 1.0 and prog == 0 and side not in self.appear:
                    idle.shadow(surf, x + sw // 2, pos[1] + sh, sw, lift)
                y -= int(lift * (1 - prog)) * S
            elif not busy and a is None and prog == 0:
                img = idle.breathe(img, self.t, foe=not mine, asleep=asleep)
                y -= img.get_height() - sh
        if white:
            img = silhouette(img, (255, 255, 255))
        if scale != 1.0:                             # materialise / absorb
            w, h = max(1, int(sw * scale)), max(1, int(sh * scale))
            img = pygame.transform.scale(img, (w, h))
            x += (sw - w) // 2                        # keep centred
            y += (sh - h)                             # keep feet planted
        elif squash:                                 # 6.1: feet planted
            img = pygame.transform.scale(img, (sw + S * squash,
                                               sh - S * squash))
            x -= S * squash // 2
            y += S * squash
        if alpha < 255:
            img = img.copy()
            img.fill((255, 255, 255, alpha), special_flags=pygame.BLEND_RGBA_MULT)
        # Level-up glow: blue radial rings that pulse in then out (player only).
        levelup = a and a.get("type") == "levelup" and a.get("key", P1) == side
        if levelup:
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
        self._draw_outline_pulse(surf, side, img, x, y)
        surf.blit(img, (x, y))
        if levelup:                                  # 1.12 arrows rise past
            self._draw_level_arrows(surf, side, x, y, sw, sh, a["t"])
        self._draw_shiny(surf, side)
        if side in self.bursts:
            self.bursts[side].draw(surf, self._battler_center(side))

    def _draw_outline_pulse(self, surf, side, img, x, y) -> None:
        """2.3: a boosting or healing user glows (two pulses over 30 f)."""
        a = self.anim
        if not (a and a.get("type") == "lunge" and a.get("side") == side):
            return
        fx = a.get("fx") or {}
        st = a["t"] - LUNGE_HIT
        if fx.get("kind") not in ("boost", "heal") or not 0 <= st < 30:
            return
        col = ((120, 240, 140) if fx["kind"] == "heal"
               else battle_fx.type_color(fx.get("type", "normal")))
        outline(surf, img, x, y, col, int(200 * abs(math.sin(math.pi * st / 15))))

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
        """1.6: a critical hit shakes the battlefield (not the HUD) ±2 px
        vertically for 10 f, with a one-frame 50 % white flash."""
        a = self.anim
        if not (a and a.get("type") == "lunge" and (a.get("fx") or {}).get("crit")):
            return
        since = a["t"] - LUNGE_HIT - battle_fx.fx_timing(a["fx"])[1]
        dy = anim.crit_shake(since)
        if dy:
            surf.scroll(0, dy * S)
        if anim.crit_flash(since):
            self._draw_crit_flash(surf)

    def _draw_info(self, surf, side, rect, *, numbers: bool = False) -> None:
        if not self.revealed[side]:
            return
        bp = self.display_mon[side]
        draw_panel(surf, rect, PANEL_DARK, BOX_BORDER, radius=4 * S)
        font = self.game.assets.font
        # Name, then the status tag and level on the right of the same row
        # (the row above the HP bar, so the tag never covers the bar).
        level, max_hp, _ = self._grown_to(bp.state)
        lv = f"Lv{level}"
        lw = font.size(lv)[0]
        lx = rect.right - lw - 5 * S
        lv_img = self._level_text(side, lv, font)    # pops on level-up
        surf.blit(lv_img, (lx + (lw - lv_img.get_width()) // 2,
                           rect.y + 3 * S + (font.get_height()
                                             - lv_img.get_height()) // 2))
        right = lx - 3 * S
        bw = status_badge_width(font, bp.state.status) if bp.state.status else 0
        if bw:
            right -= bw
            draw_status_badge(surf, font, bp.state.status, right,
                              rect.y + 2 * S)
            right -= 3 * S
        name = fit_text(font, self._identity(side, bp)[1],
                        right - rect.x - 6 * S)
        surf.blit(font.render(name, True, (250, 252, 255)),
                  (rect.x + 6 * S, rect.y + 3 * S))
        # HP bar
        frac = max(0.0, min(1.0, self.disp_hp[side] / max_hp))
        bar = pygame.Rect(rect.x + 6 * S, rect.y + 18 * S,
                          rect.width - 12 * S, 5 * S)
        ui.draw_bar(surf, bar, frac, self._hp_bar_color(side, frac))
        if numbers:
            hp_txt = f"{max(0, int(round(self.disp_hp[side])))}/{max_hp}"
            surf.blit(font.render(hp_txt, True, (228, 244, 255)),
                      (rect.x + 6 * S, rect.y + 25 * S))
            # EXP bar
            exp_frac = self.disp_exp_frac
            exp_bar = pygame.Rect(rect.x + 6 * S, rect.y + 34 * S,
                                  rect.width - 12 * S, 4 * S)
            ui.draw_bar(surf, exp_bar, exp_frac, (72, 136, 220))
