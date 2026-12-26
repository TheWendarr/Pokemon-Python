"""Battle presentation extras from docs/ANIMATIONS.md that run beside the
step timeline: ability and item banners (3.3), weather particles and the
sky crossfade (3.4, 2.3), the low-HP warning (5.6), the wild appearance
(1.3), recall (1.9) and the level-up arrows and number pop (1.12).

The timing curves live in `anim`; this mixin keeps their state and draws
them. BattleScene calls `_init_effects` at the end of its constructor and
`_tick_effects` once a frame."""
from __future__ import annotations

import math

import pygame

from ..battle.state import P1, P2
from . import anim, battle_fx, ui
from .battle_doubles import side_of
from .battle_timing import (_BACKDROPS, _WEATHER_SKY, INTRO_CLOSE,
                            INTRO_FLASH, INTRO_HOLD, SKY_FADE)
from .config import LOGICAL_H, LOGICAL_W, SCALE as S
from .contract import battle_bg_base
from .dialog import PANEL_DARK, draw_panel, hp_color
from .weather_fx import KINDS, Weather

LOW_HP = 0.2                   # fraction at which the bar turns red
OPEN_AT = INTRO_FLASH + INTRO_CLOSE + INTRO_HOLD   # frame the wipe opens
SHINY_STARS, SHINY_STAGGER = 6, 3


def silhouette(img, color):
    """Every opaque pixel of `img` in one colour, keeping alpha (6.2)."""
    out = img.copy()
    out.fill((0, 0, 0, 255), special_flags=pygame.BLEND_RGBA_MULT)
    out.fill((*color[:3], 0), special_flags=pygame.BLEND_RGBA_ADD)
    return out


def outline(surf, img, x, y, color, alpha) -> None:
    """A 1 px glow around `img` drawn at (x, y), behind it."""
    if alpha <= 0:
        return
    sil = silhouette(img, color)
    sil.set_alpha(alpha)
    for dx, dy in ((-S, 0), (S, 0), (0, -S), (0, S)):
        surf.blit(sil, (x + dx, y + dy))


class EffectsMixin:
    def _init_effects(self) -> None:
        # wild foes stand on their platform as silhouettes from the start
        self.appear = ({k: OPEN_AT for k in self._keys() if side_of(k) == P2}
                       if self.wild else {})
        self.landed: dict = {}                    # key -> frame it came out
        self.banners: list = []
        self.sky_weather = self.eng.weather       # the weather on show
        self._sky_from = None                     # (old weather, frame t)
        self._weather = None                      # weather_fx.Weather
        self._low_hp_on = False

    # ── per frame ────────────────────────────────────────────────────
    def _tick_effects(self) -> None:
        for b in self.banners:
            b["t"] += 1
        self.banners = [b for b in self.banners if b["t"] < anim.BANNER_DUR]
        if self._sky_from and self.t - self._sky_from[1] >= SKY_FADE:
            self._sky_from = None
        w = self._weather_fx()
        if w:
            w.update()
        low = self._low_hp_keys()
        if low and not self.eng.over and anim.low_hp_beep(self.t):
            self.game.audio.play_sfx("low_hp")
        self._low_hp_on = bool(low)

    def _low_hp_keys(self) -> list:
        """Your battlers whose HP is in the red (5.6)."""
        out = []
        for k in self._keys():
            if side_of(k) != P1 or not self.revealed.get(k):
                continue
            bp = self.display_mon.get(k) or self._mon(k)
            hp = self.disp_hp.get(k, bp.current_hp)
            if 0 < hp <= bp.max_hp * LOW_HP and self.faint.get(k, 0) < 1:
                out.append(k)
        return out

    def _hp_bar_color(self, key, frac):
        """Red bars on your side pulse toward a lighter red (5.6)."""
        col = hp_color(frac)
        if side_of(key) == P1 and 0 < frac <= LOW_HP:
            k = anim.low_hp_pulse(self.t)
            col = tuple(int(c + (255 - c) * 0.45 * k) for c in col)
        return col

    # ── weather (3.4) and the sky (2.3) ──────────────────────────────
    def _set_sky(self, weather) -> None:
        if weather == self.sky_weather:
            return
        self._sky_from = (self.sky_weather, self.t)
        self.sky_weather = weather

    def _start_gust(self) -> None:
        w = self._weather_fx()
        if w:
            w.gust()

    def _weather_fx(self):
        kind = self.sky_weather
        if kind not in KINDS:
            self._weather = None
            return None
        if self._weather is None or self._weather.kind != kind:
            self._weather = Weather(kind, (LOGICAL_W, LOGICAL_H),
                                    ground=(64 * S, LOGICAL_H - 52 * S),
                                    seed=len(self.eng.log))
        return self._weather

    def _sky_colors(self, weather):
        sky, ground = _BACKDROPS.get(battle_bg_base(self.backdrop),
                                     _BACKDROPS["field"])
        ground = battle_fx.picture_ground(
            self.backdrop, getattr(self.game, "game_dir", None)) or ground
        return _WEATHER_SKY.get(weather, sky), ground

    def _draw_sky_fade(self, surf, biome, layout) -> None:
        """Lay the old sky over the new one, fading out over SKY_FADE."""
        if not self._sky_from:
            return
        old, t0 = self._sky_from
        k = (self.t - t0) / SKY_FADE
        if k >= 1:
            return
        sky, ground = self._sky_colors(old)
        prev = battle_fx.backdrop(
            biome, sky, ground, game_dir=getattr(self.game, "game_dir", None),
            platforms=layout).copy()
        prev.set_alpha(int(255 * (1 - anim.ease_out(k))))
        surf.blit(prev, (0, 0))

    def _draw_weather(self, surf) -> None:
        w = self._weather_fx()
        if w:
            w.draw(surf)

    # ── banners (3.3) ────────────────────────────────────────────────
    def _add_banner(self, step) -> None:
        name = step.get("ability") or step.get("item") or ""
        if not name:
            return
        self.banners.append({"key": step["side"], "t": 0,
                             "text": name.replace("-", " ").title(),
                             "berry": bool(step.get("item"))
                             and name.endswith("berry")})

    def _info_rect(self, key):
        if isinstance(key, tuple):
            x, y = self._DOUBLE_BOXES[key]
            return pygame.Rect(x * S, y * S,
                               (104 if side_of(key) == P2 else 96) * S, 24 * S)
        if key == P2:
            return pygame.Rect(6 * S, 6 * S, 110 * S, 30 * S)
        return pygame.Rect(LOGICAL_W - 122 * S, 98 * S, 116 * S, 41 * S)

    def _draw_banners(self, surf) -> None:
        """Banners slide out from under the info box's inner side."""
        font = self.game.assets.font
        for b in self.banners:
            k = anim.banner(b["t"])
            if k <= 0 or not self.revealed.get(b["key"]):
                continue
            box = self._info_rect(b["key"])
            label = font.render(b["text"], True, (255, 255, 255))
            w, h = label.get_width() + 12 * S, 14 * S
            y = box.bottom + 2 * S if side_of(b["key"]) == P2 else box.y - h - 2 * S
            if side_of(b["key"]) == P2:
                x = box.x - w + int((w + 2 * S) * k)
            else:
                x = box.right - int((w + 2 * S) * k)
            r = pygame.Rect(x, y, w, h)
            draw_panel(surf, r, PANEL_DARK, ui.ACCENT, radius=3 * S)
            surf.blit(label, (r.x + 6 * S, r.y + (h - label.get_height()) // 2))
            if b["berry"]:
                self._draw_berry_bite(surf, b)

    def _draw_berry_bite(self, surf, b) -> None:
        """The berry shrinks into the creature; two crumbs drop off."""
        t = b["t"] - anim.BANNER_IN
        if not 0 <= t < 24 or not self.revealed.get(b["key"]):
            return
        cx, cy = self._battler_center(b["key"])
        u = t / 16
        if u < 1:
            r = max(1, round(4 * (1 - u)))
            bx, by = cx, cy - int(18 * S * (1 - u))
            pygame.draw.circle(surf, (200, 60, 80), (bx, by), r * S)
            pygame.draw.circle(surf, (80, 160, 72), (bx, by - r * S), S)
        else:
            for dx in (-1, 1):
                battle_fx._dot(surf, (200, 60, 80), cx + dx * (4 + t - 16) * S,
                               cy + (t - 16) * S, 1)

    # ── wild appearance (1.3) ────────────────────────────────────────
    def _shiny_extra(self) -> int:
        return SHINY_STARS * SHINY_STAGGER + anim.SPARKLE_DUR

    def _appear_img(self, key, img):
        """(image, lift px, squash px) for a wild foe still appearing."""
        at = self.t - self.appear[key]
        k = anim.wild_reveal(at)
        if k < 1:
            dark = img.copy()
            d = int(255 * anim.SILHOUETTE_DIM)
            dark.fill((d, d, d, 255), special_flags=pygame.BLEND_RGBA_MULT)
            rows = int(img.get_height() * k) // S * S
            if rows:
                dark.blit(img, (0, 0), (0, 0, img.get_width(), rows))
            img = dark
        lift, squash = anim.hop(at - anim.WILD_SLIDE - anim.WILD_REVEAL)
        return img, lift, squash

    def _draw_shiny(self, surf, key) -> None:
        if key not in self.appear:
            return
        bp = self.display_mon.get(key) or self._mon(key)
        if not getattr(bp.state, "shiny", False):
            return
        at = self.t - self.appear[key] - anim.WILD_DUR
        cx, cy = self._battler_center(key)
        for i in range(SHINY_STARS):
            arm = anim.sparkle(at - i * SHINY_STAGGER)
            if arm:
                a = 2 * math.pi * i / SHINY_STARS
                battle_fx._star(surf, (255, 250, 200),
                                cx + math.cos(a) * 26 * S,
                                cy + math.sin(a) * 20 * S, arm)

    # ── recall (1.9) ─────────────────────────────────────────────────
    def _draw_recall_beam(self, surf, a) -> None:
        beam, _scale = anim.recall(a["t"])
        if beam <= 0:
            return
        ox, oy = self._throw_origin(a["side"])     # the trainer's ball
        tx, ty = self._battler_center(a["side"])
        ex, ey = ox + (tx - ox) * beam, oy + (ty - oy) * beam
        pygame.draw.line(surf, (200, 40, 48), (ox, oy), (ex, ey), 3 * S)
        pygame.draw.line(surf, (255, 150, 150), (ox, oy), (ex, ey), S)

    # ── level up (1.12) ──────────────────────────────────────────────
    def _draw_level_arrows(self, surf, key, x, y, w, h, t) -> None:
        for i, u in anim.level_arrows(t):
            ax = x + w * (0.12 + 0.76 * ((i * 3) % 8) / 7)
            ay = y + h - (h + 12 * S) * u
            battle_fx.draw_sheet(surf, "stat_up", i * 2, (ax, ay), loop=True)

    def _level_text(self, key, text, font):
        """The level label, popped to 150 % during a level-up (1.12)."""
        img = font.render(text, True, (220, 236, 255))
        a = self.anim
        if a and a.get("type") == "levelup" and a.get("key", P1) == key:
            k = anim.level_pop(a["t"])
            if k != 1.0:
                w, h = img.get_size()
                img = pygame.transform.scale(img, (int(w * k), int(h * k)))
        return img

    def _draw_crit_flash(self, surf) -> None:
        wash = pygame.Surface((LOGICAL_W, LOGICAL_H - 52 * S), pygame.SRCALPHA)
        wash.fill((255, 255, 255, 128))
        surf.blit(wash, (0, 0))
