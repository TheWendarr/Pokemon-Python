"""Animation backlog (docs/ANIMATIONS.md, workstream I): the timing
curves in pkmn/game/anim.py pinned to their spec frames, and the scenes
that play them."""
import os
import types

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pygame = pytest.importorskip("pygame")

from pkmn.game import anim  # noqa: E402
from pkmn.game.config import A, B  # noqa: E402

needs_data = pytest.mark.skipif(
    not os.path.exists("game/data/species"),
    reason="needs the generated full dataset")


@pytest.fixture(scope="module", autouse=True)
def _display():
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield


# ── 6. shared building blocks ────────────────────────────────────────

def test_hop_sparkle_and_ring():
    assert [anim.hop(t)[0] for t in range(anim.HOP_DUR)][:5] == [0, 2, 3, 4, 4]
    assert max(anim.hop(t)[0] for t in range(anim.HOP_DUR)) == 4
    assert anim.hop(anim.HOP_UP + anim.HOP_DOWN) == (0, 1)       # squash
    assert anim.hop(anim.HOP_DUR) == (0, 0)
    assert [anim.sparkle(t) for t in range(12)] == \
        [4, 4, 4, 4, 3, 3, 2, 2, 1, 1, 0, 0]
    assert anim.ring(0)[0] == 4 and anim.ring(anim.RING_DUR - 1)[0] == 32
    assert anim.ring(0)[2] == 255 and anim.ring(anim.RING_DUR - 1)[2] < 255
    assert anim.ring(anim.RING_DUR) is None


# ── 1. battle flow ───────────────────────────────────────────────────

def test_intro_flashes_shutters_and_platforms():
    assert [anim.intro_flash_on(t) for t in range(14)] == \
        [True] * 4 + [False] * 3 + [True] * 4 + [False] * 3
    assert anim.shutter(0.5) < 0.5 and anim.shutter(1) == 1      # ease in
    assert anim.platform_slide(0) == 60
    assert anim.platform_slide(anim.INTRO_SLIDE) == 0
    assert anim.platform_slide(14) < 30                          # ease out


def test_wild_reveal_and_breathing():
    assert anim.wild_reveal(anim.WILD_SLIDE) == 0
    assert anim.wild_reveal(anim.WILD_SLIDE + anim.WILD_REVEAL) == 1
    assert [anim.breath(t) for t in (0, 21, 22, 29, 53, 54, 61, 84)] == \
        [(0, 0), (0, 0), (1, 0), (1, 1), (1, 1), (0, 1), (0, 0), (0, 0)]
    # the foe is half a breath behind, a sleeper breathes at half speed
    assert anim.breath(30) == (1, 1) and anim.breath(30, foe=True) == (0, 0)
    assert anim.breath(30, asleep=True) == (0, 0)
    assert anim.breath(60, asleep=True) == (1, 1)
    lifts = [anim.hover(t) for t in range(anim.HOVER)]
    assert lifts[0] == 0 and max(lifts) == anim.HOVER_PX == lifts[64]
    assert all(abs(a - b) <= 1 for a, b in zip(lifts, lifts[1:]))


def test_hit_reaction_frames():
    assert anim.knockback(0) == anim.knockback(1) == 0           # hit stop
    kb = [anim.knockback(t) for t in range(2, 16)]
    assert kb[0] == 3 and abs(kb[-1]) == 1                        # decays
    assert kb[0] > 0 and kb[2] < 0                                # alternates
    assert [t for t in range(20) if anim.hit_blink(t)] == \
        [3, 4, 5, 8, 9, 10, 13, 14, 15]
    assert [t for t in range(8) if anim.hit_tint(t)] == [2, 3]
    assert [anim.crit_shake(t) for t in range(10)] == [2, 2, -2, -2] * 2 + [2, 2]
    assert anim.crit_shake(10) == 0
    assert anim.crit_flash(0) and not anim.crit_flash(1)


def test_recall_level_up_and_evolution():
    assert anim.recall(0) == (0.0, 1.0)
    assert anim.recall(10)[0] == 1.0 and anim.recall(12)[1] < 1
    assert anim.recall(18) == (1.0, 0.0)
    assert anim.recall(anim.RECALL_DUR - 1)[0] < 0.5
    assert anim.level_pop(5) == 1.0 and anim.level_pop(10) == 1.5
    assert anim.level_pop(14) == 1.0
    arrows = [len(anim.level_arrows(t)) for t in range(40)]
    assert max(arrows) >= 3 and arrows[-1] == 0
    assert {i for t in range(40) for i, _ in anim.level_arrows(t)} == set(range(8))
    # the flicker speeds up from 12 f to 2 f
    flips = [t for t in range(60, 240)
             if anim.evo_flicker(t)[0] != anim.evo_flicker(t - 1)[0]]
    gaps = [b - a for a, b in zip(flips, flips[1:])]
    assert gaps[0] >= 10 and gaps[-1] <= 3
    assert not any(anim.evo_flicker(t)[1] for t in range(60, 180))
    assert any(anim.evo_flicker(t)[1] for t in range(180, 240))   # morph
    assert anim.evo_motes(0) and not anim.evo_motes(60)


def test_a_longer_evolution_keeps_its_last_rush():
    """What a longer song adds goes before the last 180 f of flicker."""
    def flips(start, end):
        return [end - t for t in range(start, end)
                if anim.evo_flicker(t, start, end)[0]
                != anim.evo_flicker(t - 1, start, end)[0]]
    long = flips(60, 645)
    gaps = [a - b for a, b in zip(long, long[1:])]
    assert gaps[0] >= 28 and gaps[-1] <= 3
    assert all(a >= b - 1 for a, b in zip(gaps, gaps[1:]))     # only faster
    fast = [n for n in long if n <= 180]
    assert abs(len(fast) - len(flips(60, 240))) <= 2           # no longer strobe
    assert anim.evo_motes(400, end=645) and not anim.evo_motes(465, end=645)


def test_evolution_times_follow_the_song():
    assert anim.evo_times() == (anim.EVO_WHITE, anim.EVO_EMERGE)
    assert anim.evo_times([11.25, 13.5]) == (675, 810)
    reveal, end = anim.evo_times(length=9.2)
    assert end == 552 and reveal == 552 - anim.EVO_LAST
    # a song too short for it: the shortest evolution there is
    assert anim.evo_times(length=2.0) == (anim.EVO_WHITE, anim.EVO_EMERGE)


def test_banner_dodge_gust_and_overworld_curves():
    assert anim.banner(0) == 0 and anim.banner(anim.BANNER_IN) == 1
    assert anim.banner(anim.BANNER_IN + anim.BANNER_HOLD - 1) == 1
    assert anim.banner(anim.BANNER_DUR) == 0
    assert anim.dodge(5) == 4 and anim.dodge(0) == anim.dodge(10) == 0
    assert anim.gust(20) == 1 and anim.gust(40) == 0
    assert [anim.bump(t) for t in range(7)] == [0, 1, 1, 1, 1, 0, 0]
    assert [anim.land_squash(t) for t in range(5)] == [1, 1, 1, 1, 0]
    assert anim.rustle(0) == 1 and anim.rustle(anim.GRASS_RUSTLE) == 0


def test_menu_unfold_and_low_hp_pulse():
    from pkmn.game.ui import Unfold
    assert anim.unfold(0) == 0 and anim.unfold(anim.MENU_OPEN) == 1
    assert anim.unfold(0, closing=True) == 1
    assert anim.unfold(anim.MENU_CLOSE, closing=True) == 0
    u, full = Unfold(), pygame.Rect(10, 10, 100, 200)
    heights = []
    for _ in range(7):
        heights.append(u.rect(full).height)
        u.tick()
    assert heights[0] == anim.MENU_MIN_H * 4 and heights[-1] == 200
    assert heights == sorted(heights)
    assert u.shown and u.rect(full) == full
    assert anim.low_hp_pulse(0) == 0 and anim.low_hp_pulse(10) == 1
    assert [t for t in range(100) if anim.low_hp_beep(t)] == [0, 40, 80]


# ── weather particles ────────────────────────────────────────────────

def test_weather_particles_and_gusts():
    from pkmn.game.weather_fx import COUNT, Weather
    for kind in ("rain", "hail", "sandstorm", "sun", "fog", "snow"):
        w = Weather(kind, (400, 300), seed=1)
        assert w.active() == COUNT[kind]
        surf = pygame.Surface((400, 300))
        surf.fill((0, 0, 0))
        for _ in range(30):
            w.update()
        w.draw(surf)
        assert pygame.transform.average_color(surf)[:3] != (0, 0, 0), kind
        w.gust()
        for _ in range(20):
            w.update()
        assert w.active() > COUNT[kind] or kind == "sun"
    rain = Weather("rain", (400, 300), seed=2)
    for _ in range(40):
        rain.update()
    assert rain.splashes                       # drops landed and splashed
    assert Weather("rain", (400, 300), density=0.6).active() == 24
    with pytest.raises(ValueError):
        Weather("meteors", (10, 10))


# ── 2.4 / 2.5 move effects ───────────────────────────────────────────

def test_move_fx_overrides_and_multi_hit_timing():
    from pkmn.data.models import FX_PARTS, MoveData, move_fx_problems
    from pkmn.game import battle_fx
    base = {"id": "zap", "type": "electric", "category": "special", "pp": 5}
    assert MoveData.from_dict(base).fx is None
    mv = MoveData.from_dict({**base, "fx": "impact_fire"})
    assert mv.fx == {"impact": "impact_fire"}
    assert hash(mv) == hash(MoveData.from_dict(base))   # fx stays out of it
    sheets = {"impact_fire", "beam_dragon_up", "proj_ice"}
    assert move_fx_problems({"impact": "impact_fire", "beam": "beam_dragon"},
                            sheets) == []
    probs = move_fx_problems({"glow": "x", "projectile": "proj_nope"}, sheets)
    assert any("unknown fx part 'glow'" in p for p in probs)
    assert any("proj_nope" in p for p in probs)
    assert "status" in FX_PARTS
    fx = {"type": "electric", "category": "special",
          "sheets": {"projectile": "proj_fire", "impact": "impact_fire"}}
    assert battle_fx.sheet_name(fx, "projectile") == "proj_fire"
    assert battle_fx.sheet_name(fx, "charge") == "charge_electric"
    one = battle_fx.fx_timing({"type": "normal", "category": "physical"})
    three = battle_fx.fx_timing({"type": "normal", "category": "physical",
                                 "nhits": 3})
    assert three[0] == one[0] + 2 * battle_fx.MULTI_HIT_GAP and three[1] == one[1]


def test_status_move_effects_draw_something():
    from pkmn.game import battle_fx
    for kind in ("boost", "drop", "inflict", "heal", "protect"):
        fx = {"type": "grass", "category": "status", "kind": kind,
              "status": "sleep", "self": kind in ("boost", "heal", "protect")}
        lit = 0
        for t in range(0, 30, 3):
            surf = pygame.Surface((1024, 768))
            surf.fill((0, 0, 0))
            battle_fx.draw_move_fx(surf, fx, t, (260, 400), (760, 250))
            lit += bool(pygame.surfarray.array3d(surf).any())
        assert lit, kind


# ── in the scenes ────────────────────────────────────────────────────

def _battle(seed=5, **kw):
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game
    g = Game(headless=True, seed=seed, mute=True)
    g.push(OverworldScene(g))
    g.draw()
    foe = PokemonState.generate(g.data, "patrat", 3, rng=g.state.rng)
    for k, v in kw.items():
        setattr(foe, k, v)
    bs = BattleScene(g, [foe], **{"wild": True})
    g.push(bs)
    return g, bs


@needs_data
def test_wild_foe_appears_from_a_silhouette_as_the_field_slides_in():
    from pkmn.battle.state import P2
    from pkmn.game.battle_effects import OPEN_AT
    g, bs = _battle(shiny=True)
    assert bs.intro_focus is not None             # the iris aims at the player
    assert P2 in bs.appear and not bs.revealed[P2]
    while bs.intro_t < OPEN_AT + 1:
        g.tick()
    rest = bs._anchor(P2)[0] + bs._platform_slide() * 4
    assert bs._platform_slide() > 0 and bs._anchor(P2)[0] < rest
    img = bs._sprite(P2)
    dark, lift, _ = bs._appear_img(P2, img)
    assert lift == 0
    assert sum(pygame.transform.average_color(dark)[:3]) < \
        sum(pygame.transform.average_color(img)[:3])
    g.draw()
    cries = []
    g.audio.play_cry = lambda seed: cries.append(seed)
    for _ in range(3000):
        if bs.mode == "menu":
            break
        g.input.press(A); g.tick(); g.input.release(A)
        g.draw()
    assert bs.mode == "menu" and bs.revealed[P2] and P2 not in bs.appear
    assert cries                                  # the cry came with the hop
    pygame.quit()


@needs_data
def test_recall_banners_weather_and_low_hp():
    from pkmn.battle.events import E, Event
    from pkmn.battle.state import P1, P2
    g, bs = _battle()
    for _ in range(3000):
        if bs.mode == "menu":
            break
        bs.update()
    bs.steps.clear()
    bs._enqueue([Event(E.SWITCH_OUT, P1, {"pokemon": "Bulb"}),
                 Event(E.ABILITY, P2, {"ability": "intimidate",
                                       "pokemon": "Patrat"}),
                 Event(E.ITEM_HELD, P2, {"item": "oran-berry",
                                         "pokemon": "Patrat"}),
                 Event(E.WEATHER_START, None, {"weather": "rain"})])
    kinds = [s["kind"] for s in bs.steps]
    for k in ("recall", "banner", "sky", "gust"):
        assert k in kinds, k
    played = []
    g.audio.play_sfx = lambda name: played.append(name)
    bs.mode, bs.cur = "anim", None
    recalled, texts = False, set()
    for _ in range(3000):
        bs.update()
        bs.draw(g.canvas)
        recalled = recalled or (bs.anim or {}).get("type") == "recall"
        texts |= {b["text"] for b in bs.banners}
        if bs.sky_weather == "rain":
            break
    assert recalled and not bs.revealed[P1]       # the platform is empty
    assert texts == {"Intimidate", "Oran Berry"}
    assert bs._sky_from is not None               # the sky crossfades
    assert bs._weather_fx() is not None and bs._weather_fx().kind == "rain"
    # 5.6: a red bar on your side pulses and beeps every 40 f
    bs.revealed[P1] = True
    mon = bs.display_mon[P1]
    bs.disp_hp[P1] = bs.hp_target[P1] = max(1, mon.max_hp // 10)
    played.clear()
    bs.t = 0
    for _ in range(81):
        bs.t += 1
        bs._tick_effects()
    assert played.count("low_hp") == 2
    colours = set()
    for t in (0, 5, 10):
        bs.t = t
        colours.add(bs._hp_bar_color(P1, 0.1))
    assert len(colours) > 1
    assert bs._hp_bar_color(P2, 0.1) == bs._hp_bar_color(P2, 0.15)
    pygame.quit()


@needs_data
def test_overworld_bump_grass_dust_and_weather():
    from pkmn.game.config import DOWN
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game
    g = Game(headless=True, seed=3, mute=True)
    o = OverworldScene(g)
    g.push(o)
    g.draw()
    assert o.player_screen_pos() is not None
    o.bump_t = 0
    for _ in range(anim.BUMP_DUR):
        o._tick_fx()
    assert o.bump_t is None
    o._is_grass = lambda tile: True
    o._dest = (g.state.tile[0], g.state.tile[1] + 1)
    o._running = True
    g.manifest.setdefault("features", {})["running"] = True
    step = types.SimpleNamespace(kind="walk")
    o._step_fx(DOWN, step)
    o._step_fx(DOWN, step)
    assert tuple(o._dest) in o.rustles and len(o.dust) == 1
    g.draw()                                      # rustle, dust, grass hide
    o.map.props["weather"] = "rain"
    o._tick_fx()
    assert o.weather_fx is not None and o.weather_fx.kind == "rain"
    assert o.weather_fx.base == 24                # 60 % of the battle's 40
    g.draw()
    del o.map.props["weather"]
    o._tick_fx()
    assert o.weather_fx is None
    pygame.quit()


@needs_data
def test_evolution_runs_one_clock():
    from pkmn.game.evolution import EvolutionScene
    from pkmn.game.scene import Game
    g = Game(headless=True, seed=6, mute=True)
    mon = g.state.party[0]
    g.push(EvolutionScene(g, mon, mon.species_id))
    ev = g.top
    assert ev.clock == 0
    # the built-in song: the last note at beat 11.5 of 13.5, at 88 bpm
    beat = 60 * 60 / 88
    assert abs(ev.reveal - 11.5 * beat) <= 2 and abs(ev.end - 13.5 * beat) <= 1
    began = {}
    while ev.clock < ev.end - 1:
        g.input.press(A)                  # A can't cut the song short
        g.tick()
        g.draw()
        began.setdefault(ev._phase, ev.clock)
    assert g.top is ev and ev._phase == "text2"
    assert list(began) == ["flash", "whiteout", "emerge", "text2"]
    assert began["flash"] == 1                          # A skipped the motes,
    assert began["emerge"] == ev.reveal                 # not the beat
    g.tick()
    g.input.press(A)
    g.tick()
    assert ev not in g.scenes
    pygame.quit()


def _evolving(monkeypatch, **settings):
    """(game, two evolutions one on the other, the songs that start)"""
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.evolution import EvolutionScene
    from pkmn.game.scene import Game, Scene
    g = Game(headless=True, seed=6, mute=True)
    g.manifest["settings"] = settings
    heard = []
    play = g.audio.play_music
    monkeypatch.setattr(g.audio, "play_music", lambda name, *a, **kw: (
        heard.append((name, kw.get("restart"))), play(name, *a, **kw)))
    g.push(Scene(g))
    mons = [PokemonState.generate(g.data, s, 16)
            for s in ("charmander", "bulbasaur")]
    for mon, into in zip(mons, ("charmeleon", "ivysaur")):
        g.push(EvolutionScene(g, mon, into))
    return g, mons, heard


@needs_data
def test_each_evolution_gets_its_song_from_the_start(monkeypatch):
    g, mons, heard = _evolving(monkeypatch, evolution_cues=[6, 8])
    assert heard == []                    # not all at once as they are pushed
    for n, (mon, into) in enumerate(zip(mons[::-1], ("ivysaur", "charmeleon"))):
        ev = g.top
        assert ev._state is mon and (ev.reveal, ev.end) == (360, 480)
        while g.top is ev:
            if ev.clock >= ev.end:
                g.input.press(A)
            g.tick()
            assert (mon.species_id == into) == (ev.clock >= ev.reveal)
        assert heard == [("evolution", True)] * (n + 1)
    pygame.quit()


@needs_data
def test_a_cancelled_evolution_fades_its_song_out(monkeypatch):
    g, mons, _ = _evolving(monkeypatch)
    ev = g.top
    while ev.clock < 200:
        g.tick()
    assert g.audio._music_name == "evolution"
    g.input.press(B)
    g.tick()
    assert ev.over and ev._phase == "text2"            # A works at once
    for _ in range(40):
        g.tick()
        g.draw()
    assert g.audio._music_name is None and not g.audio._is_music_busy()
    g.input.press(A)
    g.tick()
    assert g.top is not ev and mons[1].species_id == "bulbasaur"
    g.tick()                                           # the next one's turn
    assert g.audio._music_name == "evolution" and g.audio._fade is None
    pygame.quit()


@needs_data
def test_the_evolution_keeps_time_with_the_music(monkeypatch):
    """With someone watching, the clock is the music's: a computer that
    draws too few (or too many) frames still ends with the last chord."""
    g, mons, _ = _evolving(monkeypatch, evolution_cues=[6, 8])
    ev, now = g.top, [None]
    g.headless = False
    monkeypatch.setattr(g.audio, "music_time", lambda name: now[0])
    monkeypatch.setattr(g.audio, "is_pending", lambda name: now[0] is None)
    for _ in range(20):
        g.tick()
    assert ev.clock == 0                               # still rendering
    for frame in range(0, 6 * 40 + 1):                 # 40 frames a second
        now[0] = frame / 40
        g.tick()
        assert ev.clock == round(now[0] * 60)
    assert ev._phase == "emerge" and mons[1].species_id == "ivysaur"
    now[0] = 9.0                                       # and one long hang
    g.tick()
    assert ev._phase == "text2" and ev.over
    pygame.quit()


@needs_data
def test_lint_checks_move_fx(tmp_path):
    import json
    import shutil
    from pkmn.cli.lint import Lint
    from pkmn.data.repository import GameData
    dst = tmp_path / "g"
    shutil.copytree(os.path.join("examples", "isleton"), dst)
    m = json.loads((dst / "game.json").read_text())
    m["move_fx"] = {"thunderbolt": {"projectile": "proj_fire",
                                    "impact": "impact_fire"},
                    "tackle": "impact_rock",
                    "not-a-move": {"sparkle": "x"},
                    "ember": {"beam": "beam_fire"}}
    (dst / "game.json").write_text(json.dumps(m))
    lint = Lint(str(dst), GameData(os.path.join("game", "data")))
    lint.run()
    errs = [e for e in lint.errors if "move_fx" in e]
    assert not any("thunderbolt" in e or "tackle" in e for e in errs)
    assert any("not-a-move" in e and "unknown move" in e for e in errs)
    assert any("unknown fx part 'sparkle'" in e for e in errs)
    assert any("ember" in e and "beam_fire" in e for e in errs)


@needs_data
@pytest.mark.parametrize("cues, fine", [
    ([11.25, 13.5], True), ([13.5, 11.25], False), ([11.25], False),
    (11.25, False), (["a", "b"], False)])
def test_lint_checks_evolution_cues(tmp_path, cues, fine):
    import json
    import shutil
    from pkmn.cli.lint import Lint
    from pkmn.data.repository import GameData
    dst = tmp_path / "g"
    shutil.copytree(os.path.join("examples", "isleton"), dst)
    m = json.loads((dst / "game.json").read_text())
    m.setdefault("settings", {})["evolution_cues"] = cues
    (dst / "game.json").write_text(json.dumps(m))
    lint = Lint(str(dst), GameData(os.path.join("game", "data")))
    lint.run()
    assert fine != any("evolution_cues" in e for e in lint.errors)
