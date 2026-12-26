"""The authoring kit (pkmn/kit) and pkmn-new-game.

- a scaffolded game builds, lints clean, boots, and can be walked from
  the start to its NPC and its tall grass by the engine's own movement
  rules;
- building is deterministic;
- the region builder's own rules (markers, doors, terraces);
- Velmire, built through the kit, still matches its committed files.
"""
import hashlib
import os
import subprocess
import sys
from collections import deque

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

from pkmn.cli.lint import Lint  # noqa: E402
from pkmn.data.repository import GameData  # noqa: E402
from pkmn.game.nav import Nav, Pos  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.tilemap import World  # noqa: E402
from pkmn.kit import looks, music, newgame, story  # noqa: E402
from pkmn.kit.region import Map, Region, door, npc, sign  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
needs_data = pytest.mark.skipif(
    not os.path.exists(os.path.join(ROOT, "game", "data", "species")),
    reason="needs the generated full dataset")


def _digest(folder):
    """{relative path: sha1} of every generated file (not src/ or docs).
    PNGs are hashed by size and pixels: zlib builds compress the same
    picture to different bytes."""
    out = {}
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in ("src", "__pycache__")]
        for f in files:
            if f.endswith((".md",)) or f in ("gates.json", "route.json"):
                continue
            p = os.path.join(root, f)
            if f.endswith(".png"):
                img = pygame.image.load(p)
                data = repr(img.get_size()).encode() + pygame.image.tobytes(img, "RGBA")
            else:
                with open(p, "rb") as fh:
                    data = fh.read()
            out[os.path.relpath(p, folder)] = hashlib.sha1(data).hexdigest()
    return out


@pytest.fixture(scope="module")
def scaffolded(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("kit") / "harbour")
    assert newgame.main([path, "--name", 'Harbour "Lights"']) == 0
    return path


# ── pkmn-new-game ────────────────────────────────────────────────────

def test_scaffold_writes_the_template(scaffolded):
    for f in ("README.md", "STORY.md", "ART.md", "gates.json", "route.json",
              "src/build.py", "src/layouts.py", "src/story.py",
              "src/score.py", "src/palette.py",
              "game.json", "tiles.png", "tiles.tsx", "maps/town.tmx",
              "maps/home.tmx", "player.png", "npc.png", "scripts.json",
              "encounters.json", "audio/songs.json"):
        assert os.path.exists(os.path.join(scaffolded, f)), f
    import json
    with open(os.path.join(scaffolded, "game.json")) as f:
        m = json.load(f)
    assert m["game_id"] == "harbour"
    assert m["name"] == 'Harbour "Lights"'          # quotes survive
    assert "eevee" in m["dex"] and "pidgey" in m["dex"]


def test_scaffold_refuses_to_overwrite(scaffolded):
    with pytest.raises(FileExistsError):
        newgame.scaffold(scaffolded, "X", "x")
    with pytest.raises(ValueError):
        newgame.scaffold(scaffolded + "-2", "X", "Bad Id!")


@needs_data
def test_scaffolded_game_lints_clean(scaffolded):
    lint = Lint(scaffolded, GameData(os.path.join(ROOT, "game", "data")))
    assert lint.run() == 0
    assert lint.warnings == []


def test_scaffolded_game_boots(scaffolded):
    g = Game(headless=True, game_dir=scaffolded)
    g.push(OverworldScene(g))
    for _ in range(10):
        g.tick()
    assert g.state.map_id == "home"


def test_scaffolded_game_can_be_walked(scaffolded):
    """From the start, through the door, to the elder and the grass."""
    pygame.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((1, 1))
    w = World(scaffolded)
    nav = Nav(w, set())
    sx, sy = w.get("home").spawn
    seen, q = set(), deque([("home", sx, sy)])
    while q:
        node = q.popleft()
        if node in seen:
            continue
        seen.add(node)
        mid, x, y = node
        warp = w.get(mid).warps.get((x, y))
        if warp and node != ("home", sx, sy):
            q.append((warp.to_map, *warp.to_tile))
        for _d, _s, dest in nav.neighbours(Pos(mid, x, y)):
            q.append((dest.map_id, dest.x, dest.y))
    town = w.get("town")
    assert any(m == "town" for m, _, _ in seen)
    elder = next(o for o in town.npcs if o.script == "elder")
    ex, ey = elder.tile
    assert {("town", ex + dx, ey + dy) for dx, dy in
            ((0, 1), (0, -1), (1, 0), (-1, 0))} & seen, "elder unreachable"
    assert any(m == "town" and town.is_grass(x, y) for m, x, y in seen), \
        "tall grass unreachable"


def test_scaffold_build_is_deterministic(scaffolded):
    before = _digest(scaffolded)
    rc = subprocess.call([sys.executable, os.path.join(scaffolded, "src", "build.py")],
                         stdout=subprocess.DEVNULL)
    assert rc == 0
    assert _digest(scaffolded) == before


# ── region builder ───────────────────────────────────────────────────

def test_region_doors_markers_and_terraces(tmp_path):
    pygame.init()
    R = Region(str(tmp_path), looks.basic())
    R.add(Map("town", [
        "TTTTTTTTTT",
        "T%%%%%...T",
        "T%%%%%...T",
        "T%%h%%.s.T",
        "T..//....T",
        "T..:.....T",
        "T..:..e..T",
        "TTTTTTTTTT",
    ], path="dirt", heights=[
        "1111111111",
        "1111111111",
        "1111111111",
        "1111111111",
        "1111111111",
        "0000000000",
        "0000000000",
        "0000000000",
    ], markers={"h": door("house", "room"), "s": sign("HELLO"),
                "e": npc("Elder", "npc", dialog="Hi.")}))
    R.add(Map("room", ["#####", "#...#", "#.m.#"], room=True, ground="wood",
              markers={"m": {"tile": "mat", "to": ("town", "h")}}))
    R.build()
    objs = {o[0]: o for o in R.objects_for(R.maps["town"])}
    assert objs["warp"][3]["to_map"] == "room"
    assert objs["sign"][3] == {"dialog": "HELLO"}
    # a warp into the room lands above its mat
    room_warp = R.objects_for(R.maps["room"])[0]
    assert room_warp[3]["to_x"] == 3 and room_warp[3]["to_y"] == 4
    assert R.positions()[("town", "e")] == [6, 6]
    with open(tmp_path / "maps" / "town.tmx") as f:
        tmx = f.read()
    assert 'name="elevation"' in tmx                    # terraces -> layer
    assert os.path.exists(tmp_path / "elevation.tsx")
    with open(tmp_path / "maps" / "room.tmx") as f:
        assert 'name="elevation"' not in f.read()


def test_region_rejects_bad_layouts():
    R = Region("unused", looks.basic())
    with pytest.raises(ValueError, match="not 4 wide"):
        Map("a", ["....", "..."])
    with pytest.raises(ValueError, match="markers without specs"):
        Map("b", ["..q."])
    m = R.add(Map("c", ["..&&"], room=True))           # & is not a room tile
    with pytest.raises(ValueError, match="unknown char"):
        m.cell(2, 0)


def test_region_writes_the_battle_backdrop_of_each_ground(tmp_path):
    look = looks.basic(battle_bgs={"sand": "beach"})
    R = Region(str(tmp_path), look)
    (tmp_path / "maps").mkdir()
    R.add(Map("shore", [".s.", "TsT", ".s."], ground="sand", path="grass",
              markers={"s": {"spawn": {}, "tile": "@path"}}))
    R.build()
    from pkmn.game.tilemap import TileMap
    m = TileMap("shore", str(tmp_path))
    assert m.battle_bg(0, 0) == "beach"
    ids = {k: i for k, i in R.ts.index.items()}
    tsx = (tmp_path / "tiles.tsx").read_text()
    for key, i in ids.items():                     # walls don't need one
        line = next((ln for ln in tsx.splitlines()
                     if f'<tile id="{i}">' in ln), "")
        blocked = 'name="blocked"' in line
        names_sand = "sand" in str(key)
        assert ('value="beach"' in line) == (names_sand and not blocked), key


# ── music and story ──────────────────────────────────────────────────

def test_music_build_writes_songs(tmp_path):
    def compose(M):
        mel = M.mml("o5 c4 e4 g4 >c4< | g2 e2 |", "C", 4)
        M.song("tune", 120, "C", [M.T("pulse50", mel)], melody=mel)
    out = tmp_path / "audio" / "songs.json"
    assert music.build(compose, str(out), ["--quiet"]) == 0
    import json
    songs = json.loads(out.read_text())["songs"]
    assert list(songs) == ["tune"]
    assert songs["tune"]["tracks"][0]["notes"].startswith("c5:1")
    music.reset()
    assert music.SONGS == {}


def test_story_helpers_build_vm_steps():
    s = story.if_flag("f", [story.say("A", "B")], [story.flag("f")])
    assert s == {"if_flag": "f", "then": [{"say": "A|B"}],
                 "else": [{"set_flag": "f"}]}
    assert story.item_once("got", "potion", 2, "Found it!")[0]["else"][1] == \
        {"give_item": {"item": "potion", "qty": 2}}
    assert story.species_in([{"x": {"species": "eevee"}}, [{"species": "pidgey"}]],
                            set()) == {"eevee", "pidgey"}
    story.POS[("town", "e")] = [3, 4]
    assert story.warp_to("town", "e", "up") == {
        "warp": {"map": "town", "x": 3, "y": 4, "facing": "up"}}


# ── Velmire through the kit ──────────────────────────────────────────

@pytest.mark.skipif(not os.path.exists(os.path.join(ROOT, "tools", "make_velmire_region.py")),
                    reason="needs the repository's tools/")
def test_velmire_rebuilds_byte_identical(tmp_path):
    """Velmire's generator now runs on pkmn.kit; its output must still
    be exactly the committed examples/velmire (PNGs pixel for pixel)."""
    out = tmp_path / "velmire"
    rc = subprocess.call([sys.executable, os.path.join(ROOT, "tools", "make_velmire_region.py"),
                          str(out)], cwd=ROOT, stdout=subprocess.DEVNULL)
    assert rc == 0
    committed = _digest(os.path.join(ROOT, "examples", "velmire"))
    committed = {k: v for k, v in committed.items() if not k.endswith(".DS_Store")}
    built = _digest(str(out))
    assert built == committed
