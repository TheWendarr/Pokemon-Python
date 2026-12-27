"""The sign that names a place on arrival: when it shows, what it says and
how it moves (pkmn/game/placesign.py)."""
import os
import re
import shutil

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")
pytest.importorskip("pytmx")

import pygame                                      # noqa: E402

from pkmn.cli.lint import Lint                     # noqa: E402
from pkmn.game.config import LOGICAL_H, LOGICAL_W  # noqa: E402
from pkmn.game.overworld import FADE_IN, OverworldScene  # noqa: E402
from pkmn.game.pixelfont import PixelFont          # noqa: E402
from pkmn.game.placesign import TIMES, PlaceSign   # noqa: E402
from pkmn.data.repository import GameData          # noqa: E402
from pkmn.game.scene import Game                   # noqa: E402

needs_data = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


def _name(folder, mid, objects="", **props):
    """Give a map more properties and objects."""
    path = folder / "maps" / f"{mid}.tmx"
    text = path.read_text()
    more = "".join(f'<property name="{k}" value="{v}"/>'
                   for k, v in props.items())
    head, tag, rest = text.partition("<properties>")
    if tag and "<layer" not in head:
        text = head + tag + more + rest
    else:
        text = re.sub(r"(<map [^>]*>)", rf"\1<properties>{more}</properties>",
                      text, count=1)
    path.write_text(re.sub(r"</objectgroup>", objects + "</objectgroup>",
                           text, count=1))


@pytest.fixture
def region(tmp_path):
    out = tmp_path / "vale"
    shutil.copytree("examples/seamless", out)
    ids = sorted(p.stem for p in (out / "maps").glob("*.tmx"))
    return out, ids


def _start(folder, mid):
    g = Game(headless=True, seed=3, game_dir=str(folder), mute=True)
    g.state.map_id, g.state.tile = mid, None
    g.push(OverworldScene(g))
    return g, g.top


def _shown(ow):
    s = ow.place_sign
    return s and (s.district, s.place)


@needs_data
def test_a_new_place_or_district_shows_and_a_house_does_not(region):
    out, (a, b, c, *_) = region
    _name(out, a, place="Elm", district="North")
    _name(out, b, place="Elm", district="South")
    g, ow = _start(out, a)
    assert ow.place_sign is None                    # no sign for a loaded game
    assert ow.place == ("North", "Elm")
    ow.load_map(c)                                  # nameless: still in Elm
    assert ow.place_sign is None
    ow.load_map(a)
    assert ow.place_sign is None
    ow.load_map(b)
    assert _shown(ow) == ("South", "Elm")
    ow.load_map(c)                                  # indoors it is gone
    assert ow.place_sign is None
    pygame.quit()


@needs_data
def test_an_area_names_part_of_a_map(region):
    out, (a, *_) = region
    _name(out, a, place="Ford", district="North", objects=(
        '<object id="900" name="area" x="0" y="32" width="640" height="640">'
        '<properties><property name="district" value="South"/></properties>'
        '</object>'))
    g, ow = _start(out, a)
    assert ow.map.where(1, 1) == ("North", "Ford")
    assert ow.map.where(1, 2) == ("South", "Ford")
    ow.game.state.tile = (1, 1)
    ow._arrive_at_place(show=False)
    ow.game.state.tile = (1, 2)
    ow._on_arrive()
    assert _shown(ow) == ("South", "Ford")
    assert g.place_name() == "Ford"
    pygame.quit()


@needs_data
@pytest.mark.parametrize("look", sorted(TIMES))
def test_it_waits_for_the_fade_then_comes_and_goes(region, look):
    out, (a, b, *_) = region
    _name(out, b, place="Oak", district="West")
    g, ow = _start(out, a)
    g.manifest.setdefault("settings", {})["place_sign"] = look
    ow.load_map(b)
    assert ow.place_sign.look == look
    for _ in range(FADE_IN):
        g.draw()
    assert ow.place_sign.t == 0
    for _ in range(TIMES[look][-1] - 1):
        g.draw()
    assert ow.place_sign is not None
    g.draw()
    assert ow.place_sign is None
    pygame.quit()


def test_the_next_place_sends_the_sign_away():
    first, second = PlaceSign("Elm", "", "wood"), PlaceSign("Oak", "", "wood")
    assert first.then(second) is second             # hardly in yet
    into, leave, gone = TIMES["wood"]
    for _ in range(into):
        first.tick()
    assert first.then(second) is first and first.t == leave
    now = first
    for _ in range(gone - leave):
        now = now.tick()
    assert now is second and second.t == 0


@pytest.mark.parametrize("look", sorted(TIMES))
@pytest.mark.parametrize("district", ["", "Cordor"])
def test_it_is_off_the_screen_at_both_ends_and_still_between(look, district):
    pygame.init()
    font = PixelFont(4)
    sign = PlaceSign("The Drowned Cellars", district, look)
    into, leave, gone = TIMES[look]

    def seen(t):
        sign.t = t
        surf = pygame.Surface((LOGICAL_W, LOGICAL_H), pygame.SRCALPHA)
        sign.draw(surf, font)
        return surf.get_bounding_rect()
    assert not seen(0).width
    full = seen(leave - 1)
    assert full.w < LOGICAL_W * 2 // 3 and full.h < LOGICAL_H * 2 // 5
    assert full.x >= 0 and full.y >= 0
    assert seen(leave - 10) == full                 # it has stopped swinging
    assert seen(gone - 1).w < full.w or seen(gone - 1).h < full.h


@needs_data
def test_lint_knows_the_names_and_the_looks(region):
    out, (a, *_) = region
    _name(out, a, place="Elm", district="North", objects=(
        '<object id="900" name="area" x="0" y="0" width="16" height="16"/>'))
    path = out / "game.json"
    path.write_text(re.sub(r"^{", '{"settings": {"place_sign": "neon"},',
                           path.read_text().strip()))
    lint = Lint(str(out), GameData("game/data"))
    lint.run()
    found = "\n".join(map(str, lint.errors + lint.warnings))
    assert "unknown place_sign 'neon'" in found
    assert "has no place or district" in found
    assert "unknown map property" not in found
