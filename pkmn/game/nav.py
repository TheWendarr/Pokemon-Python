"""Overworld movement rules, in one place.

Everything that needs to know "can a walker go from here to there" asks
`Nav`: the overworld's input handling, the content linter, the story-gate
checker and the playtest bot. Before this module each of them carried its
own copy of the rules, and the copies drifted.

`Nav` reads tiles through `World`, so seamless edges are followed without
the caller branching on `is_seamless`; a discrete (warp-linked) map is
just a world whose maps have no connections.

    nav = Nav(world, flags=state.flags, occupied=npc_at)
    step = nav.step(Pos("town", 4, 7, 0), "up", surfing=False)
    if step.ok: walk to step.dest (step.tiles tiles: 2 for a ledge hop)

Positions in a `Step` are in the frame of the map the walker started on,
so a step off a seamless edge has coordinates outside that map; the
overworld rebases on arrival. `canonical` rebases a position onto the map
that owns it.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Callable, Container, Iterator

from ..core.ids import Capability
from . import elevation
from .contract import SIDE_STAIRS, SPINS
from .elevation import Cell

DIRS: dict[str, tuple[int, int]] = {"up": (0, -1), "down": (0, 1),
                                    "left": (-1, 0), "right": (1, 0)}
OPPOSITE: dict[str, str] = {"up": "down", "down": "up",
                            "left": "right", "right": "left"}


# Terrain crossed in one go by pressing A: tile flag -> what it takes.
CROSSINGS: dict[str, Capability] = {"rock_climb": Capability.ROCK_CLIMB,
                                    "whirlpool": Capability.WHIRLPOOL}


@dataclass(frozen=True)
class Pos:
    """Where a walker stands: a tile on a map, at an elevation."""
    map_id: str
    x: int
    y: int
    z: int = 0

    @property
    def tile(self) -> tuple[int, int]:
        return self.x, self.y

    def moved(self, d: str, n: int = 1) -> "Pos":
        dx, dy = DIRS[d]
        return Pos(self.map_id, self.x + dx * n, self.y + dy * n, self.z)


@dataclass(frozen=True)
class Step:
    """The result of trying to move one step.

    kind:
      walk    a normal step onto land
      surf    a step onto water (the walker must be able to surf)
      ledge   a one-way hop over a ledge, landing two tiles away
      ride    carried by a platform (only from `neighbours`)
      cross   over a rock_climb wall or a whirlpool, several tiles at once
      bump    the way is solid, or a cliff or the side of a staircase
              (the overworld plays the bump sound)
      stop    a ledge with a blocked landing: nothing happens, silently

    stairs is the style ("stairs", "ramp" or "ladder") of the staircase
    the step is on, onto or off, for the presentation; None otherwise.
    """
    ok: bool
    kind: str
    dest: Pos | None = None
    tiles: int = 1
    stairs: str | None = None


class Nav:
    """Movement rules over a `World`.

    flags     the walker's state flags; capabilities (can_surf, ...) are
              read from it. Pass the live set to follow story changes.
    occupied  occupied(map_id, x, y) -> bool, in the frame of map_id: is
              someone standing there? Defaults to nobody.
    clear_obstacles
              treat Cut / Rock Smash obstacles as open when the walker
              has the capability (reachability checks; in play the
              obstacle is cleared by pressing A first). Walls and
              whirlpools (CROSSINGS) count the same way, and so does the
              bicycle, with can_bike.
    docks     look ahead: count every place a platform stops at as floor,
              and being carried from one to the next as a step (on for
              reachability checks, off in play, where only the platforms'
              present places count). Platforms moved by scripts count too:
              whether the lever can be reached is for the reader to see.
    bike      bike() -> the gear the walker cycles in: "", "low" or "high".
    """

    def __init__(self, world, flags: Container[str] = frozenset(),
                 occupied: Callable[[str, int, int], bool] | None = None,
                 *, clear_obstacles: bool = False, docks: bool | None = None,
                 bike: Callable[[], str] | None = None):
        self.world = world
        self.flags = flags
        self.occupied = occupied or (lambda map_id, x, y: False)
        self.clear_obstacles = clear_obstacles
        self.docks = clear_obstacles if docks is None else docks
        self.bike = bike or (lambda: "high" if clear_obstacles
                             and Capability.BIKE in flags else "")

    def _landings(self, tm, x: int, y: int) -> list[tuple]:
        """Where platforms that stop at a tile would take someone standing
        on it; empty away from any stop."""
        out: list[tuple] = []
        for p in getattr(tm, "platforms", ()) if self.docks else ():
            if p.visible_if and p.visible_if not in self.flags \
                    or p.visible_unless and p.visible_unless in self.flags:
                continue
            for sx, sy in p.stops:
                if 0 <= x - sx < p.w and 0 <= y - sy < p.h:
                    out += [(x - sx + a, y - sy + b) for a, b in p.stops]
        return out

    # ── cell queries (seamless-aware) ────────────────────────────────
    def resolve(self, pos: Pos):
        """(TileMap, local_x, local_y) for a position, or None past an
        unconnected edge."""
        return self.world.resolve(pos.map_id, pos.x, pos.y)

    def canonical(self, pos: Pos) -> Pos | None:
        """The same position on the map that owns its tile."""
        r = self.resolve(pos)
        return Pos(r[0].id, r[1], r[2], pos.z) if r else None

    def tile_flags(self, pos: Pos) -> dict:
        """Behaviour flags of a cell at the position's elevation (empty
        past an unconnected edge)."""
        r = self.resolve(pos)
        if r and self._landings(*r):
            return {}
        return r[0]._merged(r[1], r[2], pos.z) if r else {}

    def blocked(self, pos: Pos) -> bool:
        r = self.resolve(pos)
        if r is None:
            return True
        tm, x, y = r
        if self._landings(tm, x, y):
            return False
        if tm.blocked(x, y, pos.z):
            return not (self.clear_obstacles and self._clearable(tm, x, y, pos.z))
        return False

    def is_surf(self, pos: Pos) -> bool:
        r = self.resolve(pos)
        return bool(r) and r[0].is_surf(r[1], r[2], pos.z) \
            and not self._landings(*r)

    def is_waterfall(self, pos: Pos) -> bool:
        r = self.resolve(pos)
        return bool(r) and r[0].is_waterfall(r[1], r[2], pos.z)

    def has_ledge(self, pos: Pos, facing: str) -> bool:
        r = self.resolve(pos)
        return bool(r) and r[0].has_ledge(r[1], r[2], facing, pos.z) \
            and not self._landings(*r)

    def passable(self, pos: Pos, direction: str) -> bool:
        """Directional (partial) passability of one tile edge."""
        r = self.resolve(pos)
        return bool(r) and (r[0].passable(r[1], r[2], direction, pos.z)
                            or bool(self._landings(*r)))

    def cell(self, pos: Pos) -> Cell | None:
        """The elevation cell under a position (None: no elevation rule)."""
        r = self.resolve(pos)
        return self._height(r) if r else None

    def _height(self, r) -> Cell | None:
        """A platform reaches whatever it stops beside, at any height."""
        return None if self._landings(*r) else r[0].elevation(r[1], r[2])

    def level_ok(self, src: Pos, d: str, dst: Pos) -> bool:
        """The elevation rule: same height, or along a staircase. Heights
        are per map, so a step across a seamless edge is only checked when
        both maps say how theirs line up (`elev_base`)."""
        pair = self._cells(src, dst)
        return pair is None or elevation.step_ok(*pair, d)

    def _cells(self, src: Pos, dst: Pos):
        """The elevation cells under two positions in one shared height
        scale, or None when they can't be compared."""
        a, b = self.resolve(src), self.resolve(dst)
        if not a or not b:
            return None
        ca, cb = self._height(a), self._height(b)
        if a[0] is not b[0]:
            ba, bb = a[0].props.get("elev_base"), b[0].props.get("elev_base")
            if ba is None or bb is None:
                return None
            ca, cb = elevation.raised(ca, int(ba)), elevation.raised(cb, int(bb))
        return ca, cb

    def same_level(self, a: Pos, b: Pos) -> bool:
        """Can someone at `a` talk to or see someone at `b`?"""
        pair = self._cells(a, b)
        return pair is None or elevation.same_level(*pair)

    def rise(self, at: Pos, d: str) -> int:
        """Rows a step toward `d` moves up (-1) or down (1) because of
        sideways stairs: up onto each stair tile that climbs that way, and
        down off each one that climbs the other way."""
        if d not in SIDE_STAIRS:
            return 0
        ahead, here = self.tile_flags(at.moved(d)), self.tile_flags(at)
        return bool(here.get(SIDE_STAIRS[OPPOSITE[d]])) \
            - bool(ahead.get(SIDE_STAIRS[d]))

    def stairs_style(self, src: Pos, dst: Pos) -> str | None:
        """Style of the staircase a step between two cells is on."""
        if any(self.tile_flags(p).get(f) for p in (dst, src)
               for f in SIDE_STAIRS.values()):
            return "stairs"
        for c in (self.cell(dst), self.cell(src)):
            if c is not None and c.is_stairs:
                return c.style
        return None

    def is_occupied(self, pos: Pos) -> bool:
        return bool(self.occupied(pos.map_id, pos.x, pos.y))

    def _clearable(self, tm, x, y, z) -> bool:
        m = tm._merged(x, y, z)
        return bool((m.get("cuttable") and Capability.CUT in self.flags)
                    or (m.get("rock_smash")
                        and Capability.ROCK_SMASH in self.flags))

    # ── movement rules ───────────────────────────────────────────────
    def can_enter(self, pos: Pos, facing: str, surfing: bool) -> bool:
        """Can a walker moving `facing` stand on `pos`? (Not counting the
        edges crossed to get there; see `can_cross`.)"""
        if self.is_occupied(pos):
            return False
        m = self.tile_flags(pos)
        if any(m.get(f) for f in CROSSINGS):    # only by `crossing`
            return False
        if m.get("bike_only") and not self.bike():
            return False
        if m.get("mud_slope") and facing == "up" and self.bike() != "high":
            return False
        if self.is_surf(pos):                   # water: only if able to surf
            if not (surfing or Capability.SURF in self.flags):
                return False
            return not (facing == "up" and self.is_waterfall(pos)
                        and Capability.WATERFALL not in self.flags)
        return not self.blocked(pos)

    def can_cross(self, src: Pos, d: str, dst: Pos) -> bool:
        """Can the walker leave `src` toward `d` and enter `dst` from the
        opposite side? (block_up / block_down / ... tile flags.)"""
        return self.passable(src, d) and self.passable(dst, OPPOSITE[d])

    def crossing(self, at: Pos, d: str, surfing: bool = False) -> tuple | None:
        """What A does at a wall or whirlpool in front: (tile flag, Step),
        the step landing on the first tile past it, or a failed one when
        there is no footing there. None: nothing of the kind ahead."""
        nxt = at.moved(d)
        kind = next((f for f in CROSSINGS if self.tile_flags(nxt).get(f)), None)
        if kind is None:
            return None
        n = 1
        while self.tile_flags(nxt).get(kind) and n < 64:
            nxt, n = nxt.moved(d), n + 1
        wet = kind == "whirlpool"
        if (surfing or not wet) and self.can_enter(nxt, d, surfing) \
                and self.is_surf(nxt) == wet:
            return kind, Step(True, "cross", nxt, n)
        return kind, Step(False, "bump")

    def step(self, at: Pos, facing: str, surfing: bool = False) -> Step:
        """Try one step from `at` toward `facing`."""
        nxt = at.moved(facing)
        if self.clear_obstacles:
            over = self.crossing(at, facing, surfing)
            if over and CROSSINGS[over[0]] in self.flags:
                return over[1]
        if self.has_ledge(nxt, facing):          # one-way ledge: hop over it
            land = nxt.moved(facing)
            if (not self.blocked(land) and not self.is_surf(land)
                    and not self.is_occupied(land)):
                return Step(True, "ledge", land, 2)
            return Step(False, "stop")
        rise = self.rise(at, facing)
        if rise:                                 # sideways stairs
            nxt = Pos(nxt.map_id, nxt.x, nxt.y + rise, nxt.z)
        if (self.can_enter(nxt, facing, surfing)
                and self.can_cross(at, facing, nxt)
                and self.level_ok(at, facing, nxt)):
            return Step(True, "surf" if self.is_surf(nxt) else "walk", nxt,
                        stairs=self.stairs_style(at, nxt))
        return Step(False, "bump")

    def carry(self, at: Pos, d: str, spinning: bool,
              surfing: bool = False) -> tuple[str, bool, Step] | None:
        """What the floor does with a walker who has just come to `at`
        going `d`: ice slides them on, a spin tile sends them off spinning
        until a `spin_stop` tile or a wall. (direction, spinning, step), or
        None where they come to rest."""
        m = self.tile_flags(at)
        turn = next((way for way, f in SPINS.items() if m.get(f)), None)
        if turn:
            d, spinning = turn, True
        elif m.get("spin_stop") or not (spinning or m.get("ice")):
            return None
        s = self.step(at, d, surfing)
        return (d, spinning, s) if s.ok and s.kind in ("walk", "surf") \
            else None

    def _settle(self, at: Pos, d: str) -> Pos:
        """Where a walker who steps onto `at` going `d` ends up. A warp on
        the way takes them; a loop of spin tiles lets go after one round."""
        spinning, seen = False, set()
        while (at, d) not in seen:
            seen.add((at, d))
            r = self.resolve(at)
            if (r[1], r[2]) in getattr(r[0], "warps", ()):
                break
            on = self.carry(at, d, spinning, self.is_surf(at))
            if on is None:
                break
            d, spinning, step = on
            at = self.canonical(step.dest)
        return at

    def way(self, at: Pos, to: Pos, surfing: bool | None = None, *,
            avoid: Container[tuple[int, int]] = (), hops: bool = True) -> list[tuple[str, Pos]] | None:
        """The shortest way on foot from `at` to `to`, one (direction, tile
        reached) for each step, or None if there is none. Everything is in
        the frame of `at`'s map. It keeps off warps (short of `to` itself),
        off water unless `surfing`, off floors that slide or spin, and off
        the tiles in `avoid`; without `hops`, off ledges too."""
        surfing = self.is_surf(at) if surfing is None else surfing
        came: dict[tuple[int, int], tuple | None] = {at.tile: None}
        q = deque([at])
        while q:
            pos = q.popleft()
            if pos.tile == to.tile:
                out, here = [], pos.tile
                while came[here] is not None:
                    d, was = came[here]
                    out.append((d, Pos(at.map_id, *here, at.z)))
                    here = was
                return out[::-1]
            for d in DIRS:
                s = self.step(pos, d, surfing)
                if not s.ok or s.dest.tile in came or s.dest.tile in avoid \
                        or s.kind == "ledge" and not hops \
                        or s.kind == "surf" and not surfing:
                    continue
                r = self.resolve(s.dest)
                if r is None or s.dest.tile != to.tile and (
                        (r[1], r[2]) in getattr(r[0], "warps", ())
                        or self.carry(s.dest, d, False, surfing)):
                    continue
                came[s.dest.tile] = (d, pos.tile)
                q.append(s.dest)
        return None

    def neighbours(self, at: Pos, surfing: bool | None = None) -> Iterator[tuple[str, Step, Pos]]:
        """Every step the walker can take from `at`, as (direction, step,
        destination on its own map, after any sliding), and with `docks`
        the rides from there, whose direction is "". `surfing` defaults to
        "on water now"."""
        if surfing is None:
            surfing = self.is_surf(at)
        for d in DIRS:
            s = self.step(at, d, surfing)
            if s.ok:
                dest = self.canonical(s.dest)
                if dest is not None:
                    dest = self._settle(dest, d)
                    yield d, s, dest
        r = self.resolve(at) if self.docks else None
        for x, y in self._landings(*r) if r else ():
            if (x, y) != (r[1], r[2]):
                dest = Pos(r[0].id, x, y, at.z)
                yield "", Step(True, "ride", dest), dest
