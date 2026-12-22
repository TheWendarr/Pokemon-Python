"""Moving platforms: lifts, ferries over a pit, a gym's sliding floors.

A map object `platform`, as big as it is drawn in Tiled (one tile if it is
a point), stands where it starts. `route` says how it goes from stop to
stop:

    "right:6"                there and back
    "right:6 down:3"         round a corner to its other stop
    "up:4 | right:5"         three stops, then back through them
    "right:4|down:4|left:4|up:4"    a route that ends where it began: round
                             and round

`when` says when: "step" (the default) as soon as the player steps on, and
walking into the empty place at a stop calls it over; "loop" all the time,
resting `wait` frames at each stop; "script" only by the script command
`move_platform`. Those stay where they were left, also in a save; the others
are back at their start when the map loads, or under the player's feet.

At rest its tiles are plain floor (`TileMap.decks`), whatever lies below:
paint `blocked` tiles or water there. On the way they are not.
"""
from __future__ import annotations

from dataclasses import dataclass

import pygame

from .config import DIRS, SCALE as S, TILE, WALK_SPEED

WAIT = 60                       # frames a "loop" platform rests at a stop
OPPOSITE = {"up": "down", "down": "up", "left": "right", "right": "left"}
KEYS = {"name", "to", "wait"}   # of the script command


@dataclass
class PlatformSpawn:
    tile: tuple
    w: int
    h: int
    legs: list                     # one list of directions per leg
    when: str = "step"             # contract.PLATFORM_WHEN
    name: str = ""
    speed: float = 1.0             # x walking speed
    wait: int = WAIT
    sprite: str = ""
    visible_if: str = ""
    visible_unless: str = ""

    def __post_init__(self):
        x, y = self.tile
        self.stops = [(x, y)]
        for leg in self.legs:
            for d in leg:
                x, y = x + DIRS[d][0], y + DIRS[d][1]
            self.stops.append((x, y))
        self.round = len(self.legs) > 1 and self.stops[-1] == self.stops[0]
        if self.round:
            self.stops.pop()

    def path(self, a: int, b: int) -> list[str]:
        """The directions from stop `a` to the one before or after it."""
        if (a + 1) % len(self.stops) == b and (self.round or b > a):
            return list(self.legs[a])
        return [OPPOSITE[d] for d in reversed(self.legs[b])]

    def tiles(self, at: tuple) -> list[tuple]:
        return [(at[0] + i, at[1] + j)
                for j in range(self.h) for i in range(self.w)]

    def swept(self) -> set:
        """Every tile it ever covers."""
        out, (x, y) = set(self.tiles(self.tile)), self.tile
        for d in (d for leg in self.legs for d in leg):
            x, y = x + DIRS[d][0], y + DIRS[d][1]
            out.update(self.tiles((x, y)))
        return out


def parse_route(text) -> list[list[str]]:
    """'right:6 down:3 | left:2' as a list of directions for each leg."""
    legs = []
    for part in str(text or "").split("|"):
        leg = []
        for word in part.replace(",", " ").split():
            d, _, n = word.partition(":")
            if d not in DIRS or not (n or "1").isdigit():
                raise ValueError(f"bad route {text!r} (use \"right:6 down:3 | "
                                 "left:2\")")
            leg += [d] * int(n or 1)
        if not leg:
            raise ValueError(f"route {text!r} has a leg that goes nowhere")
        legs.append(leg)
    return legs


def read(tile, w: int, h: int, p: dict) -> PlatformSpawn:
    return PlatformSpawn(
        tile, w, h, parse_route(p.get("route")), p.get("when") or "step",
        p.get("display", ""), float(p.get("speed") or 1),
        int(p.get("wait", WAIT)), p.get("sprite", ""),
        p.get("visible_if", ""), p.get("visible_unless", ""))


class Platform:
    def __init__(self, spawn: PlatformSpawn, tm, stop: int = 0):
        self.spawn, self.map = spawn, tm
        self.stop, self.tile = stop, spawn.stops[stop]
        self.way = 1                    # on to the next stop, or back (-1)
        self.goal: int | None = None    # the stop it wants to get to
        self.path: list[str] = []       # the rest of the leg it is on
        self.px = 0.0                   # of the step it is on
        self.heading = 0                # the stop at the end of the leg
        self.rider: tuple | None = None  # where on it the player stands
        self.rest = spawn.wait
        self.waiting = None             # a script that waits for it

    @property
    def key(self) -> str:
        return f"{self.map.id}:{self.spawn.tile[0]},{self.spawn.tile[1]}"

    def tiles(self) -> list[tuple]:
        return self.spawn.tiles(self.tile)

    def offset(self) -> tuple[float, float]:
        """Pixels past its tile."""
        dx, dy = DIRS[self.path[0]] if self.path else (0, 0)
        return dx * self.px, dy * self.px

    def following(self) -> int:
        """The next stop, turning round at the ends of the route."""
        n = len(self.spawn.stops)
        if self.spawn.round:
            return (self.stop + 1) % n
        if not 0 <= self.stop + self.way < n:
            self.way = -self.way
        return self.stop + self.way

    def toward(self, goal: int) -> int:
        """The next stop on the way to another."""
        if self.spawn.round:
            return (self.stop + 1) % len(self.spawn.stops)
        return self.stop + (1 if goal > self.stop else -1)


class Fleet:
    """The platforms on the maps in view."""

    def __init__(self, ow):
        self.ow = ow
        self.all: dict[str, list[Platform]] = {}

    @property
    def st(self):
        return self.ow.game.state

    def reset(self) -> None:
        """The map was loaded: everything is where it starts."""
        for ps in self.all.values():
            for p in ps:
                p.map.decks.clear()
        self.all = {}
        self.on(self.ow.map)

    def on(self, tm) -> list[Platform]:
        """The platforms of a map, put in place the first time it's asked."""
        if tm.id not in self.all:
            from .people import visible
            self.all[tm.id] = out = []
            tm.decks.clear()
            for s in getattr(tm, "platforms", ()):
                if not visible(s, self.st.flags):
                    continue
                p = Platform(s, tm)
                stop = 0
                if s.when == "script":
                    stop = min(self.st.platforms.get(p.key, 0), len(s.stops) - 1)
                elif tm is self.ow.map:
                    stop = next((i for i, at in enumerate(s.stops)
                                 if self.st.tile in s.tiles(at)), 0)
                p.stop, p.tile = stop, s.stops[stop]
                self._dock(p)
                out.append(p)
        return self.all[tm.id]

    @staticmethod
    def _dock(p: Platform) -> None:
        p.map.decks.update({t: p for t in p.tiles()})

    def _here(self) -> list[Platform]:
        return self.on(self.ow.map)

    # ── what the overworld asks ──────────────────────────────────────
    def riding(self) -> bool:
        """The player is being carried, or about to be: no input."""
        return any(p.rider is not None or p.goal not in (None, p.stop)
                   and self.st.tile in p.tiles() for p in self._here())

    def carried(self) -> tuple[float, float]:
        """How far past their tile a ride has taken the player."""
        return next((p.offset() for p in self._here()
                     if p.rider is not None), (0, 0))

    def busy(self) -> bool:
        """Is something under way that comes to an end by itself?"""
        return self.riding() or any(
            p.goal not in (None, p.stop) and p.spawn.when != "loop"
            for p in self._here())

    def boarded(self, left: Platform | None) -> None:
        """The player finished a step, off platform `left` if any."""
        if self.ow.fade_out is not None:
            return
        p = self.ow.map.decks.get(self.st.tile)
        if p is not None and p is not left and p.spawn.when == "step" \
                and p.goal is None:
            p.goal = p.following()

    def call(self, d: str) -> bool:
        """The player walks into the empty place in front: a platform that
        stops there comes over."""
        x, y = self.st.tile[0] + DIRS[d][0], self.st.tile[1] + DIRS[d][1]
        for p in self._here():
            if p.spawn.when != "step":
                continue
            for i, at in enumerate(p.spawn.stops):
                if i != p.stop and (x, y) in p.spawn.tiles(at):
                    if p.goal is None and not p.path:
                        p.goal = i
                        self.ow.game.audio.play_sfx("confirm")
                    return True
        return False

    def send(self, spec, runner) -> bool:
        """The script command. True: the script waits for it to arrive."""
        spec = spec if isinstance(spec, dict) else {"name": spec}
        p = next((p for p in self._here()
                  if p.spawn.name == spec["name"]), None)
        if p is None:
            return False
        to = spec.get("to")
        goal = p.following() if to is None else int(to)
        if not 0 <= goal < len(p.spawn.stops) or goal == p.stop and not p.path:
            return False
        p.goal = goal
        if spec.get("wait", True) and not runner.parallel:
            p.waiting = runner
            return True
        return False

    # ── moving ───────────────────────────────────────────────────────
    def update(self) -> None:
        ow = self.ow
        held = ow.script is not None or ow.cutscene is not None
        for p in [p for ps in self.all.values() for p in ps]:
            if p.path:
                self._glide(p)
                continue
            if held and p.waiting is None and p.spawn.when != "script":
                continue
            if p.goal is None and p.spawn.when == "loop":
                p.rest -= 1
                if p.rest <= 0:
                    p.goal = p.following()
            if p.goal is not None and self._clear(p):
                self._leave(p)

    def _clear(self, p: Platform) -> bool:
        """Nobody is halfway on or off, or where it is about to stop."""
        ow = self.ow
        if p.map is not ow.map:
            return True
        deck = p.tiles()
        if ow.moving:
            return self.st.tile not in deck \
                and tuple(ow._dest) not in deck
        ahead = p.spawn.tiles(p.spawn.stops[p.toward(p.goal)])
        return self.st.tile in deck or self.st.tile not in ahead

    def _leave(self, p: Platform) -> None:
        aboard = p.map is self.ow.map and self.st.tile in p.tiles()
        for t in p.tiles():
            p.map.decks.pop(t, None)
        p.heading = p.toward(p.goal)
        p.path, p.px = p.spawn.path(p.stop, p.heading), 0.0
        if aboard:
            p.rider = (self.st.tile[0] - p.tile[0], self.st.tile[1] - p.tile[1])
            self.ow.follower.tuck()
        if p.map is self.ow.map and p.spawn.when != "loop" or aboard:
            self.ow.game.audio.play_sfx("stairs")

    def _glide(self, p: Platform) -> None:
        p.px += WALK_SPEED * p.spawn.speed
        if p.px < TILE:
            return
        dx, dy = DIRS[p.path.pop(0)]
        p.tile, p.px = (p.tile[0] + dx, p.tile[1] + dy), 0.0
        if p.rider is not None:
            self.st.tile = (p.tile[0] + p.rider[0], p.tile[1] + p.rider[1])
            self.ow.follower.tuck()
        if not p.path:
            self._arrive(p)

    def _arrive(self, p: Platform) -> None:
        ow = self.ow
        p.stop = p.heading
        self._dock(p)
        if p.spawn.when == "script":
            self.st.platforms[p.key] = p.stop
        if p.stop != p.goal:
            return                          # only passing through
        p.goal, p.rest = None, p.spawn.wait
        rode, p.rider = p.rider is not None, None
        runner, p.waiting = p.waiting, None
        if runner is not None:
            if runner is ow.script and runner.resume() == "done":
                ow._script_done(runner)
        elif rode and ow.script is None and ow.cutscene is None:
            ow._on_arrive()                 # doors, triggers, trainers' eyes

    # ── looks ────────────────────────────────────────────────────────
    def draw(self, surf, cam_x: int, cam_y: int) -> None:
        ow = self.ow
        views = [(ow.map, 0, 0)]
        if ow.map.is_seamless:
            views = ow.world.regions(ow.map.id, (
                cam_x // TILE, cam_y // TILE,
                (cam_x + surf.get_width()) // TILE,
                (cam_y + surf.get_height()) // TILE))
        for tm, ox, oy in views:
            for p in self.on(tm):
                img = self._image(p.spawn)
                dx, dy = p.offset()
                w, h = p.spawn.w * TILE, p.spawn.h * TILE
                x = ow._snap((p.tile[0] + ox) * TILE + dx)
                y = ow._snap((p.tile[1] + oy) * TILE + dy)
                surf.blit(img, (x - cam_x + (w - img.get_width()) // 2,
                                y - cam_y + h - img.get_height()))

    def _image(self, s: PlatformSpawn) -> pygame.Surface:
        from .people import own_art
        if s.sprite:
            own = own_art(self.ow, s.sprite)
            if own is not None:
                return own
        if (s.w, s.h) not in _slabs:
            small = pygame.Surface((s.w * 16, s.h * 16), pygame.SRCALPHA)
            _paint(small)
            _slabs[s.w, s.h] = pygame.transform.scale(
                small, (s.w * TILE, s.h * TILE))
        return _slabs[s.w, s.h]


_slabs: dict = {}


def _paint(s: pygame.Surface) -> None:
    """A steel plate with a lit rim, rivets and a warning stripe."""
    w, h = s.get_size()
    out, side, plate = (40, 44, 60), (84, 92, 116), (136, 148, 172)
    light, stripe = (176, 188, 208), (232, 184, 72)
    pygame.draw.rect(s, out, (0, 0, w, h), border_radius=2)
    s.fill(side, (1, h - 4, w - 2, 3))
    s.fill(plate, (1, 1, w - 2, h - 5))
    s.fill(light, (1, 1, w - 2, 1))
    s.fill(light, (1, 1, 1, h - 5))
    for x in range(3, w - 4, 4):
        s.fill(stripe, (x, h - 3, 2, 1))
    pygame.draw.rect(s, side, (3, 3, w - 6, h - 9), 1)
    for x, y in ((2, 2), (w - 3, 2), (2, h - 6), (w - 3, h - 6)):
        s.set_at((x, y), out)
