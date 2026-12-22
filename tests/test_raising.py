"""The Day Care, eggs, and people who teach, recall and delete moves."""
import json
import os
import random
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.core import breeding  # noqa: E402
from pkmn.core.pokemon import PokemonState  # noqa: E402
from pkmn.data.repository import GameData  # noqa: E402
from pkmn.game import raising  # noqa: E402
from pkmn.game.config import A, B, RIGHT  # noqa: E402
from pkmn.game.menus import PartyScene, PCScene  # noqa: E402
from pkmn.game.menus.bag import has_effect  # noqa: E402
from pkmn.game.menus.choice import ChoiceScene  # noqa: E402
from pkmn.game.menus.summary import SummaryScene  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.save import summarize  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.state import GameState  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


@pytest.fixture(scope="module")
def data():
    return GameData("game/data")


@pytest.fixture
def ow():
    """An empty open field: the player at (5, 5) facing right."""
    g = Game(headless=True, seed=5)
    g.daynight = "day"
    o = OverworldScene(g)
    g.push(o)
    m = o.map
    m.npcs, m.trainers, m.things, m.triggers = [], [], [], []
    m.warps, m.signs, m.connections = {}, {}, {}
    m._merged = lambda x, y, z=0: {} if m.in_bounds(x, y) else {"blocked": True}
    m.elev_layer = None
    o.people, o.scripts = {}, {}
    g.state.tile, g.state.facing = (5, 5), RIGHT
    g.state.repel_steps = 10 ** 6
    yield o
    pygame.quit()


def mon(data, species, gender=None, level=20, **kw):
    extra = {k: kw.pop(k) for k in ("held_item", "ot") if k in kw}
    m = PokemonState.generate(data, species, level, gender=gender,
                              rng=random.Random(1), **kw)
    for k, v in extra.items():
        setattr(m, k, v)
    return m


def press(g, key):
    g.top.handle(SimpleNamespace(held=set(), pressed={key}))


def play(ow, answers, limit=4000):
    """Run until the map is back, answering each question in turn: a label
    or its start for a choice, a creature for the party screen, None: B."""
    g, answers = ow.game, list(answers)
    for _ in range(limit):
        top = g.top
        if top is ow and ow.script is None:
            assert not answers, answers
            return
        if isinstance(top, ChoiceScene):
            want = answers.pop(0)
            if want is None:
                press(g, B)
            else:
                top.cursor = next(i for i, x in enumerate(top.labels)
                                  if x.startswith(want))
                press(g, A)
        elif isinstance(top, PartyScene):
            want = answers.pop(0)
            if want is None:
                press(g, B)
            else:
                top.cursor = next(i for i, m in enumerate(g.state.party)
                                  if m is want)
                press(g, A)
                if g.top is top:                 # turned down
                    answers.insert(0, None)
        elif not isinstance(top, (raising.Talk, OverworldScene)):
            press(g, A)
        g.tick()
    raise AssertionError(f"stuck on {g.top}")


# ── who gets along ───────────────────────────────────────────────────
def test_compatibility(data):
    a, b = mon(data, "pikachu", "female"), mon(data, "pikachu", "male")
    ditto = mon(data, "ditto")
    assert breeding.compatibility(a, b) == 50
    b.ot = "Ann"
    assert breeding.compatibility(a, b) == 70
    c = mon(data, "clefairy", "male")
    assert breeding.compatibility(a, c) == 20
    c.ot = "Ann"
    assert breeding.compatibility(a, c) == 50
    assert breeding.compatibility(a, ditto) == 20
    assert breeding.compatibility(mon(data, "magnemite"), ditto) == 20
    for x, y in ((a, a), (ditto, ditto), (a, mon(data, "bulbasaur", "male")),
                 (mon(data, "pichu", "female"), b),
                 (mon(data, "magnemite"), mon(data, "magnemite"))):
        assert breeding.compatibility(x, y) == 0


def test_what_the_egg_is(data):
    r = random.Random(2)

    def kinds(a, b):
        return {breeding.egg_species(a, b, data, r) for _ in range(40)}
    ditto = mon(data, "ditto")
    assert kinds(mon(data, "raichu", "female"),
                 mon(data, "clefairy", "male")) == {"pichu"}
    assert kinds(ditto, mon(data, "charizard", "male")) == {"charmander"}
    assert kinds(mon(data, "manaphy"), ditto) == {"phione"}
    assert kinds(mon(data, "nidoran-f", "female"), ditto) == {
        "nidoran-f", "nidoran-m"}
    assert kinds(mon(data, "nidoran-m", "male"), ditto) == {"nidoran-m"}
    lax = mon(data, "snorlax", "female")
    assert kinds(lax, ditto) == {"snorlax"}
    lax.held_item = "full-incense"
    assert kinds(lax, ditto) == {"munchlax"}


def test_every_species_that_can_breed_has_an_egg(data):
    ditto, r = mon(data, "ditto"), random.Random(3)
    n = 0
    for sid in data.all_species_ids():
        m = mon(data, sid)
        if breeding.compatibility(m, ditto):
            egg = breeding.make_egg(m, ditto, data, r)
            assert egg.level == 1 and egg.egg and egg.moves
            assert not data.species(egg.species_id).egg_groups == ("ditto",)
            n += 1
    assert n > 300


def test_inherited_moves(data):
    ls = data.species("pichu").learnset
    machine = next(m for m in ls["machine"] if data.has_move(m))
    level = next(e.move for e in reversed(ls["level_up"]) if e.level > 1)
    dad = mon(data, "pikachu", "male", moves=[machine, level])
    mum = mon(data, "pikachu", "female", moves=[level], held_item="light-ball")
    got = [s.move_id for s in
           breeding.make_egg(mum, dad, data, random.Random(1)).moves]
    assert got[-3:] == [level, machine, "volt-tackle"] and len(got) <= 4
    # what only the mother knows isn't passed on, nor anything Ditto knows
    got = breeding.inherited_moves(data.species("pichu"), mum,
                                   mon(data, "ditto"), data)
    assert level not in got
    egg_move = data.species("togepi").learnset["egg"][0]
    dad = mon(data, "togetic", "male", moves=[egg_move])
    got = breeding.make_egg(mon(data, "togetic", "female"), dad, data,
                            random.Random(1))
    assert got.move_slot(egg_move)


def test_inherited_ivs_and_nature(data):
    high = {s: 31 for s in breeding.STAT_KEYS}
    a = mon(data, "pikachu", "female", ivs=high, nature="timid")
    b = mon(data, "pikachu", "male", ivs=high)
    r = random.Random(4)
    for _ in range(30):
        assert len(breeding.inherited_ivs(a, b, r)) == 3
    a.held_item = "power-anklet"
    assert all("speed" in breeding.inherited_ivs(a, b, r) for _ in range(30))
    a.held_item = "everstone"
    same = sum(breeding.make_egg(a, b, data, r).nature == "timid"
               for _ in range(200))
    assert 80 < same < 130
    ditto = mon(data, "ditto", nature="bold", held_item="everstone")
    same = sum(breeding.make_egg(a, ditto, data, r).nature == "bold"
               for _ in range(200))
    assert 80 < same < 130


# ── the Day Care ─────────────────────────────────────────────────────
def steps(st, n):
    for _ in range(n):
        raising.stepped(st)


def test_a_stay_at_the_day_care(ow):
    st, data = ow.game.state, ow.game.data
    a = mon(data, "pikachu", "female", level=10)
    b = mon(data, "pikachu", "male", level=10)
    keep = mon(data, "patrat")
    st.party[:] = [a, b, keep]
    st.money = 5000
    ow.start_script([{"daycare": True}, {"set_flag": "after"}])
    play(ow, ["LEAVE", a, "LEAVE", b, "GOODBYE"])
    assert "after" in st.flags and st.daycare == [a, b] and st.party == [keep]
    steps(st, 3000)
    assert raising.EGG_FLAG in st.flags and st.nursery["egg"].egg
    # it all survives a save
    back = GameState.from_dict(data, json.loads(json.dumps(st.to_dict())))
    assert back.nursery["egg"].egg == st.nursery["egg"].egg
    assert [m.exp for m in back.daycare] == [m.exp for m in st.daycare]
    now = raising.level_now(a)
    assert now > 10 and a.level == 10
    ow.start_script([{"daycare": True}])
    play(ow, ["YES", "TAKE", a.name, "YES", "GOODBYE"])
    assert st.party[1].egg and st.party[2] is a and a.level == now
    assert a.current_hp == a.max_hp and st.daycare == [b]
    assert st.money == 5000 - 100 * (1 + now - 10)
    assert raising.EGG_FLAG not in st.flags and "egg" not in st.nursery
    assert "pichu" not in st.caught


def test_the_last_one_able_stays_and_money_is_needed(ow):
    st, data = ow.game.state, ow.game.data
    a, b = mon(data, "pikachu"), mon(data, "patrat")
    b.current_hp = 0
    st.party[:] = [a, b, breeding.as_egg(mon(data, "pichu", level=1))]
    ow.start_script([{"daycare": True}])
    play(ow, ["LEAVE", a, "LEAVE", st.party[2], "LEAVE", b, "GOODBYE"])
    assert st.daycare == [b] and a in st.party
    st.money = 50
    ow.start_script([{"daycare": True}])
    play(ow, ["TAKE", b.name, "YES", "GOODBYE"])
    assert st.daycare == [b] and st.money == 50


def test_refusing_the_egg(ow):
    st, data = ow.game.state, ow.game.data
    st.nursery["egg"] = breeding.as_egg(mon(data, "pichu", level=1))
    st.flags.add(raising.EGG_FLAG)
    ow.start_script([{"daycare": True}])
    play(ow, ["NO", "NO"])                       # thought better of it
    assert st.nursery["egg"]
    ow.start_script([{"daycare": True}])
    play(ow, ["NO", "YES"])
    assert "egg" not in st.nursery and raising.EGG_FLAG not in st.flags


def test_an_egg_goes_to_the_pc_when_the_party_is_full(ow):
    st, data = ow.game.state, ow.game.data
    st.party[:] = [mon(data, "patrat") for _ in range(6)]
    st.nursery["egg"] = breeding.as_egg(mon(data, "pichu", level=1))
    ow.start_script([{"daycare": True}])
    play(ow, ["YES", "GOODBYE"])
    assert len(st.party) == 6 and st.pc[0].egg


# ── eggs ─────────────────────────────────────────────────────────────
def test_an_egg_hatches_after_enough_steps(ow):
    st, data = ow.game.state, ow.game.data
    ow.start_script([{"give_pokemon": {"species": "togepi", "level": 1,
                                       "egg": True}}])
    egg = st.party[-1]
    assert egg.egg == data.species("togepi").hatch_cycles * 255
    assert egg.name == "EGG" and egg.fainted and "togepi" not in st.caught
    st.heal_party()
    assert egg.fainted
    egg.egg = 3
    ow._on_arrive()
    assert ow.game.top is ow
    ow._on_arrive()
    assert isinstance(ow.game.top, raising.HatchScene)
    for _ in range(300):
        ow.game.tick()
    play(ow, ["NO"])
    assert not egg.egg and egg.current_hp == egg.max_hp
    assert egg.name == "Togepi" and "togepi" in st.caught
    assert egg.friendship == 120 and egg.met["level"] == 1


def test_warm_company_halves_the_wait(data):
    egg = breeding.as_egg(mon(data, "pichu", level=1))
    st = SimpleNamespace(party=[egg], daycare=[])
    n = egg.egg
    raising.stepped(st)
    assert egg.egg == n - 1
    st.party.append(mon(data, "slugma", ability="flame-body"))
    raising.stepped(st)
    assert egg.egg == n - 3


def test_eggs_are_left_alone_and_drawn(ow):
    g, st, data = ow.game, ow.game.state, ow.game.data
    egg = breeding.as_egg(mon(data, "pichu", level=1))
    st.party[:] = [egg, mon(data, "patrat")]
    assert not has_effect(data.item("revive"), egg)
    assert st.first_able() is st.party[1]
    assert len(summarize(st.to_dict())["party"]) == 1
    st.pc.append(breeding.as_egg(mon(data, "pichu", level=1)))
    for sc in (PartyScene(g), SummaryScene(g, egg), PCScene(g),
               raising.HatchScene(g, egg)):
        g.push(sc)
        for _ in range(3):
            g.tick()
        sc.draw(g.canvas if hasattr(g, "canvas") else pygame.Surface((1024, 768)))
        g.scenes.pop()
    assert "ITEM" not in PartyScene(g).actions


# ── moves ────────────────────────────────────────────────────────────
def test_the_relearner_wants_a_heart_scale(ow):
    st, data = ow.game.state, ow.game.data
    a = mon(data, "pikachu", level=30, moves=["tackle"])
    st.party[:] = [a]
    step = [{"relearn_move": {"item": "heart-scale"}}]
    ow.start_script(step)
    play(ow, ["YES"])                            # has none
    assert len(a.moves) == 1
    st.bag["heart-scale"] = 1
    want = raising.forgotten(a)[0]
    ow.start_script(step)
    play(ow, ["YES", a, "CANCEL"])
    assert st.bag["heart-scale"] == 1
    ow.start_script(step)
    play(ow, ["YES", a, data.move(want).name])
    assert a.move_slot(want) and not st.bag.get("heart-scale")


def test_a_tutor(ow):
    st, data = ow.game.state, ow.game.data
    move = data.species("pikachu").learnset["tutor"][0]
    a, b = mon(data, "pikachu", moves=["tackle"]), mon(data, "caterpie")
    st.party[:], st.money = [a, b], 1000
    step = [{"teach_move": {"move": move, "money": 400, "flag": "taught"}}]
    ow.start_script(step)
    play(ow, ["YES", b])                         # can't learn it
    assert "taught" not in st.flags and st.money == 1000
    ow.start_script(step)
    play(ow, ["YES", a])
    assert a.move_slot(move) and "taught" in st.flags and st.money == 600


def test_the_deleter_leaves_one_move(ow):
    st, data = ow.game.state, ow.game.data
    a = mon(data, "pikachu", moves=["tackle", "growl"])
    st.party[:] = [a]
    ow.start_script([{"forget_move": True}])
    play(ow, ["YES", a, "Tackle", "YES"])
    assert [s.move_id for s in a.moves] == ["growl"]
    ow.start_script([{"forget_move": True}])
    play(ow, ["YES", a])
    assert len(a.moves) == 1


def test_the_linter_checks_lessons():
    from pkmn.cli.lint import Lint
    lint = Lint.__new__(Lint)
    lint.data, lint.dex, said = GameData("game/data"), None, []
    lint.err = lambda where, text: said.append(text)
    lint.check_lesson("x", "relearn_move", True)
    lint.check_lesson("x", "relearn_move", {"item": "heart-scale"})
    lint.check_lesson("x", "teach_move", {"moves": ["tackle"], "money": 5})
    assert not said
    lint.check_lesson("x", "teach_move", {"money": 5})
    lint.check_lesson("x", "teach_move", {"move": "tackel"})
    lint.check_lesson("x", "relearn_move", {"item": "hart-scale"})
    lint.check_lesson("x", "relearn_move", {"move": "tackle"})
    assert len(said) == 4
