"""Whoever walks behind the player."""
import os
import random
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.core.pokemon import PokemonState  # noqa: E402
from pkmn.game.config import A, DOWN, LEFT, RIGHT, TILE, UP  # noqa: E402
from pkmn.game.dialog import DialogScene  # noqa: E402
from pkmn.game.nav import Pos  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


@pytest.fixture
def ow():
    """An empty open field: the player at (5, 5) facing right."""
    g = Game(headless=True, seed=5)
    g.daynight = "day"
    g.manifest.setdefault("features", {})["follower"] = True
    o = OverworldScene(g)
    g.push(o)
    m = o.map
    m.npcs, m.trainers, m.things, m.triggers = [], [], [], []
    m.warps, m.signs, m.connections = {}, {}, {}
    m._merged = lambda x, y, z=0: {} if m.in_bounds(x, y) else {"blocked": True}
    m.elev_layer = None
    o.people, o.scripts = {}, {}
    st = g.state
    st.party[:] = [PokemonState.generate(st.data, "patrat", 9,
                                         rng=random.Random(1))]
    st.tile, st.facing, st.repel_steps = (5, 5), RIGHT, 10 ** 6
    o.follower.tuck()
    yield o
    g.manifest["features"].pop("follower")
    pygame.quit()


def walk(o, *ways):
    st = o.game.state
    for d in ways:
        st.facing, o.turn_cool = d, 0
        o.handle(SimpleNamespace(held={d}, pressed=set()))
        for _ in range(100):
            if not o.moving:
                break
            o.update()


def test_it_steps_where_the_player_was(ow):
    f = ow.follower
    assert not f.seen()
    walk(ow, RIGHT)
    assert f.seen() and f.tile == (5, 5)
    walk(ow, RIGHT, DOWN)
    assert f.tile == (7, 5) and f.facing == RIGHT
    walk(ow, DOWN)
    assert f.tile == (7, 6) and f.facing == DOWN
    walk(ow, UP)                                 # past each other
    assert ow.game.state.tile == (7, 6) and f.tile == (7, 7)


def test_it_keeps_time_with_the_player(ow):
    walk(ow, RIGHT, RIGHT)
    ow.handle(SimpleNamespace(held={RIGHT}, pressed=set()))
    for _ in range(3):
        ow.update()
        assert ow._player_px()[0] - ow.follower.px()[0] == TILE


def test_nobody_follows_unless_asked_to(ow):
    walk(ow, RIGHT)
    ow.game.manifest["features"]["follower"] = False
    assert not ow.follower.seen()
    ow.game.manifest["features"]["follower"] = True
    ow.map.props["follower"] = False
    assert not ow.follower.seen()
    del ow.map.props["follower"]
    ow.game.state.party[0].current_hp = 0
    assert not ow.follower.seen()


def test_out_of_sight_on_a_bike_and_back_after_it(ow):
    walk(ow, RIGHT)
    ow.game.state.bike = "low"
    assert not ow.follower.seen()
    walk(ow, RIGHT, RIGHT)
    ow.game.state.bike = ""
    assert not ow.follower.seen()                # beside the player
    walk(ow, RIGHT)
    assert ow.follower.seen() and ow.follower.tile == (8, 5)


def test_across_a_seamless_edge_and_through_a_door(ow):
    walk(ow, RIGHT)
    ow._cross_to(ow.map, (1, 5))
    assert ow.follower.tile == (0, 5)
    ow.load_map(ow.map.id, (3, 3))
    assert ow.follower.tile == (3, 3) and not ow.follower.seen()


def test_talking_to_it(ow):
    g, mon = ow.game, ow.game.state.party[0]
    walk(ow, RIGHT)
    g.state.facing = LEFT
    ow.handle(SimpleNamespace(held=set(), pressed={A}))
    assert isinstance(g.top, DialogScene) and ow.follower.facing == RIGHT
    g.pop()
    said = set()
    for hp, status, liking in ((mon.max_hp, None, 0), (mon.max_hp, None, 100),
                               (mon.max_hp, None, 180), (mon.max_hp, None, 255),
                               (1, None, 255), (mon.max_hp, "burn", 255)):
        mon.current_hp, mon.status, mon.friendship = hp, status, liking
        said.add(ow.follower.mood())
    assert len(said) == 6 and all(s.startswith(mon.name) for s in said)


def test_a_partner_walks_along_instead(ow):
    g = ow.game
    ow.start_script([{"partner": {"name": "Cheryl", "party": "patrat:5",
                                  "talk": "Stay close!"}}])
    g.manifest["features"]["follower"] = False
    walk(ow, RIGHT)
    assert ow.follower.seen() and ow.follower.mon is None
    g.state.facing = LEFT
    ow._interact()
    assert g.top.pages[0][0].startswith("Stay close")
    g.pop()
    ow.start_script([{"partner": None}])
    assert not ow.follower.seen()


def test_others_leave_it_room_or_send_it_aside(ow):
    walk(ow, RIGHT)
    n = SimpleNamespace(map_id=ow.map.id, tile=(4, 5))
    assert not ow._free_step(n, RIGHT)
    ow.follower.make_way([(1, 1)])
    assert ow.follower.seen()
    ow.follower.make_way([(5, 5)])
    assert not ow.follower.seen()
    assert ow.nav.canonical(Pos(ow.map.id, 5, 5, 0))


@pytest.mark.parametrize("shiny", [False, True])
def test_it_is_drawn_with_and_without_a_sheet(ow, shiny, tmp_path):
    g, surf = ow.game, pygame.Surface((1024, 768))
    g.state.party[0].shiny = shiny
    for d in (RIGHT, UP, LEFT, DOWN):
        walk(ow, d)
        ow.draw(surf)
    (tmp_path / "followers").mkdir()
    pygame.image.save(pygame.Surface((64, 64)),
                      str(tmp_path / "followers" / "patrat.png"))
    root, g.assets.root = g.assets.root, str(tmp_path)
    ow.draw(surf)
    img = ow.follower.image(ow)
    g.assets.root = root
    assert img.get_size() == (TILE, TILE)


def test_the_linter_knows_followers(tmp_path):
    from pkmn.cli.lint import Lint
    from pkmn.data.repository import GameData
    lint = Lint.__new__(Lint)
    lint.dir, lint.data, said = str(tmp_path), GameData("game/data"), []
    lint.warn = lambda where, text: said.append(where)
    lint.check_followers()
    (tmp_path / "followers").mkdir()
    for n in ("pikachu.png", "pikachu-shiny.png", "pikachoo.png"):
        (tmp_path / "followers" / n).write_bytes(b"")
    lint.check_followers()
    assert said == ["followers/pikachoo.png"]
