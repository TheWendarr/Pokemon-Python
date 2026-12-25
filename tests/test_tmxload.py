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
    assert tmx.gidmap[border] == everything.gidmap[border]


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
