"""Theme tokens (game.json "theme"): every token changes what is drawn,
the defaults come back, and the linter checks the block."""
import os
import random

import pygame
import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from pkmn.game import theme  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
needs_data = pytest.mark.skipif(
    not os.path.exists(os.path.join(ROOT, "game", "data", "species")),
    reason="needs the generated full dataset")


@pytest.fixture(scope="module")
def game():
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game
    pygame.display.set_mode((1, 1))
    g = Game(headless=True, seed=3, mute=True)
    g.push(OverworldScene(g))
    g.state.party[:] = [PokemonState.generate(g.data, s, 12, rng=random.Random(i))
                        for i, s in enumerate(("pidove", "patrat", "lillipup"))]
    for mon, frac in zip(g.state.party, (1.0, 0.4, 0.1)):   # green, yellow, red
        mon.current_hp = max(1, int(mon.max_hp * frac))
    yield g
    theme.apply(None)
    pygame.quit()


def _shots(g) -> list[bytes]:
    """The pause menu, party screen, a dialog box and the battle menus,
    each drawn on its own surface."""
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.dialog import DialogScene
    from pkmn.game.menus import PartyScene, PauseScene
    from pkmn.core.pokemon import PokemonState
    foe = PokemonState.generate(g.data, "patrat", 5, rng=random.Random(9))
    bs = BattleScene(g, [foe], wild=True)
    g.push(bs)
    for _ in range(400):
        if bs.mode == "menu":
            break
        g.tick()
    scenes = [PauseScene(g), PartyScene(g), DialogScene(g, ["Hello there."])]
    for _ in range(6):                               # let the menu unfold
        scenes[0].update()
    scenes[2].reveal.sync(scenes[2].pages[0])
    scenes[2].reveal.finish()
    out = []
    for sc in scenes:
        surf = pygame.Surface(g.canvas.get_size())
        sc.draw(surf)
        out.append(pygame.image.tobytes(surf, "RGB"))
    bs.learning = (g.state.party[0], g.data.move("tackle"))
    for mode in ("menu", "moves", "learn"):         # learn: YES and NO
        bs._enter(mode)
        bs.reveal.finish()
        surf = pygame.Surface(g.canvas.get_size())
        bs.draw(surf)
        out.append(pygame.image.tobytes(surf, "RGB"))
    g.pop()
    return out


ODD = (255, 0, 255)


@needs_data
@pytest.mark.parametrize("token", sorted(theme.COLORS) + ["corner_step", "bevel"])
def test_each_token_changes_the_pixels(game, token):
    theme.apply(None)
    before = _shots(game)
    if token in theme.COLORS:
        block = {"colors": {token: list(ODD)}}
    elif token == "corner_step":
        block = {"frame": {"corner_step": 0}}
    else:
        block = {"frame": {"bevel": False}}
    theme.apply(block)
    try:
        after = _shots(game)
    finally:
        theme.apply(None)
    assert after != before, f"{token} changed nothing on screen"
    assert _shots(game) == before                  # and the defaults return


def test_timing_tokens_rebind_their_constants():
    from pkmn.game import dialog, overworld, ui
    theme.apply({"timing": {"fade_frames": 30, "text_speed": "fast",
                            "cursor_nudge": False}})
    try:
        assert (overworld.FADE_OUT, overworld.FADE_IN) == (30, 30)
        assert dialog.DEFAULT_TEXT_SPEED == "fast"
        assert ui.CURSOR_NUDGE is False
        a = pygame.Surface((40, 40))
        b = pygame.Surface((40, 40))
        ui.draw_cursor(a, 20, 20, t=0)
        ui.draw_cursor(b, 20, 20, t=30)           # would be nudged
        assert pygame.image.tobytes(a, "RGB") == pygame.image.tobytes(b, "RGB")
    finally:
        theme.apply(None)
    assert (overworld.FADE_OUT, overworld.FADE_IN) == (12, 14)
    assert dialog.DEFAULT_TEXT_SPEED == "mid" and ui.CURSOR_NUDGE is True


def test_validate_and_contrast():
    assert theme.validate(None) == []
    assert theme.low_contrast(None) == []          # the defaults read well
    probs = theme.validate({"colors": {"pannel": [1, 2, 3], "box": [300, 0, 0]},
                            "frame": {"corner_step": 3},
                            "timing": {"text_speed": "warp"}, "sound": {}})
    text = "\n".join(probs)
    for bit in ("'pannel'", "theme.colors.box", "corner_step", "text_speed",
                "unknown theme group 'sound'"):
        assert bit in text
    low = theme.low_contrast({"colors": {"panel_text": [40, 44, 60]}})
    assert ("panel_text", "panel") in [(t, b) for t, b, _ in low]
    assert theme.contrast((0, 0, 0), (255, 255, 255)) == pytest.approx(21.0)


def test_bad_tokens_are_skipped_not_fatal():
    from pkmn.game import dialog
    theme.apply({"colors": {"panel": [1, 2, 3], "box": "white"}})
    try:
        assert dialog.PANEL_DARK == (1, 2, 3)
        assert dialog.BOX_BG == (248, 248, 240)
    finally:
        theme.apply(None)


@needs_data
def test_lint_reports_theme_problems(tmp_path):
    import json
    import shutil
    from pkmn.cli.lint import Lint
    from pkmn.data.repository import GameData
    dst = tmp_path / "g"
    shutil.copytree(os.path.join(ROOT, "examples", "isleton"), dst)
    m = json.loads((dst / "game.json").read_text())
    m["theme"] = {"colors": {"panel_text": [30, 34, 50], "pannel": [0, 0, 0]}}
    (dst / "game.json").write_text(json.dumps(m))
    lint = Lint(str(dst), GameData(os.path.join(ROOT, "game", "data")))
    lint.run()
    assert any("'pannel'" in e for e in lint.errors)
    assert any("panel_text on panel has contrast" in w for w in lint.warnings)
