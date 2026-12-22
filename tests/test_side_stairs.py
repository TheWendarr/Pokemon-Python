"""Stairs seen from the side (tile flags stairs_left / stairs_right)."""
import os
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.game.config import LEFT, RIGHT, TILE  # noqa: E402
from pkmn.game.nav import DIRS, Nav, Pos  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402

# Two tiles long, room for two side by side; F is the front of a step.
RISING_RIGHT = ["###R.",
                "##RR.",
                "..RF#",
                "..F##"]
RISING_LEFT = [row[::-1] for row in RISING_RIGHT]


def flags_of(grid, climbs):
    front = {f"stairs_{climbs}": True, "block_down": True, "block_up": True,
             f"block_{climbs}": True}
    kinds = {"#": {"blocked": True}, ".": {}, "F": front,
             "R": {f"stairs_{climbs}": True}}

    def at(x, y, z=0):
        if 0 <= y < len(grid) and 0 <= x < len(grid[0]):
            return kinds[grid[y][x]]
        return {"blocked": True}
    return at


def make_nav(grid, climbs, split=None):
    """A Nav over the grid; `split` cuts it into two seamless maps there."""
    at = flags_of(grid, climbs)

    class Map:
        props: dict = {}

        def __init__(self, id):
            self.id = id

        def _merged(self, x, y, z=0):
            return at(x + (split if self.id == "b" else 0), y)

        def blocked(self, x, y, z=0):
            return bool(self._merged(x, y).get("blocked"))

        def passable(self, x, y, d, z=0):
            return not self._merged(x, y).get(f"block_{d}")

        def elevation(self, x, y):
            return None

        def is_surf(self, *a):
            return False
        is_waterfall = has_ledge = is_surf

    a, b = Map("a"), Map("b")

    def resolve(mid, x, y):
        if mid == "b":
            x += split
        return (b, x - split, y) if split and x >= split else (a, x, y)
    return Nav(SimpleNamespace(resolve=resolve))


def walk(nav, start, d, n):
    at, out = Pos("a", *start), []
    for _ in range(n):
        step = nav.step(at, d)
        if not step.ok:
            out.append(None)
            break
        at = step.dest
        out.append(at.tile)
    return out


@pytest.mark.parametrize("lane", [0, 1])
def test_up_and_down_again(lane):
    nav = make_nav(RISING_RIGHT, "right")
    assert walk(nav, (1, 2 + lane), "right", 3) == [
        (2, 1 + lane), (3, lane), (4, lane)]
    assert walk(nav, (4, lane), "left", 3) == [
        (3, lane), (2, 1 + lane), (1, 2 + lane)]
    nav = make_nav(RISING_LEFT, "left")
    assert walk(nav, (3, 2 + lane), "left", 3) == [
        (2, 1 + lane), (1, lane), (0, lane)]
    assert walk(nav, (0, lane), "right", 3) == [
        (1, lane), (2, 1 + lane), (3, 2 + lane)]


def test_every_step_can_be_walked_back():
    for grid, climbs in ((RISING_RIGHT, "right"), (RISING_LEFT, "left")):
        nav = make_nav(grid, climbs)
        back = {"left": "right", "right": "left", "up": "down", "down": "up"}
        seen, todo = {(1, 2) if climbs == "right" else (3, 2)}, []
        todo = list(seen)
        while todo:
            at = todo.pop()
            for d in DIRS:
                step = nav.step(Pos("a", *at), d)
                if not step.ok:
                    continue
                assert nav.step(step.dest, back[d]).dest.tile == at
                if step.dest.tile not in seen:
                    seen.add(step.dest.tile)
                    todo.append(step.dest.tile)
        assert len(seen) == 10                 # both lanes, never a front
        assert all(grid[y][x] in ".R" for x, y in seen)


def test_over_a_seam():
    nav = make_nav(RISING_RIGHT, "right", split=3)
    assert walk(nav, (1, 3), "right", 3) == [(2, 2), (3, 1), (4, 1)]
    assert walk(nav, (4, 0), "left", 3) == [(3, 0), (2, 1), (1, 2)]


def test_a_dip_stays_level():
    """Down one staircase and straight up another."""
    grid = ["......", "......"]
    nav = make_nav(grid, "right")
    tiles = {(1, 0): {"stairs_right": True}, (0, 0): {"stairs_left": True}}
    nav.tile_flags = lambda p: tiles.get(p.tile, {})
    assert nav.rise(Pos("a", 1, 0), "left") == 0


pytestmark_game = pytest.mark.skipif(
    not os.path.exists("game/data/species"),
    reason="needs the generated dataset")


@pytest.fixture
def ow():
    """The stairs in an open field, the player at their foot."""
    g = Game(headless=True, seed=5)
    o = OverworldScene(g)
    g.push(o)
    m = o.map
    m.npcs, m.trainers, m.things, m.triggers = [], [], [], []
    m.warps, m.signs, m.connections = {}, {}, {}
    at = flags_of(RISING_RIGHT, "right")
    m._merged = lambda x, y, z=0: at(x - 4, y - 4) \
        if 4 <= x < 9 and 4 <= y < 8 else {}
    m.elev_layer = None
    o.people, o.scripts = {}, {}
    o._encounters = {}
    g.state.tile, g.state.facing = (5, 7), RIGHT
    yield o
    pygame.quit()


def hold(g, key):
    inp = SimpleNamespace(held={key}, pressed=set())
    g.top.handle(inp)
    while g.top.moving:
        g.top.update()


@pytestmark_game
def test_the_player_glides_up_and_the_follower_comes_along(ow):
    g, st = ow.game, ow.game.state
    st.partner = {"name": "Mira", "party": []}
    ow.handle(SimpleNamespace(held={RIGHT}, pressed=set()))
    ow.move_px = TILE // 2                       # halfway: right and up
    x, y = ow._player_px()
    assert x == 5 * TILE + TILE // 2 and 6 * TILE < y < 7 * TILE
    assert ow._stairs == "stairs"
    while ow.moving:
        ow.update()
    assert st.tile == (6, 6)
    hold(g, RIGHT)
    assert st.tile == (7, 5) and ow.follower.tile == (6, 6)
    ow.handle(SimpleNamespace(held={RIGHT}, pressed=set()))
    ow.move_px = TILE // 2                       # no hop on the way up
    fx, fy = ow.follower.px()
    assert (fx, fy) == (6 * TILE + TILE // 2, 6 * TILE - TILE // 2)
    assert ow.follower.facing == "right"
    ow.draw(pygame.Surface((1024, 768)))
    while ow.moving:
        ow.update()
    assert st.tile == (8, 5) and ow._rise == 0
    st.facing = LEFT
    for want in ((7, 5), (6, 6), (5, 7)):
        hold(g, LEFT)
        assert st.tile == want


@pytestmark_game
def test_people_follow_them_on_a_route(ow):
    npc = SimpleNamespace(tile=(5, 7), map_id=ow.map.id, settle=lambda: None)
    ow.start_npc_route(npc, ["right", "right", "right", "up"])
    assert npc.path == [(6, 6), (7, 5), (8, 5), (8, 4)]
