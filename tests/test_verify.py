"""The verification commands: pkmn-check, pkmn-playtest, pkmn-preview
and the newer pkmn-lint rules."""
import json
import os
import shutil

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from pkmn.cli import check, preview  # noqa: E402
from pkmn.cli.lint import Lint  # noqa: E402
from pkmn.data.repository import GameData  # noqa: E402
from pkmn.kit import newgame, playtest  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VELMIRE = os.path.join(ROOT, "examples", "velmire")
needs_data = pytest.mark.skipif(
    not os.path.exists(os.path.join(ROOT, "game", "data", "species")),
    reason="needs the generated full dataset")


@pytest.fixture(scope="module")
def game(tmp_path_factory):
    path = str(tmp_path_factory.mktemp("verify") / "g")
    assert newgame.main([path]) == 0
    return path


@pytest.fixture
def copy(game, tmp_path):
    """A throwaway copy of the scaffolded game to break."""
    dst = str(tmp_path / "g")
    shutil.copytree(game, dst)
    return dst


def _edit_json(path, fn):
    with open(path) as f:
        d = json.load(f)
    fn(d)
    with open(path, "w") as f:
        json.dump(d, f)


# ── pkmn-check ───────────────────────────────────────────────────────

def test_check_velmire_stages_match_the_story():
    rep = check.Checker(VELMIRE).run(check.load_gates(VELMIRE), log=lambda *a: None)
    assert rep.ok, rep.failures
    assert [s["maps"] for s in rep.stages] == [14, 21, 29, 31, 33]


def test_check_scaffold_and_failures(game):
    c = check.Checker(game)
    assert c.run(check.load_gates(game), log=lambda *a: None).ok
    rep = c.run({"stages": [{"name": "x", "flags": [], "reach": ["nowhere"],
                             "not_reach": ["town"]}]}, log=lambda *a: None)
    assert not rep.ok
    assert any("unknown map 'nowhere'" in f for f in rep.failures)
    assert rep.stages[0]["early"] == ["town"]
    assert check.main([game, "--json"]) == 0


def test_check_without_gates_finds_unreachable_objects(copy):
    os.remove(os.path.join(copy, "gates.json"))
    c = check.Checker(copy)
    c.W.get("town").npcs[0].tile = (0, 0)      # into the woods
    rep = c.run(None, log=lambda *a: None)
    assert any("unreachable" in f for f in rep.unreachable)


# ── pkmn-playtest ────────────────────────────────────────────────────

def test_playtest_walks_the_scaffold_route(game):
    bot = playtest.Bot(game, out=lambda *a: None)
    playtest.run_route(bot, json.load(open(os.path.join(game, "route.json"))))
    assert "met_elder" in bot.st.flags
    assert bot.stats["battles"] == 1
    assert [c["name"] for c in bot.chapters] == ["supplies", "first wild battle"]


def test_playtest_stops_and_fails_clearly(game):
    bot = playtest.Bot(game, out=lambda *a: None)
    route = {"beats": [{"chapter": "one"}, {"talk": "Nobody"}]}
    playtest.run_route(bot, route, chapters=1)         # stops before Nobody
    bot = playtest.Bot(game, out=lambda *a: None)
    with pytest.raises(playtest.BeatFailed, match="beat 2"):
        playtest.run_route(bot, route)


# ── pkmn-preview ─────────────────────────────────────────────────────

def test_preview_maps_region_and_elevation(tmp_path):
    out = str(tmp_path)
    assert preview.main([VELMIRE, out, "mossgrave", "--elev", "--scale", "1"]) == 0
    import pygame
    img = pygame.image.load(os.path.join(out, "mossgrave.png"))
    assert img.get_width() % 16 == 0 and img.get_height() % 16 == 0
    pos = preview.region_layout(VELMIRE, ["ferrows_landing", "peatwater_causeway",
                                          "mossgrave"])
    # the causeway sits directly north of the landing, mossgrave north of it
    assert pos["peatwater_causeway"][1] < pos["ferrows_landing"][1]
    assert pos["mossgrave"][1] < pos["peatwater_causeway"][1]
    assert preview.main([VELMIRE, out, "--region", "--scale", "1"]) == 0
    assert os.path.exists(os.path.join(out, "region.png"))


# ── pkmn-lint: flags, songs, warps, files ────────────────────────────

def _lint(path, strict=False):
    lint = Lint(path, GameData(os.path.join(ROOT, "game", "data")), strict=strict)
    lint.run()
    return lint


@needs_data
def test_lint_follows_flags(copy):
    def edit(s):
        s["elder"][0]["then"].append({"if_flag": "never_set", "then": [], "else": []})
        s["mom"].append({"set_flag": "never_read"})
        s["mom"].append({"set_flag": "can_surfs"})
    _edit_json(os.path.join(copy, "scripts.json"), edit)
    lint = _lint(copy)
    errors, warns = "\n".join(lint.errors), "\n".join(lint.warnings)
    assert "'never_set' is read but nothing sets it" in errors
    assert "unknown capability flag 'can_surfs'" in errors
    assert "'never_read' is set but nothing reads it" in warns
    assert "met_elder" not in errors + warns


@needs_data
def test_lint_checks_songs_statuses_and_files(copy):
    def edit(s):
        s["mom"].append({"music": "no_such_song"})
        s["mom"].append({"give_pokemon": {"species": "eevee", "level": 5,
                                          "status": "sleepy"}})
    _edit_json(os.path.join(copy, "scripts.json"), edit)
    shutil.copy(os.path.join(copy, "npc.png"), os.path.join(copy, "npc-unused.png"))
    lint = _lint(copy, strict=True)
    errors, warns = "\n".join(lint.errors), "\n".join(lint.warnings)
    assert "unknown song 'no_such_song'" in errors
    assert "unknown status 'sleepy'" in errors
    assert "npc-unused.png: not used" in warns
    assert "npc-mom.png" not in warns


@needs_data
def test_lint_warns_about_one_way_warps(copy):
    tmx = os.path.join(copy, "maps", "home.tmx")
    text = open(tmx).read()
    import re
    text = re.sub(r'<object id="\d+" name="warp".*?</object>', "", text, flags=re.S)
    open(tmx, "w").write(text)
    lint = _lint(copy)
    assert any("has no warp back to town" in w for w in lint.warnings)
