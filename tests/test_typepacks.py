"""Opt-in type packs (pkmn/data/typepack.py) and per-game species
patches: the Fairy pack, a custom game pack, and that games which don't
opt in keep the plain Gen 5 data."""
import json
import os
import random

import pytest

from pkmn.battle.engine import BattleEngine
from pkmn.battle.events import E
from pkmn.battle.state import MoveAction
from pkmn.core.pokemon import PokemonState, gain_exp
from pkmn.data import typepack
from pkmn.data.repository import GameData, GameDataError

FULL = "game/data"
needs_full = pytest.mark.skipif(
    not os.path.exists(os.path.join(FULL, "species")),
    reason="needs the generated full dataset")


# ── packs on the fixture dataset ─────────────────────────────────────

def test_plain_data_is_unchanged_without_packs(game_dir):
    plain = GameData(game_dir)
    again = GameData.for_game(game_dir, {"name": "x"})
    assert plain.type_chart == again.type_chart
    assert "fairy" not in plain.type_chart
    assert plain.extra_types == [] and plain.type_colors == {}


def test_fairy_pack_adds_row_and_column(game_dir):
    d = GameData(game_dir, types=["fairy"])
    chart = d.type_chart
    assert "fairy" in chart
    for t in chart:                       # every row gains a Fairy cell
        assert "fairy" in chart[t]
    assert set(chart["fairy"]) == set(chart)
    assert d.effectiveness("fairy", ["dragon"]) == 2.0
    assert d.effectiveness("dragon", ["fairy"]) == 0.0
    assert d.effectiveness("poison", ["fairy"]) == 2.0
    assert d.effectiveness("fighting", ["fairy"]) == 0.5
    assert d.effectiveness("fairy", ["fire"]) == 0.5
    assert d.effectiveness("fairy", ["normal"]) == 1.0
    # the plain dataset's cached table was not touched
    assert "fairy" not in GameData(game_dir).type_chart


def test_unknown_pack_is_a_clear_error(game_dir):
    with pytest.raises(GameDataError, match="not found"):
        GameData(game_dir, types=["sound"])


def test_pack_shape_is_checked():
    assert typepack.check({"type": "Fairy"})           # not lowercase
    assert typepack.check({"type": "x", "attack": {"fire": -1}})
    assert typepack.check({"type": "x", "bogus": 1})
    assert typepack.check({"type": "x", "species": {"a": ["b", "c", "d"]}})
    assert typepack.check({"type": "x", "new_moves": {"m": {"name": "M"}}})
    assert typepack.check({"type": "x"}) == []
    assert "fairy" in typepack.builtin_packs()
    assert typepack.load("fairy")["type"] == "fairy"


def _custom_pack(root):
    pack = {
        "type": "sound",
        "attack": {"normal": 2, "steel": 0.5},
        "defend": {"ghost": 0},
        "self": 0.5,
        "color": [10, 200, 180],
        "species": {"pikachu": ["electric", "sound"]},
        "moves": {"growl": "sound"},
        "new_moves": {"echo-wave": {
            "name": "Echo Wave", "type": "sound", "category": "special",
            "power": 60, "accuracy": 100, "pp": 20, "priority": 0,
            "target": "selected-pokemon", "flags": ["sound", "protect"],
            "effect": {"kind": "damage"}}},
        "learnsets": {"pikachu": [{"move": "echo-wave", "level": 3}]},
    }
    (root / "packs").mkdir()
    (root / "packs" / "sound.json").write_text(json.dumps(pack))
    return root


def test_custom_pack_from_the_game_folder(game_dir, tmp_path):
    root = _custom_pack(tmp_path)
    d = GameData.for_game(game_dir, {"types": ["packs/sound.json"]},
                          str(root))
    assert d.extra_types == ["sound"]
    assert d.effectiveness("sound", ["normal"]) == 2.0
    assert d.effectiveness("ghost", ["sound"]) == 0.0
    assert d.effectiveness("sound", ["sound"]) == 0.5
    assert d.species("pikachu").types == ("electric", "sound")
    assert d.move("growl").type == "sound"
    assert d.has_move("echo-wave") and d.move("echo-wave").power == 60
    lv = [(e.move, e.level) for e in d.species("pikachu").learnset["level_up"]]
    assert ("echo-wave", 3) in lv
    assert d.type_colors["sound"][0] == (10, 200, 180)
    assert not [p for p in d.validate() if "type pack" in p]


def test_custom_type_works_in_battle(game_dir, tmp_path):
    root = _custom_pack(tmp_path)
    d = GameData.for_game(game_dir, {"types": ["packs/sound.json"]},
                          str(root))
    rng = random.Random(1)
    a = PokemonState.generate(d, "pikachu", 20, rng=rng,
                              moves=["echo-wave"])
    b = PokemonState.generate(d, "geodude", 20, rng=rng, moves=["tackle"])
    eng = BattleEngine(d, [a], [b], rng=random.Random(2))
    ev = eng.submit_turn(MoveAction("echo-wave"), MoveAction("tackle"))
    effs = [e.data.get("effectiveness") for e in ev if e.type == E.DAMAGE]
    assert 1.0 in effs                    # sound vs rock/ground: neutral
    assert b.current_hp < b.max_hp


def test_species_patch_changes_an_evolution(game_dir):
    d = GameData(game_dir, species={"pikachu": {
        "evolves_to": [{"species": "gengar", "trigger": "level-up",
                        "level": 6, "item": None}],
        "learnset_add": [{"move": "growl", "level": 6}]}})
    sp = d.species("pikachu")
    assert sp.evolves_to[0]["level"] == 6
    assert ("growl", 6) in [(e.move, e.level)
                            for e in sp.learnset["level_up"]]
    assert GameData(game_dir).species("pikachu").evolves_to != sp.evolves_to
    mon = PokemonState.generate(d, "pikachu", 5, rng=random.Random(0))
    res = gain_exp(mon, d, 10 ** 6)
    assert res["evolution"] == "gengar"


# ── the real dataset ─────────────────────────────────────────────────

@needs_full
def test_fairy_pack_on_the_full_dataset():
    plain = GameData(FULL)
    fairy = GameData(FULL, types=["fairy"])
    assert fairy.validate() == []
    assert plain.species("togekiss").types == ("normal", "flying")
    assert fairy.species("togekiss").types == ("fairy", "flying")
    assert fairy.species("gardevoir").types == ("psychic", "fairy")
    assert fairy.species("mawile").types == ("steel", "fairy")
    assert plain.move("charm").type == "normal"
    assert fairy.move("charm").type == "fairy"
    for m in ("moonblast", "dazzling-gleam", "play-rough", "fairy-wind",
              "draining-kiss", "disarming-voice", "baby-doll-eyes"):
        assert fairy.has_move(m) and fairy.move(m).type == "fairy"
        assert not plain.has_move(m)
    # Steel keeps its Gen 5 resistances; only Fairy is new
    assert fairy.effectiveness("ghost", ["steel"]) == 0.5
    assert fairy.effectiveness("dragon", ["fairy", "flying"]) == 0.0


@needs_full
def test_moonblast_hits_a_dragon_hard():
    d = GameData(FULL, types=["fairy"])
    rng = random.Random(3)
    atk = PokemonState.generate(d, "togekiss", 50, rng=rng,
                                moves=["moonblast"])
    dfn = PokemonState.generate(d, "haxorus", 50, rng=rng,
                                moves=["dragon-claw"])
    eng = BattleEngine(d, [atk], [dfn], rng=random.Random(4))
    ev = eng.submit_turn(MoveAction("moonblast"), MoveAction("dragon-claw"))
    effs = [e.data.get("effectiveness") for e in ev
            if e.type == E.DAMAGE and e.data.get("effectiveness") is not None]
    assert 2.0 in effs                    # Moonblast: super effective
    assert any(e.type == E.MOVE_IMMUNE for e in ev)   # Dragon Claw: no effect


@needs_full
def test_examples_without_types_keep_gen5(tmp_path):
    for game in ("examples/triad", "examples/velmire"):
        with open(os.path.join(game, "game.json")) as f:
            m = json.load(f)
        assert "types" not in m
        d = GameData.for_game(FULL, m, game)
        assert "fairy" not in d.type_chart


def test_choice_box_scrolls_long_lists():
    pytest.importorskip("pygame")
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    os.environ["SDL_AUDIODRIVER"] = "dummy"
    from pkmn.game.config import DOWN, UP
    from pkmn.game.menus import ChoiceScene
    from pkmn.game.scene import Game
    g = Game(headless=True, seed=1, game_dir="examples/triad")
    labels = [f"Option {i}" for i in range(18)]
    sc = ChoiceScene(g, "Pick one", labels)
    g.push(sc)
    n = sc.visible_rows()
    assert 1 < n < 18
    for _ in range(17):
        g.input.press(DOWN)
        g.tick()
        g.input.release(DOWN)
    assert sc.cursor == 17
    assert sc.top == 18 - n               # last row in view
    sc.draw(g.canvas)                     # draws with arrows, no error
    for _ in range(17):
        g.input.press(UP)
        g.tick()
        g.input.release(UP)
    assert sc.cursor == 0 and sc.top == 0
    import pygame
    pygame.quit()


def test_kit_dex_walk_skips_the_species_patch_table():
    from pkmn.kit.story import species_in
    manifest = {"species": {"kadabra": {"evolves_to": [
        {"species": "alakazam", "trigger": "level-up", "level": 36}]}},
        "starter": {"species": "abra"}}
    assert species_in(manifest, set()) == {"alakazam", "abra"}
