"""The Town Map: the region on one screen, with the player's place marked.
With `fly`, A travels to a place that has been visited."""
from __future__ import annotations

import pygame

from .. import regionmap
from ..config import A, B, DOWN, LEFT, LOGICAL_H, LOGICAL_W, RIGHT, SCALE as S, UP
from ..dialog import (BOX_BORDER, draw_box, draw_panel, fit_text,
                      PANEL_DARK, TEXT)
from ..keybinds import SELECT
from ..scene import Scene
from ..ui import draw_backdrop

WAYS = {UP: (0, -1), DOWN: (0, 1), LEFT: (-1, 0), RIGHT: (1, 0)}
GOLD, WHITE, SKY = (255, 216, 72), (255, 255, 255), (120, 208, 255)
INK, GREY = (24, 28, 40), (128, 136, 152)
BLUE, GREEN = (56, 128, 248), (64, 216, 72)
TOWN_R, PLACE_R, EDGE = 5 * S // 2, 2 * S, 3 * S // 4    # the markers' sizes


def fly_to(game, map_id: str, tile) -> None:
    """Close every menu and set off."""
    game.pending_warp = (map_id, tile, "down")
    while len(game.scenes) > 1:
        game.pop()


def travel_words(game) -> dict:
    """What the destination screens say: Fly, or the game's Fast Travel."""
    if game.feature("fast_travel", False):
        return {"title": "FAST TRAVEL", "go": "A: travel there   B: cancel",
                "no": "You can't travel there.",
                "unseen": "You haven't discovered this place yet."}
    no = "You can't fly there."
    return {"title": "FLY TO WHERE?", "go": "A: fly there   B: cancel",
            "no": no, "unseen": no}


class TownMapScene(Scene):
    translucent = False

    def __init__(self, game, fly: bool = False, regions=None):
        super().__init__(game)
        self.fly = fly
        self.words = travel_words(game)
        self.t = 0
        self.world = game.overworld().world
        self.regions = regions if regions is not None else regionmap.for_game(
            game, self.world, game.state.map_id)
        self.page = 0
        self._open()

    @classmethod
    def can_show(cls, game) -> list:
        """The regions to show, or [] when the game has none."""
        ow = game.overworld()
        return regionmap.for_game(game, ow.world, game.state.map_id) if ow else []

    def _open(self) -> None:
        self.note = ""
        self.here = None
        self.region = r = self.regions[self.page] if self.regions else None
        if r is None:
            self.spot = None
            return
        at = regionmap.through_doors(self.world, self.game.state.map_id, r.areas)
        if at and (at == self.game.state.map_id or self.page == 0):
            x, y, w, h = r.areas[at]
            self.here = (x + w / 2, y + h / 2)
            tm = self.world.get(at)
            if at == self.game.state.map_id and not r.picture:
                self.here = (x + w * (self.game.state.tile[0] + .5) / tm.width,
                             y + h * (self.game.state.tile[1] + .5) / tm.height)
        wild = getattr(self.game.overworld(), "wild", None)
        self.roaming = [r.areas[s["map"]] for _, s in
                        (wild.roamers() if wild else [])
                        if s.get("seen") and s["map"] in r.areas]
        self.spot = r.spot_of(at) if at else None
        if self.spot is None and r.spots:
            cx, cy = self.here or (r.size[0] / 2, r.size[1] / 2)
            self.spot = min(r.spots, key=lambda s: (s.centre[0] - cx) ** 2
                            + (s.centre[1] - cy) ** 2)
        # fit the region into the panel, on the art-pixel grid
        self.panel = pygame.Rect(6 * S, 28 * S, LOGICAL_W - 12 * S,
                                 LOGICAL_H - 62 * S)
        img = regionmap.picture(r, self.world, self.game.state.visited_maps)
        room_w, room_h = self.panel.w - 8 * S, self.panel.h - 8 * S
        k = min(room_w / img.get_width(), room_h / img.get_height())
        if k >= S:
            k = int(k // S) * S
        size = (max(1, round(img.get_width() * k)),
                max(1, round(img.get_height() * k)))
        self.img = (pygame.transform.scale if k >= 1
                    else pygame.transform.smoothscale)(img, size)
        self.at = self.img.get_rect(center=self.panel.center)
        self.unit = size[0] / r.size[0], size[1] / r.size[1]

    def _can_land(self, spot) -> bool:
        return bool(spot and spot.fly
                    and spot.fly in self.game.state.visited_maps)

    # ── input ────────────────────────────────────────────────────────
    def update(self) -> None:
        self.t += 1

    def _seek(self, d: str) -> None:
        """Move the cursor to the nearest place that way."""
        dx, dy = WAYS[d]
        x, y = self.spot.centre
        best, score = None, None
        for s in self.region.spots:
            ax, ay = s.centre[0] - x, s.centre[1] - y
            ahead, aside = ax * dx + ay * dy, abs(ax * dy) + abs(ay * dx)
            if s is self.spot or ahead <= 0:
                continue
            v = ahead + 2 * aside
            if score is None or v < score:
                best, score = s, v
        if best is not None:
            self.spot, self.note = best, ""
            self.game.audio.play_sfx("menu_move")

    def handle(self, inp) -> None:
        if B in inp.pressed or (A in inp.pressed and not self.fly):
            self.game.audio.play_sfx("menu_back")
            self.game.pop()
            return
        if SELECT in inp.pressed and len(self.regions) > 1:
            self.page = (self.page + 1) % len(self.regions)
            self._open()
            return
        if self.spot is None:
            return
        for d in WAYS:
            if d in inp.pressed:
                self._seek(d)
                return
        if A in inp.pressed:
            if self._can_land(self.spot):
                self.game.audio.play_sfx("confirm")
                fly_to(self.game, self.spot.fly,
                       self.world.get(self.spot.fly).spawn)
            else:
                self.game.audio.play_sfx("bump")
                self.note = self.words["unseen" if self.spot.fly else "no"]

    # ── drawing ──────────────────────────────────────────────────────
    def _px(self, x: float, y: float) -> tuple:
        return (int(self.at.x + x * self.unit[0]) // S * S,
                int(self.at.y + y * self.unit[1]) // S * S)

    def _mark(self, surf, spot) -> None:
        """A place on the map: a marker for its kind, grey until the player
        has been there, or a plain dot when it has none."""
        x, y = self._px(*spot.centre)
        if not spot.kind:
            c = (SKY if self._can_land(spot) else GREY) if self.fly else WHITE
            surf.fill(INK, (x - 3 * S, y - 3 * S, 6 * S, 6 * S))
            surf.fill(c, (x - 2 * S, y - 2 * S, 4 * S, 4 * S))
            return
        town = spot.kind == "town"
        seen = spot.discovered(self.game.state.visited_maps)
        c = (BLUE if town else GREEN) if seen else GREY
        r = TOWN_R if town else PLACE_R               # towns stand out
        if self.region.shapes.get(spot.kind) == "circle":
            pygame.draw.circle(surf, INK, (x, y), r)
            pygame.draw.circle(surf, c, (x, y), r - EDGE)
        else:
            surf.fill(INK, (x - r, y - r, 2 * r, 2 * r))
            r -= EDGE
            surf.fill(c, (x - r, y - r, 2 * r, 2 * r))

    def draw(self, surf) -> None:
        font, big = self.game.assets.font, self.game.assets.font_big
        draw_backdrop(surf, self.t)
        r = self.region
        title = self.words["title"] if self.fly else (r and r.name or "TOWN MAP").upper()
        surf.blit(big.render(title, True, WHITE), (10 * S, 7 * S))
        foot = pygame.Rect(6 * S, LOGICAL_H - 32 * S, LOGICAL_W - 12 * S, 28 * S)
        draw_box(surf, foot)
        if r is None:
            surf.blit(font.render("There is no map of this place.", True, TEXT),
                      (foot.x + 8 * S, foot.y + 8 * S))
            return
        draw_panel(surf, self.panel, PANEL_DARK, BOX_BORDER)
        surf.blit(self.img, self.at)
        for s in sorted(r.spots, key=lambda s: (s is self.spot,
                                                s.kind == "town")):
            self._mark(surf, s)                 # the chosen one on top
        for area in self.roaming:                 # seen on the run
            x, y = self._px(area[0] + area[2] / 2, area[1] + area[3] / 2)
            o = (self.t // 10 % 3) * S
            pygame.draw.circle(surf, (184, 112, 240), (x, y), 4 * S + o, S)
        if self.here and self.t // 20 % 2 == 0:        # you are here
            x, y = self._px(*self.here)
            pygame.draw.circle(surf, INK, (x, y), 3 * S)
            pygame.draw.circle(surf, (232, 72, 72), (x, y), 3 * S - EDGE)
        if self.spot is None:
            return
        x, y = self._px(*self.spot.centre)
        o = 5 * S + (self.t // 15 % 2) * S            # corner brackets
        for sx in (-1, 1):
            for sy in (-1, 1):
                cx, cy = x + sx * o, y + sy * o
                surf.fill(GOLD, (min(cx, cx - sx * 3 * S), cy, 3 * S, S))
                surf.fill(GOLD, (cx, min(cy, cy - sy * 3 * S), S, 3 * S))
        seen = self.spot.discovered(self.game.state.visited_maps)
        surf.blit(font.render(self.spot.name, True, TEXT),
                  (foot.x + 8 * S, foot.y + 3 * S))
        line = self.note or (self.spot.about if seen else "") or (
            self.words["go"] if self.fly and self._can_land(self.spot)
            else "B: back" if seen else "You haven't been here yet.")
        surf.blit(font.render(fit_text(font, line, foot.w - 16 * S), True,
                              BOX_BORDER), (foot.x + 8 * S, foot.y + 15 * S))
