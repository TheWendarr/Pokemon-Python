"""The `cutscene` script command (pkmn/game/cutscene.py) and the timing
keys it added to title-scene layers."""
import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")
pytest.importorskip("pytmx")

import pygame                                       # noqa: E402

from pkmn.game.config import A, START               # noqa: E402
from pkmn.game.contract import SCRIPT_COMMANDS      # noqa: E402
from pkmn.game.cutscene import CutsceneScene        # noqa: E402
from pkmn.game.dialog import DialogScene            # noqa: E402
from pkmn.game.overworld import OverworldScene      # noqa: E402
from pkmn.game.scene import Game                    # noqa: E402
from pkmn.game.title import TitleArt                # noqa: E402

pytestmark = pytest.mark.skipif(
    not os.path.exists("game/data/species"),
    reason="needs the generated full dataset")


@pytest.fixture
def game():
    g = Game(headless=True, seed=3)
    g.push(OverworldScene(g))
    yield g
    pygame.quit()


def press(g, key):
    g.input.press(key)
    g.tick()
    g.input.release(key)


def run_until(g, pred, frames=2000):
    for _ in range(frames):
        if pred():
            return True
        g.tick()
        g.draw()
    return pred()


def test_cutscene_is_a_script_command():
    assert "cutscene" in SCRIPT_COMMANDS


def test_shots_play_in_order_then_the_script_goes_on(game):
    ow = game.scenes[0]
    ow.start_script([
        {"cutscene": {"frames": 10, "fade_in": 2, "fade_out": 3}},
        {"cutscene": {"frames": 5, "fade_in": 0, "fade_out": 0,
                      "say": ["Over the shot."]}},
        {"set_flag": "after_film"}])
    first = game.top
    assert isinstance(first, CutsceneScene)
    assert run_until(game, lambda: game.top is not first)
    second = game.top
    assert isinstance(second, CutsceneScene)
    # the second shot talks over itself, and keeps moving under the box
    assert run_until(game, lambda: isinstance(game.top, DialogScene))
    t = second.t
    game.draw()
    assert second.t == t + 1
    press(game, A)
    while isinstance(game.top, DialogScene):
        press(game, A)
    assert run_until(game, lambda: "after_film" in game.state.flags, 50)
    assert isinstance(game.top, OverworldScene)


def test_start_skips_to_the_end_of_a_shot(game):
    game.scenes[0].start_script([{"cutscene": {"frames": 600}},
                                 {"set_flag": "skipped"}])
    shot = game.top
    press(game, START)
    assert shot.t >= 600
    assert run_until(game, lambda: "skipped" in game.state.flags, 40)


def test_missing_images_still_play(game):
    game.scenes[0].start_script([{"cutscene": {
        "frames": 3, "fade_in": 0, "fade_out": 0, "bars": True,
        "shake": {"at": 0, "frames": 3},
        "layers": [{"image": "nope/missing.png"}]}}, {"set_flag": "ok"}])
    assert run_until(game, lambda: "ok" in game.state.flags, 40)


def test_layer_windows_and_moves(tmp_path):
    pygame.display.init()
    pygame.display.set_mode((1, 1))
    img = pygame.Surface((2, 2))
    img.fill((255, 0, 0))
    pygame.image.save(img, str(tmp_path / "dot.png"))
    art = TitleArt.load(str(tmp_path), {"size": [16, 8], "layers": [
        {"image": "dot.png", "from": 2, "until": 6, "move": [2, 0]},
        {"flash": {"at": 7, "frames": 1, "color": [0, 0, 255],
                   "alpha": 255}}]})
    out = pygame.Surface((16, 8))

    def frame(t):
        art.t = t
        out.fill((0, 0, 0))
        art.draw(out)
        return out

    assert frame(1).get_at((0, 0))[:3] == (0, 0, 0)        # not yet
    assert frame(2).get_at((0, 0))[:3] == (255, 0, 0)      # appears at x 0
    s = frame(4)                                           # moved 4 px
    assert s.get_at((4, 0))[:3] == (255, 0, 0)
    assert s.get_at((0, 0))[:3] == (0, 0, 0)
    assert frame(6).get_at((12, 0))[:3] == (0, 0, 0)       # gone at until
    assert frame(7).get_at((8, 4))[2] > 200                # one-shot flash
    assert frame(8).get_at((8, 4))[:3] == (0, 0, 0)


def test_a_held_shot_stays_behind_the_next_steps(game):
    ow = game.scenes[0]
    ow.start_script([
        {"cutscene": {"frames": 2, "fade_in": 0, "hold": True}},
        {"say": "Over the held picture."},
        {"set_flag": "held_done"}])
    shot = game.top
    assert run_until(game, lambda: isinstance(game.top, DialogScene), 40)
    assert ow.backdrop is shot
    t = shot.t
    game.draw()                       # still moving under the box
    assert shot.t > t
    while isinstance(game.top, DialogScene):
        press(game, A)
    assert "held_done" in game.state.flags
    assert ow.backdrop is None        # the script ended, so did the shot


def test_a_shot_lifts_while_a_text_box_covers_it(game):
    game.scenes[0].start_script([{"cutscene": {
        "frames": 2, "fade_in": 0, "lift": 30, "say": ["Look up."]}}])
    shot = game.top
    assert shot._offset()[1] == 0 or game.top is shot
    assert run_until(game, lambda: isinstance(game.top, DialogScene), 40)
    for _ in range(20):
        game.draw()
    assert shot._offset()[1] == -30
