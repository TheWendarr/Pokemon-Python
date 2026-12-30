"""Phase 9 -- fuller trainer/party spec: parse_party accepts a rich list of
per-mon dicts (level/nature/ability/moves/item/IVs) alongside the legacy
compact string. Needs the dataset."""
import os
import random

os.environ["SDL_VIDEODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")
from pkmn.game.scene import Game                        # noqa: E402
from pkmn.game.script import parse_party, trainer_party  # noqa: E402

pytestmark = pytest.mark.skipif(
    not os.path.exists("game/data/species"),
    reason="needs the generated full dataset")


@pytest.fixture(scope="module")
def data():
    g = Game(headless=True, seed=1)
    yield g.state.data
    import pygame
    pygame.quit()


def test_legacy_string_party_still_works(data):
    party = parse_party("pikachu:12@light-ball|onix:14", data, random.Random(1))
    assert [p.species_id for p in party] == ["pikachu", "onix"]
    assert party[0].held_item == "light-ball"


def test_rich_list_party_sets_everything(data):
    spec = [{"species": "gengar", "level": 36, "nature": "timid",
             "ability": "levitate", "item": "black-sludge",
             "moves": ["shadow-ball", "sludge-bomb", "thunderbolt", "hypnosis"],
             "ivs": {"speed": 31}}]
    party = parse_party(spec, data, random.Random(2))
    mon = party[0]
    assert mon.species_id == "gengar" and mon.level == 36
    assert mon.nature == "timid" and mon.ability == "levitate"
    assert mon.held_item == "black-sludge"
    assert mon.ivs["speed"] == 31
    assert [m.move_id for m in mon.moves] == [
        "shadow-ball", "sludge-bomb", "thunderbolt", "hypnosis"]


def test_a_trainers_team_is_the_same_every_time(data):
    step = {"trainer": "Ann", "flag": "beat_ann",
            "party": "nidorina:20|patrat:12|patrat:12"}
    team = [m.to_dict() for m in trainer_party(step, data)]
    assert team == [m.to_dict() for m in trainer_party(step, data)]
    assert team[1]["ivs"] != team[2]["ivs"]          # not copies of each other
    bea = trainer_party({**step, "trainer": "Bea"}, data)
    assert bea[0].ivs != team[0]["ivs"]              # nor of someone else's
    # a new level or neighbour leaves the others, and who it is, alone
    grown = trainer_party({**step, "party": "nidorina:30|pidove:9"}, data)[0]
    same = ("ivs", "nature", "ability", "gender")
    assert [grown.to_dict()[k] for k in same] == [team[0][k] for k in same]


def test_what_the_party_says_wins(data):
    ivs = dict.fromkeys(("hp", "attack", "defense", "special_attack",
                         "special_defense", "speed"), 20)
    mon = {"species": "gengar", "level": 40, "nature": "timid", "ivs": ivs,
           "evs": {"speed": 100}, "gender": "female", "item": "black-sludge",
           "ability": "levitate"}
    out = trainer_party({"trainer": "Ann", "party": [mon]}, data)[0]
    assert (out.nature, out.ivs, out.gender, out.held_item, out.ability) == (
        "timid", ivs, "female", "black-sludge", "levitate")
    assert out.evs["speed"] == 100 and out.evs["hp"] == 0


def test_a_trainer_is_shiny_only_on_purpose(data, monkeypatch):
    monkeypatch.setattr(data, "shiny_odds", 1, raising=False)
    step = {"trainer": "Ann", "party": [{"species": "patrat"}]}
    assert not trainer_party(step, data)[0].shiny
    step["party"][0]["shiny"] = True
    assert trainer_party(step, data)[0].shiny
