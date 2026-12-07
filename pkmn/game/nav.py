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

from dataclasses import dataclass
from typing import Callable, Container, Iterator

from ..core.ids import Capability

DIRS: dict[str, tuple[int, int]] = {"up": (0, -1), "down": (0, 1),
                                    "left": (-1, 0), "right": (1, 0)}
OPPOSITE: dict[str, str] = {"up": "down", "down": "up",
                            "left": "right", "right": "left"}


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
      bump    the way is solid (the overworld plays the bump sound)
      stop    a ledge with a blocked landing: nothing happens, silently
    """
    ok: bool
    kind: str
    dest: Pos | None = None
    tiles: int = 1


class Nav:
    """Movement rules over a `World`.

    flags     the walker's state flags; capabilities (can_surf, ...) are
              read from it. Pass the live set to follow story changes.
    occupied  occupied(map_id, x, y) -> bool, in the frame of map_id: is
              someone standing there? Defaults to nobody.
    clear_obstacles
              treat Cut / Rock Smash obstacles as open when the walker
              has the capability (reachability checks; in play the
              obstacle is cleared by pressing A first).
    """

    def __init__(self, world, flags: Container[str] = frozenset(),
                 occupied: Callable[[str, int, int], bool] | None = None,
                 *, clear_obstacles: bool = False):
        self.world = world
        self.flags = flags
        self.occupied = occupied or (lambda map_id, x, y: False)
        self.clear_obstacles = clear_obstacles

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
        return r[0]._merged(r[1], r[2], pos.z) if r else {}

    def blocked(self, pos: Pos) -> bool:
        r = self.resolve(pos)
        if r is None:
            return True
        tm, x, y = r
        if tm.blocked(x, y, pos.z):
            return not (self.clear_obstacles and self._clearable(tm, x, y, pos.z))
        return False

    def is_surf(self, pos: Pos) -> bool:
        r = self.resolve(pos)
        return bool(r) and r[0].is_surf(r[1], r[2], pos.z)

    def is_waterfall(self, pos: Pos) -> bool:
        r = self.resolve(pos)
        return bool(r) and r[0].is_waterfall(r[1], r[2], pos.z)

    def has_ledge(self, pos: Pos, facing: str) -> bool:
        r = self.resolve(pos)
        return bool(r) and r[0].has_ledge(r[1], r[2], facing, pos.z)

    def passable(self, pos: Pos, direction: str) -> bool:
        """Directional (partial) passability of one tile edge."""
        r = self.resolve(pos)
        return bool(r) and r[0].passable(r[1], r[2], direction, pos.z)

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

    def step(self, at: Pos, facing: str, surfing: bool = False) -> Step:
        """Try one step from `at` toward `facing`."""
        nxt = at.moved(facing)
        if self.has_ledge(nxt, facing):          # one-way ledge: hop over it
            land = nxt.moved(facing)
            if (not self.blocked(land) and not self.is_surf(land)
                    and not self.is_occupied(land)):
                return Step(True, "ledge", land, 2)
            return Step(False, "stop")
        if self.can_enter(nxt, facing, surfing) and self.can_cross(at, facing, nxt):
            return Step(True, "surf" if self.is_surf(nxt) else "walk", nxt)
        return Step(False, "bump")

    def neighbours(self, at: Pos, surfing: bool | None = None) -> Iterator[tuple[str, Step, Pos]]:
        """Every step the walker can take from `at`, as (direction, step,
        destination on its own map). `surfing` defaults to "on water now"."""
        if surfing is None:
            surfing = self.is_surf(at)
        for d in DIRS:
            s = self.step(at, d, surfing)
            if s.ok:
                dest = self.canonical(s.dest)
                if dest is not None:
                    yield d, s, dest
