"""Getting around: the region map, the bicycle, Rock Climb, Whirlpool, fog."""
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

from pkmn.battle.damage import accuracy_check  # noqa: E402
from pkmn.game import regionmap  # noqa: E402
from pkmn.game.config import A, B, DOWN, RIGHT, UP  # noqa: E402
from pkmn.game.keybinds import SELECT  # noqa: E402
from pkmn.game.menus import (BagScene, FlyScene, PauseScene,  # noqa: E402
                             TownMapScene)
from pkmn.game.menus.pause import fly_scene  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.state import GameState  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


def start(game_dir):
    g = Game(headless=True, seed=5, game_dir=str(game_dir))
    g.daynight = "day"
    o = OverworldScene(g)
    g.push(o)
    return g, o


@pytest.fixture
def ow():
    """An open field whose tile flags the test sets in `o.ground`."""
    g, o = start("examples/seamless")
    m = o.map
    m.npcs, m.trainers, m.things, m.triggers = [], [], [], []
    m.warps, m.signs, m.connections = {}, {}, {}
    m.is_seamless = True
    o.ground = {}
    m._merged = lambda x, y, z=0: (o.ground.get((x, y), {})
                                   if m.in_bounds(x, y) else {"blocked": True})
    m.elev_layer = None
    o.people, o.scripts = {}, {}
    g.state.tile, g.state.facing = (3, 5), RIGHT
    g.state.bag = {"bicycle": 1, "town-map": 1}
    yield o
    pygame.quit()


def press(g, *keys):
    for k in keys:
        g.top.handle(SimpleNamespace(held=set(), pressed={k}))


def walk(o, key, n=60):
    """Hold a direction for one step; frames it took, 0 if it can't."""
    t0 = o.game.state.tile
    for f in range(n):
        if not o.moving:
            o.handle(SimpleNamespace(held={key}, pressed=set()))
        o.update()
        if o.game.state.tile != t0:
            return f + 1
    return 0


# ── bicycle ──────────────────────────────────────────────────────────

def test_bicycle_gears_are_faster(ow):
    g = ow.game
    foot = walk(ow, RIGHT)
    assert ow.toggle_bike() == "" and g.state.bike == "low"
    low = walk(ow, RIGHT)
    press(g, B)
    assert g.state.bike == "high"
    assert foot > low > walk(ow, RIGHT) > 0


def test_bicycle_only_tiles_and_slopes(ow):
    ow.ground = {(4, 5): {"bike_only": True}, (3, 4): {"mud_slope": True}}
    assert not walk(ow, RIGHT) and not walk(ow, UP)
    ow.toggle_bike()
    assert not walk(ow, UP)                       # low gear isn't enough
    ow.game.state.bike = "high"
    assert walk(ow, UP) and walk(ow, DOWN) and walk(ow, RIGHT)
    assert "can't get off" in ow.toggle_bike()
    assert ow.game.state.bike


def test_no_cycling_indoors(ow):
    ow.map.is_seamless = False
    assert ow.toggle_bike() and not ow.game.state.bike
    ow.map.props["bike"] = True
    try:
        assert ow.toggle_bike() == ""
    finally:
        del ow.map.props["bike"]


def test_registered_item_is_used_with_select_and_saved(ow):
    g = ow.game
    bag = BagScene(g)
    g.push(bag)
    while not any(k == "bicycle" for k, _ in bag.items()):
        press(g, RIGHT)
    bag.cursor = [k for k, _ in bag.items()].index("bicycle")
    press(g, SELECT, B)
    press(g, SELECT)
    assert g.state.bike == "low" and g.top is ow
    ow.draw(g.canvas)
    st = GameState.from_dict(g.data, json.loads(json.dumps(g.state.to_dict())))
    assert (st.bike, st.registered) == ("low", "bicycle")
    press(g, SELECT)
    assert not g.state.bike


# ── Rock Climb and Whirlpool ─────────────────────────────────────────

def test_rock_climb_crosses_the_whole_wall(ow):
    g = ow.game
    ow.ground = {(x, 5): {"rock_climb": True} for x in (4, 5, 6)}
    assert not walk(ow, RIGHT)
    press(g, A)
    assert g.top is not ow                        # only a hint
    while g.top is not ow:
        press(g, A)
    g.state.flags.add("can_rock_climb")
    press(g, A)
    while g.top is not ow:
        press(g, A)
    for _ in range(120):
        ow.update()
    assert g.state.tile == (7, 5) and not ow.crossing


def test_wall_without_footing_beyond_is_refused(ow):
    ow.game.state.flags.add("can_rock_climb")
    ow.ground = {(4, 5): {"rock_climb": True}, (5, 5): {"blocked": True}}
    kind, step = ow.nav.crossing(ow._pos(3, 5), RIGHT)
    assert kind == "rock_climb" and not step.ok


def test_whirlpool_needs_the_move_and_water_beyond(ow):
    g = ow.game
    water = {"surf": True, "blocked": True}
    ow.ground = {(x, 5): dict(water) for x in range(3, 8)}
    ow.ground[(5, 5)]["whirlpool"] = True
    g.state.flags |= {"can_surf"}
    ow.surfing = True
    assert walk(ow, RIGHT) and not walk(ow, RIGHT)
    g.state.flags.add("can_whirlpool")
    press(g, A)
    while g.top is not ow:
        press(g, A)
    for _ in range(60):
        ow.update()
    assert g.state.tile == (6, 5) and ow.surfing


# ── fog ──────────────────────────────────────────────────────────────

def test_defog_lifts_fog(ow):
    ow.map.props["weather"] = "fog"
    try:
        assert ow.weather() == "fog"
        ow.draw(ow.game.canvas)
        ow.game.state.flags.add("can_defog")
        assert ow.weather() is None
    finally:
        del ow.map.props["weather"]


def test_fog_lowers_accuracy_and_defog_blows_it_away(data, make_mon):
    from pkmn.battle.engine import BattleEngine
    eng = BattleEngine(data, [make_mon("pikachu", moves=["tackle"])],
                       [make_mon("pikachu", moves=["tackle"])], rng=random.Random(1))
    a, b = eng.active("p1"), eng.active("p2")
    move = SimpleNamespace(id="x", accuracy=100, category="physical",
                           is_damaging=True)
    hits = [accuracy_check(move, a, b, rng=eng.rng, weather="fog")
            for _ in range(400)]
    assert 200 < sum(hits) < 280
    from pkmn.battle.moves import HANDLERS
    eng.set_weather("fog", -1, [])
    eng.sides["p2"].spikes, eng.sides["p2"].reflect = 2, 3
    ev = []
    defog = SimpleNamespace(name="Defog", is_damaging=False, targets_user=False,
                            effect=SimpleNamespace(stat_changes=[]))
    HANDLERS["defog"](eng, a, b, defog, ev)
    assert eng.weather is None and not eng.sides["p2"].spikes
    assert not eng.sides["p2"].reflect and len(ev) == 3


# ── region map ───────────────────────────────────────────────────────

def test_region_is_laid_out_from_the_seams():
    g, o = start("examples/velmire")
    pos = regionmap.layout(o.world, "mossgrave")
    assert {"mossgrave", "peatwater_causeway", "ferrows_landing"} <= set(pos)
    for mid, (x, y) in pos.items():               # every seam agrees
        tm = o.world.get(mid)
        for nb, off in ((c, k) for d, (c, k) in tm.connections.items()
                        if d in ("north", "south")):
            assert pos[nb][0] == x + off
    r = regionmap.from_maps(o.world, "mossgrave")
    assert min(a[0] for a in r.areas.values()) == 0
    assert regionmap.through_doors(o.world, "mossgrave_clinic",
                                   r.areas) == "mossgrave"
    pygame.quit()


def test_fly_from_the_region_map():
    g, o = start("examples/velmire")
    o.load_map("ferrows_landing", o.world.get("ferrows_landing").spawn)
    g.state.visited_maps |= {"ferrows_landing", "mossgrave"}
    s = fly_scene(g)
    assert isinstance(s, TownMapScene) and s.spot.name == "Ferrow's Landing"
    g.push(s)
    s.draw(g.canvas)
    pic = regionmap.picture(s.region, o.world, {"mossgrave"})
    x, y, w, h = s.region.areas["mossgrave"]
    town = pygame.transform.average_color(pic.subsurface((x, y, w, h)))
    assert max(town[:3]) > 60 and town[:3] != regionmap.UNSEEN
    unseen = next(p for p in s.region.spots
                  if p.fly and p.fly not in g.state.visited_maps)
    here, s.spot = s.spot, unseen
    press(g, A)
    assert g.top is s and "can't fly" in s.note
    s.spot = here
    for _ in range(5):
        if s.spot.name != "Mossgrave":
            press(g, UP)
    press(g, A)
    assert g.pending_warp[0] == "mossgrave" and g.top is o
    pygame.quit()


def test_a_map_on_the_wall_is_only_to_look_at():
    g, o = start("examples/velmire")
    travel(g)                                    # both ways to travel are on
    g.state.flags.add("can_fly")
    o.load_map("mossgrave_clinic", o.world.get("mossgrave_clinic").spawn)
    g.state.visited_maps |= {"ferrows_landing", "mossgrave"}
    at = g.state.map_id, g.state.tile
    o.start_script([{"town_map": True}, {"set_flag": "looked"}])
    g.tick()
    s = g.top
    assert isinstance(s, TownMapScene) and not s.fly
    assert s.spot.name == "Mossgrave"            # you are here, indoors too
    assert "looked" not in g.state.flags         # the script waits for it
    s.draw(g.canvas)
    s.spot = next(p for p in s.region.spots if p.fly == "ferrows_landing")
    s.draw(g.canvas)
    press(g, A)
    for _ in range(5):
        g.tick()
    assert g.top is o and "looked" in g.state.flags
    assert not g.pending_warp and (g.state.map_id, g.state.tile) == at
    pygame.quit()


def test_a_map_on_the_wall_of_a_game_without_one(monkeypatch):
    g, o = start("examples/velmire")
    monkeypatch.setattr(TownMapScene, "can_show", classmethod(lambda cls, game: []))
    o.start_script([{"town_map": True}])
    g.tick()
    assert not isinstance(g.top, TownMapScene) and g.top is not o
    pygame.quit()


def travel(g, on=True):
    g.manifest.setdefault("features", {}).update(fast_travel=on, fly=True)


def pick(g, label):
    g.push(PauseScene(g))
    g.top.cursor = g.top.OPTIONS.index(label)
    press(g, A)


def test_fast_travel_needs_no_flag_and_only_goes_where_you_have_been():
    g, o = start("examples/velmire")
    g.state.flags.discard("can_fly")
    assert "FAST TRAVEL" not in PauseScene(g).OPTIONS     # off by default
    travel(g)
    g.state.flags.add("can_fly")
    assert "FLY" not in PauseScene(g).OPTIONS             # it replaces FLY
    g.state.flags.discard("can_fly")
    o.load_map("ferrows_landing", o.world.get("ferrows_landing").spawn)
    g.state.visited_maps |= {"ferrows_landing", "mossgrave"}
    pick(g, "FAST TRAVEL")
    s = g.top
    assert isinstance(s, TownMapScene) and s.words["title"] == "FAST TRAVEL"
    s.draw(g.canvas)
    here = s.spot
    s.spot = next(p for p in s.region.spots
                  if p.fly and p.fly not in g.state.visited_maps)
    press(g, A)
    assert g.top is s and "discovered" in s.note and not g.pending_warp
    s.spot = next((p for p in s.region.spots if not p.fly), here)
    if not s.spot.fly:
        press(g, A)
        assert g.top is s and s.note == "You can't travel there."
    s.spot = next(p for p in s.region.spots if p.fly == "mossgrave")
    press(g, A)
    assert g.pending_warp[0] == "mossgrave" and g.top is o
    assert "fly" not in " ".join(FlyScene(g).words.values()).lower()
    pygame.quit()


def test_fast_travel_starts_out_of_doors():
    g, o = start("examples/velmire")
    travel(g)
    o.load_map("mossgrave_clinic", o.world.get("mossgrave_clinic").spawn)
    assert not o.can_fast_travel()
    pick(g, "FAST TRAVEL")
    assert isinstance(g.top, PauseScene) and "from here" in g.top.note
    g.top.draw(g.canvas)
    g.pop()
    o.map.props["fast_travel"] = True                     # the map decides
    assert o.can_fast_travel()
    o.map.props.pop("fast_travel")
    o.map.props["fly_name"] = "Clinic Isle"               # an island town
    assert o.can_fast_travel()
    o.map.props.pop("fly_name")
    o.load_map("mossgrave", o.world.get("mossgrave").spawn)
    assert o.can_fast_travel()
    o.map.props["fast_travel"] = False
    assert not o.can_fast_travel()
    o.map.props.pop("fast_travel")
    g.state.safari = {"map": "mossgrave"}
    assert not o.can_fast_travel()
    pygame.quit()


def test_own_region_picture(tmp_path):
    game = tmp_path / "game"
    shutil.copytree("examples/velmire", game)
    pygame.image.save(pygame.Surface((64, 48)), str(game / "isle.png"))
    spec = {"name": "Isle", "image": "isle.png", "cell": 8, "places": [
        {"name": "Moss", "maps": ["mossgrave"], "x": 2, "y": 1}]}
    (game / "region_map.json").write_text(json.dumps(spec))
    g, o = start(game)
    o.load_map("mossgrave_clinic", o.world.get("mossgrave_clinic").spawn)
    s = TownMapScene(g)
    assert s.region.size == (8, 6) and s.spot.name == "Moss"
    assert s.here == (2.5, 1.5)
    s.draw(g.canvas)
    # a town that isn't on the picture is still in the list
    g.state.visited_maps |= {"saltreach"}
    assert isinstance(fly_scene(g), FlyScene)

    from pkmn.cli.lint import Lint
    spec["places"][0]["maps"] = ["nowhere"]
    (game / "region_map.json").write_text(json.dumps(spec))
    lint = Lint(str(game), g.data)
    lint.run()
    assert any("nowhere" in str(e) for e in lint.errors)
    pygame.quit()


def test_markers_by_kind(tmp_path):
    """Towns are squares, grey then blue; routes and dungeons are circles,
    grey then green. On the Town Map and on the travel map alike."""
    from pkmn.game.menus.townmap import (BLUE, GREEN, GREY, PLACE_R, TOWN_R,
                                         WHITE)
    game = tmp_path / "game"
    shutil.copytree("examples/velmire", game)
    pygame.image.save(pygame.Surface((200, 120)), str(game / "isle.png"))
    spec = {"image": "isle.png", "cell": 1, "places": [
        {"name": "Moss", "kind": "town", "maps": ["mossgrave", "mossgrave_clinic"],
         "x": 40, "y": 60},
        {"name": "Causeway", "kind": "route", "maps": ["peatwater_causeway"],
         "x": 80, "y": 60},
        {"name": "Mine", "kind": "dungeon", "maps": ["salt_mine_deep"],
         "x": 120, "y": 60},
        {"name": "Dot", "maps": ["saltreach"], "x": 160, "y": 60}]}
    g, o = start(game)

    def look(fly, visited, **region):
        """{place: (its colour, whether its corners are filled)}"""
        (game / "region_map.json").write_text(json.dumps({**spec, **region}))
        g.state.visited_maps = set(visited)
        s = TownMapScene(g, fly=fly)
        s.here = s.spot = None                   # nothing drawn over them
        s.draw(g.canvas)
        out = {}
        for p in s.region.spots:
            x, y = s._px(*p.centre)
            r = (TOWN_R if p.kind == "town" else PLACE_R) - 1
            out[p.name] = (tuple(g.canvas.get_at((x, y))[:3]),
                           g.canvas.get_at((x - r, y - r))
                           == g.canvas.get_at((x - r, y)))
        return out

    everywhere = {"mossgrave", "peatwater_causeway", "salt_mine_deep"}
    for fly in (False, True):
        new = look(fly, ())
        assert new["Moss"] == (GREY, True)
        assert new["Causeway"] == new["Mine"] == (GREY, False)
        been = look(fly, everywhere)
        assert been["Moss"] == (BLUE, True)
        assert been["Causeway"] == been["Mine"] == (GREEN, False)
        # blue means it can be flown to: a room of the town isn't enough
        assert look(fly, {"mossgrave_clinic"})["Moss"] == (GREY, True)
        swapped = look(fly, everywhere, shapes={
            "town": "circle", "route": "square", "dungeon": "square"})
        assert swapped["Moss"] == (BLUE, False)
        assert swapped["Causeway"] == swapped["Mine"] == (GREEN, True)
    assert look(False, ())["Dot"] == (WHITE, True)       # as it always was
    pygame.quit()


def test_lint_knows_the_kinds_of_places(tmp_path):
    from pkmn.cli.lint import Lint
    from pkmn.data.repository import GameData
    game = tmp_path / "game"
    shutil.copytree("examples/velmire", game)

    def errors(kind, shapes):
        (game / "region_map.json").write_text(json.dumps({
            "shapes": shapes, "places": [{"name": "Moss", "kind": kind,
                                          "maps": ["mossgrave"], "x": 2, "y": 1}]}))
        lint = Lint(str(game), GameData(os.path.join("game", "data")))
        lint.check_region_map()
        return lint.errors
    assert not any("kind" in str(e) or "shapes" in str(e)
                   for e in errors("town", {"town": "circle"}))
    assert any("castle" in str(e) for e in errors("castle", {}))
    assert any("star" in str(e) for e in errors("town", {"town": "star"}))
