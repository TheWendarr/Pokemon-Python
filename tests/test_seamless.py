"""Seamless overworld: per-edge connections + offsets and the recursive
World.resolve() primitive stitch separate maps into one continuous world
(the headline lift from the Gen 1 map-data video). Driven on the 'Vale'
demo region, whose maps have open grass seams."""
import os
import re
import shutil
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")
pytest.importorskip("pytmx")

from pkmn.game.config import DOWN, RIGHT          # noqa: E402
from pkmn.game.overworld import OverworldScene     # noqa: E402
from pkmn.game.scene import Game                   # noqa: E402

pytestmark = pytest.mark.skipif(
    not os.path.exists("game/data/species"),
    reason="needs the generated dataset")

GAME = "examples/seamless"


@pytest.fixture
def ow():
    g = Game(headless=True, seed=3, game_dir=GAME)
    o = OverworldScene(g)
    g.push(o)
    yield g, o
    import pygame
    pygame.quit()


def _hold(o, g, key, stop, limit=1000):
    inp = SimpleNamespace(held={key}, pressed=set())
    for _ in range(limit):
        o.handle(inp)
        o.update()
        if stop(g):
            return True
    return False


def test_maps_declare_connections(ow):
    g, o = ow
    assert o.map.is_seamless
    assert o.map.connections["south"] == ("glade", 0)


def test_resolve_stitches_neighbours_and_borders(ow):
    g, o = ow
    w = o.world
    meadow, glade, dell = w.get("meadow"), w.get("glade"), w.get("dell")
    # north/south align (same width, offset 0)
    assert w.resolve("meadow", 10, meadow.height) == (glade, 10, 0)
    assert w.resolve("glade", 7, -1) == (meadow, 7, meadow.height - 1)
    # east/west carry a vertical offset of +1 / -1 and are reciprocal
    assert w.resolve("glade", glade.width, 5) == (dell, 0, 4)
    assert w.resolve("dell", -1, 4) == (glade, glade.width - 1, 5)
    # an unconnected edge resolves to nothing -> treated as a wall
    assert w.resolve("meadow", -1, 5) is None
    assert w.blocked("meadow", -1, 5)
    # corners chain through two recursions without blowing up
    assert w.resolve("meadow", -1, -1) is None


def test_walking_off_an_edge_crosses_into_the_neighbour(ow):
    g, o = ow
    assert g.state.map_id == "meadow"
    assert _hold(o, g, DOWN, lambda g: g.state.map_id == "glade")
    assert g.state.tile[1] <= 1               # landed at glade's top edge
    assert o.map.id == "glade"                # current map switched


def test_offset_seam_crossing_is_seamless(ow):
    g, o = ow
    # cross into glade and stay in its top rows (above the encounter band)
    # so the walk is deterministic, then cross the offset east seam to dell
    assert _hold(o, g, DOWN, lambda g: g.state.map_id == "glade")
    assert _hold(o, g, DOWN, lambda g: g.state.tile[1] >= 3)
    assert _hold(o, g, RIGHT, lambda g: g.state.map_id == "dell")
    assert o.map.id == "dell"


def test_discrete_region_is_not_seamless():
    # a warp-linked region keeps the clamped single-map path
    g = Game(headless=True, seed=1, game_dir="examples/triad")
    o = OverworldScene(g)
    g.push(o)
    assert not o.map.is_seamless
    import pygame
    pygame.quit()


# ── what changes as you cross, and who is next door ──────────────────
def _neighbour_npc(o, tile, cls="npc", **kw):
    """Stand someone on glade while the player is on meadow."""
    from pkmn.game.tilemap import NpcSpawn, TrainerSpawn
    glade = o.world.get("glade")
    if cls == "npc":
        glade.npcs.append(NpcSpawn(tile, "Post", "up", ["Hello over there."],
                                   False, **kw))
    else:
        glade.trainers.append(TrainerSpawn(tile, "Scout", "up", 4, "patrat:3",
                                           10, "beat_scout", ["!"], ["."], **kw))
    o.people.pop("glade", None)
    return glade


def _stand_at_south_edge(o, g, x=10):
    meadow = o.world.get("meadow")
    g.state.tile = (x, meadow.height - 1)
    g.state.facing = DOWN
    return g.state.tile


def test_crossing_takes_on_the_new_maps_music_background_and_name(ow):
    g, o = ow
    played = []
    g.audio.play_music = lambda name, loop=True: played.append(name)
    o.world.get("glade").props.update(music="cave", battle_bg="forest",
                                      place="Glade")
    _stand_at_south_edge(o, g)
    assert _hold(o, g, DOWN, lambda g: g.state.map_id == "glade")
    assert played == ["cave"] and o.field_music == "cave"
    assert g.battle_bg == "forest"
    assert "glade" in g.state.visited_maps
    assert o.place_sign["text"] == "Glade"
    for _ in range(200):
        o.update()
    assert o.place_sign is None


def test_a_script_song_survives_an_edge_between_maps_that_share_a_track(ow):
    g, o = ow
    played = []
    g.audio.play_music = lambda name, loop=True: played.append(name)
    o.field_music = "festival"
    _stand_at_south_edge(o, g)
    assert _hold(o, g, DOWN, lambda g: g.state.map_id == "glade")
    assert played == [] and o.field_music == "festival"


def test_people_next_door_block_talk_and_are_drawn(ow):
    import pygame
    g, o = ow
    _neighbour_npc(o, (10, 0))
    _stand_at_south_edge(o, g)
    assert not _hold(o, g, DOWN, lambda g: g.state.map_id == "glade", 60)
    surf = pygame.Surface((1024, 768))
    o.draw(surf)
    names = [n.name for n, _, _ in o._people_in_view(
        10 * 64 - 480, g.state.tile[1] * 64 - 352)]
    assert "Post" in names
    top = g.top
    o._interact()
    assert g.top is not top                     # a dialog opened
    assert o.find_npc("Post").facing == "up"


def test_someone_who_moved_stays_put_when_you_cross(ow):
    g, o = ow
    _neighbour_npc(o, (3, 0))
    o._occupied(3, o.map.height)                 # they come into view
    post = o.find_npc("Post")
    post.tile = (4, 0)
    _stand_at_south_edge(o, g)
    assert _hold(o, g, DOWN, lambda g: g.state.map_id == "glade")
    assert o.find_npc("Post") is post and post.tile == (4, 0)


def test_a_trainer_sees_across_an_edge(ow):
    g, o = ow
    _neighbour_npc(o, (10, 1), "trainer")
    x, y = _stand_at_south_edge(o, g)
    o._occupied(10, y + 2)
    assert o._check_trainer_los()
    for _ in range(200):
        o.update()
        if g.top is not o:
            break
    scout = o.find_npc("Scout")
    assert o._spot(scout) == ("glade", 10, 0)    # walked up to the edge


def test_heights_line_up_across_an_edge_only_when_both_maps_say_so(ow):
    from pkmn.game.elevation import Cell
    from pkmn.game.nav import Pos
    g, o = ow
    meadow, glade = o.world.get("meadow"), o.world.get("glade")
    meadow.elevation = lambda x, y: Cell("plain", level=2)
    glade.elevation = lambda x, y: Cell("plain", level=0)
    a = Pos("meadow", 10, meadow.height - 1)
    assert o.nav.level_ok(a, "down", a.moved("down"))      # not comparable
    meadow.props["elev_base"], glade.props["elev_base"] = 0, 0
    assert not o.nav.level_ok(a, "down", a.moved("down"))  # a cliff
    assert not o.nav.same_level(a, a.moved("down"))
    glade.props["elev_base"] = 2
    assert o.nav.level_ok(a, "down", a.moved("down"))


def test_regions_agree_with_resolve(ow):
    g, o = ow
    for mid in ("meadow", "glade", "dell"):
        rect = (-9, -7, o.world.get(mid).width + 8, o.world.get(mid).height + 6)
        regions = o.world.regions(mid, rect)
        for y in range(rect[1], rect[3] + 1):
            for x in range(rect[0], rect[2] + 1):
                r = o.world.resolve(mid, x, y)
                if r:
                    assert any(tm is r[0] and (x - ox, y - oy) == r[1:]
                               for tm, ox, oy in regions), (mid, x, y)


def _pixels(img):
    size = img.get_width()
    return [img.get_at((x, y)) for x in range(0, size, 3)
            for y in range(0, size, 3)]


def test_the_border_is_the_tile_the_map_file_names(ow, tmp_path):
    """pytmx numbers tiles anew, so the number in the file is not its own."""
    import pygame

    from pkmn.game.tilemap import World
    folder = tmp_path / "game"
    shutil.copytree(GAME, folder)
    path = folder / "maps" / "meadow.tmx"
    text = path.read_text()

    def border(number):
        path.write_text(re.sub(
            r'(name="border"[^/]*value=")\d+', rf"\g<1>{number}", text))
        m = World(str(folder)).get("meadow")
        assert int(m.border) == number
        return m, m.border_image()

    m, _ = border(1)
    ts = next(t for t in m.tmx.tilesets if t.firstgid == 1)
    sheet = pygame.image.load(os.path.join(folder, "maps", ts.source))
    for number in range(1, ts.tilecount + 1):
        m, got = border(number)
        row, col = divmod(number - 1, ts.columns)
        tile = pygame.Surface((ts.tilewidth, ts.tileheight), pygame.SRCALPHA)
        tile.blit(sheet, (0, 0), (
            ts.margin + col * (ts.tilewidth + ts.spacing),
            ts.margin + row * (ts.tileheight + ts.spacing),
            ts.tilewidth, ts.tileheight))
        want = pygame.transform.scale(tile, got.get_size())
        assert _pixels(got) == _pixels(want)
        m.tmx.gidmap[number], m._border = [], None     # used nowhere else
        assert _pixels(m.border_image()) == _pixels(want)
    assert border(9999)[1] is None


def test_the_border_moves_with_its_tile(ow):
    m = ow[1].map
    m.border_image()
    gid, _ = m._border
    other = next(g for g, im in enumerate(m.tmx.images) if im and g != gid)
    m.anim[gid] = [(other, 100)]
    assert m.border_image() is m._scaled(m.tmx.images[other])
