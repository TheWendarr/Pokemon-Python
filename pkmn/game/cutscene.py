"""Cutscene shots: the `cutscene` script command.

A shot is a full-screen layered picture, built exactly like the animated
title scene (pkmn/game/title.py, TitleArt), that plays for a while and
can talk over itself:

    {"cutscene": {
        "size": [256, 192],            # canvas, scaled up (default 256x192)
        "layers": [...],               # title-scene layers; timing keys
                                       #   from / until / move / fade_out
        "frames": 180,                 # how long it plays before `say`
        "say": ["line", "line"],       # optional; shown over the moving shot
        "fade_in": 12, "fade_out": 12, # from / to black, frames
        "shake": {"at": 60, "frames": 20, "amp": 3},   # optional
        "bars": true,                  # letterbox bars (cinematic)
        "hold": false,                 # stay on screen after it ends
        "lift": 0,                     # px the picture slides up while a
                                       #   text box covers its bottom
        "skip": true}}                 # START jumps to the end of the play

The script waits until the shot has faded out, so a run of `cutscene`
steps plays as one film; any other command (a `choice`, a `battle`) can
sit between shots. A shot with `hold` doesn't fade out: it stays behind
the field (still moving) so the `say` and `choice` steps after it play
over the picture, until the next shot, a warp or a battle's end. Layers whose image is missing are skipped, and a shot
with no drawable layers still plays its lines over black.
"""
from __future__ import annotations

import math

import pygame

from .config import LOGICAL_H, LOGICAL_W, SCALE as S, START
from .dialog import DialogScene
from .scene import Scene
from .title import TitleArt

BAR_H = 18          # letterbox bar height in scene pixels (of 192)


class CutsceneScene(Scene):
    def __init__(self, game, spec: dict, field=None):
        super().__init__(game)
        self.field = field          # the overworld, for `hold`
        spec = dict(spec or {})
        spec.setdefault("size", [LOGICAL_W // S, LOGICAL_H // S])
        self.art = TitleArt.load(game.game_dir, spec)
        self.frames = max(0, int(spec.get("frames", 120)))
        lines = spec.get("say") or []
        self.lines = lines.split("|") if isinstance(lines, str) else list(lines)
        self.fade_in = max(0, int(spec.get("fade_in", 12)))
        self.fade_out = max(0, int(spec.get("fade_out", 12)))
        self.shake = spec.get("shake") or None
        self.bars = bool(spec.get("bars", False))
        self.skip = bool(spec.get("skip", True))
        self.hold = bool(spec.get("hold", False)) and field is not None
        if self.hold:
            self.fade_out = 0
        self.t = 0                  # frames since the shot began
        self.out_t = 0              # frames into the fade-out
        self.phase = "play"         # play | talk | out
        self._ticked = False
        self.lift = max(0, int(spec.get("lift", 0)))
        self._lift_u = 0.0          # 0 down .. 1 fully lifted

    # ── timeline ─────────────────────────────────────────────────────
    def _advance(self):
        self.t += 1
        if self.art:
            self.art.update()

    def handle(self, inp) -> None:
        if self.phase == "play" and self.skip and START in inp.pressed:
            while self.t < self.frames:
                self._advance()

    def update(self) -> None:
        self._ticked = True
        self._advance()
        if self.phase == "play" and self.t >= self.frames:
            if self.lines:
                self.phase = "talk"
                self.game.push(DialogScene(self.game, self.lines))
            else:
                self.phase = "out"
        elif self.phase == "out":
            self.out_t += 1
            if self.out_t >= self.fade_out:
                self._end()

    def on_resume(self) -> None:           # the lines were read
        if self.phase == "talk":
            self.phase = "out"
            if self.fade_out == 0:
                self._end()

    def _end(self) -> None:
        if self.hold:
            self.field.backdrop = self     # keeps drawing under what's next
            self.phase = "held"
        self.game.pop()                    # resumes the script below

    # ── drawing ──────────────────────────────────────────────────────
    def _ease_lift(self):
        """Slide up while something (a text box, a choice) is over us."""
        covered = bool(self.game.scenes) and self.game.top is not self
        goal = 1.0 if covered else 0.0
        step = 1 / 14
        if self._lift_u < goal:
            self._lift_u = min(goal, self._lift_u + step)
        elif self._lift_u > goal:
            self._lift_u = max(goal, self._lift_u - step)
        u = self._lift_u
        return -round(self.lift * (u * u * (3 - 2 * u)))

    def _offset(self):
        lift = self._ease_lift() if self.lift else 0
        sh = self.shake
        if not sh:
            return (0, lift)
        k = self.t - int(sh.get("at", 0))
        n = int(sh.get("frames", 20))
        if not 0 <= k < n:
            return (0, lift)
        amp = float(sh.get("amp", 3)) * (1 - k / n)
        return (round(amp * math.sin(k * 2.7)),
                lift + round(amp * 0.6 * math.cos(k * 3.9)))

    def draw(self, surf) -> None:
        # a dialog on top stops update(); keep the picture moving anyway
        if not self._ticked:
            self._advance()
        self._ticked = False
        surf.fill((0, 0, 0))
        offset = self._offset()            # also eases the lift
        if self.art:
            self.art.draw(surf, offset)
        if self.bars:
            bh = BAR_H * S
            surf.fill((0, 0, 0), (0, 0, LOGICAL_W, bh))
            surf.fill((0, 0, 0), (0, LOGICAL_H - bh, LOGICAL_W, bh))
        a = 0.0
        if self.fade_in and self.t < self.fade_in:
            a = 1 - self.t / self.fade_in
        if self.phase == "out" and self.fade_out:
            a = max(a, self.out_t / self.fade_out)
        if a > 0:
            veil = pygame.Surface((LOGICAL_W, LOGICAL_H))
            veil.fill((0, 0, 0))
            veil.set_alpha(int(255 * min(1.0, a)))
            surf.blit(veil, (0, 0))
