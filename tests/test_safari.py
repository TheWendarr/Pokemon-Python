"""The Safari Zone: the visit, and battles with balls, bait and mud."""
import json
import os
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.game import safari  # noqa: E402
from pkmn.game.battle_scene import BattleScene  # noqa: E402
from pkmn.game.config import A, DOWN, RIGHT  # noqa: E402
from pkmn.game.menus.choice import ChoiceScene  # noqa: E402
from pkmn.game.menus.pause import PauseScene  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.safari import SafariBattle, stage  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.state import GameState  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


@pytest.fixture
def ow():
    """An empty open field, part of the zone: the player at (5, 5)."""
    g = Game(headless=True, seed=5)
    g.daynight = "day"
    o = OverworldScene(g)
    g.push(o)
    m = o.map
    m.npcs, m.trainers, m.things, m.triggers = [], [], [], []
    m.warps, m.signs, m.connections = {}, {}, {}
    m._merged = lambda x, y, z=0: {} if m.in_bounds(x, y) else {"blocked": True}
    m.elev_layer = None
    m.props["safari"] = True
    o.people, o.scripts = {}, {}
    o._encounters = {m.id: {"land": [
        {"species": "patrat", "min": 5, "max": 5, "flee": 0}]}}
    st = g.state
    st.tile, st.facing = (5, 5), RIGHT
    o.start_script([{"safari": {"balls": 3, "steps": 4}}])
    st.repel_steps = 10 ** 6
    yield o
    pygame.quit()


def press(g, *keys):
    for k in keys:
        g.top.handle(SimpleNamespace(held=set(), pressed={k}))


def to_menu(g, limit=3000):
    """Run the battle until it wants a choice; False once it is over."""
    b = g.top
    for _ in range(limit):
        if g.top is not b:
            return False
        if b.mode == "menu":
            return True
        press(g, A)
        g.tick()
    raise AssertionError("stuck")


def battle(ow, **kw):
    ow.wild.meet(ow.wild.make("patrat", 5))
    b = ow.game.top
    for k, v in kw.items():
        setattr(b, k, v)
    assert to_menu(ow.game)
    return b


def never(b):
    """No ball works from here on."""
    b.eng._do_catch = lambda side, action, events: None


def test_stages():
    assert [stage(n) for n in (-6, -2, 0, 1, 6)] == [0.25, 0.5, 1, 1.5, 4]


def test_only_a_visit_makes_battles_different(ow):
    assert ow.wild.roll("land")
    b = ow.game.top
    assert isinstance(b, SafariBattle) and b.flee_rate == 0
    assert b._menu_items() == ["BALL", "BAIT", "MUD", "RUN"]
    ow.game.scenes.pop()
    ow.game.state.safari = {}
    assert ow.wild.roll("land")
    assert type(ow.game.top) is BattleScene


def test_bait_and_mud(ow):
    b = battle(ow, flee_rate=0)
    b._pick_menu("BAIT")
    assert b.flee_stage == -1 and b.catch_stage in (-1, 0)
    assert to_menu(ow.game)
    b.catch_stage = b.flee_stage = 0
    b._pick_menu("MUD")
    assert b.catch_stage == 1 and b.flee_stage in (0, 1)
    for _ in range(9):
        b._shift("catch_stage", 1)
    assert b.catch_stage == 6


def test_mud_makes_catching_likelier(ow):
    eng = battle(ow, flee_rate=0).eng

    def shakes(mult):
        eng.catch_mult, eng.parties["p2"][0].state.current_hp = mult, 12
        n = 0
        for _ in range(300):
            ev = []
            from pkmn.battle.state import CatchAction
            eng._do_catch("p1", CatchAction("safari-ball"), ev)
            n += eng.caught_pokemon is not None
            eng.caught_pokemon = None
        return n
    assert shakes(0.25) < shakes(4)


def test_it_can_flee(ow):
    b = battle(ow)
    b.flee_rate = 255
    b._pick_menu("BAIT")                         # half as likely at least
    b.flee_stage, b.flee_rate = 0, 255
    if not b.eng.over:
        assert to_menu(ow.game)
        b._pick_menu("BALL")
    assert b.eng.over and not to_menu(ow.game)
    assert ow.game.last_battle in ("escaped", "caught")


def test_a_catch_costs_a_ball_of_the_visit(ow):
    g, st = ow.game, ow.game.state
    n, bag = len(st.party) + len(st.pc), dict(st.bag)
    b = battle(ow, flee_rate=0)
    b.eng.rng.randint = lambda a, c: a           # the lowest roll: caught
    b._pick_menu("BALL")
    assert not to_menu(g)
    del b.eng.rng.randint
    assert st.safari["balls"] == 2 and st.bag == bag
    assert len(st.party) + len(st.pc) == n + 1 and "patrat" in st.caught
    assert (st.party + list(st.pc))[-1].ball == "safari-ball" \
        or any(m.ball == "safari-ball" for m in st.party)


def test_out_of_balls_ends_the_visit(ow):
    g, st = ow.game, ow.game.state
    st.safari["balls"], st.tile = 1, (9, 9)
    b = battle(ow, flee_rate=0)
    never(b)
    b._pick_menu("BALL")
    assert not to_menu(g)
    for _ in range(600):
        if g.top is ow and ow.script is None:
            break
        if g.top is not ow:
            press(g, A)
        g.tick()
    assert st.safari == {} and st.tile == (5, 5)


def test_the_steps_run_out(ow):
    g, st = ow.game, ow.game.state
    for i in range(3):
        ow._on_arrive()
    assert st.safari["steps"] == 1 and g.top is ow
    st.tile = (8, 8)
    ow._on_arrive()
    assert g.top is not ow
    for _ in range(600):
        if g.top is ow and ow.script is None:
            break
        if g.top is not ow:
            press(g, A)
        g.tick()
    assert st.safari == {} and st.tile == (5, 5)


def test_no_limit_and_leaving_the_zone(ow):
    st = ow.game.state
    safari.begin(st, {"steps": 0})
    for _ in range(5):
        ow._on_arrive()
    assert st.safari["steps"] == -1 and safari.status(st) == ["Balls 30"]
    back = GameState.from_dict(st.data, json.loads(json.dumps(st.to_dict())))
    assert back.safari == st.safari
    outside = SimpleNamespace(props={})
    safari.left(st, outside, ow.map)             # on the way in
    assert st.safari
    safari.left(st, ow.map, outside)
    assert not st.safari


def test_retiring(ow):
    g, st = ow.game, ow.game.state
    st.tile = (7, 7)
    g.push(PauseScene(g))
    g.top.draw(pygame.Surface((1024, 768)))
    while g.top.OPTIONS[g.top.cursor] != "RETIRE":
        press(g, DOWN)
    press(g, A)
    assert isinstance(g.top, ChoiceScene)
    press(g, A)
    for _ in range(100):
        g.tick()
    assert g.top is ow and not st.safari and st.tile == (5, 5)
    assert "RETIRE" not in PauseScene(g).OPTIONS


def test_running_away_and_drawing(ow):
    b = battle(ow, flee_rate=0)
    b.draw(pygame.Surface((1024, 768)))
    assert not b.revealed["p1"]
    b._pick_menu("RUN")
    assert not to_menu(ow.game) and ow.game.state.safari["balls"] == 3


def test_a_zone_map_without_a_table_of_its_own(ow):
    ow._encounters = {}                          # something from a "*" table
    ow.wild.meet(ow.wild.make("patrat", 5))
    assert ow.game.top.flee_rate == safari.FLEE


def test_the_full_pause_menu_fits_the_screen(ow):
    g = ow.game
    p = PauseScene(g)
    p.OPTIONS = p.OPTIONS[:-1] + ("BADGES", "MAP", "PHONE", "FLY", "CLOSE")
    p.cursor = len(p.OPTIONS) - 1
    for _ in range(20):
        p.update()
    surf = pygame.Surface((1024, 768))
    p.draw(surf)
    assert len(p.OPTIONS) >= 10
    assert not any(surf.get_at((x, 767))[:3] != (0, 0, 0)
                   for x in range(600, 1024, 8))
