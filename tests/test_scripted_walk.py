"""Scenes that move people about: `move_player`, `camera`, and `move_npc`
with `around`."""
import os
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.game.config import B, LOGICAL_W, RIGHT, TILE  # noqa: E402
from pkmn.game.events import Event  # noqa: E402
from pkmn.game.nav import Pos  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.people import Npc  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


@pytest.fixture
def ow():
    """An open field, bigger than the screen, with a wall down x = 8 that
    has one gap, at y = 2. Player at (5, 5), Ann at (11, 5)."""
    g = Game(headless=True, seed=5, mute=True, daynight="day")
    o = OverworldScene(g)
    g.push(o)
    m = o.map
    m.npcs, m.trainers, m.things, m.triggers, m.areas = [], [], [], [], []
    m.warps, m.signs, m.connections = {}, {}, {}
    m.width, m.height = 40, 30
    m._merged = lambda x, y, z=0: {"blocked": True} if x == 8 and y != 2 \
        or not (0 <= x < 40 and 0 <= y < 30) else {}
    m.elev_layer = None
    ann = Npc(SimpleNamespace(name="Ann", tile=(11, 5), facing="down", sprite="npc",
                              dialog=[], script="", move="", range=1))
    o.people, o.scripts, o.script = {m.id: [ann]}, {}, None
    g.state.tile, g.state.facing = (5, 5), RIGHT
    o.follower.tuck()
    yield o
    pygame.quit()


def play(o, event, frames=600):
    """Run a script to its end; the frames it took."""
    o.start_script(event.build())
    for n in range(frames):
        if o.script is None:
            return n
        o.update()
    raise AssertionError("the script never ended")


def test_the_player_walks_round_the_wall_and_turns(ow):
    ow.start_script(Event().move_player((11, 6), "up").set_flag("there").build())
    seen = set()
    for _ in range(600):
        if ow.script is None:
            break
        seen.add(ow.game.state.tile)
        ow.update()
    st = ow.game.state
    assert st.tile == (11, 6) and st.facing == "up" and "there" in st.flags
    assert (8, 2) in seen and (11, 5) not in seen       # the gap; not through Ann
    assert ow.led is None and not ow.moving


def test_nothing_happens_on_a_scripted_walk(ow):
    st = ow.game.state
    ow.map.warps = {(6, 5): SimpleNamespace(to_map="elsewhere", to_tile=(0, 0))}
    ow.map.triggers = [SimpleNamespace(when="step", tile=(7, 5), script="x",
                                       time="", unless_flag="")]
    ow.scripts = {"x": [{"set_flag": "stepped"}]}
    steps = st.steps
    play(ow, Event().move_player((7, 5)))
    assert st.tile == (7, 5) and st.steps == steps
    assert "stepped" not in st.flags and ow.fade_out is None


def test_holding_b_does_not_hurry_a_scene(ow):
    ow.start_script(Event().move_player((7, 5)).build())
    ow.handle(SimpleNamespace(held={B}, pressed=set()))
    assert not ow._running


def test_already_there_or_no_way_there(ow):
    st = ow.game.state
    assert play(ow, Event().move_player((5, 5), "left")) == 0
    assert st.facing == "left"
    ow.map._merged = lambda x, y, z=0: {"blocked": True} if x == 8 else {}
    assert play(ow, Event().move_player((12, 5), "down")) == 0      # put there
    assert st.tile == (12, 5) and st.facing == "down"


def test_an_npc_goes_around(ow):
    ann = ow.find_npc("Ann")
    ow.game.state.tile = (8, 2)                 # the player fills the gap
    ow.start_script(Event().move_npc("Ann", (5, 5), around=True).build())
    assert ann.path[0] == (10, 5)               # no way round: straight there
    ow.script, ann.path = None, []
    ow.game.state.tile = (10, 5)
    play(ow, Event().move_npc("Ann", (6, 5), around=True))
    assert ann.tile == (6, 5)


def test_an_npc_who_is_there_already_does_not_stop_the_script(ow):
    play(ow, Event().move_npc("Ann", (11, 5)).set_flag("on"))
    assert "on" in ow.game.state.flags


def test_the_view_slides_away_and_back(ow):
    ow.game.state.tile = (20, 15)
    home = ow._camera()
    ow.start_script(Event().camera((25.5, 15), 20).move_player((18, 15))
                    .wait(5).camera(frames=10).build())
    for _ in range(20):
        ow.update()
    x, y = ow._camera()
    assert (x - home[0], y - home[1]) == (int(5.5 * TILE), 0)
    for _ in range(30):                         # held while the player walks
        ow.update()
    assert ow.game.state.tile == (18, 15) and ow.view is None
    assert ow._camera() == (home[0] - 2 * TILE, home[1])


def test_a_held_view_ends_with_its_script_and_with_the_map(ow):
    ow.start_script(Event().camera((25, 15), 0).wait(3).build())
    assert ow._camera() == (25 * TILE - LOGICAL_W // 2 + TILE // 2, ow._camera()[1])
    for _ in range(5):
        ow.update()
    assert ow.script is None and ow.view is None
    ow.look_at((25, 15), 0)
    ow.load_map(ow.map.id, (3, 3))
    assert ow.view is None


def test_way_keeps_off_warps_and_off_what_it_is_told_to(ow):
    way = ow.nav.way(Pos(ow.map.id, 5, 5), Pos(ow.map.id, 7, 5))
    assert [d for d, _p in way] == ["right", "right"]
    ow.map.warps = {(6, 5): None}
    assert len(ow.nav.way(Pos(ow.map.id, 5, 5), Pos(ow.map.id, 7, 5))) == 4
    assert len(ow.nav.way(Pos(ow.map.id, 5, 5), Pos(ow.map.id, 6, 5))) == 1
    assert ow.nav.way(Pos(ow.map.id, 5, 5), Pos(ow.map.id, 9, 2),
                      avoid=((8, 2),)) is None
