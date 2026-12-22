"""Weather on maps: daily draws, scripts, fading over; and what abilities
do outside battle."""
import os
import random

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.core.pokemon import PokemonState  # noqa: E402
from pkmn.game import field_abilities as fa, weather  # noqa: E402
from pkmn.game.contract import WEATHERS  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.script import ScriptRunner  # noqa: E402
from pkmn.game.state import GameState  # noqa: E402
from pkmn.game.weather_fx import KINDS, Weather  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


@pytest.fixture
def ow():
    g = Game(headless=True, seed=5)
    o = OverworldScene(g)
    g.push(o)
    o.map.triggers = []
    o._encounters = {}
    yield o
    pygame.quit()


def test_property():
    assert weather.parse("rain") == [("rain", 1)]
    assert weather.parse("rain:30, none:70") == [("rain", 30), ("none", 70)]
    assert weather.parse(None) == []
    for bad in ("drizzle", "rain:x", "rain:-1", "rain:0,fog:0"):
        with pytest.raises(ValueError):
            weather.parse(bad)


def test_every_kind_shows(ow):
    assert set(weather.BATTLE) <= WEATHERS
    assert WEATHERS <= set(KINDS) | set(weather.TINT)
    for kind in sorted(WEATHERS):
        ow.map.props["weather"], ow.sky.at_once = kind, True
        plain = pygame.Surface((1024, 768))
        for _ in range(30):
            ow.sky.update(ow.weather())
        shown = plain.copy()
        ow.sky.draw(shown)
        assert pygame.image.tobytes(shown, "RGB") \
            != pygame.image.tobytes(plain, "RGB"), kind


def test_drawn_once_a_day(ow):
    ow.map.props["weather"] = "rain:1, fog:1, none:1"
    seen = set()
    for day in range(40):
        ow.game.today = lambda d=day: d
        kinds = {ow.weather() for _ in range(5)}
        assert len(kinds) == 1
        seen |= kinds
    assert seen == {"rain", "fog", None}


def test_scripts_overrule_the_map(ow):
    st = ow.game.state
    ow.map.props["weather"] = "sun"
    ScriptRunner(ow.game, ow, [{"weather": "thunderstorm"}]).advance()
    assert ow.weather() == "thunderstorm" and ow.battle_weather() == "rain"
    ScriptRunner(ow.game, ow, [{"weather": {"kind": "ash", "map": "x"}}]
                 ).advance()
    st2 = GameState.from_dict(st.data, st.to_dict())
    assert st2.weather == {ow.map.id: "thunderstorm", "x": "ash"}
    ScriptRunner(ow.game, ow, [{"weather": "none"}]).advance()
    assert ow.weather() is None
    ScriptRunner(ow.game, ow, [{"weather": "default"}]).advance()
    assert ow.weather() == "sun"


def test_fades_from_one_to_the_next():
    sky = weather.Sky((256, 192))
    sky.update("rain")
    assert sky.level == 1 and sky.fx.kind == "rain"      # came by a door
    sky.update("sandstorm")
    assert sky.kind == "rain" and 0 < sky.level < 1
    for _ in range(weather.FADE + 1):
        sky.update("sandstorm")
    assert sky.kind == "sandstorm" and sky.level < 0.5
    for _ in range(weather.FADE):
        sky.update("sandstorm")
    assert sky.level == 1
    for _ in range(weather.FADE + 1):
        sky.update(None)
    assert sky.kind is None and sky.fx is None


def test_lightning():
    w = Weather("thunderstorm", (64, 48))
    bright = 0
    for _ in range(500):
        w.update()
        s = pygame.Surface((64, 48))
        w._draw_thunderstorm(s)
        bright += min(s.get_at((x, 20))[0] for x in range(64)) > 0
    assert bright


# ── abilities outside battle ─────────────────────────────────────────
def leader(ow, ability, on=True, **kw):
    g = ow.game
    g.manifest.setdefault("settings", {})["field_abilities"] = on
    mon = PokemonState.generate(g.state.data, "ralts", 30, ability=ability,
                                rng=random.Random(1), **kw)
    g.state.party = [mon]
    return mon


def test_off_unless_asked_for(ow):
    leader(ow, "illuminate", on=False)
    assert fa.steps_per_encounter(ow.game, 10, None) == 10
    ow.game.manifest["settings"] = {"ruleset": "gen4"}
    assert fa.steps_per_encounter(ow.game, 10, None) == 5


def test_more_or_fewer_encounters(ow):
    leader(ow, "stench")
    assert fa.steps_per_encounter(ow.game, 10, None) == 20
    leader(ow, "snow-cloak")
    assert fa.steps_per_encounter(ow.game, 10, "rain") == 10
    assert fa.steps_per_encounter(ow.game, 10, "blizzard") == 20
    leader(ow, "suction-cups")
    assert fa.bite_chance(ow.game, 0.4) == 0.8


def share(ow, table, test, n=400):
    return sum(test(*ow.wild.pick(table)) for _ in range(n)) / n


def test_which_ones_appear(ow):
    table = [{"species": "pikachu", "min": 5, "max": 5},
             {"species": "pidgey", "min": 2, "max": 30, "weight": 9}]
    leader(ow, "static")
    assert 0.45 < share(ow, table, lambda s, _: s == "pikachu") < 0.65
    leader(ow, "pressure")
    assert share(ow, table, lambda _, lv: lv == 30) > 0.35
    leader(ow, "intimidate")
    assert any(fa.scared_off(ow.game, 25) for _ in range(20))
    assert not any(fa.scared_off(ow.game, 26) for _ in range(20))


def test_what_they_are_like(ow):
    leader(ow, "synchronize", nature="timid")
    got = [ow.wild.make("pidgey", 5).nature == "timid" for _ in range(200)]
    assert 0.4 < sum(got) / 200 < 0.65
    leader(ow, "cute-charm", gender="male")
    got = [ow.wild.make("pidgey", 5).gender == "female" for _ in range(200)]
    assert sum(got) / 200 > 0.7
    assert ow.wild.make("magnemite", 5).gender == "genderless"


def test_finds_after_a_battle(ow):
    mon = leader(ow, "pickup")
    found = set()
    for _ in range(400):
        mon.held_item = None
        found |= {i for _, i in fa.find_items(ow.game)}
    assert "super-potion" in found and "leftovers" not in found
    mon.held_item = "potion"
    assert fa.find_items(ow.game) == []
    mon.ability, mon.held_item, mon.level = "honey-gather", None, 100
    assert any(fa.find_items(ow.game) for _ in range(40))
    assert mon.held_item == "honey"
