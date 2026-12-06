"""Presentation polish: built-in pixel font, letter-by-letter text,
warp fades, the battle intro wipe, and the new manifest settings."""
import json
import os
import shutil

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pygame = pytest.importorskip("pygame")
pytest.importorskip("pytmx")

from pkmn.game.config import A                       # noqa: E402
from pkmn.game.dialog import DialogScene, TextReveal  # noqa: E402
from pkmn.game.pixelfont import PixelFont            # noqa: E402

needs_data = pytest.mark.skipif(
    not os.path.exists("game/data/species"),
    reason="needs the generated full dataset")


@pytest.fixture(scope="module", autouse=True)
def _display():
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield


# ── pixel font ───────────────────────────────────────────────────────

def test_pixel_font_metrics_scale_with_px():
    f1, f4 = PixelFont(1), PixelFont(4)
    assert f4.get_height() == 4 * f1.get_height()
    assert f4.size("Hello")[0] == 4 * f1.size("Hello")[0]
    assert f4.size("") == (0, f4.get_height())


def test_pixel_font_renders_coloured_text():
    surf = PixelFont(2).render("Hi!", True, (255, 0, 0))
    assert surf.get_size() == PixelFont(2).size("Hi!")
    colours = {tuple(surf.get_at((x, y)))
               for x in range(surf.get_width())
               for y in range(surf.get_height())}
    assert (255, 0, 0, 255) in colours                 # glyph pixels
    assert any(c[3] == 0 for c in colours)             # transparent gaps


def test_pixel_font_falls_back_for_unknown_characters():
    f = PixelFont(1)
    assert f.size("é") != (0, f.get_height())          # has its own glyph
    assert f.size("ü") == f.size("u")                  # accent dropped
    assert f.size("中") == f.size("?")             # no glyph -> ?


# ── text reveal ──────────────────────────────────────────────────────

def test_text_reveal_advances_and_finishes():
    r = TextReveal()
    lines = ["Hello", "world"]
    r.sync(lines)
    assert r.visible() == ["", ""] and not r.done
    r.tick(3)
    assert r.visible() == ["Hel", ""]
    r.tick(4)
    assert r.visible() == ["Hello", "wo"]
    r.finish()
    assert r.done and r.visible() == lines
    r.sync(["New page"])                               # restarts on change
    assert not r.done and r.visible() == [""]


@needs_data
def test_dialog_first_press_completes_page_second_advances():
    from pkmn.game.scene import Game
    g = Game(headless=True, seed=1, mute=True)
    closed = []
    g.push(DialogScene(g, ["A fairly long first line of text.", "Second"],
                       on_close=lambda: closed.append(True)))
    dlg = g.top
    g.tick()
    assert not dlg.reveal.done
    g.input.press(A); g.tick(); g.input.release(A)
    assert dlg.reveal.done and dlg.idx == 0            # page shown, not skipped
    g.input.press(A); g.tick(); g.input.release(A)
    assert dlg.idx == 1                                # now advanced
    pygame.quit()


# ── warp fade and battle intro ───────────────────────────────────────

@needs_data
def test_warp_fades_out_then_loads_and_fades_in():
    from pkmn.game.overworld import FADE_OUT, OverworldScene
    from pkmn.game.scene import Game
    g = Game(headless=True, seed=11, mute=True)       # game/assets region
    g.push(OverworldScene(g))
    ow = g.top
    warp_tile, warp = next(iter(ow.map.warps.items()))
    start_map = ow.map.id
    g.state.tile = warp_tile
    ow._on_arrive()
    assert ow.fade_out is not None and ow.map.id == start_map
    for _ in range(FADE_OUT):
        g.tick()
    assert ow.fade_out is None and ow.map.id == warp.to_map
    assert ow.fade_in > 0                              # clearing back in
    pygame.quit()


@needs_data
def test_battle_intro_holds_input_then_runs_timeline():
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import INTRO_DUR, BattleScene
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game
    g = Game(headless=True, seed=5, mute=True)
    g.push(OverworldScene(g))
    g.draw()
    wild = PokemonState.generate(g.data, "patrat", 3, rng=g.state.rng)
    g.push(BattleScene(g, [wild], wild=True))
    bs = g.top
    for _ in range(INTRO_DUR - 1):
        g.input.press(A); g.tick(); g.input.release(A)
        g.draw()
    assert bs.intro_t == INTRO_DUR - 1 and bs.mode != "menu"
    for _ in range(2000):                              # then it plays out
        if bs.mode == "menu":
            break
        g.input.press(A); g.tick(); g.input.release(A)
    assert bs.mode == "menu"
    pygame.quit()


# ── manifest settings ────────────────────────────────────────────────

@needs_data
def test_lint_accepts_documented_settings(tmp_path):
    from pkmn.cli.lint import Lint
    from pkmn.data.repository import GameData
    game = tmp_path / "isle"
    shutil.copytree("examples/isleton", game)
    manifest = json.load(open(game / "game.json"))
    manifest["settings"] = {"audio_volume": 0.5, "music_volume": 0.4,
                            "sfx_volume": 0.9, "midi": False,
                            "text_speed": "fast", "font": "missing.ttf"}
    json.dump(manifest, open(game / "game.json", "w"))
    lint = Lint(str(game), GameData("game/data"))
    lint.run()
    assert not [e for e in lint.errors if "setting" in e]


@needs_data
def test_bad_font_setting_falls_back_to_pixel_font():
    from pkmn.game.assets import Assets
    pygame.init()
    pygame.display.set_mode((1, 1))                    # earlier tests quit
    a = Assets("game/assets", font="nope/missing.ttf")
    assert isinstance(a.font, PixelFont)


# ── UI skin and party screen ─────────────────────────────────────────

def test_skin_frame_is_exact_size_with_stepped_corners():
    from pkmn.game import ui
    skin = ui.Skin()
    f = skin.frame((123, 57), (20, 30, 40), (200, 200, 200))
    assert f.get_size() == (123, 57)
    assert f.get_at((0, 0))[3] == 0                    # corner cut away
    assert f.get_at((60, 0))[:3] == (200, 200, 200)    # outline on the edge
    assert f.get_at((60, 28))[:3] == (20, 30, 40)      # fill inside


def test_skin_uses_a_games_nine_slice_override(tmp_path):
    from pkmn.game import ui
    (tmp_path / "ui").mkdir()
    img = pygame.Surface((6, 6), pygame.SRCALPHA)
    img.fill((255, 0, 0))
    img.fill((0, 0, 255), (2, 2, 2, 2))                 # centre cell blue
    pygame.image.save(img, str(tmp_path / "ui" / "box.png"))
    skin = ui.Skin(str(tmp_path))
    f = skin.frame((200, 100), (0, 0, 0), (0, 0, 0), light=True)
    assert f.get_at((1, 1))[:3] == (255, 0, 0)          # corner from the art
    assert f.get_at((100, 50))[:3] == (0, 0, 255)       # tiled centre


@needs_data
def test_party_grid_navigation_is_reading_order():
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.config import DOWN, LEFT, RIGHT, UP
    from pkmn.game.menus import PartyScene
    from pkmn.game.scene import Game
    g = Game(headless=True, seed=2, mute=True)
    while len(g.state.party) < 5:
        g.state.party.append(PokemonState.generate(g.data, "pidgey", 5))
    g.push(PartyScene(g))
    ps = g.top

    def go(key):
        g.input.press(key); g.tick(); g.input.release(key)

    go(RIGHT); assert ps.cursor == 1
    go(DOWN); assert ps.cursor == 3
    go(DOWN); assert ps.cursor == 3                    # slot 5 is empty
    go(LEFT); assert ps.cursor == 2
    go(DOWN); assert ps.cursor == 4
    go(UP); go(UP); assert ps.cursor == 0
    g.draw()                                           # full-screen draw runs
    pygame.quit()


@needs_data
def test_map_fade_in_clears_while_a_dialog_covers_it():
    from pkmn.game.overworld import FADE_IN, OverworldScene
    from pkmn.game.scene import Game
    g = Game(headless=True, seed=1, mute=True)
    g.push(OverworldScene(g))
    ow = g.top
    g.push(DialogScene(g, ["Entry event text."]))
    for _ in range(FADE_IN + 1):
        g.tick()
        g.draw()
    assert ow.fade_in == 0
    pygame.quit()


# ── battle presentation ──────────────────────────────────────────────

def test_backdrops_paint_every_biome_and_accept_overrides(tmp_path):
    from pkmn.game import battle_fx
    from pkmn.game.battle_scene import _BACKDROPS
    from pkmn.game.config import LOGICAL_H, LOGICAL_W
    for biome, (sky, ground) in _BACKDROPS.items():
        img = battle_fx.backdrop(biome, sky, ground)
        assert img.get_size() == (LOGICAL_W, LOGICAL_H)
        assert img.get_at((5, 5))[:3] != img.get_at((5, LOGICAL_H - 5))[:3]
    (tmp_path / "battle").mkdir()
    pic = pygame.Surface((256, 192))
    pic.fill((10, 200, 30))
    pygame.image.save(pic, str(tmp_path / "battle" / "forest.png"))
    sky, ground = _BACKDROPS["forest"]
    img = battle_fx.backdrop("forest", sky, ground, game_dir=str(tmp_path),
                             platforms=False)
    assert img.get_at((40, 40))[:3] == (10, 200, 30)


def test_battler_fit_is_crisp_cropped_and_capped(tmp_path):
    from pkmn.game.assets import Assets
    from pkmn.game.config import SCALE, SPRITE_PX
    pygame.display.set_mode((1, 1))
    a = Assets("examples/triad")
    real = pygame.Surface((SPRITE_PX, SPRITE_PX), pygame.SRCALPHA)
    real.fill((200, 50, 50), (60, 80, 40, 60))        # 20x30 native pixels
    a._battlers[("mon", False)] = real
    a._real.add(("mon", False))
    big = a.battler_fit("mon", "Mon", (400, 400))
    assert big.get_size() == (40 * SCALE // 2, 60 * SCALE // 2)  # capped
    small = a.battler_fit("mon", "Mon", (60, 70))
    assert small.get_size() == (40, 60)                # half-step down
    assert small.get_bounding_rect() == small.get_rect()   # cropped tight


def test_move_effects_draw_for_each_category():
    from pkmn.game import battle_fx
    for cat, me in (("physical", False), ("special", False),
                    ("status", True)):
        surf = pygame.Surface((400, 300))
        surf.fill((0, 0, 0))
        fx = {"type": "fire", "category": cat, "self": me}
        for t in range(0, battle_fx.FX_DUR + 1, 3):
            battle_fx.draw_move_fx(surf, fx, t, (80, 220), (300, 80))
        assert surf.get_at((0, 0))[:3] == (0, 0, 0)
        assert any(surf.get_at((x, y))[:3] != (0, 0, 0)
                   for x in range(0, 400, 4) for y in range(0, 300, 4)), cat


@needs_data
def test_move_used_event_carries_type_for_the_effect():
    from pkmn.battle.events import E
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.scene import Game
    pygame.display.set_mode((1, 1))
    g = Game(headless=True, seed=4, mute=True)
    wild = PokemonState.generate(g.data, "patrat", 3, rng=g.state.rng)
    g.push(BattleScene(g, [wild], wild=True))
    bs = g.top
    moves = bs._move_actions()
    events = bs.eng.submit_turn(moves[0], bs.ai.choose_action(bs.eng))
    used = [e for e in events if e.type == E.MOVE_USED]
    assert used
    for e in used:
        assert e.data["type"] and e.data["category"] in (
            "physical", "special", "status")
    pygame.quit()


@needs_data
def test_evolution_scene_draws_every_phase():
    from pkmn.game.evolution import EvolutionScene
    from pkmn.game.scene import Game
    pygame.display.set_mode((1, 1))
    g = Game(headless=True, seed=6, mute=True)
    mon = g.state.party[0]
    g.push(EvolutionScene(g, mon, mon.species_id))
    ev = g.top
    for phase in ("text1", "flash", "whiteout", "emerge", "text2"):
        ev._phase, ev._timer = phase, 5
        g.draw()
        x, y = ev._at(ev._old_sprite)
        assert y + ev._old_sprite.get_height() < g.canvas.get_height()
    pygame.quit()


# ── module split and doubles layout ──────────────────────────────────

def test_split_modules_keep_their_old_import_paths():
    from pkmn.game import battle_scene, menus
    for name in ("PauseScene", "PartyScene", "SummaryScene", "PokedexScene",
                 "BagScene", "ShopScene", "PCScene", "ChoiceScene",
                 "ControlsScene", "BadgesScene", "FlyScene",
                 "HeldItemPicker", "nav_list"):
        assert hasattr(menus, name), name
    for name in ("BattleScene", "INTRO_DUR", "LUNGE_DUR", "_BACKDROPS",
                 "_WEATHER_SKY", "FOE_BOX", "PLAYER_BOX"):
        assert hasattr(battle_scene, name), name


@needs_data
def test_doubles_battlers_stand_on_their_platforms():
    import random
    from pkmn.battle.state import P1, P2
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.config import SCALE
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game
    pygame.display.set_mode((1, 1))
    g = Game(headless=True, seed=3, mute=True)
    g.push(OverworldScene(g))
    g.draw()
    g.state.party.append(PokemonState.generate(g.data, "pidove", 8,
                                               rng=random.Random(1)))
    foes = [PokemonState.generate(g.data, s, 8, rng=random.Random(i))
            for i, s in enumerate(("patrat", "lillipup"))]
    g.push(BattleScene(g, foes, wild=False, trainer_name="Twins",
                       format="double"))
    bs = g.top
    for _ in range(60):
        g.tick()
    g.draw()
    for side in (P1, P2):
        for slot in range(2):
            x, y = bs._doubles_pos(side, slot)
            w, h = bs._doubles_sprite(side, slot).get_size()
            ax, ay = bs._doubles_anchor(side, slot)
            assert (x + w // 2, y + h) == (ax, ay)       # feet on the anchor
            assert ay % SCALE == 0
    pygame.quit()
