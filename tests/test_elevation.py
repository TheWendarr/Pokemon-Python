"""Elevation layers and stairs (pkmn/game/elevation.py, pkmn/game/nav.py)."""
import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from pkmn.game import elevation as E  # noqa: E402
from pkmn.game.elevation import Cell  # noqa: E402
from pkmn.game.nav import Nav, Pos  # noqa: E402
from pkmn.game.tilemap import World  # noqa: E402

# 0-9 plain heights; ^ v < > stairs climbing that way; L ladder up;
# R ramp right; * any; . unpainted
LEGEND = {"^": {"stairs": "up"}, "v": {"stairs": "down"},
          "<": {"stairs": "left"}, ">": {"stairs": "right"},
          "L": {"stairs": "up", "stairs_style": "ladder"},
          "R": {"stairs": "right", "stairs_style": "ramp"},
          "*": {"elev_any": True}}

GRID = [
    "1111111",
    "11^1111",     # north stairs at (2,1): 0 below, 1 above
    "0000>11",     # side stairs at (4,2): 0 left, 1 right
    "00000*1",     # `any` at (5,3) joins 0 and 1
    "0000000",
]


def gid(ch):
    if ch == ".":
        return 0
    spec = {"elev": int(ch)} if ch.isdigit() else LEGEND[ch]
    return E.tile_id(spec) + 1


def write_map(root, name, grid, with_layer=True):
    h, w = len(grid), len(grid[0])
    csv = ",\n".join(",".join(str(gid(c)) for c in row) for row in grid)
    empty = ",\n".join(",".join("0" for _ in row) for row in grid)
    elev = (f' <layer id="2" name="elevation" width="{w}" height="{h}">\n'
            f'  <data encoding="csv">\n{csv}\n</data>\n </layer>\n'
            if with_layer else "")
    os.makedirs(os.path.join(root, "maps"), exist_ok=True)
    with open(os.path.join(root, "maps", f"{name}.tmx"), "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<map version="1.10" orientation="orthogonal" renderorder="right-down"'
                f' width="{w}" height="{h}" tilewidth="16" tileheight="16"'
                ' infinite="0" nextobjectid="1">\n'
                ' <tileset firstgid="1" source="../elevation.tsx"/>\n'
                f' <layer id="1" name="ground" width="{w}" height="{h}">\n'
                f'  <data encoding="csv">\n{empty}\n</data>\n </layer>\n'
                f'{elev}'
                ' <objectgroup id="3" name="objects"/>\n</map>\n')


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    pygame.init()
    pygame.display.set_mode((1, 1))
    root = str(tmp_path_factory.mktemp("elev"))
    E.write_tileset(root)
    write_map(root, "hill", GRID)
    write_map(root, "flat", GRID, with_layer=False)
    yield World(root)
    pygame.quit()


def go(nav, x, y, d, m="hill"):
    s = nav.step(Pos(m, x, y), d)
    return s.ok, s.dest.tile if s.dest else None, s.stairs


def test_cells_parse(world):
    tm = world.get("hill")
    assert tm.elevation(0, 0) == Cell("plain", 1)
    assert tm.elevation(2, 1) == Cell("stairs", up="up")
    assert tm.elevation(5, 3) == Cell("any")
    assert world.get("flat").elevation(0, 0) is None
    assert tm.elev_layer not in tm.tile_layers        # never drawn


def test_cliffs_block_without_blocked_flags(world):
    nav = Nav(world)
    assert go(nav, 0, 2, "up")[0] is False             # 0 -> 1: a cliff
    assert go(nav, 0, 1, "down")[0] is False           # 1 -> 0: a drop
    assert go(nav, 0, 2, "right")[0] is True           # 0 -> 0


def test_north_stairs_climb_along_their_axis_only(world):
    nav = Nav(world)
    assert go(nav, 2, 2, "up") == (True, (2, 1), "stairs")    # onto
    assert go(nav, 2, 1, "up") == (True, (2, 0), "stairs")    # off the top
    assert go(nav, 2, 0, "down") == (True, (2, 1), "stairs")  # back down
    assert go(nav, 1, 1, "right")[0] is False          # into the side
    assert go(nav, 2, 1, "left")[0] is False           # off the side


def test_side_stairs(world):
    nav = Nav(world)
    assert go(nav, 3, 2, "right") == (True, (4, 2), "stairs")
    assert go(nav, 4, 2, "right") == (True, (5, 2), "stairs")
    assert go(nav, 4, 3, "up")[0] is False             # from below: side
    assert go(nav, 5, 2, "left")[0] is True


def test_any_cells_join_every_height(world):
    nav = Nav(world)
    assert go(nav, 4, 3, "right")[0] is True           # 0 -> any
    assert go(nav, 5, 3, "right")[0] is True           # any -> 1
    assert go(nav, 5, 3, "down")[0] is True            # any -> 0
    assert go(nav, 5, 3, "right")[2] is None           # not stairs


def test_a_map_without_the_layer_has_no_rule(world):
    nav = Nav(world)
    assert go(nav, 0, 2, "up", m="flat")[0] is True


def test_same_level_for_talking():
    p1, p0, st = Cell("plain", 1), Cell("plain", 0), Cell("stairs", up="up")
    assert not E.same_level(p1, p0)
    assert E.same_level(p1, st) and E.same_level(None, p0)


def test_validate_reports_backwards_stairs():
    grid = ["1", "v", "0"]                             # says down, climbs up
    cells = {(0, y): E.cell_from_props(
        {"elev": int(c)} if c.isdigit() else LEGEND[c])
        for y, c in enumerate(r[0] for r in grid)}
    probs = E.validate(lambda x, y: cells.get((x, y)), 1, 3)
    assert probs and "climb down" in probs[0][2]
    ok = {**cells, (0, 1): Cell("stairs", up="up")}
    assert E.validate(lambda x, y: ok.get((x, y)), 1, 3) == []


def test_infer_stairs_points_uphill():
    levels = [[2, 2, 2], [0, 0, 0], [0, 0, 0]]
    stair = {(1, 1)}
    got = E.infer_stairs(levels, lambda x, y: (x, y) in stair)
    assert got == {(1, 1): "up"}
    # a two-cell run climbing east
    levels = [[0, 0, 0, 3]]
    got = E.infer_stairs(levels, lambda x, y: x in (1, 2))
    assert got == {(1, 0): "right", (2, 0): "right"}

