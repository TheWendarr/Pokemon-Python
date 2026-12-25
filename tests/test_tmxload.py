"""Maps share tile images and keep only the tiles they use
(pkmn/game/tmxload.py)."""
import glob
import os
import shutil

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pytest

pygame = pytest.importorskip("pygame")
pytest.importorskip("pytmx")

import pytmx                                           # noqa: E402
from pytmx.util_pygame import load_pygame              # noqa: E402

from pkmn.game import tmxload                          # noqa: E402
from pkmn.game.tmxload import load_map                 # noqa: E402


def _some_maps(game, n=3):
    maps = sorted(glob.glob(f"{game}/maps/**/*.tmx", recursive=True))
    return maps[::max(1, len(maps) // n)][:n]


MAPS = [m for game in sorted(glob.glob("examples/*")) for m in _some_maps(game)]
SEAMLESS = "examples/seamless/maps"


@pytest.fixture(autouse=True)
def screen():
    pygame.init()
    pygame.display.set_mode((16, 16))


def _pixels(img):
    return img and (img.get_size(), pygame.image.tobytes(img, "RGBA"))


def _tile(tmx, gid):
    """A tile as the game sees it, whatever number pytmx gave it."""
    props = dict(tmx.tile_properties.get(gid) or {})
    frames = [(_pixels(tmx.images[f.gid]), f.duration)
              for f in props.pop("frames", ())]
    return _pixels(tmx.images[gid]), props, frames


@pytest.mark.parametrize("path", MAPS)
def test_a_map_looks_and_behaves_as_pytmx_loads_it(path):
    want, got = load_pygame(path), load_map(path)
    assert got.properties == want.properties
    same = {}
    for a, b in zip(want.layers, got.layers, strict=True):
        if isinstance(a, pytmx.TiledTileLayer):
            for row_a, row_b in zip(a.data, b.data, strict=True):
                same.update(zip(row_a, row_b, strict=True))
    same.pop(0, None)
    for a, b in same.items():
        assert _tile(want, a) == _tile(got, b)


def test_maps_share_their_tile_images():
    a, b = (load_map(f"{SEAMLESS}/{m}.tmx") for m in ("meadow", "glade"))
    shared = {id(i) for i in a.images if i} & {id(i) for i in b.images if i}
    assert len(shared) > 1


def test_a_map_forgets_the_tiles_it_does_not_use():
    path = f"{SEAMLESS}/meadow.tmx"
    everything, tmx = load_pygame(path), load_map(path)
    used = {g for lyr in tmx.layers if isinstance(lyr, pytmx.TiledTileLayer)
            for row in lyr.data for g in row if g}
    assert len(tmx.tiledgidmap) < len(everything.tiledgidmap)
    assert used <= set(tmx.tiledgidmap)
    border = int(tmx.properties["border"])
    assert _tile(tmx, tmx.gidmap[border][0][0]) \
        == _tile(everything, everything.gidmap[border][0][0])


def test_a_sheet_that_changes_is_read_again(tmp_path):
    shutil.copytree("examples/seamless", tmp_path / "game")
    path = str(tmp_path / "game" / "maps" / "meadow.tmx")
    before = load_map(path)
    ts = next(t for t in before.tilesets if t.source)
    sheet = os.path.join(os.path.dirname(path), ts.source)
    img = pygame.image.load(sheet)
    img.fill((255, 0, 0))
    pygame.image.save(img, sheet)
    os.utime(sheet, ns=(1, 1))
    gid = next(g for row in before.get_layer_by_name("ground").data
               for g in row if g)
    assert load_map(path).images[gid].get_at((3, 3))[:3] == (255, 0, 0)


def test_a_tileset_file_is_read_once_until_it_changes(tmp_path, monkeypatch):
    shutil.copytree("examples/seamless", tmp_path / "game")
    maps = tmp_path / "game" / "maps"
    read = []
    parse = tmxload.ElementTree.parse
    monkeypatch.setattr(tmxload.ElementTree, "parse",
                        lambda path: read.append(str(path)) or parse(path))
    load_map(str(maps / "meadow.tmx"))
    first = [p for p in read if p.endswith(".tsx")]
    assert first
    load_map(str(maps / "glade.tmx"))
    load_map(str(maps / "meadow.tmx"))
    assert [p for p in read if p.endswith(".tsx")] == first

    tsx = first[0]
    text = open(tsx, encoding="utf-8").read()
    assert 'name="blocked"' in text
    with open(tsx, "w", encoding="utf-8") as f:
        f.write(text.replace('name="blocked"', 'name="grass"'))
    os.utime(tsx, ns=(1, 1))
    tmx = load_map(str(maps / "meadow.tmx"))
    assert not any("blocked" in p for p in tmx.tile_properties.values())
    assert any("grass" in p for p in tmx.tile_properties.values())


# a tileset of its own with an animation whose second frame no layer uses, a
# tileset of single pictures, a tile object and an image layer
MIXED = """<map version="1.10" orientation="orthogonal" renderorder="right-down"
 width="2" height="2" tilewidth="16" tileheight="16" infinite="0">
 <properties><property name="border" value="4"/></properties>
 <tileset firstgid="1" name="own" tilewidth="16" tileheight="16" tilecount="8"
  columns="4"><image source="sheet.png" width="64" height="32"/>
  <tile id="0"><animation><frame tileid="0" duration="100"/>
   <frame tileid="5" duration="200"/></animation></tile>
  <tile id="2"><properties><property name="grass" type="bool" value="true"/>
   </properties></tile>
  <tile id="7"><properties><property name="blokced" type="bool" value="true"/>
   </properties></tile>
 </tileset>
 <tileset firstgid="9" source="sub/pictures.tsx"/>
 <layer id="1" name="ground" width="2" height="2"><data encoding="csv">
1,2147483649,2,10</data></layer>
 <imagelayer id="2" name="sky"><image source="sheet.png" width="64"
  height="32"/></imagelayer>
 <objectgroup id="3" name="objects"><object id="1" name="bush" gid="3" x="16"
  y="32" width="16" height="16"/></objectgroup>
</map>"""
PICTURES = """<tileset name="pictures" tilewidth="16" tileheight="16"
 tilecount="2" columns="0">
 <tile id="0"><image source="a.png" width="16" height="16"/></tile>
 <tile id="1"><image source="b.png" width="16" height="16"/></tile>
</tileset>"""


@pytest.fixture
def mixed(tmp_path):
    (tmp_path / "sub").mkdir()
    sheet = pygame.Surface((64, 32))
    for i in range(8):
        sheet.fill((30 * i, 5, 9), (i % 4 * 16, i // 4 * 16, 16, 16))
        sheet.set_at((i % 4 * 16, i // 4 * 16), (255, 255, 255))
    pygame.image.save(sheet, str(tmp_path / "sheet.png"))
    for name, colour in (("a", (1, 2, 3)), ("b", (4, 5, 6))):
        picture = pygame.Surface((16, 16))
        picture.fill(colour)
        pygame.image.save(picture, str(tmp_path / "sub" / f"{name}.png"))
    (tmp_path / "sub" / "pictures.tsx").write_text(PICTURES)
    (tmp_path / "mixed.tmx").write_text(MIXED)
    return str(tmp_path / "mixed.tmx")


def test_every_kind_of_tileset_and_layer_loads_as_pytmx_loads_it(mixed):
    test_a_map_looks_and_behaves_as_pytmx_loads_it(mixed)
    want, got = load_pygame(mixed), load_map(mixed)
    row = got.get_layer_by_name("ground").data
    assert len(_tile(got, row[0][0])[2]) == 2
    assert _tile(got, row[1][1])[0][1][:3] == bytes((4, 5, 6))
    a, b = (t.get_object_by_name("bush") for t in (want, got))
    assert (a.x, a.y, a.properties["grass"]) == (b.x, b.y, b.properties["grass"])
    assert _pixels(a.image) == _pixels(b.image)
    # not compared with pytmx, which shows a tile's picture here
    sheet = pygame.image.load(os.path.join(os.path.dirname(mixed), "sheet.png"))
    assert _pixels(got.get_layer_by_name("sky").image) == _pixels(sheet)


def test_flags_of_unused_tiles_are_still_known(mixed):
    tmx = load_map(mixed, images=False)
    assert not any("blokced" in p for p in tmx.tile_properties.values())
    assert tmx.tile_flags["blokced"] == 1


def test_a_missing_tileset_is_reported_as_pytmx_does(mixed):
    os.remove(os.path.join(os.path.dirname(mixed), "sub", "pictures.tsx"))
    with pytest.raises(Exception, match="Cannot find tileset file"):
        load_map(mixed)
