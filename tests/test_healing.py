"""The nurse and her machine: `heal` with someone to do it."""
import json
import os
import shutil
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.cli.lint import Lint  # noqa: E402
from pkmn.core.pokemon import PokemonState  # noqa: E402
from pkmn.data.repository import GameData  # noqa: E402
from pkmn.game.events import Event  # noqa: E402
from pkmn.game.healing import small_ball  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.people import Npc  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")

MACHINE = [8, 2, 3, 2]                  # tiles 8-10, 2-3


@pytest.fixture
def ow():
    """A room with a machine, a nurse at (6, 6) and the player below her."""
    g = Game(headless=True, seed=5, game_dir="examples/seamless")
    g.daynight = "day"
    o = OverworldScene(g)
    g.push(o)
    m = o.map
    m.npcs, m.trainers, m.things, m.triggers = [], [], [], []
    m.warps, m.signs, m.connections = {}, {}, {}
    o.walls = {(x, y) for x in (8, 9, 10) for y in (2, 3)}
    m._merged = lambda x, y, z=0: {"blocked": True} \
        if (x, y) in o.walls or not m.in_bounds(x, y) else {}
    m.elev_layer = None
    o.scripts = {}
    o.npcs = [Npc(SimpleNamespace(tile=(6, 6), name="Nurse", facing="down"))]
    g.state.tile, g.state.facing = (6, 7), "up"
    g.state.party[:] = [PokemonState.generate(g.state.data, "pidgey", 9, rng=g.state.rng)
                        for _ in range(3)]
    for mon, ball in zip(g.state.party, ("poke-ball", "great-ball", "ultra-ball")):
        mon.ball, mon.current_hp, mon.status = ball, 1, "poison"
    yield o
    pygame.quit()


def well(o):
    return all(p.current_hp == p.max_hp and not p.status for p in o.game.state.party)


def run(o, spec, watch=lambda: None):
    """Frames until the script has gone on to the step after `heal`."""
    o.start_script([{"heal": spec}, {"set_flag": "after"}])
    for frame in range(2000):
        if "after" in o.game.state.flags:
            return frame
        watch()
        o.update()
        o.draw(o.game.canvas)
    raise AssertionError("the scene never ends")


def test_she_takes_them_to_the_machine_and_brings_them_back(ow):
    nurse, seen = ow.npcs[0], []

    def watch():
        h = ow.healing
        seen.append((nurse.tile, sum(b.shown for b in h.balls), h.glow, well(ow)))

    assert run(ow, {"by": "Nurse", "machine": MACHINE}, watch) > 100
    assert ow.healing is None and well(ow)
    assert (nurse.tile, nurse.facing) == ((6, 6), "down")
    tiles = {t for t, *_ in seen}
    beside = {(x, y) for x in (7, 11) for y in (2, 3)} \
        | {(x, y) for x in (8, 9, 10) for y in (1, 4)}
    assert len(tiles & beside) == 1 and not tiles & ow.walls
    glowing = [s for s in seen if s[2] > .5]
    assert glowing and all(t in beside and n == 3 and ok for t, n, _, ok in glowing)
    assert not any(ok for t, *_, ok in seen[:60])        # not before the machine


def test_the_balls_are_the_ones_they_were_caught_in(ow):
    kept = []
    run(ow, {"by": "Nurse", "machine": MACHINE}, lambda: kept.append(ow.healing.balls))
    want = [small_ball(b) for b in ("poke-ball", "great-ball", "ultra-ball")]
    assert [b.img for b in kept[0]] == want and len({id(i) for i in want}) == 3


def test_she_goes_round_the_player(ow):
    ow.game.state.tile = (7, 6)                 # in her way to the right
    ow.walls |= {(6, 5), (5, 6)}                # and the only way out is below
    nurse, tiles = ow.npcs[0], set()
    run(ow, {"by": "Nurse", "machine": MACHINE}, lambda: tiles.add(nurse.tile))
    assert (7, 6) not in tiles and (6, 7) in tiles


def test_the_balls_lie_where_the_game_says(ow):
    nurse, last = ow.npcs[0], []
    spots = [[4 * i, 20] for i in range(6)]

    def watch():
        if ow.healing.glow > .5:
            last[:] = [nurse.tile, nurse.facing, [b.at for b in ow.healing.balls]]

    ow.walls |= {(7, 2), *((x, 4) for x in range(7, 11))}
    run(ow, {"by": "Nurse", "machine": MACHINE, "balls": spots}, watch)
    assert last == [(7, 3), "right", [(128 + 4 * i, 52) for i in range(3)]]


@pytest.mark.parametrize("shut_in", [False, True])
def test_healed_at_once_when_she_cannot_go(ow, shut_in):
    if shut_in:
        ow.walls |= {(5, 6), (7, 6), (6, 5)}    # the player is on the fourth side
    assert run(ow, {"by": "Nurse" if shut_in else "Nobody", "machine": MACHINE}) == 0
    assert well(ow) and ow.healing is None


def test_a_new_map_ends_it(ow):
    ow.start_script([{"heal": {"by": "Nurse", "machine": MACHINE}}])
    assert ow.healing is not None
    ow.load_map(ow.map.id, (6, 7))
    assert ow.healing is None and ow.script is None


def test_heal_at_once_still_works(ow):
    assert run(ow, True) == 0 and well(ow)


def test_the_event_builder():
    assert Event().heal().build() == [{"heal": True}]
    assert Event().heal("Nurse", (3, 3, 3, 2), balls=[[2, 3]]).build() == [
        {"heal": {"by": "Nurse", "machine": [3, 3, 3, 2], "balls": [[2, 3]]}}]


@pytest.mark.parametrize("spec, says", [
    ({"machine": MACHINE}, None),
    ({"machine": MACHINE, "balls": [[1, 2]] * 6}, None),
    ({"by": "Nobody", "machine": MACHINE}, "nobody is called"),
    ({}, "machine is"),
    ({"machine": MACHINE, "balls": [3]}, "balls is"),
    ({"machine": MACHINE, "nurse": 1}, "heal takes"),
])
def test_lint(spec, says, tmp_path):
    """The whole check, on a game with a script that heals."""
    game = tmp_path / "game"
    shutil.copytree("examples/isleton", game)
    data = GameData(os.path.join("game", "data"))
    lint = Lint(str(game), data)
    assert lint.run() == 0
    someone = next(o.properties["display"] for tm in lint.maps.values()
                   for o in tm.objects if o.name == "npc")
    scripts = json.loads((game / "scripts.json").read_text())
    scripts["clinic"] = [{"heal": {"by": someone, **spec}}]
    (game / "scripts.json").write_text(json.dumps(scripts))
    lint = Lint(str(game), data)
    lint.run()
    assert len(lint.errors) == bool(says) and (not says or says in lint.errors[0])
