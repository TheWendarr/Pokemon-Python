"""Evolution conditions, friendship, EXP sharing and learning moves."""
import json
import os
import random
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.battle.engine import SwitchAction  # noqa: E402
from pkmn.core import evolution, friendship  # noqa: E402
from pkmn.core.evolution import Surroundings  # noqa: E402
from pkmn.core.experience import battle_exp, exp_total  # noqa: E402
from pkmn.core.pokemon import PokemonState, evolve, gain_exp  # noqa: E402
from pkmn.data.repository import GameData  # noqa: E402
from pkmn.game.battle_scene import BattleScene  # noqa: E402
from pkmn.game.config import A, B, RIGHT  # noqa: E402
from pkmn.game.evolution import EvolutionScene  # noqa: E402
from pkmn.game.menus import BagScene  # noqa: E402
from pkmn.game.menus.learn import LearnMoveScene, teach  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


@pytest.fixture(scope="module")
def data():
    return GameData("game/data")


@pytest.fixture
def game():
    g = Game(headless=True, seed=5)
    g.daynight = "day"
    g.push(OverworldScene(g))
    yield g
    pygame.quit()


def press(g, *keys):
    for k in keys:
        g.top.handle(SimpleNamespace(held=set(), pressed={k}))


def make(data, species, level=20, **kw):
    kw.setdefault("rng", random.Random(1))
    return PokemonState.generate(data, species, level, **kw)


def grown(data, mon, **around):
    """The species `mon` evolves into on its next level, if any."""
    need = exp_total(mon.species.growth_rate, mon.level + 1) - mon.exp
    return gain_exp(mon, data, need, Surroundings(**around))["evolution"]


# ── the data ─────────────────────────────────────────────────────────
def test_no_evolution_from_a_later_games_regional_form(data):
    ways = {s: [(w["species"], w["trigger"], w["level"], w["item"])
                for w in data.species(s).evolves_to]
            for s in ("sandshrew", "vulpix", "slowpoke", "meowth", "voltorb",
                      "cyndaquil", "darumaka")}
    assert ways["sandshrew"] == [("sandslash", "level-up", 22, None)]
    assert ways["vulpix"] == [("ninetales", "use-item", None, "fire-stone")]
    assert ways["slowpoke"] == [("slowbro", "level-up", 37, None),
                                ("slowking", "trade", None, None)]
    assert ways["meowth"] == [("persian", "level-up", 28, None)]
    assert ways["voltorb"] == [("electrode", "level-up", 30, None)]
    assert ways["cyndaquil"] == [("quilava", "level-up", 14, None)]
    assert ways["darumaka"] == [("darmanitan", "level-up", 35, None)]


def test_every_evolution_says_when_it_happens(data):
    for sid in data.all_species_ids():
        for w in data.species(sid).evolves_to:
            assert set(w) <= evolution.KEYS, (sid, w)
            data.species(w["species"])
            if w["trigger"] == "level-up":
                assert any(w.get(k) is not None
                           for k in evolution.CONDITIONS), (sid, w)
            for k in ("item", "held_item"):
                assert not w.get(k) or data.item(w[k]), (sid, w)
            if w.get("site"):
                assert w["site"] in evolution.SITES
    assert data.species("chansey").base_friendship == 140
    assert data.species("magikarp").hatch_cycles == 5
    assert data.species("pichu").is_baby
    assert data.species("ditto").egg_groups == ("ditto",)


# ── conditions ───────────────────────────────────────────────────────
def test_friendship_time_and_place(data):
    assert grown(data, make(data, "golbat", 30)) is None
    assert grown(data, make(data, "golbat", 30, friendship=220)) == "crobat"
    close = dict(friendship=230)
    assert grown(data, make(data, "riolu", **close), time="night") is None
    assert grown(data, make(data, "riolu", **close), time="day") == "lucario"
    assert grown(data, make(data, "eevee", **close), time="day") == "espeon"
    assert grown(data, make(data, "eevee", **close), time="night") == "umbreon"
    assert grown(data, make(data, "eevee", **close), site="moss") == "leafeon"
    assert grown(data, make(data, "eevee"), site="ice") == "glaceon"
    assert grown(data, make(data, "magneton", 31), site="magnetic") == "magnezone"
    assert grown(data, make(data, "magneton", 31)) is None


def test_item_move_party_gender_and_stats(data):
    m = make(data, "gligar")
    m.held_item = "razor-fang"
    assert grown(data, m, time="day") is None
    assert grown(data, m, time="night") == "gliscor"
    evolve(m, data, "gliscor")
    assert m.held_item is None                       # used up
    assert grown(data, make(data, "aipom", moves=["double-hit"])) == "ambipom"
    assert grown(data, make(data, "mantyke"), party=("remoraid",)) == "mantine"
    assert grown(data, make(data, "mantyke")) is None
    assert grown(data, make(data, "burmy", gender="female")) == "wormadam"
    assert grown(data, make(data, "burmy", gender="male")) == "mothim"
    even = {s: 10 for s in ("hp", "attack", "defense", "special_attack",
                            "special_defense", "speed")}
    for atk, dfn, want in ((31, 0, "hitmonlee"), (0, 31, "hitmonchan"),
                           (10, 10, "hitmontop")):
        t = make(data, "tyrogue", nature="hardy",
                 ivs={**even, "attack": atk, "defense": dfn})
        assert grown(data, t) == want
    f = make(data, "feebas")
    f.contest["beauty"] = 170
    assert grown(data, f) == "milotic"


def test_wurmple_is_decided_at_birth(data):
    got = {evolution.by_level(make(data, "wurmple", 7, rng=random.Random(i)))
           for i in range(12)}
    assert got == {"silcoon", "cascoon"}


def test_stones_check_gender_and_everstone_stops_levels(data):
    k = make(data, "kirlia", gender="female")
    assert evolution.by_item(k, "dawn-stone") is None
    k.gender = "male"
    assert evolution.by_item(k, "dawn-stone") == "gallade"
    m = make(data, "oshawott", 16)
    m.held_item = "everstone"
    assert grown(data, m) is None


def test_trades(data):
    assert evolution.by_trade(make(data, "haunter")) == "gengar"
    o = make(data, "onix")
    assert evolution.by_trade(o) is None
    o.held_item = "metal-coat"
    assert evolution.by_trade(o) == "steelix"
    k = make(data, "karrablast")
    assert evolution.by_trade(k, "shelmet") == "escavalier"
    assert evolution.by_trade(k, "pidgey") is None


def test_ability_keeps_its_slot(data):
    m = make(data, "nincada", ability="compound-eyes")
    evolve(m, data, "ninjask")
    assert m.ability in data.species("ninjask").abilities


# ── friendship ───────────────────────────────────────────────────────
def test_friendship_steps_down_as_it_grows_and_items_help(data):
    m = make(data, "patrat", friendship=50)
    assert friendship.change(m, "level_up") == 5
    m.friendship = 150
    assert friendship.change(m, "level_up") == 3
    m.ball, m.held_item = "luxury-ball", "soothe-bell"
    assert friendship.change(m, "level_up") == 6
    m.friendship = 3
    assert friendship.change(m, "energy-root") == -3


def test_walking_makes_friends(game):
    ow, mon = game.top, game.state.party[0]
    before = mon.friendship
    game.state.steps = friendship.STEPS - 1
    ow.map.triggers, ow.map.warps = [], {}
    game.manifest["features"] = {"encounters": False, "trainers": False}
    ow._on_arrive()
    assert mon.friendship == before + 1


# ── EXP ──────────────────────────────────────────────────────────────
def _battle(game, foe="patrat", level=10, wild=True):
    b = BattleScene(game, [make(game.data, foe, level)], wild=wild)
    game.push(b)
    return b


def test_exp_goes_to_the_battler_by_default(game):
    st = game.state
    st.party.append(make(game.data, "pidove", 8))
    b = _battle(game)
    foe = b.eng.actives("p2")[0].state
    assert b._exp_shares(foe) == [(st.party[0], battle_exp(
        foe.species.base_experience, 10, winner_level=st.party[0].level))]


def test_gen4_rules_split_exp_among_those_who_fought(game):
    game.manifest["settings"] = {"ruleset": "gen4"}
    assert game.setting("exp_formula", "scaled") == "flat"
    st = game.state
    second, third = make(game.data, "pidove", 8), make(game.data, "patrat", 8)
    st.party += [second, third]
    b = _battle(game)
    foe = b.eng.actives("p2")[0].state
    b._note_matchup()
    b._faced[id(foe)].append(second)
    base = foe.species.base_experience * 10 // 7
    assert [(m, x) for m, x in b._exp_shares(foe)] == [
        (st.party[0], base // 2), (second, base // 2)]
    third.held_item = "exp-share"                    # takes half, unfought
    shares = {id(m): x for m, x in b._exp_shares(foe)}
    assert shares == {id(st.party[0]): base // 2 // 2,
                      id(second): base // 2 // 2, id(third): base // 2}
    second.ot = "Ann"                                # traded
    assert dict((id(m), x) for m, x in b._exp_shares(foe))[id(second)] \
        == base // 2 // 2 * 3 // 2


def _bw(game):
    """The Black and White rules: level-scaled EXP, shared by who fought."""
    game.manifest["settings"] = {"exp_split": True}


def test_black_white_rules_scale_each_share_by_level(game):
    _bw(game)
    st = game.state
    second, holder = make(game.data, "pidove", 5), make(game.data, "patrat", 7)
    st.party += [second, holder]
    b = _battle(game, level=10, wild=False)
    foe = b.eng.actives("p2")[0].state
    b._note_matchup()
    b._faced[id(foe)].append(second)

    def share(m, among):
        return battle_exp(foe.species.base_experience, 10, trainer=True,
                          winner_level=m.level, participants=among)

    def shares():
        return {id(m): x for m, x in b._exp_shares(foe)}

    lead = st.party[0]
    assert shares() == {id(lead): share(lead, 2), id(second): share(second, 2)}
    holder.held_item = "exp-share"       # half for it, half for who fought
    assert shares() == {id(lead): share(lead, 4), id(second): share(second, 4),
                        id(holder): share(holder, 2)}
    b._faced[id(foe)].append(holder)     # it fought as well: both parts
    assert shares()[id(holder)] == share(holder, 6) + share(holder, 2)
    second.held_item = "exp-share"       # two holders split their half
    assert shares()[id(holder)] == share(holder, 6) + share(holder, 4)
    second.current_hp = 0                # fainted: no EXP, and not counted
    assert shares() == {id(lead): share(lead, 4),
                        id(holder): share(holder, 4) + share(holder, 2)}


def test_a_switched_out_battler_still_earns_its_share(game):
    _bw(game)
    st = game.state
    st.party[0].level, st.party[0].exp, st.party[0].current_hp = 30, -1, -1
    st.party[0].bind(game.data)
    second, bench = make(game.data, "pidove", 30), make(game.data, "patrat", 30)
    st.party += [second, bench]
    before = [m.exp for m in st.party]
    b = _battle(game, level=3)
    b._submit(SwitchAction(1))
    for _ in range(6000):
        if game.top is not b:
            break
        press(game, A)
        game.tick()
    assert b.eng.winner == "p1"
    assert [m.exp > e for m, e in zip(st.party, before)] == [True, True, False]


def test_a_bench_holder_levels_up_in_a_real_battle(game):
    st = game.state
    st.party[0].level, st.party[0].exp, st.party[0].current_hp = 30, -1, -1
    st.party[0].bind(game.data)
    bench = make(game.data, "pidove", 3)
    bench.held_item = "exp-share"
    st.party.append(bench)
    b = _battle(game, level=12)
    for _ in range(6000):
        if game.top is not b:
            break
        press(game, A)
        game.tick()
    assert b.eng.winner == "p1" and bench.level > 3


# ── moves and items ──────────────────────────────────────────────────
def test_teach_fills_a_slot_then_asks(game):
    mon = make(game.data, "patrat", 10, moves=["tackle", "leer", "bite"])
    got = []
    teach(game, mon, "cut", got.append)
    press(game, A), press(game, A)
    assert [m.move_id for m in mon.moves][-1] == "cut" and got == [True]
    teach(game, mon, "surf", got.append)
    assert isinstance(game.top, LearnMoveScene)
    game.top.draw(pygame.Surface((1024, 768)))
    press(game, RIGHT, A)
    assert mon.moves[1].move_id == "leer"            # asked about first
    press(game, A)
    assert mon.moves[1].move_id == "surf"
    while isinstance(game.top, type(game.top)) and len(got) < 2:
        press(game, A)
    teach(game, mon, "strength", got.append)
    press(game, B, A)
    while len(got) < 3:
        press(game, A)
    assert got == [True, True, False] and mon.move_slot("strength") is None


def _use(game, item, mon):
    game.state.bag = {item: 1}
    bag = BagScene(game)
    game.push(bag)
    bag._dispatch(item, mon)
    for _ in range(3000):
        if game.top is bag:
            return bag
        press(game, A)
        game.tick()
    raise AssertionError("stuck")


def test_rare_candy_levels_and_evolves(game):
    mon = make(game.data, "golbat", 30, friendship=230)
    game.state.party.append(mon)
    _use(game, "rare-candy", mon)
    assert mon.level == 31 and mon.species_id == "crobat"
    assert game.state.bag["rare-candy"] == 0


def test_tms_break_only_under_gen4_rules(game):
    mon = make(game.data, "patrat", 10, moves=["tackle"])
    tm = next(i for i in game.data.all_item_ids() if i.startswith("tm")
              and (game.data.item(i).short_effect or "").startswith("Teaches Protect"))
    _use(game, tm, mon)
    assert mon.move_slot("protect") and game.state.bag[tm] == 1
    mon.moves = mon.moves[:1]
    game.manifest["settings"] = {"ruleset": "gen4"}
    _use(game, tm, mon)
    assert mon.move_slot("protect") and game.state.bag[tm] == 0


def test_nincada_leaves_its_shell(game):
    st = game.state
    mon = make(game.data, "nincada", 20)
    st.party.append(mon)
    st.bag["poke-ball"] = 1
    game.push(EvolutionScene(game, mon, "ninjask"))
    for _ in range(3000):
        if isinstance(game.top, OverworldScene):
            break
        press(game, A)
        game.tick()
    assert [p.species_id for p in st.party[1:]] == ["ninjask", "shedinja"]
    assert st.party[2].max_hp == 1 and st.bag["poke-ball"] == 0


def test_new_fields_are_saved(data):
    m = make(data, "patrat")
    m.ot, m.ball, m.met = "Ann", "dusk-ball", {"place": "Cave", "level": 4}
    m.contest = {"beauty": 40}
    back = PokemonState.from_dict(json.loads(json.dumps(m.to_dict())), data)
    assert (back.ot, back.ball, back.met, back.contest) == (
        m.ot, m.ball, m.met, m.contest)
    old = {k: v for k, v in m.to_dict().items()
           if k not in ("ot", "ball", "met", "contest")}
    assert PokemonState.from_dict(old, data).ball == "poke-ball"


# ── trades in scripts ────────────────────────────────────────────────
def _play(game, until, limit=6000):
    for _ in range(limit):
        if until():
            return
        press(game, A)
        game.tick()
    raise AssertionError(f"stuck on {game.top}")


def test_in_game_trade(game):
    st, ow = game.state, game.top
    st.party.append(make(game.data, "patrat", 9))
    ow.start_script([
        {"trade": {"want": "patrat", "ot": "Kay", "flag": "traded",
                   "give": {"species": "haunter", "nickname": "Boo"}}},
        {"set_flag": "after"}])
    picker = game.top
    picker._pick(0)                                  # not a Patrat
    assert game.top is picker and "Patrat" in picker.note
    picker._pick(1)
    _play(game, lambda: "after" in st.flags)
    got = st.party[1]
    assert (got.species_id, got.nickname, got.ot, got.level) == (
        "gengar", "Boo", "Kay", 9)                   # it evolved on arrival
    assert "traded" in st.flags


def test_trade_machine_and_changing_your_mind(game):
    st, ow = game.state, game.top
    st.party.append(make(game.data, "machoke", 30))
    ow.start_script([{"trade_machine": {}}, {"set_flag": "a"}])
    assert "a" not in st.flags
    press(game, B)
    assert "a" in st.flags and st.party[1].species_id == "machoke"
    ow.start_script([{"trade_machine": {}}, {"set_flag": "b"}])
    game.top._pick(1)
    _play(game, lambda: "b" in st.flags)
    assert st.party[1].species_id == "machamp"


def test_pp_item_picker_draws_and_restores(game):
    mon = game.state.party[0]
    mon.moves[0].pp = 0
    game.state.bag = {"ether": 1}
    bag = BagScene(game)
    game.push(bag)
    bag._dispatch("ether", mon)
    game.top.draw(game.canvas)
    press(game, A)
    assert mon.moves[0].pp == 10 and game.top is bag
