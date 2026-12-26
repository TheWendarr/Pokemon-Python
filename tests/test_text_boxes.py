"""Text boxes the player can choose from (pkmn/game/text_boxes.py)."""
import json
import os

import pygame
import pytest

from pkmn.cli.lint import Lint
from pkmn.data.repository import GameData
from pkmn.game import dialog, text_boxes, theme, ui
from pkmn.game.config import A, B, DOWN, LEFT, RIGHT
from pkmn.game.menus import ControlsScene, OptionsScene, PauseScene
from pkmn.game.overworld import OverworldScene
from pkmn.game.scene import Game

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
needs_data = pytest.mark.skipif(
    not os.path.exists(os.path.join(ROOT, "game", "data", "species")),
    reason="needs the generated full dataset")

WOOD, LAKE = [90, 60, 30], [20, 40, 90]
BOXES = [{"id": "wood", "name": "Old wood", "colors": {"panel": WOOD}},
         {"id": "lake", "colors": {"panel": LAKE, "box": [240, 250, 255]}},
         {"id": "plain", "name": "Plain"}]


@pytest.fixture(autouse=True)
def usual_look():
    yield
    theme.apply(None)
    ui.set_skin(ui.Skin())


@pytest.fixture
def region(tmp_path):
    """A copy of a small game with three text boxes; the lake has its own art."""
    import shutil
    d = tmp_path / "game"
    shutil.copytree(os.path.join(ROOT, "examples", "isleton"), d)
    m = json.loads((d / "game.json").read_text())
    m["text_boxes"] = BOXES
    m["theme"] = {"colors": {"accent": [255, 200, 100]}}
    (d / "game.json").write_text(json.dumps(m))
    (d / "ui" / "boxes" / "lake").mkdir(parents=True)
    img = pygame.Surface((6, 6), pygame.SRCALPHA)
    img.fill((1, 2, 3))
    pygame.image.save(img, str(d / "ui" / "boxes" / "lake" / "box.png"))
    return str(d)


def play(region, **k):
    return Game(headless=True, seed=1, mute=True, game_dir=region, **k)


def press(g, key):
    g.input.press(key)
    g.tick()
    g.input.release(key)
    g.tick()


@needs_data
def test_a_game_starts_with_its_first_text_box(region):
    g = play(region)
    assert text_boxes.name(text_boxes.chosen(g)) == "Old wood"
    assert dialog.PANEL_DARK == ui.PANEL_DARK == tuple(WOOD)
    assert ui.ACCENT == (255, 200, 100)              # the game's theme stays


@needs_data
def test_the_player_changes_it_in_the_options(region):
    g = play(region)
    g.push(OverworldScene(g))
    g.push(PauseScene(g))
    assert "CONTROLS" not in g.top.OPTIONS
    g.top.cursor = g.top.OPTIONS.index("OPTIONS")
    press(g, A)
    assert isinstance(g.top, OptionsScene)
    g.draw()
    press(g, RIGHT)
    assert g.state.options["text_box"] == "lake"
    assert dialog.PANEL_DARK == tuple(LAKE)
    assert dialog.BOX_BG == (240, 250, 255)
    assert ui.skin().box_img is not None             # its own art
    press(g, A)                                      # on to the plain one
    assert dialog.PANEL_DARK == (22, 27, 40)
    assert dialog.BOX_BG == (248, 248, 240)          # nothing left behind
    assert ui.skin().box_img is None
    press(g, RIGHT)                                  # round the end, and back
    assert g.state.options["text_box"] == "wood"
    press(g, LEFT)
    assert g.state.options["text_box"] == "plain"
    g.draw()
    press(g, DOWN)
    press(g, A)
    assert isinstance(g.top, ControlsScene)
    press(g, B)
    press(g, B)
    assert isinstance(g.top, PauseScene)


@needs_data
def test_each_save_keeps_its_own(region, tmp_path):
    saves = str(tmp_path / "saves")
    g = play(region, saves_dir=saves)
    g.new_game_in(1)
    text_boxes.choose(g, 1)
    g.save()
    g.new_game_in(2)
    assert dialog.PANEL_DARK == tuple(WOOD)          # a new game: the first
    g.save()
    g = play(region, saves_dir=saves)
    g.load_slot(1)
    assert dialog.PANEL_DARK == tuple(LAKE)
    g.load_slot(2)
    assert dialog.PANEL_DARK == tuple(WOOD)


@needs_data
def test_a_choice_the_game_no_longer_has_is_the_first(region):
    g = play(region)
    g.state.options["text_box"] = "gone"
    text_boxes.install(g)
    assert dialog.PANEL_DARK == tuple(WOOD)
    text_boxes.choose(g, 1)
    assert g.state.options["text_box"] == "lake"


@needs_data
def test_a_game_without_a_list_keeps_its_menu(region):
    m = json.loads(open(os.path.join(region, "game.json")).read())
    for boxes in (None, [], BOXES[:1]):              # one is nothing to choose
        m["text_boxes"] = boxes
        with open(os.path.join(region, "game.json"), "w") as f:
            json.dump(m, f)
        g = play(region)
        assert "OPTIONS" not in PauseScene(g).OPTIONS
        assert "CONTROLS" in PauseScene(g).OPTIONS


def test_the_list_is_checked():
    assert text_boxes.validate({}) == []
    assert text_boxes.validate({"text_boxes": BOXES}) == []
    bad = text_boxes.validate({"text_boxes": [
        {"id": "a"}, {"id": "a"}, {"id": "No Good"}, {"id": "b", "art": "x"},
        {"id": "c", "colors": {"pannel": [1, 2, 3], "box": [1, 2, 300]}}, 7]})
    for bit in ("used twice", "lowercase", "takes colors, id, name",
                "'pannel'", "theme.colors.box"):
        assert any(bit in msg for msg in bad), bit


@needs_data
def test_lint_warns_about_hard_to_read_and_unlisted_boxes(region):
    m = json.loads(open(os.path.join(region, "game.json")).read())
    m["text_boxes"][1]["colors"]["box_text"] = [200, 210, 220]
    with open(os.path.join(region, "game.json"), "w") as f:
        json.dump(m, f)
    os.mkdir(os.path.join(region, "ui", "boxes", "forgotten"))
    lint = Lint(region, GameData(os.path.join(ROOT, "game", "data")))
    lint.run()
    text = " ".join(str(w) for w in lint.warnings)
    assert "text_boxes[lake]" in text and "forgotten" in text
    assert not lint.errors
