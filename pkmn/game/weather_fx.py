"""Weather particles (docs/ANIMATIONS.md 3.4 and 4.11), drawn in screen
space over the battle field or the overworld map and under the UI.

    w = Weather("rain", surf.get_size(), density=0.6)
    w.update(); w.draw(surf)          # once a frame
    w.gust()                          # 40 f burst when weather starts or hurts

Rain falls in diagonal 1x4 px streaks and splashes where it lands; hail
falls straight down and bounces once; sandstorm blows grains right to
left in three speed layers under a tan haze; harsh sun sweeps two or
three soft light shafts from the top left and brightens the scene 10 %.
Particles land anywhere in the `ground` band (top, bottom) in pixels:
the battle passes the floor below the horizon, the overworld (seen
from above) the whole screen.
"""
from __future__ import annotations

import math
import random

import pygame

from . import anim
from .config import SCALE as S

KINDS = ("rain", "sun", "sandstorm", "hail", "fog", "snow", "thunderstorm",
         "blizzard", "diamond-dust", "ash")
COUNT = {"fog": 7, "snow": 44, "rain": 40, "sandstorm": 48, "hail": 22, "sun": 3,
         "thunderstorm": 76, "blizzard": 110, "diamond-dust": 34, "ash": 40}
GUST_EXTRA = 0.6               # a gust adds up to 60 % more particles
RAIN = (196, 214, 236)
HAIL = (244, 250, 255)
ASH = ((168, 160, 158), (136, 128, 128), (196, 190, 186))
BOLT_EVERY = (180, 420)        # frames between two flashes of lightning
BOLT = (70, 40, 0, 0, 90, 70, 50, 34, 22, 12, 6)      # their brightness
SAND = ((214, 186, 130), (190, 158, 104), (236, 214, 170))


class Weather:
    def __init__(self, kind: str, size, *, density: float = 1.0,
                 ground=None, seed: int = 0):
        if kind not in KINDS:
            raise ValueError(f"unknown weather {kind!r}")
        self.kind = kind
        self.w, self.h = size
        self.ground = ground or (0, self.h)
        self.rng = random.Random(seed)
        self.base = max(1, round(COUNT[kind] * density))
        self.t = 0
        self.gust_t = None
        self.level = 1.0               # below 1 while it comes or goes
        self.bolt = self.rng.randint(*BOLT_EVERY)    # frames to the next
        self.splashes: list = []
        pool = math.ceil(self.base * (1 + GUST_EXTRA))
        self.parts = [self._spawn(anywhere=True, i=i) for i in range(pool)]

    # ── state ────────────────────────────────────────────────────────
    def gust(self) -> None:
        self.gust_t = 0

    def strength(self) -> float:
        return anim.gust(self.gust_t) if self.gust_t is not None else 0.0

    def active(self) -> int:
        """How many particles are drawn this frame."""
        return min(len(self.parts),
                   round(self.base * self.level
                         * (1 + GUST_EXTRA * self.strength())))

    def _spawn(self, anywhere=False, i=0) -> dict:
        r, w, h = self.rng, self.w, self.h
        g0, g1 = self.ground
        if self.kind == "sandstorm":
            layer = i % 3
            return {"x": r.uniform(0, w) if anywhere else w + r.uniform(0, w * 0.3),
                    "y": r.uniform(0, h), "layer": layer,
                    "len": r.choice((1, 2, 3)) + layer, "c": r.choice(SAND)}
        if self.kind == "sun":
            return {"a": 0.25 + 0.22 * i + r.uniform(-0.04, 0.04),
                    "wd": r.uniform(0.05, 0.09)}
        if self.kind == "fog":
            return {"x": r.uniform(-w * 0.4, w), "y": r.uniform(-h * 0.1, h),
                    "wd": r.uniform(0.5, 0.9) * w, "ht": r.uniform(0.1, 0.22) * h,
                    "v": r.uniform(0.15, 0.4)}
        land = r.uniform(g0, g1)
        y = r.uniform(-h * 0.2, land) if anywhere else r.uniform(-h * 0.2, 0)
        x = r.uniform(0, w + h * 0.25)
        return {"x": x, "y": y, "land": land, "vy": 0.0, "bounced": False}

    def update(self) -> None:
        self.t += 1
        if self.gust_t is not None:
            self.gust_t += 1
            if self.gust_t >= anim.GUST_DUR:
                self.gust_t = None
        speed = 1 + 0.5 * self.strength()
        self.bolt -= 1
        if self.bolt < -len(BOLT):
            self.bolt = self.rng.randint(*BOLT_EVERY)
        n = self.active()
        for i in range(n):
            p = self.parts[i]
            if self.kind in ("rain", "thunderstorm"):
                p["x"] -= 1.5 * S * speed
                p["y"] += 6 * S * speed
                if p["y"] >= p["land"]:
                    self.splashes.append([p["x"], p["land"], 0])
                    self.parts[i] = self._spawn()
            elif self.kind == "hail":
                if not p["bounced"]:
                    p["y"] += 3 * S * speed
                    if p["y"] >= p["land"]:
                        p["bounced"], p["vy"] = True, -1.5 * S
                else:
                    p["vy"] += 0.3 * S
                    p["y"] += p["vy"]
                    if p["vy"] > 0 and p["y"] >= p["land"]:
                        self.parts[i] = self._spawn()
            elif self.kind == "snow":
                p["y"] += S * (0.35 + 0.15 * (i % 3)) * speed
                p["x"] += math.sin((self.t + i * 23) / 24) * S * 0.25
                if p["y"] >= p["land"]:
                    self.parts[i] = self._spawn()
            elif self.kind == "blizzard":
                p["x"] -= (3, 5, 7)[i % 3] * S * speed
                p["y"] += (1, 1.5, 2)[i % 3] * S * speed
                if p["y"] >= p["land"] or p["x"] < 0:
                    self.parts[i] = self._spawn()
                    if self.rng.random() < 0.6:      # in from the side
                        self.parts[i].update(x=self.w, y=self.rng.uniform(
                            0, self.h * 0.9), land=self.h)
            elif self.kind in ("ash", "diamond-dust"):
                p["y"] += S * (0.2 + 0.1 * (i % 3)) * speed
                p["x"] -= S * 0.15 + math.sin((self.t + i * 31) / 40) * S * 0.2
                if p["y"] >= p["land"]:
                    self.parts[i] = self._spawn()
            elif self.kind == "fog":
                p["x"] += p["v"] * S
                if p["x"] > self.w:
                    p["x"] = -p["wd"]
            elif self.kind == "sandstorm":
                p["x"] -= (2, 4, 7)[p["layer"]] * S * speed
                p["y"] += math.sin((self.t + i * 7) / 9) * S * 0.3
                if p["x"] < -p["len"] * S * 2:
                    self.parts[i] = self._spawn(i=p["layer"])
        self.splashes = [s for s in self.splashes if s[2] < 6]
        for s in self.splashes:
            s[2] += 1

    # ── drawing ──────────────────────────────────────────────────────
    def draw(self, surf) -> None:
        getattr(self, "_draw_" + self.kind.replace("-", "_"))(surf)

    @staticmethod
    def _snap(v) -> int:
        v = int(v)
        return v - v % S

    def _draw_rain(self, surf) -> None:
        for p in self.parts[:self.active()]:
            x, y = self._snap(p["x"]), self._snap(p["y"])
            for k in range(4):                  # 1x4 px, slanting down-left
                surf.fill(RAIN, (x + (3 - k) // 2 * S, y + k * S, S, S))
        for x, y, t in self.splashes:            # small ticks where it lands
            x, y, d = self._snap(x), self._snap(y), (1 + t // 3) * S
            surf.fill(RAIN, (x - d, y - S, S, S))
            surf.fill(RAIN, (x + d, y - S, S, S))

    def _draw_thunderstorm(self, surf) -> None:
        self._draw_rain(surf)
        glow = BOLT[-self.bolt] if -len(BOLT) < self.bolt <= 0 else 0
        if glow:                                 # lightning, far off
            surf.fill((int(glow * self.level),) * 3,
                      special_flags=pygame.BLEND_RGB_ADD)

    def _draw_blizzard(self, surf) -> None:
        for i, p in enumerate(self.parts[:self.active()]):
            d = S if i % 3 == 0 else 2 * S
            surf.fill(HAIL, (self._snap(p["x"]), self._snap(p["y"]), d + S, d))

    def _draw_diamond_dust(self, surf) -> None:
        """Ice crystals that catch the light one after the other."""
        for i, p in enumerate(self.parts[:self.active()]):
            x, y = self._snap(p["x"]), self._snap(p["y"])
            glint = (self.t + i * 17) % 90
            surf.fill(HAIL if glint < 45 else (176, 206, 240), (x, y, S, S))
            if glint < 10:
                surf.fill((255, 255, 255), (x - S, y, 3 * S, S))
                surf.fill((255, 255, 255), (x, y - S, S, 3 * S))

    def _draw_ash(self, surf) -> None:
        for i, p in enumerate(self.parts[:self.active()]):
            d = 2 * S if i % 4 == 0 else S
            surf.fill(ASH[i % 3], (self._snap(p["x"]), self._snap(p["y"]),
                                   d, d))

    def _draw_hail(self, surf) -> None:
        for p in self.parts[:self.active()]:
            x, y = self._snap(p["x"]), self._snap(p["y"])
            surf.fill((150, 170, 196), (x + S, y + S, 2 * S, 2 * S))
            surf.fill(HAIL, (x, y, 2 * S, 2 * S))

    def _draw_snow(self, surf) -> None:
        for i, p in enumerate(self.parts[:self.active()]):
            d = S if i % 3 else 2 * S
            surf.fill(HAIL, (self._snap(p["x"]), self._snap(p["y"]), d, d))

    def _draw_fog(self, surf) -> None:
        """A white haze with slow banks drifting through it."""
        fog = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        fog.fill((222, 228, 236, int(112 * self.level)))
        for p in self.parts[:self.active()]:
            x, y = self._snap(p["x"]), self._snap(p["y"])
            wd, ht = int(p["wd"]), int(p["ht"])
            for k, a in ((0, 128), (1, 144), (2, 160)):     # soft edges
                pygame.draw.ellipse(fog, (232, 236, 242, int(a * self.level)),
                                    (x + k * wd // 8, y + k * ht // 8,
                                     wd - k * wd // 4, ht - k * ht // 4))
        surf.blit(fog, (0, 0))

    def _draw_sandstorm(self, surf) -> None:
        haze = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        haze.fill((206, 176, 120, int(64 * self.level)))           # 25 % tan haze
        surf.blit(haze, (0, 0))
        for p in self.parts[:self.active()]:
            x, y = self._snap(p["x"]), self._snap(p["y"])
            surf.fill(p["c"], (x, y, p["len"] * S * 2, S))

    def _draw_sun(self, surf) -> None:
        surf.fill((int(25 * self.level),) * 3, special_flags=pygame.BLEND_RGB_ADD)  # +10 %
        beams = pygame.Surface((self.w, self.h), pygame.SRCALPHA)
        sweep = 0.08 * math.sin(self.t / 90)
        reach = math.hypot(self.w, self.h) * 1.2
        alpha = int((34 + 22 * self.strength()) * self.level)
        shafts = round(self.base * (1 + GUST_EXTRA * self.strength()))
        for p in self.parts[:shafts]:
            a = p["a"] + sweep
            a0, a1 = a - p["wd"] / 2, a + p["wd"] / 2
            pts = [(-S * 8, -S * 8),
                   (math.cos(a0) * reach, math.sin(a0) * reach),
                   (math.cos(a1) * reach, math.sin(a1) * reach)]
            pygame.draw.polygon(beams, (255, 244, 200, alpha), pts)
        surf.blit(beams, (0, 0))
