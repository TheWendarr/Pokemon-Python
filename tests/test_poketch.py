"""The Poketch: getting it, moving between apps and what the apps do."""
import os
from datetime import datetime
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.game import poketch  # noqa: E402
from pkmn.game.config import A, B, DOWN, LEFT, LOGICAL_H, LOGICAL_W, RIGHT, UP  # noqa: E402
from pkmn.game.dialog import DialogScene  # noqa: E402
from pkmn.game.keybinds import SELECT  # noqa: E402
from pkmn.game.menus.pause import PauseScene  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.state import GameState  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


@pytest.fixture
def game():
    g = Game(headless=True, seed=5)
    g.daynight = "day"
    g.push(OverworldScene(g))
    g.time = datetime(2026, 12, 22, 9, 41).timestamp()
    g.now = lambda: g.time / 3600
    yield g
    pygame.quit()


def press(scene, *keys):
    for k in keys:
        scene.handle(SimpleNamespace(pressed={k}, held={k}))


def watch(game, app):
    poketch.give(game.state, app)
    game.state.poketch["at"] = app
    scene = poketch.PoketchScene(game)
    game.push(scene)
    return scene


def test_a_script_gives_the_watch_and_more_apps(game):
    st, ow = game.state, game.overworld()
    assert not poketch.has(st)
    ow.start_script([{"poketch": ["pedometer", "calculator"]}])
    for _ in range(5):
        ow.update()
    assert st.poketch["apps"] == ["digital-watch", "calculator", "pedometer"]
    assert poketch.give(st, "pedometer") == []
    assert poketch.give(st, "counter") == ["counter"]


def test_select_opens_it_and_goes_round(game):
    ow = game.overworld()
    press(ow, SELECT)
    assert game.top is ow                        # no watch yet
    assert "POKETCH" not in PauseScene(game).OPTIONS
    poketch.give(game.state, ["counter"])
    assert "POKETCH" in PauseScene(game).OPTIONS
    press(ow, SELECT)
    scene = game.top
    assert scene.app.name == "Digital Watch"
    press(scene, SELECT)
    assert scene.app.name == "Counter"
    press(scene, A, A, B)
    assert game.top is ow and game.state.poketch["count"] == 2
    press(ow, SELECT)
    assert game.top.app.name == "Counter"        # where it was left


def test_every_app_draws_and_takes_every_key(game):
    surf = pygame.Surface((LOGICAL_W, LOGICAL_H))
    for party in (game.state.party, []):
        game.state.party = party
        for app in poketch.APPS:
            scene = watch(game, app)
            for k in (A, UP, RIGHT, DOWN, LEFT, A):
                press(scene, k)
                scene.update()
                scene.draw(surf)
            game.pop()


def test_the_watch_is_saved(game):
    st = game.state
    watch(game, "dot-artist").app.key(A)
    st.poketch["marks"] = [[0.5, 0.5]]
    back = GameState.from_dict(st.data, st.to_dict())
    assert back.poketch == st.poketch
    old = st.to_dict()
    del old["poketch"]
    assert not poketch.has(GameState.from_dict(st.data, old))


def test_calculator():
    calc = poketch.Calculator.__new__(poketch.Calculator)

    def work(keys):
        calc.press("C")
        for c in keys:
            calc.press(c)
        return calc.shown
    assert work("12+3*2=") == "30"               # as it is typed, no precedence
    assert work("1/4=") == "0.25"
    assert work("7/0=") == "ERROR"
    assert work("7/0=5+1=") == "6"
    assert work("9999999999*9=") == "ERROR"
    assert work("1..5+1=") == "2.5"
    assert work("2-5=") == "-3"
    assert work("1/3=")[:6] == "0.3333"
    assert work("1/9999999=") != ""


def test_pedometer_and_history(game):
    st = game.state
    app = watch(game, "pedometer").app
    st.steps += 42
    app.key(A)
    st.steps += 7
    assert app.count() == 7
    for s in ["pidgey"] + ["rattata", "pidgey"]:
        st.register_caught(s)
    assert st.poketch["history"][-2:] == ["rattata", "pidgey"]
    for i in range(20):
        st.register_caught(f"kind-{i}")
    assert len(st.poketch["history"]) == 12


def test_the_timer_rings_when_the_watch_is_away(game):
    st, ow = game.state, game.overworld()
    st.poketch["timer"] = 2
    scene = watch(game, "kitchen-timer")
    press(scene, A, B)
    st.playtime += 1
    assert poketch.ringing(game) == ""
    st.playtime += 1
    poketch.tick(ow)
    assert isinstance(game.top, DialogScene)
    game.pop()
    poketch.tick(ow)
    assert game.top is ow


def test_the_alarm_rings_once_a_day(game):
    app = watch(game, "alarm-clock").app
    app.al.update(h=9, m=42)
    app.key(A)
    assert poketch.ringing(game) == ""
    game.time += 60
    assert "09:42" in poketch.ringing(game)
    assert poketch.ringing(game) == ""
    game.time += 24 * 3600
    assert "09:42" in poketch.ringing(game)


def test_a_missed_alarm_rings_late_but_a_new_one_waits(game):
    app = watch(game, "alarm-clock").app
    app.al.update(h=9, m=40)
    app.key(A)                                   # already past: tomorrow's
    assert poketch.ringing(game) == ""
    game.time += 24 * 3600 + 120                 # busy at 9:40 itself
    assert "09:40" in poketch.ringing(game)


def test_dowsing_and_berries(game):
    from pkmn.core import berries
    from pkmn.game.people import HiddenItem
    from pkmn.game.tilemap import ThingSpawn
    st, ow = game.state, game.overworld()
    x, y = st.tile
    ow.npcs = [HiddenItem(ThingSpawn((x + 3, y - 2), "hidden_item",
                                     {"item": "nugget"}, "", "f"), ow.map.id)]
    app = watch(game, "dowsing").app
    app.key(A)
    assert app.found == [(3, -2)]
    st.plots[f"{ow.map.id}:1,1"] = berries.plant("oran-berry", game.now())
    st.plots["no_such_map:1,1"] = berries.plant("oran-berry", game.now())
    lines = watch(game, "berries").app.lines
    assert [q[1:] for q in lines] == [("Oran Berry", 0)]


def test_move_tester_and_calendar(game):
    app = watch(game, "move-tester").app
    t = app.types.index
    app.pick = [t("electric"), t("water"), t("flying")]
    assert app.result() == 4
    app.pick = [t("water"), t("water"), t("water")]    # one type, not two
    assert app.result() == .5
    cal = watch(game, "calendar").app
    cal.key(A)
    assert game.state.poketch["days"] == [22]
    game.time += 15 * 24 * 3600
    watch(game, "calendar")
    assert game.state.poketch["days"] == []


def test_marks_move_on_the_map(game):
    app = watch(game, "marking-map").app
    app.at = list(app.marks[0])
    app.key(A)
    app.key(UP)
    app.key(A)
    app.key(UP)
    assert app.held is None
    assert app.marks[0][1] < 0.94 and app.marks[1][1] == 0.94
