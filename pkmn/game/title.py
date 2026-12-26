"""Title screen: logo / "Press Start" / New Game or Continue menu.

game.json "title" keys: text, music, art (one still image), and an
optional animated `scene`, drawn at its own pixel size and scaled up to
the screen:

    "scene": {"size": [256, 192], "layers": [
        {"image": "title/sky.png"},
        {"image": "title/clouds.png", "scroll": [0.15, 0]},   # px/frame, wraps
        {"image": "title/beam.png", "frames": 16, "fps": 8, "blend": "add"},
        {"image": "title/sea.png", "frames": 4, "fps": 4, "y": 120},
        {"rain": {"count": 80, "speed": 3.5, "slant": 1.0,
                  "color": [150, 170, 210]}},
        {"flash": {"every": 420, "frames": 8, "color": [210, 220, 255],
                   "alpha": 110}},
        {"image": "title/logo.png", "x": 64, "y": 12, "fade_in": 45,
         "bob": [1, 150]}],                   # amplitude px, period frames
     "hide_text": true}

An image layer with `frames` is a horizontal strip of equal frames.

Timing keys (used by cutscene shots, pkmn/game/cutscene.py, and fine on
a title too): `from` / `until` show a layer only in that frame window
(`fade_in` then counts from `from`, `fade_out` fades it before `until`);
`move` [vx, vy] slides it that many pixels per frame without wrapping;
a `flash` with `at` fires once at that frame instead of `every`.
"""
from __future__ import annotations

import math
import os
import random

import pygame

from .config import A, B, DOWN, LOGICAL_H, LOGICAL_W, SCALE as S, START, UP
from .ui import draw_cursor
from .dialog import BOX_BORDER, BOX_BG, TEXT, draw_box
from .scene import Scene
from .state import GameState


class TitleScene(Scene):
    counts_playtime = False

    def __init__(self, game):
        super().__init__(game)
        ti = game.manifest.get("title") or {}
        self._title_text = ti.get("text") or game.manifest.get("name", "pkmn")
        music = ti.get("music", "title")
        game.audio.play_music(music)
        self._art = self._load_art(game, ti.get("art"))
        self._scene = TitleArt.load(game.game_dir, ti.get("scene"))
        self._hide_text = bool(ti.get("hide_text")) and self._scene is not None
        self._phase = "start"   # "start" | "menu"
        self._cursor = 0
        self._blink = 0
        self._has_save = getattr(game, "has_save", bool(
            game.save_path and os.path.exists(game.save_path)))
        self._options = ["NEW GAME", "CONTINUE"] if self._has_save else ["NEW GAME"]

    @staticmethod
    def _load_art(game, filename) -> "pygame.Surface | None":
        if not filename:
            return None
        path = os.path.join(game.game_dir, filename)
        if not os.path.exists(path):
            return None
        try:
            img = pygame.image.load(path).convert_alpha()
            max_w, max_h = LOGICAL_W * 2 // 3, LOGICAL_H // 3
            scale = min(max_w / img.get_width(), max_h / img.get_height(), 1.0)
            if scale < 1.0:
                img = pygame.transform.scale(
                    img,
                    (int(img.get_width() * scale), int(img.get_height() * scale)))
            return img
        except Exception:
            return None

    def handle(self, inp) -> None:
        if self._phase == "start":
            if START in inp.pressed or A in inp.pressed:
                self.game.audio.play_sfx("confirm")
                self._phase = "menu"
            return
        # menu phase
        if UP in inp.pressed:
            self._cursor = max(0, self._cursor - 1)
            self.game.audio.play_sfx("menu_move")
        if DOWN in inp.pressed:
            self._cursor = min(len(self._options) - 1, self._cursor + 1)
            self.game.audio.play_sfx("menu_move")
        if B in inp.pressed:
            self._phase = "start"
            self.game.audio.play_sfx("menu_back")
            return
        if A in inp.pressed or START in inp.pressed:
            self._select()

    def _select(self) -> None:
        choice = self._options[self._cursor]
        self.game.audio.play_sfx("confirm")
        if self.game.saves_dir:            # slots: pick one first
            from .menus.slots import SlotsScene
            if choice == "CONTINUE":
                self.game.push(SlotsScene(self.game, "load", self._continue))
            else:
                self.game.push(SlotsScene(self.game, "new", self._new_game))
            return
        if choice == "CONTINUE":
            self._launch(saved=True)
        else:  # NEW GAME
            self.game.state = GameState.new_game(
                self.game.data,
                manifest=self.game.manifest,
                seed=self.game._seed)
            self._launch()

    def _continue(self, n: int) -> None:
        self.game.load_slot(n)
        self._launch(saved=True)

    def _new_game(self, n: int) -> None:
        self.game.new_game_in(n)
        self._launch()

    def _launch(self, saved: bool = False) -> None:
        from .overworld import OverworldScene
        ow = OverworldScene(self.game)
        if saved:
            ow.welcome_back(self.game.manifest.get("on_continue"))
        # Replace TitleScene in-place so the stack is never empty
        # (an empty stack during pop() sets running=False and exits the loop).
        idx = self.game.scenes.index(self)
        self.game.scenes[idx] = ow

    def update(self) -> None:
        self._blink = (self._blink + 1) % 60
        if self._scene:
            self._scene.update()

    def draw(self, surf) -> None:
        surf.fill((8, 12, 24))
        font = self.game.assets.font
        big = self.game.assets.font_big
        if self._scene:
            self._scene.draw(surf)

        # title text
        title_surf = big.render(self._title_text, True, (240, 240, 220))
        tw = title_surf.get_width()
        ty = LOGICAL_H // 4
        if not self._hide_text:
            surf.blit(title_surf, (LOGICAL_W // 2 - tw // 2, ty))

        # optional art
        art_y = ty + title_surf.get_height() + 16 * S
        if self._art:
            ax = LOGICAL_W // 2 - self._art.get_width() // 2
            surf.blit(self._art, (ax, art_y))
            art_y += self._art.get_height() + 8 * S

        if self._phase == "start":
            if self._blink < 40:
                ps = font.render("Press START", True, (220, 220, 200))
                x, y = LOGICAL_W // 2 - ps.get_width() // 2, LOGICAL_H * 5 // 8
                if self._scene:              # keep it legible over the art
                    y = LOGICAL_H * 13 // 16
                    sh = font.render("Press START", True, (10, 12, 24))
                    surf.blit(sh, (x + S, y + S))
                surf.blit(ps, (x, y))
        else:
            # draw menu box
            box_w, box_h = 120 * S, (len(self._options) * 16 + 12) * S
            bx = LOGICAL_W // 2 - box_w // 2
            by = LOGICAL_H * 5 // 8
            rect = pygame.Rect(bx, by, box_w, box_h)
            draw_box(surf, rect)
            for i, label in enumerate(self._options):
                iy = by + 6 * S + i * 16 * S
                if i == self._cursor:
                    draw_cursor(surf, bx + 11 * S, iy + font.get_height() // 2,
                                TEXT, self._blink)
                surf.blit(font.render(label, True, TEXT),
                          (bx + 16 * S, iy))
        note = getattr(self.game, "save_note", "")
        if note and self._phase == "menu":     # e.g. another game's save
            nt = font.render(note, True, (240, 200, 120))
            nx = LOGICAL_W // 2 - nt.get_width() // 2
            ny = LOGICAL_H - nt.get_height() - 6 * S
            sh = font.render(note, True, (10, 12, 24))
            surf.blit(sh, (nx + S, ny + S))
            surf.blit(nt, (nx, ny))


class TitleArt:
    """The animated title scene (see the module docstring)."""

    def __init__(self, size, layers):
        self.w, self.h = size
        self.layers = layers
        self.t = 0
        self.canvas = pygame.Surface((self.w, self.h))
        rnd = random.Random(7)
        for ly in layers:
            if "rain" in ly:
                r = ly["rain"]
                ly["_drops"] = [[rnd.uniform(0, self.w), rnd.uniform(0, self.h),
                                 rnd.uniform(0.7, 1.3), rnd.choice((2, 3, 3, 4))]
                                for _ in range(int(r.get("count", 60)))]

    @classmethod
    def load(cls, game_dir, spec):
        if not spec or not isinstance(spec, dict):
            return None
        size = tuple(spec.get("size", (LOGICAL_W // S, LOGICAL_H // S)))
        layers = []
        try:
            for raw in spec.get("layers", []):
                ly = dict(raw)
                if "image" in ly:
                    path = os.path.join(game_dir, ly["image"])
                    if not os.path.exists(path):
                        continue
                    img = pygame.image.load(path).convert_alpha()
                    n = max(1, int(ly.get("frames", 1)))
                    fw = img.get_width() // n
                    ly["_frames"] = [img.subsurface((i * fw, 0, fw, img.get_height()))
                                     for i in range(n)]
                layers.append(ly)
        except Exception:
            return None
        return cls(size, layers) if layers else None

    def update(self):
        self.t += 1
        for ly in self.layers:
            if "_drops" in ly:
                r = ly["rain"]
                sp, sl = float(r.get("speed", 3)), float(r.get("slant", 1))
                for d in ly["_drops"]:
                    d[0] += sl * d[2]
                    d[1] += sp * d[2]
                    if d[1] > self.h:
                        d[1] -= self.h + 6
                        d[0] = (d[0] * 7.31 + 13) % self.w
                    if d[0] > self.w:
                        d[0] -= self.w

    @staticmethod
    def _window(ly, t):
        """(shown, frames since the layer's `from`) for timed layers."""
        start = int(ly.get("from", 0))
        until = ly.get("until")
        if t < start or (until is not None and t >= int(until)):
            return False, 0
        return True, t - start

    def draw(self, surf, offset=(0, 0)):
        c, t = self.canvas, self.t
        c.fill((0, 0, 0))
        for ly in self.layers:
            shown, lt = self._window(ly, t)
            if not shown:
                continue
            if "_frames" in ly:
                fr = ly["_frames"]
                img = fr[int(lt * ly.get("fps", 0) / 60) % len(fr)] if len(fr) > 1 else fr[0]
                x, y = float(ly.get("x", 0)), float(ly.get("y", 0))
                if "move" in ly:
                    mx, my = ly["move"]
                    x += mx * lt
                    y += my * lt
                if "bob" in ly:
                    amp, per = ly["bob"]
                    y += round(amp * math.sin(2 * math.pi * t / max(1, per)))
                alpha = 1.0
                fade = ly.get("fade_in")
                if fade:
                    alpha = min(alpha, lt / fade)
                fout, until = ly.get("fade_out"), ly.get("until")
                if fout and until is not None:
                    alpha = min(alpha, (int(until) - t) / fout)
                if alpha < 1.0:
                    img = img.copy()
                    img.set_alpha(int(255 * max(0.0, alpha)))
                flags = pygame.BLEND_RGB_ADD if ly.get("blend") == "add" else 0
                sx, sy = ly.get("scroll", (0, 0))
                if sx or sy:
                    iw, ih = img.get_size()
                    ox = int(x + sx * t) % iw
                    oy = int(y + sy * t) % ih if sy else int(y)
                    for dx in (ox - iw, ox):
                        c.blit(img, (dx, oy), special_flags=flags)
                        if sy:
                            c.blit(img, (dx, oy - ih), special_flags=flags)
                else:
                    c.blit(img, (int(x), int(y)), special_flags=flags)
            elif "_drops" in ly:
                r = ly["rain"]
                col = tuple(r.get("color", (150, 170, 210)))
                sl = float(r.get("slant", 1)) / max(0.1, float(r.get("speed", 3)))
                for x, y, k, ln in ly["_drops"]:
                    pygame.draw.line(c, col, (int(x), int(y)),
                                     (int(x - sl * ln), int(y - ln)))
            elif "flash" in ly:
                f = ly["flash"]
                every, n = int(f.get("every", 400)), int(f.get("frames", 8))
                k = (t - int(f["at"])) if "at" in f else t % every
                if 0 <= k < n:
                    a = int(f.get("alpha", 100) * (1 - k / n) *
                            (0.6 if k in (1, 2) else 1.0))
                    o = pygame.Surface((self.w, self.h))
                    o.fill(tuple(f.get("color", (220, 225, 255))))
                    o.set_alpha(a)
                    c.blit(o, (0, 0))
        sw, sh = surf.get_size()
        k = min(sw // self.w, sh // self.h) or 1
        big = pygame.transform.scale(c, (self.w * k, self.h * k))
        surf.blit(big, ((sw - self.w * k) // 2 + offset[0] * k,
                        (sh - self.h * k) // 2 + offset[1] * k))
