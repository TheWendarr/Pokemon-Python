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


def test_a_games_dark_panel_art_leaves_coloured_panels_alone(tmp_path):
    from pkmn.game import theme, ui
    from pkmn.game.dialog import PANEL_DARK, PANEL_SEL
    (tmp_path / "ui").mkdir()
    img = pygame.Surface((6, 6), pygame.SRCALPHA)
    img.fill((255, 0, 0))
    pygame.image.save(img, str(tmp_path / "ui" / "panel.png"))
    skin = ui.Skin(str(tmp_path))
    edge = (200, 200, 200)
    assert skin.frame((60, 60), PANEL_DARK, edge).get_at((30, 30))[:3] == (255, 0, 0)
    for own in (PANEL_SEL, (176, 60, 52)):              # a row, FIGHT
        assert skin.frame((60, 60), own, edge).get_at((30, 30))[:3] == own
    try:                                                # a themed panel too
        theme.apply({"colors": {"panel": [9, 8, 7]}})
        skin = ui.Skin(str(tmp_path))
        assert skin.frame((60, 60), (9, 8, 7), edge).get_at((30, 30))[:3] == (255, 0, 0)
    finally:
        theme.apply(None)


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
        ev._phase, ev._since = phase, ev.clock - 5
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


# ── effect sheets (pkmn/game/fx, made by tools/make_battle_fx.js) ────

TYPES = ("normal", "fighting", "flying", "poison", "ground", "rock", "bug",
         "ghost", "steel", "fire", "water", "grass", "electric", "psychic",
         "ice", "dragon", "dark", "fairy")


def test_fx_sheets_cover_every_type_and_fit_their_images():
    from pkmn.game import battle_fx
    sh = battle_fx.Sheets()
    names = [f"{k}_{t}" for t in TYPES for k in ("impact", "proj", "charge")]
    names += [f"beam_{t}_{d}" for t in battle_fx.BEAM_TYPES
              for d in ("up", "down")]
    names += ["burst_white", "dust_puff", "burn", "poison_bubbles",
              "para_sparks", "sleep_z", "confusion", "stat_up", "stat_down",
              "sparkle", "heal", "cloud_poison", "cloud_spore", "cloud_dark",
              "ice_glint"]
    for n in names:
        assert sh.has(n), n
        a = sh.meta(n)
        img = pygame.image.load(os.path.join(battle_fx.FX_DIR, a["file"]))
        assert a["x"] + a["w"] * a["frames"] <= img.get_width(), n
        assert a["y"] + a["h"] <= img.get_height(), n
        # every animation shows something in its first frames
        assert any(sh.frame(n, i)[0] is not None for i in range(3)), n


def test_move_fx_timing_and_sheet_drawing():
    from pkmn.game import battle_fx
    phys = {"type": "fighting", "category": "physical"}
    spec = {"type": "fire", "category": "special"}
    beam = {"type": "water", "category": "special"}
    miss = {"type": "fire", "category": "special", "miss": True}
    assert battle_fx.fx_timing(phys)[1] == 0          # bursts on contact
    d, hit = battle_fx.fx_timing(spec)
    assert hit == battle_fx.CHARGE + battle_fx.TRAVEL and d > hit
    assert battle_fx.fx_timing(miss) == (d, hit)       # burst lands past it
    assert battle_fx.fx_timing(beam)[1] > battle_fx.CHARGE
    for fx in (phys, spec, beam, miss):
        dur, hit = battle_fx.fx_timing(fx)
        lit = []
        for t in range(0, dur, 2):
            surf = pygame.Surface((1024, 768))
            surf.fill((0, 0, 0))
            battle_fx.draw_move_fx(surf, fx, t, (260, 400), (760, 250))
            lit.append(any(surf.get_at((x, y))[:3] != (0, 0, 0)
                           for x in range(0, 1024, 4)
                           for y in range(0, 768, 4)))
        assert sum(lit) > len(lit) // 2, fx


def test_missing_sheets_fall_back_to_procedural(tmp_path, monkeypatch):
    from pkmn.game import battle_fx
    monkeypatch.setattr(battle_fx, "_sheets", battle_fx.Sheets(str(tmp_path)))
    fx = {"type": "fire", "category": "special"}
    assert battle_fx.fx_timing(fx) == (battle_fx.FX_DUR, battle_fx.FX_DUR // 3)
    surf = pygame.Surface((400, 300))
    surf.fill((0, 0, 0))
    battle_fx.draw_move_fx(surf, fx, 6, (80, 220), (300, 80))
    assert any(surf.get_at((x, y))[:3] != (0, 0, 0)
               for x in range(0, 400, 4) for y in range(0, 300, 4))
    assert not battle_fx.draw_sheet(surf, "burn", 0, (10, 10))


def test_lunge_has_wind_up_strike_and_return():
    from pkmn.game.battle_draw import lunge_offset
    from pkmn.game.battle_timing import LUNGE_DUR, LUNGE_HIT
    assert lunge_offset(3) < 0                  # pulls back first
    assert lunge_offset(LUNGE_HIT) == 1.0       # full reach at contact
    assert lunge_offset(LUNGE_HIT + 1) == 1.0   # ...and holds there
    assert 0 < lunge_offset(LUNGE_HIT + 5) < 1
    assert lunge_offset(LUNGE_DUR) == 0.0


def test_move_outcome_looks_ahead_to_the_result():
    from pkmn.battle.events import E, Event
    from pkmn.battle.state import P1, P2
    from pkmn.game.battle_timeline import _move_outcome
    evs = [Event(E.MOVE_USED, P1, {}),
           Event(E.DAMAGE, P2, {"crit": True, "remaining_hp": 3}),
           Event(E.MOVE_USED, P2, {}),
           Event(E.MOVE_MISSED, P2, {})]
    keys = [e.side for e in evs]
    base = {"super": False, "immune": False, "nhits": 1, "kind": None,
            "status": None}
    assert _move_outcome(evs, keys, 0) == {**base, "miss": False, "hit": True,
                                           "crit": True, "hits": [P2],
                                           "target": P2}
    assert _move_outcome(evs, keys, 2) == {**base, "miss": True, "hit": False,
                                           "crit": False, "hits": [],
                                           "target": None}


def test_move_outcome_tells_doubles_slots_apart():
    from pkmn.battle.events import E, Event
    from pkmn.battle.state import P1, P2
    from pkmn.game.battle_timeline import _move_outcome
    evs = [Event(E.MOVE_USED, P1, {}),
           Event(E.DAMAGE, P2, {"remaining_hp": 3}),
           Event(E.DAMAGE, P2, {"remaining_hp": 5}),
           Event(E.DAMAGE, P1, {"remaining_hp": 9})]
    keys = [(P1, 0), (P2, 1), (P2, 0), (P1, 1)]      # a spread move
    out = _move_outcome(evs, keys, 0)
    assert out["hits"] == [(P2, 1), (P2, 0), (P1, 1)]
    assert out["target"] == (P2, 1)


@needs_data
@pytest.mark.parametrize("side", ["p1", "p2"])
@pytest.mark.parametrize("move", ["absorb", "mega-drain", "giga-drain",
                                  "drain-punch", "horn-leech", "leech-life",
                                  "dream-eater", "leech-seed"])
def test_draining_moves_fill_the_users_hp_bar(move, side):
    from pkmn.battle.state import MoveAction, P1
    from pkmn.core.pokemon import MoveSlot, PokemonState
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.scene import Game
    g = Game(headless=True, seed=5, mute=True)
    mine, foe = (PokemonState.generate(g.data, "snorlax", 50, rng=g.state.rng)
                 for _ in range(2))
    g.state.party[:] = [mine]
    user, other = (mine, foe) if side == P1 else (foe, mine)
    user.moves[:] = [MoveSlot(move, 10, 10)]
    other.moves[:] = [MoveSlot("splash", 10, 10)]
    user.current_hp = before = user.max_hp // 4
    if move == "dream-eater":
        other.status = "sleep"
    g.push(BattleScene(g, [foe], wild=True))
    bs = g.top

    def play():
        for _ in range(4000):
            g.input.press(A); g.tick(); g.input.release(A)
            if bs.mode == "menu":
                return
    play()
    assert bs.disp_hp[side] == before
    bs.ai.choose_action = lambda eng: MoveAction(foe.moves[0].move_id)
    bs._submit(MoveAction(mine.moves[0].move_id))
    play()
    assert bs.mode == "menu"
    assert user.current_hp > before                    # the HP came back
    assert bs.disp_hp[side] == user.current_hp         # and the bar shows it
    pygame.quit()


@needs_data
def test_status_and_stat_events_queue_sheet_animations():
    from pkmn.battle.events import E, Event
    from pkmn.battle.state import P1, P2
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.scene import Game
    pygame.display.set_mode((1, 1))
    g = Game(headless=True, seed=4, mute=True)
    wild = PokemonState.generate(g.data, "patrat", 3, rng=g.state.rng)
    g.push(BattleScene(g, [wild], wild=True))
    bs = g.top
    bs.steps = []
    bs._enqueue([
        Event(E.STATUS_APPLIED, P2, {"status": "burn", "pokemon": "Patrat"}),
        Event(E.STAT_CHANGE, P1, {"pokemon": "X", "stat": "attack",
                                  "change": -1, "stage": -1}),
        Event(E.ASLEEP, P2, {"pokemon": "Patrat"})])
    fx = [(s["side"], s["name"]) for s in bs.steps if s["kind"] == "fx"]
    assert fx == [(P2, "burn"), (P1, "stat_down"), (P2, "sleep_z")]
    # each plays as an animation the timeline waits for, and draws
    bs.revealed = {P1: True, P2: True}
    bs.mode, bs.cur = "anim", None
    bs._advance_steps()
    assert bs.anim and bs.anim["type"] == "fx" and bs.anim["name"] == "burn"
    bs.anim["t"] = 10
    g.draw()
    pygame.quit()


@needs_data
def test_status_tag_sits_on_the_name_row_above_the_hp_bar():
    from pkmn.battle.state import P2
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.config import SCALE
    from pkmn.game.dialog import STATUS_LABELS, status_badge_width
    from pkmn.game.scene import Game
    assert STATUS_LABELS["toxic"] == "TOX"         # the engine's name
    pygame.display.set_mode((1, 1))
    g = Game(headless=True, seed=4, mute=True)
    wild = PokemonState.generate(g.data, "patrat", 3, rng=g.state.rng)
    g.push(BattleScene(g, [wild], wild=True))
    bs = g.top
    font = g.assets.font
    assert status_badge_width(font, "toxic") > 0
    rect = pygame.Rect(0, 0, 110 * SCALE, 30 * SCALE)

    def render(status):
        bs.eng.active(P2).state.status = status
        surf = pygame.Surface(rect.size)
        surf.fill((0, 0, 0))
        bs._draw_info(surf, P2, rect)
        return surf

    bs.revealed[P2] = True
    bs.display_mon[P2] = bs.eng.active(P2)
    plain = render(None)
    for status in ("paralysis", "toxic"):
        surf = render(status)
        # everything the tag changes lies above the HP bar's rows
        changed = [y for y in range(rect.height)
                   for x in range(0, rect.width, SCALE)
                   if surf.get_at((x, y)) != plain.get_at((x, y))]
        assert changed and max(changed) < 18 * SCALE, status
    bs.eng.active(P2).state.status = None
    pygame.quit()
