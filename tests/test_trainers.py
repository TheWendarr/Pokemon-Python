"""Trainers who think, fight again, call, and fight at your side."""
import json
import os
import random
import shutil
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.battle.ai import GreedyAI  # noqa: E402
from pkmn.battle.engine import BattleEngine, BattleError, Phase  # noqa: E402
from pkmn.battle.state import (ItemAction, MoveAction, P1, P2,  # noqa: E402
                               SwitchAction)
from pkmn.battle.tactics import TrainerAI, parse_items  # noqa: E402
from pkmn.data.repository import GameData  # noqa: E402
from pkmn.game.battle_scene import BattleScene  # noqa: E402
from pkmn.game.config import A, RIGHT  # noqa: E402
from pkmn.game.dialog import DialogScene  # noqa: E402
from pkmn.game.menus import PhoneScene  # noqa: E402
from pkmn.game.menus.bag import BagScene  # noqa: E402
from pkmn.game.phone import Phone  # noqa: E402
from pkmn.game.rematch import SEEKER_STEPS, tiers  # noqa: E402
from pkmn.game.state import GameState  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.tilemap import TrainerSpawn  # noqa: E402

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
    yield o
    pygame.quit()


def trainer(o, tile, name="Ann", facing="left", party="patrat:3", **kw):
    s = TrainerSpawn(tile, name, facing, kw.pop("sight", 0), party, 50,
                     f"beat_{name}", ["Hi!"], ["Bye."], **kw)
    o.map.trainers.append(s)
    o._place_people(o.map)
    return next(n for n in o.npcs if n.spawn is s)


def press(g, *keys):
    for k in keys:
        g.top.handle(SimpleNamespace(held=set(), pressed={k}))


def ai(items=(), smart=True, seed=1):
    return TrainerAI(P2, random.Random(seed), items=items, smart=smart)


def engine(data, p1, p2, **kw):
    return BattleEngine(data, p1, p2, rng=random.Random(3), **kw)


# ── choosing ─────────────────────────────────────────────────────────
def test_items_are_parsed_from_text_and_lists():
    assert parse_items("potion:2|x-attack") == ["potion", "potion", "x-attack"]
    assert parse_items(["potion"]) == ["potion"] and parse_items("") == []


def test_a_hurt_battler_is_healed_once_per_item(data, make_mon):
    eng = engine(data, [make_mon("bidoof", 5)], [make_mon("snorlax", 40)])
    me, t = eng.active(P2), ai("hyper-potion")
    me.state.current_hp = me.max_hp // 5
    assert t.choose_action(eng) == ItemAction("hyper-potion", 0)
    assert isinstance(t.choose_action(eng), MoveAction)      # that was the last


def test_status_is_cured_and_an_x_item_used_early(data, make_mon):
    eng = engine(data, [make_mon("bidoof", 5)], [make_mon("snorlax", 40)])
    t = ai("full-heal|x-attack", smart=False)
    eng.active(P2).status = "paralysis"
    assert t.choose_action(eng).item_id == "full-heal"
    eng.active(P2).status = None
    assert t.choose_action(eng).item_id == "x-attack"
    assert isinstance(t.choose_action(eng), MoveAction)


def test_smart_trainers_use_status_only_while_it_helps(data, make_mon):
    foe = make_mon("snorlax", 50, moves=["tackle"])
    me = make_mon("roserade", 50, moves=["sleep-powder", "absorb"])
    eng = engine(data, [foe], [me])
    assert GreedyAI(P2, random.Random(1)).choose_action(eng).move_id == "absorb"
    assert ai().choose_action(eng).move_id == "sleep-powder"
    eng.active(P1).status = "sleep"
    assert ai().choose_action(eng).move_id == "absorb"
    eng.active(P1).status = None
    eng.active(P1).state.current_hp = 1
    assert ai().choose_action(eng).move_id == "absorb"       # finish it off


def test_smart_trainers_switch_when_they_can_do_nothing(data, make_mon):
    eng = engine(data, [make_mon("gengar", 40, moves=["shadow-ball"])],
                 [make_mon("snorlax", 40, moves=["tackle"]),
                  make_mon("bidoof", 5, moves=["tackle"]),
                  make_mon("houndoom", 40, moves=["bite"])])
    assert ai().choose_action(eng) == SwitchAction(2)
    assert ai().choose_replacement(eng) == 2
    assert isinstance(ai(smart=False).choose_action(eng), MoveAction)


def test_battles_between_smart_trainers_always_end(data, make_mon):
    pool = ["gengar", "blissey", "skarmory", "roserade", "gyarados", "lucario"]
    for fmt in ("single", "double"):
        for seed in range(6):
            r = random.Random(seed)
            sides = [[make_mon(s, 40) for s in r.sample(pool, 3)]
                     for _ in range(2)]
            eng = BattleEngine(data, *sides, rng=r, format=fmt)
            who = {s: TrainerAI(s, r, items="full-restore") for s in (P1, P2)}
            while not eng.over and eng.turn < 400:
                if eng.phase == Phase.WAITING_REPLACEMENT:
                    t = sorted(eng.pending_replacements, key=str)[0]
                    s, sl = t if isinstance(t, tuple) else (t, 0)
                    eng.submit_replacement(
                        s, who[s].choose_replacement(eng, sl), sl)
                elif fmt == "double":
                    eng.submit_turn(*[who[s].choose_actions(eng, 2)
                                      for s in (P1, P2)])
                else:
                    eng.submit_turn(*[who[s].choose_action(eng)
                                      for s in (P1, P2)])
            assert eng.over


# ── two trainers on one side ─────────────────────────────────────────
def test_partners_send_in_only_their_own(data, make_mon):
    mine = [make_mon("bidoof", 5), make_mon("starly", 5)]
    theirs = [make_mon("shinx", 5), make_mon("zubat", 5)]
    eng = engine(data, mine + theirs, [make_mon("snorlax", 50)],
                 format="double", owners={P1: [0, 0, 1, 1]})
    assert eng.active_slots[P1] == [0, 2]
    assert eng.bench(P1, 0) == [1] and eng.bench(P1, 1) == [3]
    assert {a.party_index for a in eng.legal_actions(P1, 1)
            if isinstance(a, SwitchAction)} == {3}
    eng.parties[P1][2].take_damage(999)
    ev = []
    eng._resolve_faints(ev)
    assert eng.pending_replacements == {(P1, 1)}
    with pytest.raises(BattleError):
        eng.submit_replacement(P1, 1, slot=1)
    eng.submit_replacement(P1, 3, slot=1)
    eng.parties[P1][3].take_damage(999)            # the partner is out...
    eng._resolve_faints(ev)
    assert not eng.over and not eng.pending_replacements
    for bp in eng.parties[P1][:2]:                 # ...then the player
        bp.take_damage(999)
    eng.parties[P1][3].heal(5)
    eng._resolve_faints(ev)
    assert eng.winner == P2


def test_an_x_item_goes_to_the_battler_it_is_meant_for(data, make_mon):
    eng = engine(data, [make_mon("bidoof", 9), make_mon("starly", 9)],
                 [make_mon("snorlax", 5)], format="double")
    eng._do_item(P1, ItemAction("x-attack", 1), [])
    assert [b.stages["attack"] for b in eng.actives(P1)] == [0, 1]


def play(b, frames=9000):
    """Fight a battle through, attacking with the first move each time."""
    g = b.game
    for _ in range(frames):
        if g.top is not b:
            if isinstance(g.top, BattleScene) or g.top.__class__.__name__ \
                    not in ("PartyScene",):
                return
            pick = next(i for i, m in enumerate(g.state.party)
                        if m.current_hp > 0 and i in b.eng.bench(P1, 0))
            g.pop()
            b._pick_doubles_replacement(pick)
        b.update()
        press(g, A)
    raise AssertionError("the battle never ended")


def to_menu(b, frames=3000):
    for _ in range(frames):
        b.update()
        if b.mode == "menu":
            return
        press(b.game, A)
    raise AssertionError("no menu")


def strong(o, make_mon, *names):
    o.game.state.party[:] = [make_mon(n, 60).bind(o.game.data)
                             for n in names or ("garchomp",)]


CHERYL = {"name": "Cheryl", "party": "chansey:30|blissey:30",
          "items": "potion", "heal": True}


def test_with_someone_along_wild_battles_are_two_on_two(ow, make_mon):
    g = ow.game
    strong(ow, make_mon)
    ow.start_script([{"partner": CHERYL}])
    ow._encounters = {ow.map.id: [{"species": "bidoof", "min": 3, "max": 3}]}
    g.state.party[0].current_hp -= 5
    assert ow.wild.roll("land")
    b = g.top
    assert b.doubles and len(b.eng.actives(P2)) == 2
    assert [bp.name for bp in b.eng.actives(P1)] == ["Garchomp", "Chansey"]
    assert len(g.state.party) == 1
    said = [" ".join(s["lines"]) for s in b.steps if s["kind"] == "text"]
    assert "Cheryl sent out Chansey!" in said and "Go Garchomp!" in said
    play(b)
    assert b.eng.winner == P1
    assert g.state.party[0].current_hp == g.state.party[0].max_hp
    ow.start_script([{"partner": None}])
    assert not g.state.partner


def test_the_partner_picks_their_own_moves_and_replacements(ow, make_mon):
    strong(ow, make_mon)
    ow.game.state.partner = dict(CHERYL)
    ow.start_script([{"battle": {"party": "snorlax:20|snorlax:20",
                                 "partner": True}}])
    b = ow.game.top
    assert b.doubles
    to_menu(b)
    b._commit_doubles(b._doubles_move_actions(0)[0])
    assert b.mode == "anim"                       # only one command to give
    b.eng.parties[P1][1].take_damage(9999)
    b.eng._resolve_faints([])
    b._auto_replace_foe()
    assert b.eng.active_slots[P1] == [0, 2] and not b.eng.pending_replacements


def test_a_ball_needs_a_single_target(ow, make_mon):
    g = ow.game
    strong(ow, make_mon)
    g.state.partner = dict(CHERYL)
    ow._encounters = {ow.map.id: [{"species": "bidoof", "min": 3, "max": 3}]}
    ow.wild.roll("land")
    b = g.top
    to_menu(b)
    bag = BagScene(g, battle=b)
    ball = g.data.item("master-ball") or g.data.item("poke-ball")
    g.push(bag)
    bag._battle_choose(ball.id, ball)
    assert g.top is bag and "two" in bag.note
    b.eng.parties[P2][0].take_damage(999)
    g.state.bag[ball.id] = 1
    bag._battle_choose(ball.id, ball)
    assert b._catch_key() == (P2, 1)


def test_two_foes_keep_their_own_teams(ow, make_mon):
    strong(ow, make_mon, "garchomp", "lucario")
    trainer(ow, (8, 5), "Ann", party="patrat:3|bidoof:4", partner="Bob")
    trainer(ow, (8, 6), "Bob", party="starly:3|shinx:4", items="potion")
    ann = next(n for n in ow.npcs if n.name == "Ann")
    battle = ow._trainer_script(ann)[2]["battle"]
    assert battle["owners"] == [0, 1, 0, 1] and battle["items"] == ["potion"]
    ow.start_script([{"battle": battle}])
    eng = ow.game.top.eng
    assert eng.bench(P2, 0) == [2] and eng.bench(P2, 1) == [3]


# ── the setting ──────────────────────────────────────────────────────
def test_the_ruleset_and_the_trainer_decide_how_they_think(ow):
    g = ow.game

    def opponent(**kw):
        ow.start_script([{"battle": {"party": "patrat:3", **kw}}])
        return g.top.ai
    g.manifest["settings"] = {}
    assert type(opponent()) is GreedyAI
    assert opponent(ai="smart").smart and not opponent(items="potion").smart
    g.manifest["settings"] = {"ruleset": "gen4"}
    assert opponent().smart and type(opponent(ai="basic")) is GreedyAI


# ── rematches ────────────────────────────────────────────────────────
def test_rematch_parties_are_read_from_text_or_json():
    assert tiers("a:3|b:4; big? c:9;same") == [
        ("", "a:3|b:4"), ("big", "c:9"), ("", "same")]
    assert tiers('["a:3", [{"species": "b"}]]') == [
        ("", "a:3"), ("", [{"species": "b"}])]


def test_the_vs_seeker_brings_trainers_back(ow, make_mon):
    g, st = ow.game, ow.game.state
    strong(ow, make_mon)
    ann = trainer(ow, (7, 5), "Ann", rematch="bidoof:5;big?bidoof:9")
    far = trainer(ow, (7, 25), "Far", rematch="same")
    r = ow.rematches
    assert "nobody" in r.seek()                    # not beaten yet
    st.flags |= {ann.flag, far.flag}
    assert not r.open(ann)
    st.steps = 1000
    st.rng = random.Random(0)
    notes = []
    while not r.ready and len(notes) < 40:
        notes.append(r.seek())
        st.steps += SEEKER_STEPS
    assert r.ready == [ann.flag] and r.open(ann)   # not the one off screen
    st.steps = st.rematch["seeker"] + 1
    assert "99 more steps" in r.seek()
    ow.draw(g.canvas)                              # the bubble over their head

    def fight():
        ow.start_script(ow._trainer_script(ann))
        for _ in range(200):
            if not isinstance(g.top, DialogScene):
                break
            g.top.update()
            press(g, A)
        level = g.top.eng.active(P2).level
        play(g.top)
        for _ in range(500):
            if g.top is ow:
                break
            g.top.update()
            press(g, A)
        return level
    money = st.money
    assert fight() == 5 and not r.ready and st.money == money + 50
    r.ask(ann.flag)
    assert fight() == 5                            # the next one needs a flag
    st.flags.add("big")
    r.ask(ann.flag)
    assert fight() == 9
    again = GameState.from_dict(st.data, json.loads(json.dumps(st.to_dict())))
    assert again.rematch["won"] == {ann.flag: 3}


# ── the phone ────────────────────────────────────────────────────────
@pytest.fixture
def phone(ow, make_mon):
    ow.game.manifest["features"] = {"phone": True}
    strong(ow, make_mon)
    t = trainer(ow, (7, 5), "Joe", rematch="bidoof:5", phone="joe")
    ow.phone.book = {
        "joe": {"name": "Camper Joe", "map": ow.map.id, "trainer": t.flag,
                "chat": ["Nice day.|Bye!"], "calls": ["I saw a bug!"],
                "rematch": "Fight me!", "rematch_time": "morning"},
        "prof": {"name": "Prof", "script": "call_prof"}}
    ow.scripts = {"call_prof": [{"set_flag": "called"}]}
    ow.game.state.flags.add(t.flag)
    return ow.phone


def text(g):
    return " ".join(line for page in g.top.pages for line in page)


def test_a_beaten_trainer_offers_their_number(ow, phone):
    g = ow.game
    g.state.tile = (6, 5)
    press(g, A)                                    # talk to Joe
    for _ in range(400):
        if g.top is ow:
            break
        g.top.update()
        press(g, A)
    assert phone.knows("joe") and phone.offer("joe") == []


def test_calling_someone(ow, phone):
    g = ow.game
    phone.add("joe"), phone.add("prof"), phone.add("nobody")
    assert [c for c, _ in phone.contacts()] == ["joe", "prof"]
    g.daynight = "day"
    g.time_phase = lambda: "day"
    g.push(PhoneScene(g))
    g.top.draw(g.canvas)
    press(g, A)
    assert isinstance(g.top, DialogScene) and "Nice day." in text(g)
    g.pop()
    g.time_phase = lambda: "morning"
    phone.dial("joe")
    assert "Fight me!" in text(g) and ow.rematches.ready == ["beat_Joe"]
    g.pop()
    phone.dial("joe")
    assert "waiting for you" in text(g)
    g.pop()
    ow.rematches.won(["beat_Joe"])
    phone.dial("joe")                              # once a day is enough
    assert "Nice day." in text(g)
    g.pop()
    phone.dial("prof")
    assert g.top is ow and "called" in g.state.flags


def test_the_phone_rings_now_and_then(ow, phone):
    g, st = ow.game, ow.game.state
    before = st.rng.getstate()
    assert not phone.stepped() and st.rng.getstate() == before  # no numbers
    phone.add("joe")
    g.time_phase = lambda: "night"
    rang = 0
    for _ in range(3000):
        st.steps += 1
        if phone.stepped():
            rang += 1
            assert "I saw a bug!" in text(g)
            g.pop()
    assert 3 <= rang <= 9


def test_a_script_can_place_a_call(ow, phone):
    ow.start_script([{"phone": {"add": "prof"}},
                     {"phone": {"call": "prof", "say": "Come quick!"}},
                     {"set_flag": "after"}])
    assert phone.knows("prof") and "Come quick!" in text(ow.game)
    assert "after" not in ow.game.state.flags


def test_no_phone_file_is_fine(ow):
    assert Phone(ow).contacts() == []


# ── lint ─────────────────────────────────────────────────────────────
def test_lint_checks_trainers_partners_and_the_phone(tmp_path, data):
    from pkmn.cli.lint import Lint
    game = tmp_path / "game"
    shutil.copytree("examples/seamless", game)
    m = json.loads((game / "game.json").read_text())
    m.pop("dex", None)
    base = json.loads((game / "scripts.json").read_text()) \
        if (game / "scripts.json").exists() else {}
    maps = {p.stem: p for p in (game / "maps").rglob("*.tmx")}
    mid, path = sorted(maps.items())[0]
    tmx = path.read_text()

    def errors(steps=(), book=None, settings=None, **props):
        (game / "game.json").write_text(json.dumps(
            {**m, "settings": {**m.get("settings", {}), **(settings or {})}}))
        (game / "scripts.json").write_text(json.dumps(
            {**base, "new": list(steps)}))
        (game / "phone.json").write_text(json.dumps(book or {}))
        body = "".join(f'<property name="{k}" value="{v}"/>'
                       for k, v in {"flag": "beat_x", "party": "bidoof:3",
                                    **props}.items())
        path.write_text(tmx.replace("</map>", (
            '<objectgroup id="98" name="more"><object id="999" '
            'name="trainer" x="0" y="0" width="16" height="16"><properties>'
            f"{body}</properties></object></objectgroup></map>")))
        lint = Lint(str(game), data)
        lint.run()
        return " ".join(str(e) for e in lint.errors)

    joe = {"joe": {"name": "Joe", "map": mid, "trainer": "beat_x"}}
    clean = errors()
    assert errors([{"partner": CHERYL}, {"phone": {"add": "joe"}},
                   {"battle": {"party": "bidoof:3", "items": "potion",
                               "partner": True}}, {"partner": None}],
                  joe, {"trainer_ai": "smart"}, items="potion:2", ai="basic",
                  rematch="bidoof:9;same", phone="joe") == clean
    assert "genius" in errors(ai="genius")
    assert "genius" in errors(settings={"trainer_ai": "genius"})
    assert "nonsense" in errors(items="nonsense")
    assert "nomon" in errors(rematch="same;nomon:4")
    assert "'bob'" in errors([{"phone": {"add": "bob"}}])
    assert "beat_y" in errors(book={"joe": {**joe["joe"],
                                             "trainer": "beat_y"}})
    assert "partner needs" in errors([{"partner": {"name": "X"}}])


def test_a_dark_cave_draws_on_seamless_and_single_maps(ow):
    ow.map.props["dark_cave"] = True
    for seamless in (True, False):
        ow.map.is_seamless = seamless
        ow.draw(pygame.Surface((1024, 768)))
