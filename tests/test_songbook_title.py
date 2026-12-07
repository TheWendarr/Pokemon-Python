"""Per-game songbooks, per-battle music, the `music` script command and the
animated title scene."""
import glob
import json
import os
import re

import numpy as np
import pygame
import pytest

from pkmn.game import audio
from pkmn.game.contract import OBJECT_TYPES, SCRIPT_COMMANDS

VELMIRE = "examples/velmire"
_REAL = os.path.exists("game/data/species")


# ── the songbook synth ───────────────────────────────────────────────
SONG = {"bpm": 120, "loop": True, "tracks": [
    {"inst": "pulse25", "vol": 0.4, "echo": [0.75, 0.4, 0.3],
     "vib": [0.2, 5, 0.1], "notes": "c5:1 e5:1 g5:1 c5+e5+g5:1"},
    {"inst": "bell", "notes": "c4:4"},
    {"inst": "drum", "notes": "K:1 S:1 H:0.5 O:0.5 X:0.5 C:0.5"},
]}


def test_render_spec_length_and_level():
    st = audio.render_spec(SONG)
    assert st.shape == (int(round(4 * 0.5 * audio.RATE)), 2)   # 4 beats @ 120
    assert 0.5 < float(np.abs(st).max()) <= 0.81
    assert float(np.abs(st).mean()) > 0.01


def test_loop_tails_wrap_round_to_the_start():
    """Echo and release past the loop point land at the start, so a looped
    song never clicks into silence."""
    once = dict(SONG, loop=False)
    looped = audio.render_spec(SONG)
    flat = audio.render_spec(once)
    assert len(flat) > len(looped)          # unlooped keeps its tail
    assert not np.allclose(looped[:200], flat[:200] * 0)


def test_note_strings_and_lists_parse_alike():
    assert audio._parse_notes("c4:1 r:.5 c4+e4:2") == \
        audio._parse_notes([("c4", 1), ("r", 0.5), ("c4+e4", 2)])


def test_load_songbook_skips_bad_entries(tmp_path):
    (tmp_path / "songs.json").write_text(json.dumps(
        {"songs": {"ok": SONG, "broken": {"tracks": []}}}))
    book = audio.load_songbook(str(tmp_path))
    assert list(book) == ["ok"]
    assert audio.load_songbook(str(tmp_path / "missing")) == {}


# ── engine contract ──────────────────────────────────────────────────
def test_contract_allows_trainer_music_and_music_command():
    assert "music" in OBJECT_TYPES["trainer"]
    assert "music" in SCRIPT_COMMANDS


# ── Velmire: every referenced song exists ────────────────────────────
def _velmire_songbook():
    with open(f"{VELMIRE}/audio/songs.json") as f:
        return json.load(f)["songs"]


def test_velmire_songbook_covers_every_reference():
    songs = set(_velmire_songbook())
    wanted = set()
    for path in glob.glob(f"{VELMIRE}/maps/*.tmx"):
        with open(path) as f:
            wanted |= set(re.findall(r'name="music" value="([^"]+)"', f.read()))
    with open(f"{VELMIRE}/scripts.json") as f:
        scripts = f.read()
    wanted |= set(re.findall(r'"music": "([^"]+)"', scripts))
    with open(f"{VELMIRE}/game.json") as f:
        wanted.add(json.load(f)["title"]["music"])
    wanted |= {"battle_wild", "battle_trainer", "victory_wild",
               "victory_trainer", "victory_boss"}
    assert wanted <= songs, sorted(wanted - songs)


def test_velmire_loops_run_at_least_thirty_seconds():
    for name, song in _velmire_songbook().items():
        if song["loop"]:
            assert audio.song_seconds(song) >= 30, name


def test_velmire_every_area_has_its_own_song():
    """Each outdoor map plays a song of its own name."""
    for m in ("ferrows_landing", "peatwater_causeway", "mossgrave",
              "glowcap_wood", "saltreach", "brinewhite_flats",
              "lamplight_point", "tidewrack_shore", "bellwater_sound"):
        with open(f"{VELMIRE}/maps/{m}.tmx") as f:
            assert f'name="music" value="{m}"' in f.read(), m


# ── battles pick their music ─────────────────────────────────────────
@pytest.mark.skipif(not _REAL, reason="needs full game data")
def test_battle_music_and_victory_choice():
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game

    g = Game(headless=True, seed=5, game_dir=VELMIRE, mute=True)
    g.push(OverworldScene(g))
    calls = []
    g.audio.play_music = lambda name, loop=True: calls.append(name)
    g.audio.has_music = lambda name: name in _velmire_songbook()
    g.state.party = [PokemonState.generate(g.data, "patrat", 5,
                                           rng=g.state.rng)]
    foe = PokemonState.generate(g.data, "lillipup", 5, rng=g.state.rng)
    bs = BattleScene(g, [foe], wild=False, music="battle_boss_major",
                     victory="victory_boss")
    assert calls[-1] == "battle_boss_major"
    assert bs.victory_music == "victory_boss"
    bs = BattleScene(g, [foe], wild=False, music="no_such_song")
    assert calls[-1] == "battle_trainer"          # unknown song: the default
    assert bs.victory_music == "victory_trainer"
    bs = BattleScene(g, [foe], wild=True)
    assert calls[-1] == "battle_wild" and bs.victory_music == "victory_wild"
    pygame.quit()


@pytest.mark.skipif(not _REAL, reason="needs full game data")
def test_music_script_command():
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game

    g = Game(headless=True, seed=5, game_dir=VELMIRE, mute=True)
    ow = OverworldScene(g)
    g.push(ow)
    calls = []
    g.audio.play_music = lambda name, loop=True: calls.append(name)
    g.audio.stop_music = lambda: calls.append(None)
    ow.start_script([{"music": "dawn"}, {"music": ""}])
    for _ in range(5):
        g.tick()
    assert calls[:2] == ["dawn", None]
    pygame.quit()


# ── the animated title scene ─────────────────────────────────────────
@pytest.mark.skipif(not _REAL, reason="needs full game data")
def test_velmire_title_scene_animates():
    from pkmn.game.scene import Game
    from pkmn.game.title import TitleScene

    g = Game(headless=True, seed=5, game_dir=VELMIRE, mute=True)
    g.push(TitleScene(g))
    t = g.top
    assert t._scene is not None and t._hide_text
    kinds = {next(k for k in ("image", "rain", "flash") if k in ly)
             for ly in t._scene.layers}
    assert kinds == {"image", "rain", "flash"}
    g.draw()
    a = g.canvas.copy()
    for _ in range(40):
        g.tick()
    g.draw()
    diff = pygame.surfarray.array3d(a).astype(int) - \
        pygame.surfarray.array3d(g.canvas).astype(int)
    assert np.abs(diff).sum() > 0                 # it moves
    pygame.quit()


def test_title_art_ignores_missing_images(tmp_path):
    from pkmn.game.title import TitleArt
    pygame.init()
    assert TitleArt.load(str(tmp_path), {"layers": [{"image": "nope.png"}]}) is None
    art = TitleArt.load(str(tmp_path), {"size": [64, 48], "layers": [
        {"rain": {"count": 5}}, {"flash": {"every": 2, "frames": 1}}]})
    surf = pygame.Surface((256, 192))
    for _ in range(3):
        art.update()
        art.draw(surf)


@pytest.mark.skipif(not _REAL, reason="needs full game data")
def test_battle_after_dialog_keeps_its_music():
    """A script that talks, then battles: closing the dialog resumes the
    script, which opens the battle; the overworld must not then restart
    the map's music over it (the bug when the battle song was cached)."""
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.config import A
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game

    g = Game(headless=True, seed=5, game_dir=VELMIRE, mute=True)
    g.state.party = [PokemonState.generate(g.data, "patrat", 50,
                                           rng=g.state.rng)]
    ow = OverworldScene(g)
    g.push(ow)
    ow.load_map("mossgrave_chapel")
    played = []
    g.audio.play_music = lambda name, loop=True: played.append(
        (name, type(g.top).__name__))
    ow.start_script([{"say": "Hesper: Let us begin."},
                     {"battle": {"trainer": "Hesper", "party": "lillipup:5",
                                 "music": "battle_boss_minor"}}])
    for _ in range(400):
        if isinstance(g.top, BattleScene):
            break
        g.input.press(A)
        g.tick()
    assert isinstance(g.top, BattleScene)
    assert played[-1][0] == "battle_boss_minor", played
    pygame.quit()


def test_latest_music_request_wins(monkeypatch):
    """Asking for the song that is already playing cancels a song still
    rendering for an earlier request."""
    m = audio.AudioManager.__new__(audio.AudioManager)
    m.enabled, m.songbook, m.audio_dir = True, {"x": SONG}, ""
    m._pending, m._request, m._ready = "x", 4, []
    m._music_name, m._is_music_busy = "map", lambda: True
    import threading
    m._lock = threading.Lock()
    m.play_music("map")
    assert m._pending is None and m._request == 5
    m._ready.append(("x", np.zeros((4, 2), np.int16), True, 4))
    started = []
    m._cache = lambda n, s: None
    m._start = lambda n, s, loop: started.append(n)
    monkeypatch.setattr(audio.pygame.sndarray, "make_sound", lambda a: object())
    m.update()
    assert started == []                 # the stale render is not played


@pytest.mark.skipif(not _REAL, reason="needs full game data")
def test_focus_resumes_the_field_track_not_the_maps():
    """Returning from a menu plays the field track; a `music` step changes
    that track, and passing through a dialog into a battle never
    restarts field music over the battle's."""
    from pkmn.game.dialog import DialogScene
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game, Scene

    g = Game(headless=True, seed=5, mute=True)   # bundled map: no entry scripts
    ow = OverworldScene(g)
    g.push(ow)
    calls = []
    g.audio.play_music = lambda name, loop=True: calls.append(name)
    g.audio.stop_music = lambda: calls.append(None)
    g.settle_focus()
    ow.start_script([{"music": "dawn"}])
    for _ in range(3):
        g.tick()
    g.push(Scene(g))                    # a menu
    g.tick()
    calls.clear()
    g.pop()
    g.tick()
    assert calls == ["dawn"]            # the script's track, not the map's

    # dialog -> (script pushes a battle-like scene) -> no field music
    class Battle(Scene):
        def on_focus(self):
            calls.append("battle")
    calls.clear()
    g.push(DialogScene(g, ["hi"]))
    g.tick()
    g.pop()                             # dialog closes ...
    g.push(Battle(g))                   # ... and the script opens a battle
    g.tick()
    assert calls == ["battle"]
    pygame.quit()
