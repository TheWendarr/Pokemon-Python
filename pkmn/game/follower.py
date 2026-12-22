"""Whoever walks behind the player: the partner who is along, else (with the
feature `follower`) the first creature of the party that can fight.

They step onto the tile the player leaves, in time with the player, and are
never in the way: walking into them swaps places. In the water, on a
bicycle, up a rock wall and on maps with `follower: false` they are out of
sight, and come out from behind the player at the next step after it.
"""
from __future__ import annotations

import os
import random

import pygame

from . import anim
from .config import DIRS, SCALE as S, TILE
from .dialog import DialogScene
from .people import Thing

FOLDER = "followers"            # <species>.png, <species>-shiny.png: walk sheets
HOP = int(TILE * 0.6)           # height of the jump down a ledge

MOODS = (                       # by friendship: at least this much
    (220, ("{mon} is snuggling up to you!", "{mon} can't stop smiling at you.",
           "{mon} would follow you anywhere.")),
    (150, ("{mon} looks very happy to be with you.",
           "{mon} is walking with a spring in its step.",
           "{mon} gives you a playful nudge.")),
    (70, ("{mon} is looking around curiously.", "{mon} is keeping up well.",
          "{mon} is sniffing at the ground.")),
    (0, ("{mon} is looking the other way.",
         "{mon} doesn't seem to trust you yet.")),
)
AILING = {"poison": "is shivering from the poison.",
          "toxic": "is shivering from the poison.",
          "burn": "is wincing at its burn.",
          "paralysis": "can hardly move its legs.",
          "sleep": "is sleepwalking!",
          "freeze": "is shaking with cold."}
WEATHER = {"rain": "{mon} is catching raindrops.",
           "snow": "{mon} is gazing up at the snow.",
           "sun": "{mon} is enjoying the warm sun."}


class Follower(Thing):
    solid = False

    def __init__(self, ow):         # no spawn: it belongs to no map
        self.ow = ow
        self.tile = (0, 0)          # in the current map's frame
        self.dest = None            # where this step takes it
        self.facing = "down"
        self.hidden = False
        self.path: list = []
        self.rng = random.Random(2)     # small talk: battles keep st.rng

    # ── who, and whether they show ───────────────────────────────────
    @property
    def partner(self) -> dict | None:
        return self.ow.game.state.partner or None

    @property
    def mon(self):
        if self.partner or not self.ow.game.feature("follower", False):
            return None
        return self.ow.game.state.first_able()

    def along(self) -> bool:
        ow = self.ow
        return not (ow.surfing or ow.crossing or ow.game.state.bike) \
            and ow.map.props.get("follower") is not False \
            and (self.partner or self.mon) is not None

    def seen(self) -> bool:
        """Drawn, and there to talk to: not while standing in one spot with
        the player."""
        return self.along() and (
            self.dest is not None or self.tile != self.ow.game.state.tile)

    # ── walking ──────────────────────────────────────────────────────
    def tuck(self) -> None:
        """Back to the player's side, out of sight until the next step."""
        self.tile, self.dest = self.ow.game.state.tile, None
        self.facing = self.ow.game.state.facing

    def step(self) -> None:
        """The player sets off: make for the tile they are leaving."""
        self.dest = self.ow.game.state.tile
        dx, dy = self.dest[0] - self.tile[0], self.dest[1] - self.tile[1]
        for d, (x, y) in DIRS.items():
            if (dx or dy) and (x, y) == ((dx > 0) - (dx < 0),
                                         0 if dx else (dy > 0) - (dy < 0)):
                self.facing = d

    def arrive(self) -> None:
        """The player has finished a step."""
        if not self.along():
            self.tuck()
        elif self.dest is not None:
            self.tile, self.dest = self.dest, None

    def make_way(self, tiles) -> None:
        """Someone is about to walk over these tiles."""
        if self.tile in tiles:
            self.tuck()

    def px(self) -> tuple:
        x, y = self.tile[0] * TILE, self.tile[1] * TILE
        ow = self.ow
        if self.dest is not None and ow.moving:
            k = min(1.0, ow.move_px / ow._move_dist)
            dx, dy = self.dest[0] - self.tile[0], self.dest[1] - self.tile[1]
            x, y = x + dx * TILE * k, y + dy * TILE * k
            if max(abs(dx), abs(dy)) > 1:               # down the ledge
                y -= int(4 * k * (1 - k) * HOP)
        return ow._snap(x), ow._snap(y)

    # ── looks ────────────────────────────────────────────────────────
    def image(self, ow) -> pygame.Surface | None:
        walks = self.dest is not None and self.dest != self.tile
        assets, mon = ow.game.assets, self.mon
        sheet = None
        if self.partner:
            sheet = assets.character(self.partner.get("sprite", ""))
        elif mon is not None:
            names = [f"{FOLDER}/{mon.species_id}"]
            if mon.shiny:
                names.insert(0, names[0] + "-shiny")
            name = next((n for n in names if os.path.isfile(
                assets.sheet_path(assets.root, n))), None)
            sheet = assets.character(name) if name else None
        if sheet:
            frames = sheet[0][self.facing]
            img = frames[ow._frame_idx(ow.walk_t, walks, len(frames))]
        elif mon is not None:
            img = self._from_battle_art(assets, mon, walks)
        else:
            return None
        if not walks and ow._is_grass(self.tile):
            w, h = img.get_size()
            img = img.subsurface((0, 0, w, h - anim.GRASS_HIDE * S))
            low = pygame.Surface((w, h), pygame.SRCALPHA)   # feet stay put
            low.blit(img, (0, 0))
            img = low
        return img

    def _from_battle_art(self, assets, mon, walks) -> pygame.Surface:
        """Without a walk sheet: the battle picture made small, hopping."""
        sp = mon.species
        img = assets.icon(mon.species_id, sp.name, TILE, dex=sp.dex)
        if self.facing == "right":
            img = pygame.transform.flip(img, True, False)
        t = self.ow.walk_t // (TILE // 4) if walks else self.ow.fx_t // 20
        if int(t) % 2:
            w, h = img.get_size()
            up = pygame.Surface((w, h + S), pygame.SRCALPHA)
            up.blit(img, (0, 0))
            img = up
        return img

    # ── talk ─────────────────────────────────────────────────────────
    def use(self, ow) -> bool:
        st = ow.game.state
        self.facing = {"up": "down", "down": "up", "left": "right",
                       "right": "left"}[st.facing]
        if self.partner:
            ow.game.audio.play_sfx("confirm")
            who = self.partner
            line = who.get("talk") or f"{who['name']}: I'm right behind you!"
        else:
            ow.game.audio.play_cry(self.mon.species.dex)
            line = self.mood()
        ow.game.push(DialogScene(ow.game, line.split("|")))
        return True

    def mood(self) -> str:
        mon = self.mon
        if mon.status in AILING:
            return f"{mon.name} {AILING[mon.status]}"
        if mon.current_hp * 4 <= mon.max_hp:
            return f"{mon.name} is worn out and about to fall over."
        lines = list(next(ls for least, ls in MOODS if mon.friendship >= least))
        weather = WEATHER.get(self.ow.battle_weather()
                              or self.ow.weather())
        if weather and mon.friendship >= 70:
            lines += [weather] * 2
        return self.rng.choice(lines).replace("{mon}", mon.name)
