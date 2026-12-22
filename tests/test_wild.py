"""Meeting wild Pokemon: time of day, swarms, honey trees, the Poke Radar,
roamers and the `wild` script command."""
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

from pkmn.battle.state import P2, MoveAction, RunAction  # noqa: E402
from pkmn.game.battle_scene import BattleScene  # noqa: E402
from pkmn.game.config import A  # noqa: E402
from pkmn.game.dialog import fill_text  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.state import GameState  # noqa: E402
from pkmn.game.tilemap import ThingSpawn  # noqa: E402
from pkmn.game.wild import shiny_patch_odds  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


def slot(species, w=1, **kw):
    return {"species": species, "min": 10, "max": 10, "weight": w, **kw}


@pytest.fixture
def ow():
    """A field of tall grass, the player in the middle; the clock is ours."""
    g = Game(headless=True, seed=5, game_dir="examples/seamless")
    g.daynight = "day"
    g.hours = 480000.0
    g.now = lambda: g.hours
    o = OverworldScene(g)
    g.push(o)
    m = o.map
    m.npcs, m.trainers, m.things, m.triggers = [], [], [], []
    m.warps, m.signs = {}, {}
    m._merged = lambda x, y, z=0: ({"grass": True} if m.in_bounds(x, y)
                                   else {"blocked": True})
    m.elev_layer = None
    o.people = {}
    g.state.tile = (m.width // 2, m.height // 2)
    yield o
    pygame.quit()


def press(g, *keys):
    for k in keys:
        g.top.handle(SimpleNamespace(held=set(), pressed={k}))


def finish(o, result):
    """End the battle on top with a result."""
    assert isinstance(o.game.top, BattleScene)
    o.game.last_battle = result
    o.game.pop()


def foe(o):
    return o.game.top.eng.active(P2).state


# ── tables ───────────────────────────────────────────────────────────

def test_slots_depend_on_time_and_flags(ow):
    ow._encounters = {ow.map.id: [slot("pidgey", time="morning, day"),
                                  slot("hoothoot", time="night"),
                                  slot("ditto", if_flag="later")]}

    def names():
        return [s["species"] for s in ow.wild.table("land")]
    assert names() == ["pidgey"]
    ow.game.daynight = "night"
    assert names() == ["hoothoot"]
    ow.game.state.flags.add("later")
    assert names() == ["hoothoot", "ditto"]


def test_one_swarm_a_day_and_people_can_tell(ow):
    maps = [m for m in ("meadow", "glade", "dell")]
    ow._encounters = {m: [slot("pidgey"), slot("doduo", swarm=True)]
                      for m in maps}
    seen = set()
    for _ in range(30):
        place, species = ow.wild.swarm()
        assert ow.wild.swarm() == (place, species)       # all day long
        seen.add(place)
        ow.game.state.map_id = place
        assert len(ow.wild.table("land")) == 2
        ow.game.state.map_id = next(m for m in maps if m != place)
        assert len(ow.wild.table("land")) == 1
        ow.game.hours += 24
    assert seen == set(maps)
    text = fill_text(ow.game, "{swarm} at {swarm_place}")
    assert text.startswith("Doduo at ") and "{" not in text


# ── honey ────────────────────────────────────────────────────────────

def test_honey_tree(ow):
    g, st = ow.game, ow.game.state
    ow._encounters = {"*": {"honey": [slot("combee")]}}
    x, y = st.tile
    ow.map.things.append(ThingSpawn((x + 1, y), "honey_tree", {}))
    ow._place_people(ow.map)
    st.facing, st.bag = "right", {"honey": 1}
    st.rng = random.Random(1)
    tree = next(n for n in ow.npcs if n.spawn.kind == "honey_tree")

    def talk():
        press(g, A)
        while g.top is not ow and not isinstance(g.top, BattleScene):
            press(g, A)
    talk()
    assert "honey" not in st.bag and ow.wild.tree(tree.key)[0] == "waiting"
    ow.draw(g.canvas)
    g.hours += 5
    talk()
    assert g.top is ow
    g.hours += 2
    assert ow.wild.tree(tree.key)[0] == "ready"
    ow.draw(g.canvas)
    st.wild = json.loads(json.dumps(st.to_dict()))["wild"]
    talk()
    assert foe(ow).species_id == "combee"
    assert ow.wild.tree(tree.key)[0] == "bare"
    st.wild["trees"][tree.key] = {"t": g.hours, "species": "combee", "level": 5}
    g.hours += 25
    assert ow.wild.tree(tree.key)[0] == "bare"           # it left


# ── Poke Radar ───────────────────────────────────────────────────────

def test_radar_builds_a_chain(ow):
    g, st, w = ow.game, ow.game.state, ow.wild
    ow._encounters = {ow.map.id: [slot("pidgey"),
                                  slot("nidoran-m", 50, radar=True)]}
    assert [s["species"] for s in w.table("land")] == ["pidgey"]
    assert w.use_radar() == "" and w.patches
    assert "more steps" in w.use_radar()
    met = []
    home = st.tile
    for i in range(4):
        spot = next(iter(w.patches))
        w.patches[spot]["same"] = i > 0
        st.tile = spot
        assert w.stepped()
        met.append(foe(ow).species_id)
        finish(ow, "p1" if i % 2 else "caught")
        st.tile = home
        for _ in range(40):                   # an edge can leave no grass
            if w.patches:
                break
            keep = dict(w.chain or {"species": met[-1], "level": 10, "n": i + 1})
            w.chain = keep
            w.scan()
    assert len(set(met)) == 1 and w.chain["n"] == 4
    ow.draw(g.canvas)
    st.tile = next(iter(w.patches))
    w.stepped()
    finish(ow, "escaped")
    assert w.chain is None and not w.patches


def test_a_shiny_patch_holds_a_shiny(ow):
    w = ow.wild
    ow._encounters = {ow.map.id: [slot("pidgey")]}
    w.chain = {"species": "pidgey", "level": 10, "n": 40}
    w.patches = {ow.game.state.tile: {"same": True, "shiny": True}}
    ow.draw(ow.game.canvas)
    assert w.stepped() and foe(ow).shiny
    assert shiny_patch_odds(40) == pytest.approx(1 / 200, rel=.01)
    assert shiny_patch_odds(99) == shiny_patch_odds(40) > shiny_patch_odds(0)


def test_other_battles_and_walking_off_end_the_chain(ow):
    w, st = ow.wild, ow.game.state
    ow._encounters = {ow.map.id: [slot("pidgey")]}
    for end in ("meet", "walk"):
        w.chain = {"species": "pidgey", "level": 10, "n": 3}
        w.patches = {(0, 0): {"same": False, "shiny": False}}
        if end == "meet":
            assert ow._roll_encounter("land")
            finish(ow, "p1")
        else:
            st.tile = (9, 0)
            assert not w.stepped()
        assert w.chain is None and not w.patches


# ── roamers ──────────────────────────────────────────────────────────

def test_roamer_moves_flees_and_remembers(ow):
    g, st, w = ow.game, ow.game.state, ow.wild
    route = ["meadow", "glade", "dell"]
    ow._encounters = {"*": {"roaming": [
        {"species": "entei", "level": 40, "maps": route}]}}
    (_, s), = w.roamers()
    where = {s["map"]}
    for _ in range(12):
        w.move_roamers()
        where.add(s["map"])
    assert where == set(route)
    s["map"] = st.map_id
    while not isinstance(g.top, BattleScene):
        w.roll("land")
    b = g.top
    assert foe(ow).species_id == "entei"
    assert isinstance(b.ai.choose_action(b.eng), RunAction)
    b.eng.active(P2).vol.no_escape = True
    assert isinstance(b.ai.choose_action(b.eng), MoveAction)
    b.eng.active(P2).vol.no_escape = False
    foe(ow).current_hp = 7
    ev = b.eng.submit_turn(b.eng.legal_actions("p1")[0], RunAction())
    assert b.eng.winner == "escaped" or foe(ow).current_hp == 0, ev
    foe(ow).current_hp = 7
    finish(ow, "escaped")
    assert s["mon"]["current_hp"] == 7 and s["map"] != "nowhere"
    st2 = GameState.from_dict(st.data, json.loads(json.dumps(st.to_dict())))
    assert st2.wild == st.wild
    s["map"] = st.map_id
    while not isinstance(g.top, BattleScene):
        w.roll("land")
    assert foe(ow).current_hp == 7
    finish(ow, "caught")
    assert w.roamers() == []


# ── the script command ───────────────────────────────────────────────

@pytest.mark.parametrize("result,flags", [
    ("caught", {"done", "got", "after"}), ("p1", {"done", "after"}),
    ("escaped", set())])
def test_wild_script_command(ow, result, flags):
    ow.start_script([{"wild": {"species": "giratina", "level": 47,
                               "flag": "done", "caught_flag": "got"}},
                     {"set_flag": "after"}])
    assert ow.game.top.wild and foe(ow).level == 47
    finish(ow, result)
    assert ow.game.state.flags & {"done", "got", "after"} == flags


def test_smashed_rocks_can_hide_something(ow):
    g = ow.game
    x, y = g.state.tile
    g.state.facing = "right"
    g.state.flags.add("can_rock_smash")
    ow.map._merged = lambda *a: {"rock_smash": True, "blocked": True}
    ow._encounters = {ow.map.id: {"rock_smash": [slot("geodude")]}}
    for _ in range(40):
        ow.map.smashed.clear()
        press(g, A)
        if g.top is not ow:
            break
    assert foe(ow).species_id == "geodude"


def test_lint_reads_the_new_tables(tmp_path):
    from pkmn.cli.lint import Lint
    from pkmn.cli.sprites import species_for_game
    from pkmn.data.repository import GameData
    game = tmp_path / "game"
    shutil.copytree("examples/seamless", game)
    manifest = json.loads((game / "game.json").read_text())
    manifest.pop("dex", None)                    # every species is allowed
    (game / "game.json").write_text(json.dumps(manifest))

    def errors(enc):
        (game / "encounters.json").write_text(json.dumps(enc))
        lint = Lint(str(game), GameData("game/data"))
        lint.run()
        return [str(e) for e in lint.errors]
    good = {"meadow": {"land": [slot("pidgey", time="day,night", swarm=True)]},
            "*": {"honey": [slot("combee")], "roaming": [
                {"species": "entei", "level": 40, "maps": ["meadow"]}]}}
    assert errors(good) == []
    assert {"pidgey", "combee", "entei"} <= species_for_game(str(game))
    assert any("noon" in e for e in errors({"meadow": [slot("pidgey",
                                                            time="noon")]}))
    assert any("mars" in e for e in errors(
        {"*": {"roaming": [{"species": "entei", "maps": ["mars"]}]}}))
