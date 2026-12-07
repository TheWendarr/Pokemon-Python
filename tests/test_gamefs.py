"""Packed games (pkmn/game/gamefs.py, pkmn-pack): every example boots
from its folder and from a .pkmn.zip; packing is deterministic and safe."""
import glob
import json
import os
import zipfile

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from pkmn.cli import pack as pack_cli  # noqa: E402
from pkmn.game import gamefs  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_GITIGNORED = {"kanto_frlg"}
EXAMPLES = sorted(os.path.dirname(p) for p in glob.glob(os.path.join(ROOT, "examples/*/game.json"))
                  if os.path.basename(os.path.dirname(p)) not in _GITIGNORED)
needs_data = pytest.mark.skipif(
    not os.path.exists(os.path.join(ROOT, "game", "data", "species")),
    reason="needs the generated full dataset")


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    monkeypatch.setenv("PKMN_CACHE", str(tmp_path / "cache"))
    return tmp_path / "cache"


@pytest.mark.parametrize("game_dir", EXAMPLES, ids=[os.path.basename(p) for p in EXAMPLES])
def test_example_boots_from_a_packed_zip(game_dir, tmp_path):
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game
    z = str(tmp_path / (os.path.basename(game_dir) + ".pkmn.zip"))
    gamefs.pack(game_dir, z)
    g = Game(headless=True, mute=True, game_dir=z)
    assert g.fs.packed and g.fs.source == z
    assert g.game_id == (g.manifest.get("game_id") or os.path.basename(game_dir))
    g.push(OverworldScene(g))
    for _ in range(10):
        g.tick()
    assert g.scenes[0].map is not None           # (eventlab opens a dialog)


def test_pack_is_deterministic_and_skips_sources(tmp_path):
    src = tmp_path / "harbour"
    (src / "maps").mkdir(parents=True)
    (src / "src").mkdir()
    (src / "saves" / "harbour").mkdir(parents=True)
    (src / "game.json").write_text('{"game_id": "harbour", "version": "1.2"}')
    (src / "maps" / "town.tmx").write_text("<map/>")
    (src / "src" / "build.py").write_text("print()")
    (src / "saves" / "harbour" / "slot1.json").write_text("{}")
    (src / "save-harbour.json").write_text("{}")
    (src / "controls.json").write_text("{}")
    (src / ".DS_Store").write_text("")
    assert gamefs.pack_files(str(src)) == ["game.json", "maps/town.tmx"]
    a, b = str(tmp_path / "a.pkmn.zip"), str(tmp_path / "b.pkmn.zip")
    gamefs.pack(str(src), a)
    gamefs.pack(str(src), b)
    assert open(a, "rb").read() == open(b, "rb").read()
    assert gamefs.pack_name(str(src), {"game_id": "harbour", "version": "1.2"}) \
        == "harbour-1.2.pkmn.zip"
    assert gamefs.pack_name(str(src), {}) == "harbour.pkmn.zip"


def test_extracts_once_and_again_when_the_zip_changes(tmp_path, cache):
    src = tmp_path / "g"
    src.mkdir()
    (src / "game.json").write_text('{"name": "One"}')
    z = str(tmp_path / "g.pkmn.zip")
    gamefs.pack(str(src), z)
    fs1 = gamefs.open_game(z)
    assert fs1.packed and fs1.name == "g"
    assert fs1.read_json("game.json") == {"name": "One"}
    assert gamefs.open_game(z).root == fs1.root          # cached
    (src / "game.json").write_text('{"name": "Two"}')
    gamefs.pack(str(src), z)
    fs2 = gamefs.open_game(z)
    assert fs2.root != fs1.root and fs2.read_json("game.json") == {"name": "Two"}
    assert len(os.listdir(cache / "games")) == 2           # no temp folders left


def test_zip_with_a_top_folder_and_unsafe_paths(tmp_path):
    z = str(tmp_path / "nested.zip")
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("mygame/game.json", '{"name": "N"}')
        zf.writestr("mygame/maps/a.tmx", "<map/>")
    fs = gamefs.open_game(z)
    assert fs.exists("maps/a.tmx") and fs.read_json("game.json")["name"] == "N"
    bad = str(tmp_path / "bad.zip")
    with zipfile.ZipFile(bad, "w") as zf:
        zf.writestr("game.json", "{}")
        zf.writestr("../escape.txt", "x")
    with pytest.raises(ValueError, match="unsafe"):
        gamefs.open_game(bad)
    assert not (tmp_path / "escape.txt").exists()
    empty = str(tmp_path / "empty.zip")
    with zipfile.ZipFile(empty, "w") as zf:
        zf.writestr("readme.txt", "x")
    with pytest.raises(ValueError, match="no game.json"):
        gamefs.open_game(empty)


def test_folder_fs():
    fs = gamefs.open_game(os.path.join(ROOT, "examples", "isleton"))
    assert not fs.packed and fs.name == "isleton"
    assert "maps" in fs.listdir() and fs.exists("game.json")
    assert fs.read_json("missing.json") == {}
    assert fs.read_bytes("game.json").startswith(b"{")


@needs_data
def test_pkmn_pack_lints_then_packs(tmp_path, capsys):
    out = tmp_path / "dist"
    out.mkdir()
    assert pack_cli.main([os.path.join(ROOT, "examples", "isleton"), "-o", str(out)]) == 0
    assert (out / "isleton.pkmn.zip").exists()
    broken = tmp_path / "broken"
    import shutil
    shutil.copytree(os.path.join(ROOT, "examples", "isleton"), broken)
    m = json.loads((broken / "game.json").read_text())
    m["start"]["map"] = "nowhere"
    (broken / "game.json").write_text(json.dumps(m))
    assert pack_cli.main([str(broken), "-o", str(out)]) == 1
    assert "not packed" in capsys.readouterr().out
    assert pack_cli.main([str(broken), "-o", str(out), "--no-lint"]) == 0
