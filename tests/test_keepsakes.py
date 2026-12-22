"""Obedience, Pokerus, ribbons, Seals and Ball Capsules."""
import json
import os
import random
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.battle.engine import BattleEngine  # noqa: E402
from pkmn.battle.events import E  # noqa: E402
from pkmn.battle.state import MoveAction  # noqa: E402
from pkmn.cli.lint import Lint  # noqa: E402
from pkmn.core import obedience, pokerus  # noqa: E402
from pkmn.core.pokemon import PokemonState  # noqa: E402
from pkmn.game import ribbons, seals  # noqa: E402
from pkmn.game.battle_scene import BattleScene  # noqa: E402
from pkmn.game.config import A, B, DOWN, RIGHT, UP  # noqa: E402
from pkmn.game.menus import ShopScene, SummaryScene  # noqa: E402
from pkmn.game.menus.pause import PauseScene  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.script import ScriptRunner, eval_condition  # noqa: E402
from pkmn.game.state import GameState  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


@pytest.fixture
def game():
    g = Game(headless=True, seed=5)
    o = OverworldScene(g)
    g.push(o)
    o.map.triggers = []
    g.state.party = [mon(g, "pidgey", 20)]
    yield g
    pygame.quit()


def mon(g, species, level=20, **kw):
    kw.setdefault("moves", ["tackle", "growl"])
    return PokemonState.generate(g.state.data, species, level,
                                 rng=random.Random(3), **kw)


def press(scene, *keys):
    for k in keys:
        scene.handle(SimpleNamespace(pressed={k}, held=set()))


def run(g, *steps):
    ScriptRunner(g, g.overworld(), list(steps)).advance()


# ── obedience ────────────────────────────────────────────────────────
def test_caps():
    assert [obedience.cap(True, n) for n in (0, 1, 2, 4, 6, 8, 12)] \
        == [10, 10, 30, 50, 70, None, None]
    assert obedience.cap(False, 0) is None
    assert obedience.cap([15, 40], 1) == 40 and obedience.cap([15], 1) is None


def test_the_further_above_the_worse():
    rng = random.Random(1)

    def obeys(level):
        return sum(obedience.decide(level, 30, rng, can_sleep=True) == "obey"
                   for _ in range(500))
    assert obeys(30) == 500 > obeys(35) > obeys(100)
    seen = {obedience.decide(90, 30, rng, can_sleep=True) for _ in range(500)}
    assert seen == {"obey", "other", "nap", "hurt", "loaf"}
    assert "nap" not in {obedience.decide(90, 30, rng, can_sleep=False)
                         for _ in range(500)}


def test_only_the_traded_refuse(game):
    def refusals(ot, cap):
        n = 0
        for seed in range(40):
            p = mon(game, "machamp", 60, moves=["tackle", "growl"])
            p.ot = ot
            eng = BattleEngine(game.data, [p], [mon(game, "snorlax", 60)],
                               rng=random.Random(seed))
            eng.obey_cap = cap
            ev = eng.submit_turn(MoveAction("tackle"), MoveAction("growl"))
            n += any(e.type == E.DISOBEYED for e in ev)
        return n
    assert refusals("Kim", 10) > 15
    assert refusals("", 10) == refusals("Kim", None) == refusals("Kim", 60) == 0


def test_the_ruleset_turns_it_on(game):
    foe = mon(game, "rattata", 3)
    assert BattleScene(game, [foe], wild=True).eng.obey_cap is None
    game.manifest["settings"] = {"ruleset": "gen4"}
    assert BattleScene(game, [foe], wild=True).eng.obey_cap == 10
    game.state.badges = set("abcdefgh")
    assert BattleScene(game, [foe], wild=True).eng.obey_cap is None


# ── Pokerus ──────────────────────────────────────────────────────────
def test_the_virus_goes_round(game):
    party = [mon(game, "pidgey") for _ in range(4)]
    assert pokerus.infect(party[1], 6) and not pokerus.infect(party[1], 2)
    assert party[1].pokerus == [6, 3]
    rng = random.Random(2)
    while not party[0].pokerus:
        pokerus.after_battle(party, rng)
    assert party[2].pokerus == [6, 3] and not party[3].pokerus
    pokerus.days_passed(party, 2)
    assert pokerus.contagious(party[1])
    pokerus.days_passed(party, 9)
    assert party[1].pokerus == [6, 0] and not pokerus.contagious(party[1])
    assert not pokerus.infect(party[1], 2)       # once is enough
    again = PokemonState.from_dict(party[1].to_dict(), game.data)
    assert again.pokerus == [6, 0]


def test_twice_the_effort(game):
    for had, evs in (([], 2), ([6, 3], 4), ([6, 0], 4)):
        p = mon(game, "pidgey")
        p.pokerus = had
        BattleScene._award_evs(p, {"speed": 2})
        assert p.evs["speed"] == evs


def test_gone_with_the_days(game):
    ow, p = game.overworld(), game.state.party[0]
    p.pokerus = [6, 3]
    game.today = lambda: 100
    ow._new_day()
    assert eval_condition({"pokerus": True}, game.state)
    game.today = lambda: 103
    ow._new_day()
    assert p.pokerus == [6, 0]
    assert eval_condition({"pokerus": False}, game.state)


# ── ribbons ──────────────────────────────────────────────────────────
def test_ribbons(game):
    st = game.state
    st.party.append(mon(game, "onix"))
    run(game, {"ribbon": "effort"}, {"ribbon": "effort"},
        {"ribbon": {"id": "champion", "who": "party"}})
    assert [m.ribbons for m in st.party] == [["effort", "champion"],
                                             ["champion"]]
    again = PokemonState.from_dict(st.party[0].to_dict(), game.data)
    assert again.ribbons == ["effort", "champion"]
    s = SummaryScene(game, st.party[0])
    press(s, RIGHT, RIGHT, RIGHT, DOWN)
    s.draw(pygame.Surface((1024, 768)))
    assert s.page == 3 and s.ribbon == 1
    st.party[0].ribbons = []
    assert len(SummaryScene(game, st.party[0])._PAGES) == 3


def test_what_the_lead_must_be(game):
    st, p = game.state, game.state.party[0]
    p.evs = dict.fromkeys(p.evs, 85)
    p.friendship, p.ribbons = 255, ["effort"]
    for need, ok in (({"evs": 510}, True), ({"friendship": 255}, True),
                     ({"level": 21}, False), ({"species": "pidgey"}, True),
                     ({"ribbon": "effort", "level": 20}, True),
                     ({"ribbon": "royal"}, False)):
        assert eval_condition({"lead": need}, st) is ok, need


def test_own_ribbons():
    table = ribbons.known({"ribbons": {"harbor": {"text": "Salty."},
                                       "effort": {"color": "#112233"}}})
    assert table["harbor"]["name"] == "Harbor Ribbon"
    assert table["effort"] == {**ribbons.RIBBONS["effort"], "color": "#112233"}


# ── Seals ────────────────────────────────────────────────────────────
def test_decorating_a_capsule(game):
    st = game.state
    assert "SEALS" not in PauseScene(game).OPTIONS
    run(game, {"give_seals": {"star-yellow": 2, "letter-a": 1}})
    assert "SEALS" in PauseScene(game).OPTIONS
    s = seals.SealScene(game)
    s._decorate()
    press(s, A)                                   # the star: to the ball
    for _ in range(12):
        s.handle(SimpleNamespace(pressed=set(), held={UP}))
    press(s, A)
    assert st.seals["capsules"][0] == [["star-yellow", 0, -0.42]]
    assert st.seals["case"] == {"star-yellow": 1, "letter-a": 1}
    s.draw(pygame.Surface((1024, 768)))
    press(s, B, RIGHT, A)                         # and off again
    assert st.seals["capsules"][0] == []
    assert st.seals["case"]["star-yellow"] == 2 and s.mode == "case"


def test_eight_places(game):
    seals.give(game.state, {"heart-red": 20})
    s = seals.SealScene(game)
    s._decorate()
    press(s, *[A] * 12)
    assert len(s.placed) == 8 and game.state.seals["case"]["heart-red"] == 12


def test_attached_and_saved(game):
    st = game.state
    st.party.append(mon(game, "onix"))
    seals.give(st, ["heart-red"])
    st.seals["capsules"][2] = [["heart-red", 0.1, 0.2]]
    s = seals.SealScene(game)
    s.at = 2
    for i in (0, 1):                              # moves from one to the next
        s._attach()
        game.top.on_pick(i)
    assert [m.capsule for m in st.party] == [0, 3]
    st = GameState.from_dict(st.data, json.loads(json.dumps(st.to_dict())))
    assert seals.on_ball(st, st.party[1]) == [["heart-red", 0.1, 0.2]]
    assert seals.on_ball(st, st.party[0]) == []


def test_bursts_when_sent_out(game):
    st = game.state
    seals.give(st, {})
    st.seals["capsules"][0] = [[i, 0.3, -0.3] for i in
                               ("heart-red", "line-blue", "letter-q")]
    st.party[0].capsule = 1
    scene = BattleScene(game, [mon(game, "rattata", 3)], wild=True)
    seen = 0
    for _ in range(900):
        scene.update()
        if scene.bursts:
            seen += 1
            scene.draw(game.canvas)
    assert seen > seals.LIFE and not scene.bursts


def test_every_seal_bursts(game):
    for sid in seals.SEALS:
        b = seals.Burst([[sid, 0, 0]], font=game.assets.font_big)
        surf, drew = pygame.Surface((400, 400)), False
        while not b.done:
            b.update()
            b.draw(surf, (200, 200))
        drew = pygame.transform.average_color(surf)[:3] != (0, 0, 0) \
            or pygame.mask.from_threshold(surf, (0, 0, 0), (1, 1, 1)).count() \
            < 400 * 400
        assert drew, sid


def test_shops_sell_them(game):
    game.state.money = 500
    s = ShopScene(game, ["star-yellow", "potion"], {"star-yellow": 80})
    press(s, A, A)
    assert game.state.seals["case"] == {"star-yellow": 1}
    assert game.state.money == 420 and "star-yellow" not in game.state.bag
    s.draw(pygame.Surface((1024, 768)))


# ── the linter ───────────────────────────────────────────────────────
def test_lint(tmp_path):
    lint = Lint.__new__(Lint)
    errors = []
    lint.err = lambda where, msg: errors.append(msg)
    lint.warn = lambda where, msg: None
    lint.manifest, lint.maps, lint.data = {}, {}, None
    lint.scripts = {"s": [
        {"ribbon": "effort"}, {"ribbon": "nope"}, {"weather": "rain"},
        {"weather": "drizzle"}, {"give_seals": {"heart-red": 2, "heart-x": 1}},
        {"shop": {"items": ["heart-red"]}}]}
    lint.check_scripts()
    assert len(errors) == 3
