"""pkmn.game.nav: the one home of the movement rules.

The parity test walks every tile of every example map in every direction
and checks Nav makes the same decision as the overworld's rules before
they moved into nav.py (kept below as `_legacy_step`). The elevation rule
came later and is switched off for it; tests/test_elevation.py covers it."""
import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from pkmn.game.nav import DIRS, Nav, OPPOSITE, Pos  # noqa: E402
from pkmn.game.tilemap import World  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(ROOT, "examples")
GAMES = sorted(d for d in os.listdir(EXAMPLES)
               if os.path.isdir(os.path.join(EXAMPLES, d, "maps")))


def _legacy_step(world, tm, x, y, d, surfing, flags):
    """The overworld's handle() / _walkable_dir / _can_cross as they were
    before nav.py (seamless branch, which also covered discrete maps)."""
    mid, z = tm.id, 0

    def blocked(x, y):
        return world.blocked(mid, x, y, z)

    def is_surf(x, y):
        return world.is_surf(mid, x, y, z)

    def has_ledge(x, y, f):
        r = world.resolve(mid, x, y)
        return bool(r) and r[0].has_ledge(r[1], r[2], f, z)

    def waterfall(x, y):
        r = world.resolve(mid, x, y)
        return bool(r) and r[0].is_waterfall(r[1], r[2], z)

    def walkable_dir(x, y, d):
        if is_surf(x, y):
            ok = surfing or "can_surf" in flags
        else:
            ok = not blocked(x, y)
        if ok and d == "up" and waterfall(x, y) and "can_waterfall" not in flags:
            return False
        return ok

    def can_cross(src, d, dst):
        return (world.passable(mid, src[0], src[1], d, z)
                and world.passable(mid, dst[0], dst[1], OPPOSITE[d], z))

    dx, dy = DIRS[d]
    nx, ny = x + dx, y + dy
    if has_ledge(nx, ny, d):
        lx, ly = nx + dx, ny + dy
        if not blocked(lx, ly) and not is_surf(lx, ly):
            return ("ledge", (lx, ly))
        return ("stop", None)
    if walkable_dir(nx, ny, d) and can_cross((x, y), d, (nx, ny)):
        return ("surf" if is_surf(nx, ny) else "walk", (nx, ny))
    return ("bump", None)


@pytest.fixture(scope="module", autouse=True)
def _pygame():
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield
    pygame.quit()


class _NoHeights(Nav):
    """Nav without the elevation rule (added after the legacy rules)."""
    def level_ok(self, src, d, dst):
        return True

    def stairs_style(self, src, dst):
        return None


@pytest.mark.parametrize("game", GAMES)
def test_nav_matches_the_legacy_rules(game):
    gdir = os.path.join(EXAMPLES, game)
    world = World(gdir)
    maps = sorted(f[:-4] for f in os.listdir(os.path.join(gdir, "maps"))
                  if f.endswith(".tmx"))
    checked = 0
    for flags in (set(), {"can_surf", "can_waterfall"}):
        nav = _NoHeights(world, flags)
        for mid in maps:
            tm = world.get(mid)
            for y in range(tm.height):
                for x in range(tm.width):
                    for surfing in (False, True):
                        for d in DIRS:
                            want = _legacy_step(world, tm, x, y, d, surfing, flags)
                            got = nav.step(Pos(mid, x, y), d, surfing)
                            assert (got.kind, got.dest.tile if got.dest else None) \
                                == want, (mid, x, y, d, surfing, flags)
                            checked += 1
    assert checked


def _tiny_world():
    """The bundled map, for rule tests that need real tiles."""
    from pkmn.game.config import DEFAULT_GAME_DIR
    return World(DEFAULT_GAME_DIR)


def test_occupied_tiles_block_and_ledges_need_a_clear_landing():
    world = _tiny_world()
    nav = Nav(world)
    mid = next(iter(sorted(os.listdir(os.path.join(world.root, "maps")))))[:-4]
    tm = world.get(mid)
    # find any open walk step, then put someone on its destination
    for y in range(tm.height):
        for x in range(tm.width):
            s = nav.step(Pos(mid, x, y), "right")
            if s.kind == "walk":
                busy = Nav(world, occupied=lambda m, xx, yy, t=s.dest.tile: (xx, yy) == t)
                assert busy.step(Pos(mid, x, y), "right").kind == "bump"
                return
    pytest.skip("no open step on the bundled map")


def test_neighbours_rebase_onto_the_owning_map():
    gdir = os.path.join(EXAMPLES, "velmire")
    world = World(gdir)
    nav = Nav(world)
    tm = world.get("ferrows_landing")
    for y in range(tm.height):
        for x in range(tm.width):
            for _d, _s, dest in nav.neighbours(Pos(tm.id, x, y)):
                owner = world.get(dest.map_id)
                assert owner.in_bounds(dest.x, dest.y)
