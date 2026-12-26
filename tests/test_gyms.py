"""Double-battle switching, trainer classes and styles, moving platforms."""
import json
import os
import random
import re
import shutil
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.battle.ai import GreedyAI  # noqa: E402
from pkmn.battle.engine import BattleEngine  # noqa: E402
from pkmn.battle.state import (ItemAction, MoveAction, P1, P2,  # noqa: E402
                               SwitchAction)
from pkmn.battle.tactics import TrainerAI  # noqa: E402
from pkmn.cli.lint import Lint  # noqa: E402
from pkmn.data.repository import GameData  # noqa: E402
from pkmn.game import trainer_class  # noqa: E402
from pkmn.game.battle_scene import BattleScene  # noqa: E402
from pkmn.game.config import DOWN, LEFT, RIGHT, TILE  # noqa: E402
from pkmn.game.nav import Nav, Pos  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.platforms import parse_route, read  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.state import GameState  # noqa: E402
from pkmn.game.tilemap import TrainerSpawn, World  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


@pytest.fixture(scope="module")
def data():
    return GameData("game/data")


def ai(style="", smart=True, seed=1, **kw):
    return TrainerAI(P2, random.Random(seed), smart=smart, style=style, **kw)


def double(data, p1, p2):
    return BattleEngine(data, p1, p2, rng=random.Random(3), format="double")


# ── double battles ───────────────────────────────────────────────────
def test_a_helpless_battler_makes_way_in_a_double(data, make_mon):
    ghosts = [make_mon(s, 40, moves=["shadow-ball"])
              for s in ("gengar", "misdreavus")]
    eng = double(data, ghosts, [
        make_mon("snorlax", 40, moves=["tackle"]),
        make_mon("umbreon", 40, moves=["bite"]),
        make_mon("bidoof", 5, moves=["tackle"]),
        make_mon("houndoom", 40, moves=["bite"])])
    first, second = ai().choose_actions(eng, 2)
    assert first == SwitchAction(3) and second.move_id == "bite"
    eng.submit_turn([MoveAction("shadow-ball", 0)] * 2, [first, second])
    assert eng.actives(P2)[0].name == "Houndoom"
    # the plain trainer stays, as ever
    assert all(isinstance(a, MoveAction)
               for a in ai(smart=False).choose_actions(eng, 2))


def test_one_switch_a_turn_and_never_the_same_one(data, make_mon):
    ghosts = [make_mon("gengar", 40, moves=["shadow-ball"]) for _ in range(2)]
    eng = double(data, ghosts, [make_mon("snorlax", 40, moves=["tackle"]),
                                make_mon("snorlax", 40, moves=["tackle"]),
                                make_mon("houndoom", 40, moves=["bite"]),
                                make_mon("umbreon", 40, moves=["bite"])])
    acts = ai().choose_actions(eng, 2)
    assert sum(isinstance(a, SwitchAction) for a in acts) == 1
    for bp in eng.actives(P2):                  # Perish Song: both must go
        bp.vol.perish_count = 1
    acts = ai().choose_actions(eng, 2)
    assert {a.party_index for a in acts} == {2, 3}
    eng.submit_turn([MoveAction("shadow-ball", 0)] * 2, acts)


def test_earthquake_spares_the_partner(data, make_mon):
    def pick(partner, who):
        eng = double(data, [make_mon("blissey", 50, moves=["tackle"])
                            for _ in range(2)],
                     [make_mon("golem", 50, moves=["earthquake", "stone-edge"]),
                      partner])
        return who.choose_actions(eng, 2)[0].move_id
    weak = make_mon("magneton", 50, moves=["thunderbolt"])
    bird = make_mon("pidgeot", 50, moves=["wing-attack"])
    assert pick(weak, ai()) == "stone-edge"
    assert pick(bird, ai()) == "earthquake"
    assert pick(weak, GreedyAI(P2, random.Random(1))) == "earthquake"


def test_the_replacement_looks_at_both_foes(data, make_mon):
    eng = double(data, [make_mon("bidoof", 5, moves=["tackle"]),
                        make_mon("gyarados", 50, moves=["surf"])],
                 [make_mon("snorlax", 40), make_mon("snorlax", 40),
                  make_mon("golem", 50, moves=["tackle"]),
                  make_mon("jolteon", 50, moves=["thunderbolt"])])
    assert ai().choose_replacement(eng, 0) == 3


# ── styles ───────────────────────────────────────────────────────────
def test_styles(data, make_mon):
    def pick(style, me, foe=None, hurt=1.0):
        eng = BattleEngine(data, [foe or make_mon("snorlax", 50, moves=["tackle"])],
                           [me], rng=random.Random(3))
        me.current_hp = int(me.max_hp * hurt)
        return ai(style).choose_action(eng).move_id
    rose = make_mon("roserade", 50, moves=["sleep-powder", "absorb"])
    assert pick("", rose) == "sleep-powder"
    assert pick("attacker", rose) == "absorb"
    dance = make_mon("scizor", 50, moves=["swords-dance", "metal-claw"])
    wall = make_mon("skarmory", 50, moves=["peck"])
    assert pick("setup", dance, wall) == "swords-dance"
    puncher = make_mon("machamp", 50, moves=["dynamic-punch", "brick-break"])
    assert pick("", puncher) == "brick-break"
    assert pick("risky", puncher) == "dynamic-punch"


def test_cautious_trainers_heal_sooner(data, make_mon):
    eng = BattleEngine(data, [make_mon("bidoof", 5)], [make_mon("snorlax", 40)],
                       rng=random.Random(3))
    me = eng.active(P2)
    me.state.current_hp = me.max_hp * 2 // 5
    assert isinstance(ai(items="potion").choose_action(eng), MoveAction)
    assert ai("cautious", items="potion").choose_action(eng) \
        == ItemAction("potion", 0)


# ── the field ────────────────────────────────────────────────────────
KINDS = {"#": {"blocked": True}, ".": {}, "~": {"surf": True}}


@pytest.fixture
def ow():
    """`lay` puts rows of tiles down from (5, 5) on; the player stands
    there facing right."""
    g = Game(headless=True, seed=5)
    g.daynight = "day"
    o = OverworldScene(g)
    g.push(o)
    m = o.map
    m.npcs, m.trainers, m.things, m.triggers = [], [], [], []
    m.warps, m.signs, m.connections = {}, {}, {}
    m.elev_layer = None
    o.people, o.scripts, o._encounters = {}, {}, {}

    def lay(*rows, **objects):
        def at(x, y, z=0):
            if (x, y) in m.decks:
                return {}
            if 0 <= y - 5 < len(rows) and 0 <= x - 5 < len(rows[0]):
                return KINDS[rows[y - 5][x - 5]]
            return {"blocked": True}
        m._merged = at
        m.platforms = [read(t, w, h, {**p, "display": name})
                       for name, (t, w, h, p) in objects.items()]
        o.fleet.reset()
    o.lay = lay
    g.state.tile, g.state.facing = (5, 5), RIGHT
    yield o
    pygame.quit()


def hold(ow, key, frames=400, until=None):
    for _ in range(frames):
        ow.handle(SimpleNamespace(pressed=set(), held={key} if key else set()))
        ow.update()
        if until and until():
            return
    assert not until, "never happened"


def settle(ow):
    for _ in range(600):
        ow.update()
        if not ow.moving and not ow.fleet.busy():
            return
    raise AssertionError("still busy")


# ── classes ──────────────────────────────────────────────────────────
CLASSES = {"leader": {"title": "Leader", "style": "setup", "prize": 120,
                      "items": "potion", "music": "battle_leader",
                      "sprite": "npc", "leader": True},
           "kid": {"title": "Youngster", "ai": "basic"}}


def test_a_class_fills_the_gaps(ow):
    ow.game.manifest["trainer_classes"] = CLASSES
    got = trainer_class.fill(ow.game, {
        "trainer": "Ann", "party": "patrat:3|onix:14", "prize": None,
        "trainer_class": "leader", "items": ""})
    assert (got["trainer"], got["prize"], got["items"], got["ai"],
            got["style"], got["leader"]) \
        == ("Leader Ann", 1680, "potion", "smart", "setup", True)
    assert trainer_class.fill(ow.game, got) == got
    own = trainer_class.fill(ow.game, {
        "party": "patrat:3", "trainer_class": "leader", "ai": "basic",
        "prize": 5, "items": "full-restore"})
    assert (own["ai"], own["prize"], own["items"]) == ("basic", 5, "full-restore")
    plain = {"trainer": "Bo", "party": "patrat:3", "prize": 7}
    assert {k: v for k, v in trainer_class.fill(ow.game, plain).items() if v} \
        == plain


def test_a_trainer_on_the_map_has_a_class(ow):
    ow.game.manifest["trainer_classes"] = CLASSES
    ow.lay("." * 12)
    ow.map.trainers.append(TrainerSpawn(
        (9, 5), "Ann", "left", 0, "onix:14", None, "beat_ann", ["Hi!"], ["Bye."],
        trainer_class="leader"))
    ow._place_people(ow.map)
    ann = ow.npcs[0]
    assert ann.sprite == "npc"
    battle = ow._trainer_script(ann)[-1]["battle"]
    assert battle["trainer"] == "Leader Ann" and battle["prize"] == 1680
    st = ow.game.state
    st.heal_party()
    before = st.party[0].friendship
    ow.start_script([{"battle": battle}])
    scene = ow.game.top
    assert isinstance(scene, BattleScene) and scene.ai.style == {"setup"}
    scene._note_matchup()
    scene._note_matchup()
    assert st.party[0].friendship == before + 3        # once, for being there


# ── platforms ────────────────────────────────────────────────────────
def test_routes():
    assert parse_route("right:2 down | up:1") == [["right", "right", "down"],
                                                  ["up"]]
    for bad in ("", "sideways:2", "right:x", "right:2|"):
        with pytest.raises(ValueError):
            parse_route(bad)
    p = read((1, 1), 2, 1, {"route": "right:4|down:4|left:4|up:4"})
    assert p.round and p.stops == [(1, 1), (5, 1), (5, 5), (1, 5)]
    assert p.path(3, 0) == ["up"] * 4
    back = read((1, 1), 1, 1, {"route": "right:2 down:1|down:3"})
    assert back.path(1, 0) == ["up", "left", "left"]


GAP = ("...#######...",)


def test_a_ride_across_and_back(ow):
    ow.lay(*GAP, lift=((8, 5), 1, 1, {"route": "right:6"}))
    st = ow.game.state
    hold(ow, RIGHT, until=lambda: st.tile == (15, 5))
    assert 8 not in {t[0] for t in ow.map.decks} and (14, 5) in ow.map.decks
    settle(ow)
    hold(ow, LEFT, until=lambda: st.tile == (7, 5))
    assert (8, 5) in ow.map.decks


def test_the_ride_carries_the_player_smoothly(ow):
    ow.lay(*GAP, lift=((8, 5), 1, 1, {"route": "right:6"}))
    st, xs = ow.game.state, []
    st.tile = (7, 5)
    canvas = pygame.Surface((1024, 768))
    for _ in range(300):
        ow.handle(SimpleNamespace(pressed=set(),
                                  held={RIGHT} if st.tile[0] < 8 else set()))
        ow.update()
        ow.draw(canvas)
        xs.append(ow._player_px()[0])
    assert st.tile == (14, 5) and xs[-1] == 14 * TILE
    assert all(0 <= b - a <= TILE // 8 for a, b in zip(xs, xs[1:]))


def test_it_comes_when_called(ow):
    ow.lay(*GAP, lift=((8, 5), 1, 1, {"route": "right:6"}))
    st = ow.game.state
    st.tile, st.facing = (15, 5), LEFT
    hold(ow, LEFT, 3)
    assert st.tile == (15, 5) and ow.fleet.busy()
    settle(ow)
    assert (14, 5) in ow.map.decks
    hold(ow, LEFT, until=lambda: st.tile == (7, 5))


def test_a_wide_deck_is_floor_to_walk_on(ow):
    ow.lay("..####..", "..####..", lift=((7, 5), 2, 2, {"route": "right:2"}))
    st = ow.game.state
    hold(ow, RIGHT, until=lambda: st.tile[0] >= 9)
    settle(ow)
    assert st.tile == (9, 5)
    hold(ow, DOWN, 40)                       # about on it: it stays
    settle(ow)
    assert st.tile == (9, 6) and (9, 5) in ow.map.decks


def test_one_that_goes_by_itself(ow):
    ow.lay(*GAP, ferry=((8, 5), 1, 1, {"route": "right:6", "when": "loop",
                                       "wait": 30}))
    st = ow.game.state
    ferry = ow.fleet.on(ow.map)[0]
    seen = set()
    for _ in range(1200):
        ow.update()
        seen.add(ferry.tile[0])
    assert seen == set(range(8, 15)) and st.tile == (5, 5)
    hold(ow, RIGHT, 3000, until=lambda: st.tile == (15, 5))


def test_scripts_move_them_and_they_stay(ow):
    ow.lay(*GAP, bridge=((8, 5), 1, 1, {"route": "right:3|right:3",
                                        "when": "script"}))
    st = ow.game.state
    hold(ow, RIGHT, until=lambda: st.tile == (8, 5))
    settle(ow)
    assert st.tile == (8, 5) and not ow.fleet.call(RIGHT)
    ow.start_script([{"move_platform": {"name": "bridge", "to": 2}},
                     {"set_flag": "there"}])
    assert "there" not in st.flags
    hold(ow, None, until=lambda: "there" in st.flags)
    assert st.tile == (14, 5) and ow.script is None
    st2 = GameState.from_dict(st.data, json.loads(json.dumps(st.to_dict())))
    assert st2.platforms == st.platforms == {f"{ow.map.id}:8,5": 2}
    ow.fleet.reset()
    assert (14, 5) in ow.map.decks
    ow.start_script([{"move_platform": "bridge"}])     # on: back one stop
    settle(ow)
    assert st.tile == (11, 5)


def test_saved_on_the_far_side_it_is_underfoot(ow):
    ow.game.state.tile = (14, 5)
    ow.lay(*GAP, lift=((8, 5), 1, 1, {"route": "right:6"}))
    assert (14, 5) in ow.map.decks and (8, 5) not in ow.map.decks


def test_checkers_see_the_way_across(ow):
    ow.lay("...~~~~~~...", lift=((8, 5), 1, 1, {"route": "right:5"}))
    world = SimpleNamespace(resolve=lambda m, x, y: (ow.map, x, y))

    def reach(nav):
        seen, todo = set(), [Pos("m", 5, 5)]
        while todo:
            at = todo.pop()
            if at.tile not in seen:
                seen.add(at.tile)
                todo += [dest for _d, _s, dest in nav.neighbours(at)]
        return seen
    assert (16, 5) in reach(Nav(world, docks=True))
    assert (16, 5) not in reach(Nav(world))


def test_the_linter_knows_them(ow, tmp_path, data):
    folder = tmp_path / "game"
    shutil.copytree("examples/isleton", folder)
    name = next((folder / "maps").glob("*.tmx"))
    text = name.read_text()
    obj = ('<object id="901" name="platform" x="{x}" y="0" width="32" '
           'height="16"><properties><property name="route" value="{r}"/>'
           '<property name="when" value="{w}"/><property name="display" '
           'value="lift"/></properties></object>')

    def lint(**kw):
        spec = {"x": 0, "r": "down:1", "w": "step", **kw}
        name.write_text(re.sub(r"(<objectgroup[^>]*>)",
                               lambda m: m[1] + obj.format(**spec), text, count=1))
        got = Lint(str(folder), data)
        got.run()
        return " ".join(got.errors)
    assert lint() == ""
    p = World(str(folder)).get(name.stem).platforms[0]
    assert (p.w, p.h, p.stops) == (2, 1, [(0, 0), (0, 1)])
    assert "leaves the map" in lint(r="up:3")
    assert "bad route" in lint(r="over:3")
    assert "bad 'when'" in lint(w="never")
    scripts = json.loads((folder / "scripts.json").read_text())
    scripts["x"] = [{"move_platform": "lift"}, {"move_platform": "boat"},
                    {"move_platform": {"name": "lift", "to": 7}},
                    {"battle": {"party": "krabby:5", "style": "odd",
                                "last_music": "nowhere",
                                "trainer_class": "nobody"}}]
    (folder / "scripts.json").write_text(json.dumps(scripts))
    errors = lint()
    for part in ("no platform called 'boat'", "no stop 7", "unknown style",
                 "unknown song 'nowhere'", "not in game.json"):
        assert part in errors


# ── the song for the last Pokemon ────────────────────────────────────
@pytest.fixture
def heard(ow, make_mon, monkeypatch):
    """Runs a `battle` step and wins it, a foe (in a double, two) a turn.
    Returns the songs asked for and, among them, who came in for the foe.
    `foe`: what the trainer does on the first turn instead of attacking."""
    def run(battle, foe=None):
        log, game = [], ow.game
        monkeypatch.setattr(game.audio, "has_music", lambda n: bool(n) and n != "nowhere")
        monkeypatch.setattr(game.audio, "play_music", lambda n, loop=True: log.append(n))
        game.state.party[:] = [make_mon("snorlax", 100, moves=["swift"])
                               for _ in range(2)]
        ow.start_script([{"battle": {"trainer": "Ann", "music": "battle_leader",
                                     **battle}}])
        scene = game.top
        assert isinstance(scene, BattleScene)
        show = scene._show_battler

        def shown(step):
            if step["side"] in (P2, (P2, 0), (P2, 1)):
                log.append("+" + step["name"].lower())
            show(step)
        monkeypatch.setattr(scene, "_show_battler", shown)
        choose = scene.ai.choose_action
        for _ in range(30000):
            scene.update()
            if scene.mode == "done":
                return log
            if scene.steps or scene.cur or scene.mode not in ("menu", "moves"):
                continue
            for bp in scene.eng.actives(P2):
                bp.state.current_hp = 1
            first, foe = foe, None
            scene.ai.choose_action = (lambda eng: first) if first else choose
            if scene.doubles:
                scene.pending_actions = [MoveAction("swift"), MoveAction("swift")]
                scene._submit_doubles()
            else:
                scene._submit(MoveAction("swift"))
        raise AssertionError("the battle never ended")
    return run


def test_the_last_pokemon_brings_its_own_song(heard):
    log = heard({"party": "patrat:3|onix:4|bidoof:5", "last_music": "battle_last"})
    assert log[:2] == ["battle_leader", "+patrat"] and log[2][0] == "+"
    assert log[3] == "battle_last" and log[4][0] == "+"
    assert log[5].startswith("victory") and len(log) == 6


def test_a_switch_is_not_the_last_pokemon(heard):
    """Patrat makes way for Onix, who falls: only then is Patrat the last."""
    log = heard({"party": "patrat:3|onix:4", "last_music": "battle_last"},
                foe=SwitchAction(1))
    assert log[:5] == ["battle_leader", "+patrat", "+onix", "battle_last", "+patrat"]


def test_two_on_two_the_song_waits_for_the_bench_to_empty(heard):
    log = heard({"party": "patrat:3|onix:4|bidoof:5|starly:5", "format": "double",
                 "last_music": "battle_last"})
    assert log[:3] == ["battle_leader", "+patrat", "+onix"]
    assert log[3][0] == "+" and log[4] == "battle_last" and log[5][0] == "+"


def test_without_a_last_song_the_first_plays_on(heard):
    for battle in ({"party": "patrat:3|onix:4"},
                   {"party": "patrat:3|onix:4", "last_music": "nowhere"},
                   {"party": "onix:4", "last_music": "battle_last"}):   # an only Pokemon
        log = heard(battle)
        assert [s for s in log if s[0] != "+" and not s.startswith("victory")] \
            == ["battle_leader"], battle


def test_the_last_song_comes_from_class_trainer_or_step(ow):
    ow.game.manifest["trainer_classes"] = {
        "leader": {"music": "battle_leader", "last_music": "battle_last"}}
    ann = TrainerSpawn((9, 5), "Ann", "left", 0, "onix:14", 0, "beat_ann", ["Hi!"],
                       ["Bye."], trainer_class="leader")
    bo = TrainerSpawn((9, 7), "Bo", "left", 0, "onix:14", 0, "beat_bo", ["Hi!"],
                      ["Bye."], last_music="battle_bo")
    ow.map.trainers += [ann, bo]
    ow._place_people(ow.map)
    got = [ow._trainer_script(n)[-1]["battle"]["last_music"]
           for n in ow.npcs if n.name in ("Ann", "Bo")]
    assert got == ["battle_last", "battle_bo"]
