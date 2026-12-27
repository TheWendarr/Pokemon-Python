"""The ground beyond a map's open edges (pkmn/game/apron.py): drawn, and
nothing else."""
import os
import shutil

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame
import pytest

from pkmn.cli import preview
from pkmn.cli.lint import Lint
from pkmn.data.repository import GameData
from pkmn.game import apron, hotreload, tilemap
from pkmn.game.config import SCALE, TILE
from pkmn.game.overworld import OverworldScene
from pkmn.game.scene import Game
from pkmn.game.tilemap import World
from pkmn.kit import scenery as kit

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RED, BLUE, GOLD, PINK = (200, 10, 10), (10, 10, 200), (250, 220, 20), (250, 120, 200)
# where the maps of examples/seamless lie, and the colour round each here
PLACE = {"glade": (0, 0, 20, 16), "meadow": (0, -16, 20, 16), "dell": (20, 1, 16, 14)}
TILE_OF = {"glade": 1, "meadow": 2, "dell": 3}
COLOUR = {"glade": RED, "meadow": BLUE, "dell": GOLD}
M = 4


def write_apron(root, name, w, h, tile, layer="ground"):
    rows = ",\n".join(",".join([str(tile)] * w) for _ in range(h))
    (root / "land" / f"{name}-apron.tmx").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<map version="1.10" orientation="orthogonal" width="{w}" height="{h}" '
        'tilewidth="16" tileheight="16" infinite="0">'
        '<tileset firstgid="1" source="plain.tsx"/>'
        f'<layer id="1" name="{layer}" width="{w}" height="{h}">'
        f'<data encoding="csv">\n{rows}\n</data></layer></map>')


def region(tmp_path, *names, tiles=None, objects=""):
    """The `seamless` example, with an apron of one colour round `names`."""
    root = tmp_path / "game"
    shutil.copytree(f"{HERE}/examples/seamless", root)
    pygame.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((1, 1))
    (root / "land").mkdir()
    sheet = pygame.Surface((64, 16))
    for i, c in enumerate((RED, BLUE, GOLD, PINK)):
        sheet.fill(c, (i * 16, 0, 16, 16))
    pygame.image.save(sheet, str(root / "land" / "plain.png"))
    (root / "land" / "plain.tsx").write_text(
        '<tileset name="plain" tilewidth="16" tileheight="16" tilecount="4" columns="4">'
        '<image source="plain.png" width="64" height="16"/>'
        '<tile id="3"><animation><frame tileid="3" duration="100"/>'
        '<frame tileid="0" duration="100"/></animation></tile></tileset>')
    for n in names:
        _, _, w, h = PLACE[n]
        write_apron(root, n, w + 2 * M, h + 2 * M, (tiles or TILE_OF)[n])
        name_apron(root, n, f"../land/{n}-apron.tmx")
    if objects:
        path = root / "maps" / "dell.tmx"
        path.write_text(path.read_text().replace("</objectgroup>", objects + "</objectgroup>"))
    return root


def name_apron(root, n, value):
    path = root / "maps" / f"{n}.tmx"
    path.write_text(path.read_text().replace(
        "<properties>", f'<properties><property name="apron" value="{value}"/>', 1))


def cell(world, here, x, y):
    """The colour in the middle of a tile, seen from the map `here`; x, y
    from glade's corner."""
    surf = pygame.Surface((TILE, TILE))
    ox, oy, *_ = PLACE[here]
    world.draw(surf, here, (x - ox) * TILE, (y - oy) * TILE)
    return tuple(surf.get_at((TILE // 2, TILE // 2)))[:3]


def test_open_edges_show_the_apron_and_then_the_border(tmp_path):
    w = World(str(region(tmp_path, "glade")))
    border = tuple(w.get("glade").border_image().get_at((TILE // 2, TILE // 2)))[:3]
    assert cell(w, "glade", 5, 16) == cell(w, "glade", 5, 16 + M - 1) == RED
    assert cell(w, "glade", -M, 3) == RED
    assert cell(w, "glade", 5, 16 + M) == cell(w, "glade", -M - 1, 3) == border != RED
    assert cell(w, "glade", 5, 5) != RED and cell(w, "glade", 5, -1) != RED


def test_the_nearest_map_wins_and_nothing_changes_at_a_seam(tmp_path):
    w = World(str(region(tmp_path, *PLACE)))
    # north-east of glade: meadow is one tile away, dell three
    assert cell(w, "glade", 20, -2) == BLUE
    assert cell(w, "glade", 23, 0) == GOLD
    assert cell(w, "glade", 20, 0) == GOLD               # as near to two: by name
    view = pygame.Surface((16 * TILE, 12 * TILE))
    for x, y in ((6, -10), (-4, -20), (4, 4), (14, 6), (20, 4)):
        assert all(near(cx, cy) for cx in range(x, x + 17) for cy in range(y, y + 13))
        drawn = set()
        for n, (ox, oy, *_) in PLACE.items():
            w.draw(view, n, (x - ox) * TILE, (y - oy) * TILE)
            drawn.add(pygame.image.tobytes(view, "RGB"))
        assert len(drawn) == 1, (x, y)


def near(cx, cy):
    return any(ox - M <= cx < ox + w + M and oy - M <= cy < oy + h + M
               for ox, oy, w, h in PLACE.values())


@pytest.mark.parametrize("here", PLACE)
def test_every_cell_looks_the_same_from_every_map(tmp_path, here):
    w = World(str(region(tmp_path, *PLACE)))
    for y in range(-22, 22, 2):
        for x in range(-6, 42, 2):
            if near(x, y):
                assert cell(w, here, x, y) == cell(w, "glade", x, y), (x, y)


def test_a_map_no_edge_leads_to_from_here_is_shown_itself(tmp_path):
    """From dell, meadow lies past an open edge."""
    w = World(str(region(tmp_path, *PLACE)))
    assert w.resolve("dell", -15, -6) is None
    tm, x, y = w.beyond("dell", -15, -6)
    assert (tm.id, x, y) == ("meadow", 5, 11) and tm is w.get("meadow")


def test_the_rules_stay_the_same(tmp_path):
    plain, with_apron = World(str(region(tmp_path / "a"))), \
        World(str(region(tmp_path / "b", *PLACE)))
    for n, (_, _, w, h) in PLACE.items():
        for y in range(-6, h + 6):
            for x in range(-6, w + 6):
                a, b = plain.resolve(n, x, y), with_apron.resolve(n, x, y)
                assert (a and (a[0].id, *a[1:])) == (b and (b[0].id, *b[1:]))
                assert plain.blocked(n, x, y) == with_apron.blocked(n, x, y)
                assert plain.is_grass(n, x, y) == with_apron.is_grass(n, x, y)


def test_an_apron_may_move(tmp_path, monkeypatch):
    w = World(str(region(tmp_path, "glade", tiles={"glade": 4})))
    seen = []
    for now in (0, 100, 200):
        monkeypatch.setattr(pygame.time, "get_ticks", lambda now=now: now)
        seen.append(cell(w, "glade", 5, 17))
    assert seen == [PINK, RED, PINK]


def scene(root, here, tile, phase="off", saves=None):
    g = Game(headless=True, seed=3, game_dir=str(root), mute=True, daynight=phase,
             saves_dir=str(saves) if saves else None)
    sc = OverworldScene(g)
    sc.load_map(here, tile)
    sc.fade_in = 0
    return sc


def look(sc, here, x, y):
    """The colour on screen at a point in pixels from glade's corner."""
    surf = pygame.Surface((1024, 768))
    sc.draw(surf)
    cx, cy = sc._camera()
    ox, oy, *_ = PLACE[here]
    return tuple(surf.get_at(((x - ox * 16) * SCALE - cx, (y - oy * 16) * SCALE - cy)))[:3]


def test_scenery_past_the_edge_of_a_map_that_is_off_screen(tmp_path):
    """A post of dell's, six tiles north of it, seen from meadow while no
    tile of dell is in view."""
    root = region(tmp_path, *PLACE, objects=(
        f'<object id="80" name="scenery" x="{5 * 16}" y="{-3 * 16}"><properties>'
        '<property name="art" value="post"/></properties></object>'))
    pack = kit.Pack()
    post = pygame.Surface((16, 32), pygame.SRCALPHA)
    post.fill(PINK)
    pack.add("post", post)
    pack.write(str(root))
    sc = scene(root, "meadow", (18, 9))
    bottom = (sc._camera()[1] + 768) // TILE + PLACE["meadow"][1]
    assert bottom < PLACE["dell"][1]
    assert look(sc, "meadow", 25 * 16, -2 * 16 - 8) == PINK


def test_the_night_and_its_lamps_reach_the_apron(tmp_path):
    root = region(tmp_path, *PLACE, objects=(
        f'<object id="80" name="scenery" x="{14 * 16}" y="{16 * 16}"><properties>'
        '<property name="art" value="lamp"/></properties></object>'))
    pack = kit.Pack()
    pack.add("lamp", pygame.Surface((2, 2), pygame.SRCALPHA),
             lights=[(0, 0, 32, "#ffd890", 0.9)])
    pack.write(str(root))
    spots = (34 * 16 + 4, 17 * 16 + 4), (28 * 16, 16 * 16 + 8)
    day, night = (
        [look(sc, "dell", *p) for p in spots]
        for sc in (scene(root, "dell", (12, 11), t, tmp_path) for t in ("day", "night")))
    assert day == [GOLD, GOLD]
    assert GOLD[1] > night[0][1] > night[1][1]           # by the lamp, and not


def test_what_the_linter_says(tmp_path):
    def errors(root):
        lint = Lint(str(root), GameData(os.path.join(HERE, "game", "data")))
        lint.load_maps()
        lint.check_aprons()
        return lint.errors, lint.warnings

    assert errors(region(tmp_path / "ok", *PLACE)) == ([], [])
    root = region(tmp_path / "bad", "glade", "meadow", "dell")
    os.remove(root / "land" / "glade-apron.tmx")
    write_apron(root, "meadow", 20 + 8, 16 + 6, 1)
    write_apron(root, "dell", 16 + 8, 14 + 8, 1, layer="floor")
    name_apron(root, "rock", "../land/rock-apron.tmx")
    write_apron(root, "rock", 14 + 2, 12 + 2, 1)
    errs, warnings = errors(root)
    assert len(errs) == 3 and len(warnings) == 1 and "rock" in warnings[0]
    text = "\n".join(errs)
    assert "no file '../land/glade-apron.tmx'" in text
    assert "28x22 doesn't lie evenly round a map of 20x16" in text
    assert "no 'ground' layer" in text


def test_a_bad_apron_leaves_the_border(tmp_path):
    root = region(tmp_path, "glade")
    before = cell(World(str(root)), "glade", 5, 17)
    write_apron(root, "glade", 21, 16, 1)
    after = cell(World(str(root)), "glade", 5, 17)
    assert before == RED != after


@pytest.mark.parametrize("around", [(20, 16), (22, 16), (21, 17), (18, 14), (23, 19)])
def test_sizes_that_do_not_fit(around):
    with pytest.raises(ValueError):
        apron.margin((20, 16), around)


def test_previews_and_hot_reload(tmp_path):
    root = str(region(tmp_path, *PLACE))
    img = preview.render_region(root, list(PLACE), objects=False)
    x0, y0 = -M, -16 - M
    assert img.get_size() == ((36 + 2 * M) * 16, (32 + 2 * M) * 16)
    w = World(root)
    for y in range(y0, 16 + M):
        for x in range(x0, 36 + M):
            if near(x, y):
                assert tuple(img.get_at(((x - x0) * 16 + 8, (y - y0) * 16 + 8)))[:3] \
                    == cell(w, "glade", x, y), (x, y)
    alone = preview.render_apron(root, "dell", objects=False)
    assert alone.get_size() == ((16 + 2 * M) * 16, (14 + 2 * M) * 16)
    assert tuple(alone.get_at((4, 4)))[:3] == GOLD
    assert hotreload.part_of("land/dell-apron.tmx") == "map"


def test_tiles_at_screen_size_do_not_pile_up(tmp_path, monkeypatch):
    monkeypatch.setattr(tilemap, "MAX_SCALED", 3)
    tilemap._SCALED.clear()
    w = World(str(region(tmp_path, *PLACE)))
    for x in range(-M, 40, 3):
        cell(w, "glade", x, 16)
        cell(w, "glade", x, 3)
    assert len(tilemap._SCALED) == 3
