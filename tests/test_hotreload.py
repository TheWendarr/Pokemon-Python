"""Hot reload (pkmn/game/hotreload.py): F5 / watcher / console `reload`
pick up edited maps, scripts and songs without losing the player's place."""
import json
import os
import re
import shutil

import pygame
import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from pkmn.game import hotreload  # noqa: E402
from pkmn.kit import newgame  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
needs_data = pytest.mark.skipif(
    not os.path.exists(os.path.join(ROOT, "game", "data", "species")),
    reason="needs the generated full dataset")


@pytest.fixture(scope="module")
def scaffold(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("hot") / "g")
    assert newgame.main([path]) == 0
    return path


@pytest.fixture
def game(scaffold, tmp_path):
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game
    d = str(tmp_path / "g")
    shutil.copytree(scaffold, d)
    pygame.display.set_mode((1, 1))
    g = Game(headless=True, seed=1, mute=True, game_dir=d, dev=True)
    g.push(OverworldScene(g))
    for _ in range(30):
        g.tick()
    yield g
    pygame.quit()


def _edit_json(path, fn):
    with open(path) as f:
        d = json.load(f)
    fn(d)
    with open(path, "w") as f:
        json.dump(d, f)


def _bump(path):
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 2_000_000_000))


def test_parts_and_watcher(scaffold, tmp_path):
    assert hotreload.part_of("scripts.json") == "scripts"
    assert hotreload.part_of("encounters.json") == "scripts"
    assert hotreload.part_of("maps/town.tmx") == "map"
    assert hotreload.part_of("tiles.png") == "map"
    assert hotreload.part_of("scenery.json") == "map"
    assert hotreload.part_of("audio/songs.json") == "songs"
    assert hotreload.part_of("game.json") is None
    assert hotreload.part_of("src/build.py") is None
    assert hotreload.parse_parts([]) == set(hotreload.PARTS)
    assert hotreload.parse_parts(["map", "songs"]) == {"map", "songs"}
    with pytest.raises(ValueError, match="'maps'"):
        hotreload.parse_parts(["maps"])
    d = str(tmp_path / "g")
    shutil.copytree(scaffold, d)
    w = hotreload.Watcher(d)
    assert w.changes() == set()
    _bump(os.path.join(d, "scripts.json"))
    _bump(os.path.join(d, "maps", "town.tmx"))
    assert w.changes() == {"scripts", "map"}
    assert w.changes() == set()
    _bump(os.path.join(d, "audio", "songs.json"))
    _bump(os.path.join(d, "src", "story.py"))          # source, not content
    assert w.changes() == {"songs"}


def test_dev_mode_from_settings(scaffold, tmp_path):
    from pkmn.game.scene import Game
    d = str(tmp_path / "g")
    shutil.copytree(scaffold, d)
    assert Game(headless=True, mute=True, game_dir=d).hotreload is None
    _edit_json(os.path.join(d, "game.json"),
               lambda m: m.setdefault("settings", {}).update(dev=True))
    g = Game(headless=True, mute=True, game_dir=d)
    assert g.dev and g.hotreload is not None
    pygame.quit()


@needs_data
def test_scripts_reload_keeps_the_player(game):
    ow, st = game.top, game.state
    where = (st.map_id, st.tile, st.z, st.facing)
    st.flags.add("met_elder")
    path = os.path.join(game.game_dir, "scripts.json")
    _edit_json(path, lambda s: s.__setitem__("mom", [{"say": "Edited!"}]))
    game.hotreload.request({"scripts"})
    game.tick()
    assert ow.scripts["mom"] == [{"say": "Edited!"}]
    assert (st.map_id, st.tile, st.z, st.facing) == where
    assert "met_elder" in st.flags
    assert any("scripts reloaded" in m for m in game.hotreload.log)


@needs_data
def test_map_reload_rebuilds_in_place(game):
    ow, st = game.top, game.state
    where = (st.map_id, st.tile, st.z)
    party = list(st.party)
    path = os.path.join(game.game_dir, "maps", f"{st.map_id}.tmx")
    old_npcs = len(ow.npcs)
    text = open(path).read()
    # drop the map's first NPC object
    text, n = re.subn(r'<object id="\d+" name="npc".*?</object>', "", text,
                      count=1, flags=re.S)
    assert n == 1
    open(path, "w").write(text)
    old_map = ow.map
    game.hotreload.request({"map"})
    game.tick()
    assert ow.map is not old_map
    assert len(ow.npcs) == old_npcs - 1
    assert (st.map_id, st.tile, st.z) == where and st.party == party


@needs_data
def test_broken_map_keeps_the_old_one(game):
    ow = game.top
    path = os.path.join(game.game_dir, "maps", f"{game.state.map_id}.tmx")
    open(path, "w").write("<map")                 # half-saved
    old = ow.map
    game.hotreload.request({"map"})
    game.tick()
    assert ow.map is old
    assert any("map not reloaded" in m for m in game.hotreload.log)


@needs_data
def test_reload_waits_for_the_overworld_and_cancels_scripts(game):
    from pkmn.game.dialog import DialogScene
    ow = game.top
    ow.start_script([{"say": "One."}, {"say": "Two."}])
    for _ in range(3):
        game.tick()
    assert ow.script is not None or game.top is not ow
    if game.top is ow:                            # make sure something is on top
        game.push(DialogScene(game, ["Hi."]))
    game.hotreload.request({"scripts"})
    game.tick()
    assert game.hotreload.pending == {"scripts"}   # waiting
    while game.top is not ow:
        game.pop()
    ow.script = object()                          # a script still "running"
    game.tick()
    assert not game.hotreload.pending
    assert ow.script is None
    assert any("cancelled the running script" in m for m in game.hotreload.log)


@needs_data
def test_console_reload_command(game):
    from pkmn.game.cheat import CheatConsoleScene
    con = CheatConsoleScene(game)
    game.push(con)
    con._execute("reload scripts songs")
    lines = [t for _, t in con._history]
    assert any("scripts reloaded" in t for t in lines)
    assert any("songs reloaded" in t for t in lines)
    con._execute("reload everything")
    assert con._history[-1][0] == "err"


def test_audio_reload_songs(scaffold, tmp_path):
    from pkmn.game.audio import AudioManager
    d = str(tmp_path / "g")
    shutil.copytree(scaffold, d)
    a = AudioManager(d, mute=True)
    n = len(a.songbook)
    assert n > 0
    _edit_json(os.path.join(d, "audio", "songs.json"),
               lambda s: s["songs"].update({"extra": next(iter(s["songs"].values()))}))
    assert a.reload_songs() == n + 1 and "extra" in a.songbook
