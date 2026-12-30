"""Map objects: items, hidden items, boulders, berry plots, people who
walk about, and double battles against trainers."""
import json
import os
import shutil
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.core import berries  # noqa: E402
from pkmn.core.pokemon import PokemonState  # noqa: E402
from pkmn.data.repository import GameData  # noqa: E402
from pkmn.game.battle_scene import BattleScene  # noqa: E402
from pkmn.game.config import A, B, RIGHT  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.people import Npc, THINGS, Trainer, in_the_way  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.script import trainer_party  # noqa: E402
from pkmn.game.state import GameState  # noqa: E402
from pkmn.game.tilemap import (NpcSpawn, ThingSpawn, TrainerSpawn,  # noqa: E402
                               TriggerSpawn)

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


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


def thing(o, kind, tile, **props):
    s = ThingSpawn(tile, kind, props, props.get("display", ""),
                   props.get("flag") or f"item:{o.map.id}:{tile[0]},{tile[1]}")
    o.map.things.append(s)
    o._place_people(o.map)
    return next(n for n in o.npcs if n.spawn is s)


def trainer(o, tile, name="Ann", facing="left", party="patrat:3", **kw):
    s = TrainerSpawn(tile, name, facing, kw.pop("sight", 0), party, 50,
                     f"beat_{name}", ["Hi!"], ["Bye."], **kw)
    o.map.trainers.append(s)
    o._place_people(o.map)
    return next(n for n in o.npcs if n.spawn is s)


def press(g, *keys):
    for k in keys:
        g.top.handle(SimpleNamespace(held=set(), pressed={k}))


def hold(o, key, frames):
    for _ in range(frames):
        o.handle(SimpleNamespace(held={key}, pressed=set()))
        o.update()


def settle(g, o, limit=500):
    for _ in range(limit):
        if g.top is o and o.script is None:
            return
        press(g, A)
        g.tick()
    raise AssertionError(f"stuck on {g.top}")


# ── items ────────────────────────────────────────────────────────────
def test_item_ball_is_taken_once(ow):
    g, st = ow.game, ow.game.state
    st.bag = {}
    ball = thing(ow, "item", (6, 5), item="potion", qty=2)
    assert ow._occupied(6, 5)
    ow.draw(g.canvas)
    press(g, A)
    settle(g, ow)
    assert st.bag == {"potion": 2} and ball.flag in st.flags
    assert not ow._occupied(6, 5)
    ow.people = {}
    assert not ow._place_people(ow.map)              # not back on reload


def test_hidden_item_and_the_dowsing_machine(ow):
    g, st = ow.game, ow.game.state
    st.bag = {}
    thing(ow, "hidden_item", (6, 5), item="nugget")
    assert not ow._occupied(6, 5)                    # you can walk over it
    assert "right" in ow.dowse() and "left" not in ow.dowse()
    press(g, A)
    settle(g, ow)
    assert st.bag == {"nugget": 1}
    assert ow.dowse() == "There's no response."


# ── boulders ─────────────────────────────────────────────────────────
def test_boulder_needs_strength_and_room(ow):
    g, st = ow.game, ow.game.state
    rock = thing(ow, "boulder", (6, 5), display="Rock")
    hold(ow, RIGHT, 40)
    assert rock.tile == (6, 5) and st.tile == (5, 5)
    press(g, A)                                      # a hint, no offer
    settle(g, ow)
    assert not ow.strength
    st.flags.add("can_strength")
    press(g, A)
    settle(g, ow)
    assert ow.strength
    ow.map.triggers = [TriggerSpawn((7, 5), "drop", when="boulder")]
    ow.scripts = {"drop": [{"hide_npc": "Rock"}, {"set_flag": "fell"}]}
    for _ in range(200):
        hold(ow, RIGHT, 1)
        if "fell" in st.flags:
            break
    assert rock.tile == (7, 5) and rock.hidden
    other = thing(ow, "boulder", (st.tile[0] + 1, 5))
    thing(ow, "item", (st.tile[0] + 2, 5), item="potion")
    at = other.tile
    hold(ow, RIGHT, 60)
    assert other.tile == at                          # something behind it


# ── berries ──────────────────────────────────────────────────────────
INFO = {"hours": 2, "harvest": 5, "dryness": 10}


def test_berry_growth_drying_and_regrowth():
    p = berries.plant("oran-berry", 100)
    assert [berries.grown(p, INFO, 100 + h).stage
            for h in (0, 2, 4, 6, 8, 15)] == [0, 1, 2, 3, 4, 4]
    assert berries.grown(p, INFO, 116).stage == 1    # dropped, sprouted anew
    assert berries.grown(p, INFO, 100 + 9999) is None
    thirsty = dict(INFO, dryness=50)                 # dry after two hours
    assert berries.grown(p, thirsty, 103).dry
    assert berries.grown(p, thirsty, 108).yields == 2
    for h in (2, 4, 6):
        berries.water(p, thirsty, 100 + h)
    assert berries.grown(p, thirsty, 108).yields == 5
    fast = berries.plant("oran-berry", 100, "growth-mulch")
    assert berries.grown(fast, INFO, 106).stage == berries.RIPE


def test_pick_plant_and_water(ow, monkeypatch):
    g, st = ow.game, ow.game.state
    clock = [1000.0]
    monkeypatch.setattr(g, "now", lambda: clock[0])
    st.bag = {}
    plot = thing(ow, "berry_plot", (6, 5), berry="oran-berry")
    ow.draw(g.canvas)
    press(g, A)
    settle(g, ow)                                    # YES to picking
    n = st.bag["oran-berry"]
    assert n == st.data.berry("oran-berry")["harvest"]
    assert plot.grown(ow) is None
    press(g, A)
    settle(g, ow)                                    # PLANT, Oran Berry
    assert st.bag["oran-berry"] == n - 1
    clock[0] += st.data.berry("oran-berry")["hours"]
    assert plot.grown(ow).stage == 1
    st.bag["sprayduck"] = 1
    press(g, A)
    settle(g, ow)
    assert st.plots[plot.key]["w"] == clock[0]
    again = GameState.from_dict(st.data, json.loads(json.dumps(st.to_dict())))
    assert again.plots == st.plots
    for stage in range(5):
        ow.draw(g.canvas)
        clock[0] += st.data.berry("oran-berry")["hours"]


def test_every_berry_is_an_item(ow):
    data = ow.game.data
    assert len(data.berry_ids()) == 64
    assert all(data.item(b).pocket == "berries" for b in data.berry_ids())


# ── people who move ──────────────────────────────────────────────────
def _person(o, tile, **kw):
    s = NpcSpawn(tile, "Bo", "down", ["Hello."], False, **kw)
    o.map.npcs.append(s)
    o._place_people(o.map)
    return next(n for n in o.npcs if n.spawn is s)


def test_wanderers_stay_near_home_and_off_the_player(ow):
    st = ow.game.state
    bo = _person(ow, (6, 6), move="wander", range=1)
    seen = set()
    for _ in range(12000):
        ow.update()
        seen.add(bo.tile)
        assert bo.tile != st.tile
    assert len(seen) > 4
    assert all(abs(x - 6) <= 1 and abs(y - 6) <= 1 for x, y in seen)


def test_pacing_keeps_to_its_axis_and_look_stays_put(ow):
    a = _person(ow, (9, 8), move="horizontal")
    b = _person(ow, (3, 8), move="look")
    rows, turns = set(), set()
    for _ in range(6000):
        ow.update()
        rows.add(a.tile[1])
        turns.add(b.facing)
        assert b.tile == (3, 8)
    assert rows == {8} and len(turns) == 4


def test_people_do_not_all_set_off_at_once(ow):
    """Each has a first pause of their own when the map loads. Whoever is
    there already keeps theirs when the flags change the company."""
    dice = ow.game.state.rng.getstate()
    ow.map.npcs += [NpcSpawn((x, 9), f"P{x}", "down", ["Hello."], False,
                             move="look") for x in range(1, 9)]
    people = ow._place_people(ow.map)
    first = {}
    for t in range(200):
        before = [n.think for n in people]
        ow.update()
        for n, was in zip(people, before):
            if n.think > was or was == 0:            # had an idea just now
                first.setdefault(n.name, t)
    assert len(first) == 8 and max(first.values()) <= 160
    assert len(set(first.values())) >= 6
    assert ow.game.state.rng.getstate() == dice      # battles keep their luck
    left = [n.think for n in people]
    _person(ow, (6, 6))
    assert [n.think for n in people] == left


def test_talking_waits_for_the_step_and_scripts_stop_them(ow):
    g = ow.game
    bo = _person(ow, (6, 5), move="vertical")
    bo.path, bo.roaming, bo.move_px = [(6, 5)], True, 1    # ends in front
    press(g, A)
    assert g.top is ow
    for _ in range(60):
        g.tick()
        if g.top is not ow:
            break
    assert g.top is not ow and bo.facing == "left"
    settle(g, ow)
    ow.start_script([{"wait": 600}])
    at = bo.path[0] if bo.path else bo.tile          # finishes its step
    for _ in range(500):
        ow.update()
    assert bo.tile == at


def test_a_step_of_their_own_never_resumes_a_script(ow):
    bo = _person(ow, (9, 9), move="wander")
    ow._send(bo, "left")
    ow.start_script([{"wait": 300}, {"set_flag": "done"}])
    for _ in range(100):
        ow.update()
    assert bo.tile == (8, 9) and "done" not in ow.game.state.flags


# ── double battles on the map ────────────────────────────────────────
def test_partners_fight_together(ow):
    g, st = ow.game, ow.game.state
    ann = trainer(ow, (6, 5), "Ann", party="patrat:3|pidove:4", partner="Ben")
    trainer(ow, (6, 4), "Ben", party="lillipup:5")
    press(g, A)                                      # one creature: refused
    assert ow.script is not None
    settle(g, ow)
    assert not isinstance(g.top, BattleScene)
    st.party.append(PokemonState.generate(st.data, "pidove", 8, rng=st.rng))
    press(g, A)
    for _ in range(300):
        if isinstance(g.top, BattleScene):
            break
        press(g, A)
        g.tick()
    b = g.top
    assert b.doubles
    assert [p.state.species_id for p in b.eng.actives("p2")] == [
        "patrat", "lillipup"]
    g.last_battle = "p1"
    g.pop()
    assert {"beat_Ann", "beat_Ben"} <= st.flags
    assert ow._partner_of(ann) is None


def test_a_pair_brings_the_teams_they_have_alone(ow):
    ann = trainer(ow, (6, 5), "Ann", party="patrat:3|pidove:4", partner="Ben")
    ben = trainer(ow, (6, 4), "Ben", party="lillipup:5")
    data = ow.game.state.data

    def team(who):
        step = next(s["battle"] for s in ow._trainer_script(who)
                    if "battle" in s)
        return {m.species_id: m.to_dict() for m in trainer_party(step, data)}
    both = team(ann)
    assert len(both) == 3 and team(ben) == both      # whoever starts it
    alone = {}
    for who in (ann, ben):
        alone |= {m.species_id: m.to_dict()
                  for m in trainer_party(ow._battle_of(who), data)}
    assert alone == both


def test_double_trainer_waits_for_two(ow):
    st = ow.game.state
    trainer(ow, (8, 5), sight=4, party="patrat:3|patrat:3", format="double")
    assert not ow._check_trainer_los()
    st.party.append(PokemonState.generate(st.data, "pidove", 8, rng=st.rng))
    assert ow._check_trainer_los()


def test_a_trainer_who_turns_sees_you(ow):
    trainer(ow, (8, 5), facing="up", sight=4, move="look")
    for _ in range(4000):
        ow.update()
        if ow.cutscene is not None:
            break
    assert ow.cutscene is not None


# ── tools ────────────────────────────────────────────────────────────
def test_the_checker_knows_what_blocks():
    tm = SimpleNamespace(npcs=[], trainers=[], things=[
        ThingSpawn((1, 1), "boulder", {}), ThingSpawn((2, 1), "item", {}, flag="f"),
        ThingSpawn((3, 1), "berry_plot", {})])
    assert [in_the_way(tm, x, 1, set()) for x in (1, 2, 3)] == [True, False, True]
    assert not in_the_way(tm, 1, 1, {"can_strength"})


def _lint(tmp_path, objects):
    from pkmn.cli.lint import Lint
    dst = tmp_path / "g"
    shutil.copytree("examples/seamless", dst)
    p = dst / "maps" / "meadow.tmx"
    s = p.read_text()
    obj = "".join(
        f'<object id="{900 + i}" name="{k}" x="{64 + 16 * i}" y="64" width="16"'
        ' height="16"><properties>' + "".join(
            f'<property name="{a}" value="{v}"/>' for a, v in pr.items())
        + "</properties></object>" for i, (k, pr) in enumerate(objects))
    p.write_text(s.replace("</objectgroup>", obj + "</objectgroup>", 1))
    li = Lint(str(dst), GameData("game/data"))
    li.run()
    return "\n".join(li.errors)


def test_lint_checks_the_new_objects(tmp_path):
    errs = _lint(tmp_path, [
        ("item", {"item": "nope"}), ("berry_plot", {"berry": "potion"}),
        ("npc", {"display": "A", "facing": "up", "move": "fly"}),
        ("trainer", {"display": "B", "facing": "up", "sight": 1,
                     "party": "patrat:3", "prize": 1, "flag": "b",
                     "partner": "Nobody"})])
    for want in ("unknown item 'nope'", "unknown berry 'potion'",
                 "bad move 'fly'", "no trainer called 'Nobody'"):
        assert want in errs
