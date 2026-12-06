"""Per-object NPC / trainer sprite sheets via the `sprite` property."""
import os
import shutil

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")
pytest.importorskip("pytmx")

from pkmn.cli.lint import Lint                      # noqa: E402
from pkmn.data.repository import GameData           # noqa: E402
from pkmn.game.overworld import OverworldScene      # noqa: E402
from pkmn.game.scene import Game                    # noqa: E402

pytestmark = pytest.mark.skipif(
    not os.path.exists("game/data/species"),
    reason="needs the generated full dataset")

TRIAD = "examples/triad"


@pytest.fixture
def game():
    g = Game(headless=True, seed=1, game_dir=TRIAD, mute=True)
    yield g
    import pygame
    pygame.quit()


def test_npcs_load_their_named_sheets(game):
    game.push(OverworldScene(game))
    ow = game.top
    by_name = {n.name: n for n in ow.npcs}
    nurse = next(n for name, n in by_name.items() if name.startswith("Nurse"))
    assert nurse.sprite == "npc-nurse"
    sheet, h = game.assets.character(nurse.sprite)
    assert sheet is not game.assets.npc               # its own sheet
    assert h == game.assets.npc_h
    assert set(sheet) == {"down", "up", "left", "right"}


def test_blank_or_missing_sprite_falls_back_to_npc_png(game):
    assert game.assets.character("")[0] is game.assets.npc
    assert game.assets.character("no-such-sheet")[0] is game.assets.npc


def test_lint_reports_missing_sprite_sheet(tmp_path):
    broken = tmp_path / "triad"
    shutil.copytree(TRIAD, broken)
    os.remove(broken / "npc-nurse.png")
    lint = Lint(str(broken), GameData("game/data"))
    assert lint.run() == 1
    assert any("npc-nurse" in e for e in lint.errors)


def test_triad_buildings_water_and_sheets(game):
    """The regenerated triad region: every NPC and trainer has a role
    sheet, buildings block movement with the door above each nurse and
    clerk, and the water tiles animate."""
    game.push(OverworldScene(game))
    ow = game.top
    world = ow.world
    for map_id in ("verdant", "mistral", "duston"):
        m = world.get(map_id)
        for s in m.npcs:
            if s.name.startswith(("Nurse", "Clerk")):
                x, y = s.tile
                assert m.blocked(x, y - 1)              # the door
                assert m.blocked(x, y - 3)              # the roof ridge
                assert not m.blocked(x, y)
    for map_id in ("verdant", "mistral", "duston", "route_canopy",
                   "route_shoreline", "route_mirage"):
        m = world.get(map_id)
        assert all(s.sprite for s in list(m.npcs) + list(m.trainers)), map_id
    assert world.get("mistral").anim                     # animated lake
    assert world.get("route_shoreline").anim
