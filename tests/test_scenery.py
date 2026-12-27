"""Scenery (pkmn/game/scenery.py): what stands on a map is sorted with the
people by where it touches the ground, on top of the tiles' own rules."""
import os
import shutil
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import numpy as np
import pygame
import pytest

from pkmn.cli import preview
from pkmn.cli.lint import Lint
from pkmn.data.repository import GameData
from pkmn.game import scenery
from pkmn.game.scene import Game
from pkmn.game.config import SCALE, TILE
from pkmn.game.overworld import OverworldScene
from pkmn.game.people import Npc
from pkmn.kit import scenery as kit

RED, BLUE, GOLD = (200, 10, 10), (10, 10, 200), (250, 220, 20)
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def block(w, h, colour):
    img = pygame.Surface((w, h), pygame.SRCALPHA)
    img.fill(colour)
    return img


def game_with(tmp_path, objects, *, art=None, maps=("glade",), layer=""):
    """The `seamless` example with scenery objects on its maps."""
    root = tmp_path / "game"
    shutil.copytree(f"{HERE}/examples/seamless", root)
    pygame.init()
    P = kit.Pack()
    P.add("house", block(48, 64, RED))
    P.add("rug", block(48, 48, BLUE), flat=True)
    lit = block(16, 48, RED)
    lit.fill(GOLD, (4, 4, 8, 8))
    P.add("lamp", block(16, 48, RED), lit=lit, lights=[(0, -40, 40, "#ffd890", 0.9)])
    P.add("flag", [block(16, 32, RED), block(16, 32, BLUE)], ms=100)
    for name, (img, more) in (art or {}).items():
        P.add(name, img, **more)
    P.write(str(root))
    for m in maps:
        path = root / "maps" / f"{m}.tmx"
        text = path.read_text()
        rows = "".join(
            f'<object id="{50 + i}" name="{kind}" x="{x}" y="{y}"><properties>'
            + "".join(f'<property name="{k}" '
                      + (f'type="int" value="{v}"' if type(v) is int else
                         f'type="bool" value="{str(v).lower()}"' if type(v) is bool else
                         f'value="{v}"') + "/>" for k, v in p.items())
            + "</properties></object>"
            for i, (kind, x, y, p) in enumerate(objects))
        text = text.replace("</objectgroup>", rows + "</objectgroup>")
        text = text.replace(' <objectgroup', layer + ' <objectgroup', 1)
        path.write_text(text)
    return str(root)


def scene(root, tile, *, game_map="glade", phase="off", tmp=None):
    g = Game(headless=True, seed=3, game_dir=root, mute=True, daynight=phase,
             saves_dir=str(tmp) if tmp else None)
    sc = OverworldScene(g)
    sc.load_map(game_map, tile)
    sc.fade_in = 0
    sc.npcs = []
    return g, sc


def shot(sc):
    surf = pygame.Surface((1024, 768))
    sc.draw(surf)
    return surf


def at(sc, surf, x, y):
    """The colour on screen at a point of the map, in art pixels."""
    cx, cy = sc._camera()
    return tuple(surf.get_at((x * SCALE - cx, y * SCALE - cy)))[:3]


# a house three tiles wide and four high; its foot is the bottom of row 8
HOUSE = kit.at("house", 10 * 16 + 8, 9 * 16)


def covered(sc, tile):
    """Is the middle of whoever stands on `tile` behind the red house?"""
    return at(sc, shot(sc), tile[0] * 16 + 8, tile[1] * 16 + 6) == RED


def test_behind_and_in_front_of_a_building(tmp_path):
    root = game_with(tmp_path, [HOUSE])
    _, sc = scene(root, (10, 7))
    assert covered(sc, (10, 7))                  # behind it: hidden
    sc.load_map("glade", (10, 9))
    sc.fade_in = 0
    assert not covered(sc, (10, 9))              # in front: seen
    head = at(sc, shot(sc), 10 * 16 + 8, 8 * 16 + 14)
    assert head != RED                           # and over its wall


def test_people_follow_the_same_rule(tmp_path):
    root = game_with(tmp_path, [HOUSE])
    _, sc = scene(root, (5, 8))
    for tile, hidden in (((10, 7), True), ((10, 9), False)):
        spawn = next(iter(sc.map.npcs))
        who = Npc(spawn)
        who.tile, who.map_id = tile, "glade"
        sc.npcs = [who]
        sc.people_on = lambda tm: sc.npcs if tm is sc.map else []
        assert covered(sc, tile) is hidden


def test_scenery_never_blocks_by_itself(tmp_path):
    root = game_with(tmp_path, [HOUSE])
    _, sc = scene(root, (10, 7))
    assert not sc.world.blocked("glade", 10, 8)


def test_walking_through_an_arch(tmp_path):
    """An arch is open in the middle: whoever is still behind its line goes
    under the lintel, whoever is past it stands before it."""
    arch = block(48, 48, RED)
    arch.fill((0, 0, 0, 0), (16, 20, 16, 28))
    root = game_with(tmp_path, [kit.at("arch", 10 * 16 + 8, 9 * 16)],
                     art={"arch": (arch, {})})
    _, sc = scene(root, (10, 7))
    lintel = (10 * 16 + 8, 6 * 16 + 12)
    assert at(sc, shot(sc), *lintel) == RED
    walker = shot(sc)
    assert at(sc, walker, 10 * 16 + 8, 7 * 16 + 10) != RED   # through the gap
    assert at(sc, walker, 9 * 16 + 8, 7 * 16 + 10) == RED    # the pillar


def test_levels_a_deck_is_over_and_under(tmp_path):
    """z: a deck one level up covers who walks below it and carries who is
    on it."""
    root = game_with(tmp_path, [("scenery", 10 * 16 + 8, 9 * 16,
                                 {"art": "rug", "z": 1})])
    g, sc = scene(root, (10, 7))
    spot = (10 * 16 + 8, 7 * 16 + 6)
    for z, hidden in ((0, True), (1, False), (2, False)):
        g.state.z = z
        assert (at(sc, shot(sc), *spot) == BLUE) is hidden


def test_walking_over_and_under_a_bridge(tmp_path):
    """A bridge drawn as scenery, with its rules on two levels: the player
    climbs on at one end, crosses over the water and later goes under it."""
    def layer(n, z, cells):
        rows = ",\n".join(",".join(str(cells.get((x, y), 0)) for x in range(20))
                          for y in range(16))
        return (f' <layer id="{n}" name="rules" width="20" height="16"><properties>'
                f'<property name="z" type="int" value="{z}"/></properties>'
                f'<data encoding="csv">\n{rows}\n</data></layer>\n')
    up, down = 12, 13                           # two tiles more on the sheet
    deck = {(x, 8): 1 for x in range(8, 13)}
    wall = {(x, y): 3 for x in range(7, 14) for y in (7, 9)}
    root = game_with(tmp_path, [("scenery", 10 * 16 + 8, 9 * 16 + 4, {"art": "span", "z": 1})],
                     art={"span": (block(5 * 16, 24, BLUE), {"flat": True})},
                     layer=layer(9, 0, {(7, 8): up, (13, 8): up})
                     + layer(10, 1, {**wall, **deck, (7, 8): down, (13, 8): down}))
    path = os.path.join(root, "tiles.tsx")
    with open(path) as f:
        text = f.read()
    text = text.replace('tilecount="11" columns="11"', 'tilecount="13" columns="13"') \
        .replace('width="176"', 'width="208"').replace("</tileset>", "".join(
            f'<tile id="{i}"><properties><property name="{n}" type="int" value="{v}"/>'
            "</properties></tile>" for i, n, v in ((11, "z_up", 1), (12, "z_down", 0)))
            + "</tileset>")
    with open(path, "w") as f:
        f.write(text)
    sheet = pygame.image.load(os.path.join(root, "tiles.png"))
    wide = pygame.Surface((208, 16), pygame.SRCALPHA)
    wide.blit(sheet, (0, 0))
    pygame.image.save(wide, os.path.join(root, "tiles.png"))

    g, sc = scene(root, (6, 8))
    g.scenes.append(sc)

    def walk(way, n):
        for _ in range(n):
            g.state.facing, sc.turn_cool = way, 0
            sc.handle(SimpleNamespace(held={way}, pressed=set()))
            for _ in range(60):
                if sc.moving:
                    sc.update()

    def under():
        x, y = g.state.tile
        return at(sc, shot(sc), x * 16 + 8, y * 16 + 6) == BLUE

    walk("right", 4)
    assert (g.state.tile, g.state.z, under()) == ((10, 8), 1, False)
    walk("down", 1)                             # the railing
    assert g.state.tile == (10, 8)
    walk("right", 4)
    assert (g.state.tile, g.state.z) == ((14, 8), 0)
    sc.load_map("glade", (10, 10))
    sc.fade_in = 0
    walk("up", 2)                               # the same tile, from below
    assert (g.state.tile, g.state.z, under()) == ((10, 8), 0, True)
    walk("up", 2)
    assert (g.state.tile, under()) == ((10, 6), False)


def test_flat_things_lie_under_everyone(tmp_path):
    root = game_with(tmp_path, [kit.at("rug", 10 * 16 + 8, 9 * 16)])
    _, sc = scene(root, (10, 7))
    img = shot(sc)
    assert at(sc, img, 9 * 16 + 8, 7 * 16 + 6) == BLUE
    assert at(sc, img, 10 * 16 + 8, 7 * 16 + 6) != BLUE


def test_animated_things_keep_their_depth(tmp_path, monkeypatch):
    root = game_with(tmp_path, [kit.at("flag", 10 * 16 + 8, 9 * 16)])
    _, sc = scene(root, (10, 7))
    seen = []
    for now in (0, 100, 200):
        monkeypatch.setattr(pygame.time, "get_ticks", lambda now=now: now)
        seen.append(at(sc, shot(sc), 10 * 16 + 8, 7 * 16 + 6))
    assert seen == [RED, BLUE, RED]               # over the player every time


def test_a_piece_hangs_over_the_edge_of_its_map(tmp_path):
    """A tree on the next map shows whole, not cut off at the border."""
    root = game_with(tmp_path, [kit.at("house", 8, 9 * 16)], maps=("dell",))
    _, sc = scene(root, (17, 8))
    # dell lies east of glade, one row down: its column 0 is glade's 20
    x, y = 20 * 16 + 8 - 20, (9 + 1) * 16 - 8
    assert at(sc, shot(sc), x, y) == RED


def test_flags_show_and_hide(tmp_path):
    root = game_with(tmp_path, [("scenery", 10 * 16 + 8, 9 * 16, {
        "art": "house", "visible_if": "built"})])
    g, sc = scene(root, (5, 8))
    spot = (10 * 16 + 8, 8 * 16)
    assert at(sc, shot(sc), *spot) != RED
    g.state.flags.add("built")
    assert at(sc, shot(sc), *spot) == RED


def test_a_lit_pane_shines_in_the_dark(tmp_path):
    root = game_with(tmp_path, [kit.at("lamp", 10 * 16 + 8, 9 * 16)])
    _, sc = scene(root, (3, 8), phase="day", tmp=tmp_path)
    day = shot(sc)
    assert at(sc, day, 10 * 16 + 8, 6 * 16 + 8) == RED
    _, sc = scene(root, (3, 8), phase="night", tmp=tmp_path)
    night = shot(sc)
    r, g, b = at(sc, night, 10 * 16 + 8, 6 * 16 + 8)      # the lit pane
    assert r > 230 and g > 200


def lit_scene(tmp_path, objects, phase, **more):
    root = game_with(tmp_path, objects, **more)
    return scene(root, (3, 8), phase=phase, tmp=tmp_path)


LAMP = kit.at("lamp", 10 * 16 + 8, 9 * 16)


def test_light_fades_out_evenly_and_ten_lamps_do_no_more_than_one(tmp_path):
    lamps = [kit.at("lamp", 10 * 16 + dx, 9 * 16) for dx in (0, 8, 16)]
    _, sc = lit_scene(tmp_path / "a", [], "night")
    dark = pygame.surfarray.array3d(shot(sc)).astype(int)
    _, day = lit_scene(tmp_path / "b", lamps, "day")
    day = pygame.surfarray.array3d(shot(day)).astype(int)
    _, sc = lit_scene(tmp_path / "c", lamps, "night")
    img = shot(sc)
    night = pygame.surfarray.array3d(img).astype(int)
    # beside the pane: what the light falls on, not what shines itself
    cx, cy = sc._camera()
    x, y = (6 * 16) * SCALE - cx, (6 * 16) * SCALE - cy
    pool = slice(x, x + 60 * SCALE), slice(y, y + 5 * 16 * SCALE)
    most = scenery.EMBER, scenery.EMBER * 0.6, 0             # over what day shows
    assert (night[pool] <= np.maximum(day, dark)[pool] + most + 1).all()
    assert night[pool].sum() > dark[pool].sum()
    thin, *_ = scenery._pool(40, (255, 216, 144), 0.9, (24, 28, 96, 115))
    line = pygame.surfarray.array_alpha(thin)[::SCALE, 40 * SCALE].astype(int)
    assert abs(np.diff(line)).max() <= 5 and line[0] == 0      # no rings


def test_lamp_light_on_grass_is_golden_not_lime(tmp_path):
    img = pygame.Surface((400, 400), pygame.SRCALPHA)
    img.fill((96, 214, 124))
    view = scenery.View.__new__(scenery.View)
    view.lights, view.glows = [(200, 200, 40, (255, 216, 144), 0.7)], []
    scenery.darken(img, (24, 28, 96, 115), view)
    (r0, g0, b0), (r1, g1, b1) = img.get_at((2, 2))[:3], img.get_at((200, 200))[:3]
    assert r1 - r0 > g1 - g0 > 0                      # it gains more red than green
    assert r1 + g1 + b1 <= 96 + 214 + 124
    assert (r1, g1, b1) != (r0, g0, b0)


def test_a_lit_window_does_not_shine_through_who_is_in_front(tmp_path):
    """The pane is above the ground point, so a wall, a person or the player
    further down can stand before it."""
    wall = block(48, 64, BLUE)
    pane = 10 * 16 + 8, 6 * 16 + 8
    for name, objects in (("a", [LAMP]), ("b", [LAMP, kit.at("wall", 10 * 16 + 8, 9 * 16 + 4)])):
        _, sc = lit_scene(tmp_path / name, objects, "night", art={"wall": (wall, {})})
        seen = at(sc, shot(sc), *pane)
        assert (seen[0] > 200) is (name == "a")
    assert max(seen) < BLUE[2]                  # the wall, and dark
    lit = block(48, 64, BLUE)
    lit.fill(GOLD, (0, 56, 48, 8))              # a lit doorstep
    root = game_with(tmp_path / "c", [kit.at("shop", 10 * 16 + 8, 9 * 16)],
                     art={"shop": (wall, {"lit": lit})})
    step = 10 * 16 + 8, 9 * 16 - 3
    for tile, shines in (((10, 7), True), ((10, 9), False)):
        g, sc = scene(root, tile, phase="night", tmp=tmp_path)
        assert (at(sc, shot(sc), *step) == GOLD) is shines     # the head hides it
        assert at(sc, shot(sc), step[0] - 20, step[1]) == GOLD


def test_a_lamp_that_is_not_there_gives_no_light(tmp_path):
    kind, x, y, p = LAMP
    root = game_with(tmp_path, [(kind, x, y, {**p, "visible_if": "power"})])
    g, sc = scene(root, (3, 8), phase="night", tmp=tmp_path)
    beside, away = (9 * 16 + 4, 6 * 16 + 8), (5 * 16 + 4, 12 * 16)
    off = [at(sc, shot(sc), *p) for p in (beside, away)]
    g.state.flags.add("power")
    on = [at(sc, shot(sc), *p) for p in (beside, away)]
    assert sum(on[0]) > sum(off[0]) and on[1] == off[1]


def test_the_alert_shows_over_a_tree(tmp_path):
    """A trainer behind a house still gets their "!"."""
    root = game_with(tmp_path, [HOUSE])
    _, sc = scene(root, (5, 8))
    who = Npc(next(iter(sc.map.npcs)))
    who.tile, who.map_id = (10, 7), "glade"
    sc.npcs = [who]
    sc.people_on = lambda tm: sc.npcs if tm is sc.map else []
    before = shot(sc)
    sc.cutscene = {"npc": who, "pause": 10}
    after = shot(sc)
    changed = [y for y in range(5 * 16, 8 * 16)
               if at(sc, before, 10 * 16 + 8, y) != at(sc, after, 10 * 16 + 8, y)]
    assert changed and at(sc, before, 10 * 16 + 8, 7 * 16 + 6) == RED


def test_rules_layer_counts_but_is_not_drawn(tmp_path):
    cells = ",\n".join(",".join("3" if (x, y) == (10, 5) else "0" for x in range(20))
                       for y in range(16))
    layer = (' <layer id="9" name="rules" width="20" height="16">'
             f'<data encoding="csv">\n{cells}\n</data></layer>\n')
    plain = game_with(tmp_path / "a", [])
    ruled = game_with(tmp_path / "b", [], layer=layer)
    _, a = scene(plain, (10, 6))
    _, b = scene(ruled, (10, 6))
    assert not a.world.blocked("glade", 10, 5)
    assert b.world.blocked("glade", 10, 5)
    assert pygame.image.tobytes(shot(a), "RGB") == pygame.image.tobytes(shot(b), "RGB")


def test_a_game_without_scenery_is_drawn_as_before(tmp_path):
    root = game_with(tmp_path, [])
    os.remove(f"{root}/scenery.json")
    _, sc = scene(root, (10, 7))
    assert sc.map.pictures is None and not sc.map.scenery.pieces
    shot(sc)


def test_unknown_art_is_named(tmp_path):
    root = game_with(tmp_path, [kit.at("castle", 100, 100)])
    with pytest.raises(ValueError, match="glade.*castle"):
        scene(root, (10, 7))
    lint = Lint(root, GameData(os.path.join(HERE, "game", "data")))
    lint.load_maps()
    lint.scenery_art = lint.check_scenery()
    lint.check_map_objects()
    assert any("castle" in e for e in lint.errors)


@pytest.mark.parametrize("spec", [
    {"at": [0, 0, 16]}, {"at": [0, 0, 0, 5]}, {"at": [0, 0, 8, 8], "order": [2]},
    {"at": [0, 0, 8, 8], "wobble": 1}])
def test_bad_art_is_refused(spec):
    with pytest.raises(ValueError):
        scenery.read_art("x", spec)


def test_the_preview_draws_scenery(tmp_path):
    house = (kit.at("house", 19 * 16, 9 * 16), kit.at("rug", 19 * 16, 9 * 16))
    root = game_with(tmp_path, house)
    one = preview.render(root, "glade", objects=False)
    assert tuple(one.get_at((19 * 16 + 4, 8 * 16)))[:3] == RED       # over the rug
    region = preview.render_region(root, ["glade", "dell", "meadow"], objects=False)
    pos = preview.region_layout(root, ["glade", "dell", "meadow"])
    x = (pos["glade"][0] - min(p[0] for p in pos.values()) + 20) * 16
    y = (pos["glade"][1] - min(p[1] for p in pos.values()) + 8) * 16
    assert tuple(region.get_at((x + 4, y)))[:3] == RED                # past the edge


def test_changed_pictures_are_read_again(tmp_path):
    root = game_with(tmp_path, [HOUSE])
    first = scenery.atlas(root)
    assert scenery.atlas(root) is first
    pygame.image.save(block(1024, 200, BLUE), os.path.join(root, "scenery.png"))
    os.utime(os.path.join(root, "scenery.png"), (1, 1))
    assert scenery.atlas(root) is not first


def test_pack_keeps_every_picture(tmp_path):
    pygame.init()
    P = kit.Pack()
    imgs = {f"a{i}": block(5 + i * 7, 9 + i * 5, (i * 9, 80, 200 - i * 9)) for i in range(20)}
    for n, img in imgs.items():
        P.add(n, img)
    sheet, specs = P.sheet()
    for n, img in imgs.items():
        x, y, w, h = specs[n]["at"]
        assert (w, h) == img.get_size()
        assert sheet.get_at((x + w - 1, y + h - 1)) == img.get_at((0, 0))
    with pytest.raises(ValueError):
        P.add("a1", imgs["a1"])


def test_tile_is_the_grid_scenery_is_sorted_on():
    assert TILE == 16 * SCALE
