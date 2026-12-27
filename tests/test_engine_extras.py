"""Engine additions made for the Velmire region: choosing the player
character, {player} in text, conditional NPC/trainer visibility, richer
give_pokemon, script double battles, rich parties on map objects, and
cave encounters."""
import json
import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pygame = pytest.importorskip("pygame")
pytest.importorskip("pytmx")

from pkmn.game.contract import MAP_PROPS, OBJECT_TYPES, SCRIPT_COMMANDS  # noqa: E402
from pkmn.game.overworld import OverworldScene, visible                  # noqa: E402
from pkmn.game.scene import Game                                         # noqa: E402
from pkmn.game.script import ScriptRunner, parse_party                   # noqa: E402
from pkmn.game.state import GameState                                    # noqa: E402

needs_data = pytest.mark.skipif(
    not os.path.exists("game/data/species"),
    reason="needs the generated full dataset")


@pytest.fixture
def game():
    g = Game(headless=True, seed=5, game_dir="examples/triad", mute=True)
    g.push(OverworldScene(g))
    yield g
    pygame.quit()


def run(game, steps):
    r = ScriptRunner(game, game.scenes[0], steps)
    r.advance()
    return r


def test_contract_knows_the_new_keys():
    assert "set_player" in SCRIPT_COMMANDS
    assert "cave_encounters" in MAP_PROPS
    assert "visible_if" in OBJECT_TYPES["npc"]
    assert {"visible_if", "visible_unless"} <= OBJECT_TYPES["trainer"]


def test_visibility_rule():
    class S:
        visible_if = ""
        visible_unless = ""
    s = S()
    assert visible(s, set())
    s.visible_if = "met"
    assert not visible(s, set()) and visible(s, {"met"})
    s.visible_unless = "gone"
    assert not visible(s, {"met", "gone"})


@needs_data
def test_set_player_changes_sheet_name_and_is_saved(game):
    st = game.state
    default = game.assets.player
    run(game, [{"set_player": {"name": "Wren", "sprite": "npc-nurse"}}])
    assert st.player_name == "Wren" and st.player_sprite == "npc-nurse"
    assert game.assets.player is not default
    back = GameState.from_dict(st.data, json.loads(json.dumps(st.to_dict())))
    assert back.player_name == "Wren" and back.player_sprite == "npc-nurse"
    # a missing sheet falls back to player.png instead of crashing
    run(game, [{"set_player": {"sprite": "no-such-sheet"}}])
    assert game.assets.player is default


@needs_data
def test_player_name_fills_dialog(game):
    from pkmn.game.dialog import DialogScene, fill_text
    assert fill_text(game, "Hi {player}!") == "Hi you!"
    game.state.player_name = "Tamsin"
    d = DialogScene(game, ["Morning, {player}."])
    assert "Tamsin" in " ".join(" ".join(p) for p in d.pages)


@needs_data
def test_give_pokemon_with_nature_ability_nickname(game):
    st = game.state
    st.party = []
    run(game, [{"give_pokemon": {
        "species": "quagsire", "level": 42, "nature": "relaxed",
        "ability": "unaware", "nickname": "Mudge", "item": "leftovers",
        "moves": ["earthquake", "waterfall", "yawn", "recover"]}}])
    mon = st.party[0]
    assert (mon.level, mon.nature, mon.ability) == (42, "relaxed", "unaware")
    assert mon.nickname == "Mudge" and mon.held_item == "leftovers"
    assert [m.move_id for m in mon.moves] == ["earthquake", "waterfall",
                                              "yawn", "recover"]
    assert "quagsire" in st.caught


@needs_data
def test_rich_party_written_on_a_map_object(game):
    spec = json.dumps([{"species": "chandelure", "level": 53,
                        "item": "spell-tag", "nature": "modest"}])
    mons = parse_party(spec, game.state.data, game.state.rng)
    assert mons[0].species_id == "chandelure" and mons[0].level == 53
    assert mons[0].held_item == "spell-tag" and mons[0].nature == "modest"


@needs_data
def test_script_battle_can_be_double(game):
    from pkmn.game.battle_scene import BattleScene
    st = game.state
    st.party = parse_party("audino:42|noctowl:41", st.data, st.rng)
    run(game, [{"battle": {"trainer": "Twins", "format": "double",
                           "party": "primeape:44|electabuzz:44"}}])
    assert isinstance(game.top, BattleScene) and game.top.doubles


@needs_data
def test_cave_encounters_roll_off_grass(game, monkeypatch):
    ow = game.scenes[0]
    rolled = []
    monkeypatch.setattr(ow, "_roll_encounter",
                        lambda method: rolled.append(method) or False)
    monkeypatch.setitem(ow.map.props, "cave_encounters", True)
    monkeypatch.setitem(ow.map.props, "encounter_chance", 1)
    st = game.state
    assert not ow.map.is_grass(*st.tile)
    ow._on_arrive()
    assert rolled == ["cave"]


# ── counters, heal points, screen effects, warp hand-off ─────────────
VELMIRE = "examples/velmire"


@pytest.fixture
def velmire():
    g = Game(headless=True, seed=5, game_dir=VELMIRE, mute=True)
    ow = OverworldScene(g)
    g.push(ow)
    yield g, ow
    pygame.quit()


def test_contract_knows_counter_and_heal_point():
    from pkmn.game.contract import TILE_FLAGS
    assert "counter" in TILE_FLAGS
    assert "screen" in SCRIPT_COMMANDS


@needs_data
def test_talking_across_a_counter(velmire):
    from pkmn.game.dialog import DialogScene
    g, ow = velmire
    ow.load_map("landing_clinic")
    nurse = next(n for n in ow.npcs if n.name == "Nurse Odile")
    x, y = nurse.tile
    assert ow._is_counter(x, y + 1) and not ow._is_counter(x, y + 2)
    g.state.tile, g.state.facing = (x, y + 2), "up"
    ow._interact()
    for _ in range(5):
        g.tick()
    assert ow.script is not None or isinstance(g.top, DialogScene)


@needs_data
def test_whiteout_goes_to_the_maps_heal_point(velmire):
    g, ow = velmire
    ow.load_map("bram_cottage")
    assert g.whiteout_location() == ("lamplight_clinic", (5, 6), "down")
    ow.load_map("marguerite")               # no heal_point: manifest whiteout
    m, tile, _ = g.whiteout_location()
    assert m == g.manifest["whiteout"]["map"]


def test_the_last_ones_fainting_together_is_a_whiteout(velmire):
    """Explosion on both last Pokemon left the player walking about with a
    fainted party, and the next battle could not start."""
    from pkmn.battle.engine import P2, MoveAction
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import BattleScene
    g, ow = velmire
    ow.load_map("bram_cottage")
    st = g.state
    mon = PokemonState.generate(st.data, "geodude", 30, rng=st.rng)
    mon.moves = mon.moves[:1]
    mon.moves[0].move_id = "explosion"
    st.party[:] = [mon]
    foe = PokemonState.generate(st.data, "pidgey", 3, rng=st.rng)
    sc = BattleScene(g, [foe], wild=False, trainer_name="Bram")
    g.push(sc)
    for _ in range(20):                                 # it could miss
        if sc.eng.over:
            break
        sc.eng.submit_turn(MoveAction("explosion"),
                           sc.eng.legal_actions(P2)[0])
    assert sc.eng.winner == "draw" and mon.current_hp == 0
    sc._queue_post_battle()
    assert mon.current_hp == mon.max_hp
    assert (st.map_id, tuple(st.tile)) == ("lamplight_clinic", (5, 6))
    assert any("whited out" in " ".join(s.get("lines", ())) for s in sc.steps)
    foe.current_hp = foe.max_hp
    BattleScene(g, [foe], wild=True)                    # and life goes on


@needs_data
def test_screen_effect_draws_and_clears(game):
    ow = game.scenes[0]
    r = run(game, [{"screen": {"kind": "fade", "color": [10, 20, 30],
                               "frames": 4, "alpha": 200}}])
    assert ow.screen_fx["kind"] == "fade" and r.wait_frames == 4
    ow.script = r
    surf = pygame.Surface((64, 64))
    for _ in range(2):
        ow._draw_screen_fx(surf)
    assert surf.get_at((5, 5))[:3] != (0, 0, 0)      # mid-fade: tinted
    for _ in range(6):
        ow._tick_waits()
    assert ow.screen_fx is None and ow.script is None


def test_finished_script_does_not_clear_its_successor():
    class Ow:
        _script_done = OverworldScene._script_done
    ow = Ow()
    old, new = object(), object()
    ow.script = new                  # a warp started the new map's autorun
    ow._script_done(old)
    assert ow.script is new
    ow._script_done(new)
    assert ow.script is None


@needs_data
def test_lint_checks_json_parties_on_map_objects():
    from pkmn.cli.lint import Lint
    from pkmn.data.repository import GameData
    lint = Lint(VELMIRE, GameData("game/data"))
    lint.check_party_spec("t", '[{"species": "nosuchmon", "level": 40}]')
    lint.check_party_spec("t", '[{"species": broken')
    assert any("not valid JSON" in e for e in lint.errors)
    assert len(lint.errors) == 2


@needs_data
def test_velmire_lints_clean():
    from pkmn.cli.lint import Lint
    from pkmn.data.repository import GameData
    assert Lint(VELMIRE, GameData("game/data")).run() == 0
