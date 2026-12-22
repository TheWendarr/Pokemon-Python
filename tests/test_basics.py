"""Ice and spin tiles, poison on the road, the cost of whiting out and the
trainer card."""
import json
import os
import re
import shutil
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.cli.lint import Lint  # noqa: E402
from pkmn.data.repository import GameData  # noqa: E402
from pkmn.game.battle_scene import BattleScene  # noqa: E402
from pkmn.game.battle_timeline import whiteout_loss  # noqa: E402
from pkmn.game.config import A, B, DOWN, RIGHT  # noqa: E402
from pkmn.game.menus.card import badge_order, TrainerCardScene  # noqa: E402
from pkmn.game.menus.pause import PauseScene  # noqa: E402
from pkmn.game.nav import Pos  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.state import GameState  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")
KINDS = {"#": {"blocked": True}, ".": {}, "i": {"ice": True},
         ">": {"spin_right": True}, "v": {"spin_down": True},
         "<": {"spin_left": True}, "^": {"spin_up": True},
         "o": {"spin_stop": True}}


@pytest.fixture
def ow():
    """An empty field; `lay` puts rows of tiles down from (5, 5) on, where
    the player stands facing right."""
    g = Game(headless=True, seed=5)
    g.daynight = "day"
    o = OverworldScene(g)
    g.push(o)
    m = o.map
    m.npcs, m.trainers, m.things, m.triggers = [], [], [], []
    m.warps, m.signs, m.connections = {}, {}, {}
    m.elev_layer = None
    o.people, o.scripts, o._encounters = {}, {}, {}

    def lay(*rows):
        def at(x, y, z=0):
            if 0 <= y - 5 < len(rows) and 0 <= x - 5 < len(rows[0]):
                return KINDS[rows[y - 5][x - 5]]
            return {"blocked": True}
        m._merged = at
    o.lay = lay
    lay("." * 12)
    g.state.tile, g.state.facing = (5, 5), RIGHT
    yield o
    pygame.quit()


def tap(ow, key):
    """One step's worth of holding a key, then hands off until at rest."""
    ow.game.state.facing = key
    ow.turn_cool = 0
    ow.handle(SimpleNamespace(held={key}, pressed=set()))
    n = 0
    while ow.moving:
        ow.update()
        n += 1
        assert n < 2000
    return ow.game.state.tile


def test_ice_slides_to_the_wall_or_the_end(ow):
    ow.lay(".iiii#", ".iii..")
    nav, at = ow.nav, Pos(ow.map.id, 5, 5)
    assert {d: p.tile for d, _s, p in nav.neighbours(at)} == {
        "right": (9, 5), "down": (5, 6)}
    assert tap(ow, RIGHT) == (9, 5) and ow._glide is None
    assert tap(ow, DOWN) == (9, 6)               # off the ice: one step
    ow.game.state.tile = (5, 6)
    assert tap(ow, RIGHT) == (9, 6)              # onto plain floor, and rest


def test_spin_tiles_turn_and_stop(ow):
    ow.lay(".>..v.",
           "####..",
           "...o<.")
    assert tap(ow, RIGHT) == (8, 7)
    assert ow.game.state.facing == "left"
    ow.game.state.tile = (5, 5)
    got = {d: p.tile for d, _s, p in ow.nav.neighbours(Pos(ow.map.id, 5, 5))}
    assert got == {"right": (8, 7)}


def test_a_loop_of_spin_tiles_lets_go(ow):
    ow.lay(".>v",
           ".^<")
    end = tap(ow, RIGHT)
    assert end in ((6, 5), (7, 5), (7, 6), (6, 6)) and ow._glide is None
    got = {d: p.tile for d, _s, p in ow.nav.neighbours(Pos(ow.map.id, 5, 5))}
    assert got["right"] == end


def test_a_warp_on_the_ice_takes_you(ow):
    ow.lay(".iiiii")
    ow.map.warps = {(7, 5): SimpleNamespace(to_map=ow.map.id, to_tile=(5, 5),
                                            facing="")}
    assert tap(ow, RIGHT) == (7, 5) and ow.fade_out is not None
    got = [p.tile for _d, _s, p in ow.nav.neighbours(Pos(ow.map.id, 5, 5))]
    assert got == [(7, 5)]


def test_spinning_is_drawn(ow):
    ow.lay(".>.....")
    ow.handle(SimpleNamespace(held={RIGHT}, pressed=set()))
    seen = set()
    while ow.moving:
        ow.update()
        seen.add(ow._sprite_facing())
    assert seen == {"up", "down", "left", "right"}
    ow.draw(pygame.Surface((1024, 768)))


def poisoned(ow, hp):
    st = ow.game.state
    st.party[0].status, st.party[0].current_hp = "poison", hp
    st.steps = 0
    return st.party[0]


def test_poison_hurts_every_fourth_step(ow):
    mon = poisoned(ow, 3)
    for _ in range(8):
        ow._on_arrive()
    assert mon.current_hp == 3                   # off unless asked for
    ow.game.manifest["settings"] = {"ruleset": "gen4"}
    ow.game.state.steps = 0
    for _ in range(4):
        ow._on_arrive()
    assert mon.current_hp == 2 and mon.status == "poison"
    assert ow.wince_t == 0 and ow.script is None
    ow.draw(pygame.Surface((1024, 768)))
    for _ in range(4):
        ow._on_arrive()
    assert mon.current_hp == 1 and mon.status is None
    assert ow.game.top is not ow                 # it says so


def test_a_harsh_map_wears_the_party_down(ow):
    st = ow.game.state
    del st.party[1:]
    walker = st.party[0]
    for name in ("sandshrew", "patrat", "patrat", "patrat"):
        st.party.append(ow.wild.make(name, 20))
    _, rock, cloaked, egg, down = st.party
    cloaked.ability, egg.egg, down.current_hp = "overcoat", 9999, 0
    walker.ability = "run-away"

    def walk(n):
        st.steps = 0
        for _ in range(n):
            ow._on_arrive()
    walk(12)
    assert walker.current_hp == walker.max_hp          # off by default
    ow.map.props["step_damage"] = 12
    before = [m.current_hp for m in st.party]
    walk(11)
    assert [m.current_hp for m in st.party] == before and ow.wince_t is None
    ow._on_arrive()
    assert walker.current_hp == before[0] - max(1, walker.max_hp // 16)
    assert [m.current_hp for m in st.party[1:]] == before[1:]
    assert ow.wince_t == 0
    ow.draw(pygame.Surface((1024, 768)))
    walk(12 * 40)
    assert walker.current_hp == 1 and ow.game.top is ow
    st.weather[ow.map.id] = "hail"
    walk(12)
    assert rock.current_hp < rock.max_hp


def test_the_right_item_ends_the_wear(ow):
    st = ow.game.state
    mon = st.party[0]
    ow.map.props.update(step_damage=1, step_damage_item="go-goggles")

    def step():
        before, ow.wince_t = mon.current_hp, None
        ow._on_arrive()
        return before - mon.current_hp
    mon.ability = "run-away"
    assert step() > 0
    st.bag["go-goggles"] = 1
    assert step() == 0 and ow.wince_t is None
    st.bag["go-goggles"] = 0
    assert step() > 0


def test_step_damage_in_the_editor(tmp_path):
    folder = tmp_path / "game"
    shutil.copytree("examples/isleton", folder)
    tmx = next((folder / "maps").glob("*.tmx"))
    text = tmx.read_text()

    def lint(value, name="step_damage"):
        prop = f'<property name="{name}" value="{value}"/>'
        tmx.write_text(re.sub(
            r"<map[^>]*>", lambda m: f"{m[0]}<properties>{prop}</properties>",
            text, count=1))
        got = Lint(str(folder), GameData("game/data"))
        got.run()
        return [e for e in got.errors + got.warnings if tmx.stem in e]
    fine = lint(12)
    assert len(lint("often")) == len(fine) + 1
    assert lint("go-goggles", "step_damage_item") == fine
    assert len(lint("gogles", "step_damage_item")) == len(fine) + 1


def test_what_whiting_out_costs(ow):
    g, st = ow.game, ow.game.state
    st.party[0].level, st.money = 20, 1000
    assert whiteout_loss(g) == 0
    g.manifest["settings"] = {"whiteout_loss": True}
    assert whiteout_loss(g) == 160
    st.badges = {str(i) for i in range(5)}
    assert whiteout_loss(g) == 1000              # 1200, but that's all there is
    st.badges = {str(i) for i in range(12)}
    st.money = 10 ** 6
    assert whiteout_loss(g) == 2400


@pytest.mark.parametrize("wild,words", [(True, "dropped"), (False, "paid")])
def test_losing_a_battle_takes_the_money(ow, wild, words):
    g, st = ow.game, ow.game.state
    g.manifest["settings"] = {"whiteout_loss": True}
    st.money = 5000
    cost = whiteout_loss(g)
    b = BattleScene(g, [ow.wild.make("patrat", 5)], wild=wild,
                    trainer_name=None if wild else "Joey")
    g.push(b)
    b.steps.clear()
    b.eng.winner = "p2"
    b._queue_post_battle()
    assert st.money == 5000 - cost > 0
    text = " ".join(ln for s in b.steps for ln in s.get("lines", []))
    assert words in text and f"${cost}" in text


def test_the_card(ow):
    g, st = ow.game, ow.game.state
    assert 0 < st.trainer_id < 65536 and len(st.started) == 10
    back = GameState.from_dict(st.data, json.loads(json.dumps(st.to_dict())))
    assert (back.trainer_id, back.started) == (st.trainer_id, st.started)
    old = st.to_dict()
    del old["trainer_id"], old["started"]
    a, b = (GameState.from_dict(st.data, old) for _ in range(2))
    assert a.trainer_id == b.trainer_id > 0 and a.started == ""
    assert "CARD" not in PauseScene(g).OPTIONS
    g.manifest["features"] = {"trainer_card": True}
    assert "CARD" in PauseScene(g).OPTIONS
    g.manifest["badges"] = ["coal", "forest"]
    st.badges = {"forest", "extra"}
    assert badge_order(g)[:4] == ["coal", "forest", "extra", ""]
    assert len(badge_order(g)) == 8
    st.vars["card_stars"] = 9
    card = TrainerCardScene(g)
    g.push(card)
    surf = pygame.Surface((1024, 768))
    card.draw(surf)
    card.handle(SimpleNamespace(pressed={A}))
    assert card.back
    card.draw(surf)
    card.handle(SimpleNamespace(pressed={B}))
    assert g.top is ow
