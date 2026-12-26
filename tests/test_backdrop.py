"""Location/terrain battle backdrops: palette table, the map -> game ->
battle wiring, and crash-free rendering for every biome."""
import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest                                              # noqa: E402

from pkmn.game.battle_scene import _BACKDROPS, _WEATHER_SKY   # noqa: E402

_REAL = os.path.exists("game/data/species")


def test_backdrop_palette_table():
    for key in ("field", "forest", "cave", "water", "sand", "snow"):
        assert key in _BACKDROPS
    for sky, ground in _BACKDROPS.values():
        assert len(sky) == 3 and len(ground) == 3
    assert set(_WEATHER_SKY) == {"rain", "sun", "sandstorm", "hail", "fog"}


@pytest.mark.skipif(not _REAL, reason="needs full game data + region")
def test_battle_scene_reads_game_battle_bg():
    import pygame

    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.scene import Game

    g = Game(headless=True, seed=1)
    assert g.battle_bg == "field"
    wild = PokemonState.generate(g.data, g.state.party[0].species_id, 5,
                                 rng=g.state.rng)
    g.battle_bg = "cave"
    assert BattleScene(g, [wild], wild=True).backdrop == "cave"
    # an explicit backdrop overrides the game default
    assert BattleScene(g, [wild], wild=True, backdrop="snow").backdrop == "snow"
    pygame.quit()


@pytest.mark.skipif(not _REAL, reason="needs full game data + region")
def test_overworld_sets_battle_bg_from_map():
    import pygame

    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game

    g = Game(headless=True, seed=1, game_dir="examples/triad")
    ow = OverworldScene(g)
    g.push(ow)
    ow.load_map("route_shoreline")
    assert g.battle_bg == "water"           # from the map's battle_bg property
    ow.load_map("verdant")                  # a map without the property
    assert g.battle_bg == "field"           # falls back to the default
    pygame.quit()


@pytest.mark.skipif(not _REAL, reason="needs full game data + region")
def test_every_biome_renders():
    import pygame

    from pkmn.core.pokemon import PokemonState
    from pkmn.game import sprites
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game

    sprites.FETCH_ENABLED = False
    g = Game(headless=True, seed=1)
    g.push(OverworldScene(g))
    wild = PokemonState.generate(g.data, g.state.party[0].species_id, 5,
                                 rng=g.state.rng)
    for bg in _BACKDROPS:
        BattleScene(g, [wild], wild=True, backdrop=bg)._draw_backdrop(g.canvas)
    pygame.quit()


def test_every_list_of_backdrops_agrees():
    from pkmn.battle import special
    from pkmn.game.contract import BATTLE_BGS, ENCLOSED_BGS, battle_bg_base
    assert set(BATTLE_BGS) == set(_BACKDROPS) == set(special.TERRAIN) | {"indoor"}
    assert set(ENCLOSED_BGS) <= set(BATTLE_BGS)
    assert battle_bg_base("field-dry") == "field" == battle_bg_base("field")


@pytest.mark.skipif(not _REAL, reason="needs full game data + region")
def test_the_backdrop_is_that_of_the_spot_you_stand_on():
    import pygame

    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game

    g = Game(headless=True, seed=1)
    ow = OverworldScene(g)
    g.push(ow)
    wild = PokemonState.generate(g.data, g.state.party[0].species_id, 5,
                                 rng=g.state.rng)

    def met():
        bs = BattleScene(g, [wild], wild=True)
        return bs.backdrop, bs.eng.terrain

    x, y = g.state.tile
    li = ow.map.tile_layers[0]
    real = ow.map.tmx.get_tile_properties
    on_tile = {"battle_bg": "field-dry"}
    ow.map.tmx.get_tile_properties = lambda xx, yy, i: (
        on_tile if (xx, yy, i) == (x, y, li) else real(xx, yy, i))
    ow.map.props["battle_bg"] = "forest"
    assert met() == ("field-dry", "field")         # the tile, not the map
    ow.surfing = True
    assert met() == ("water", "water")
    ow.map.props["battle_bg"] = "water-lagoon"
    assert met() == ("water-lagoon", "water")
    ow.map.props["battle_bg"] = "cave"             # the same all over
    assert met() == ("cave", "cave")
    ow.surfing, on_tile = False, {}
    ow.map.props["battle_bg"] = "forest"
    assert met() == ("forest", "forest")
    pygame.quit()


def test_a_game_s_own_backdrops(tmp_path):
    """A version of a backdrop has its own picture, or the plain one's; an
    open sky follows the weather; platforms match the picture's ground."""
    import pygame

    from pkmn.game import battle_fx
    from pkmn.game.config import LOGICAL_W, SCALE
    (tmp_path / "battle").mkdir()
    pic = pygame.Surface((256, 192), pygame.SRCALPHA)
    pic.fill((90, 60, 200, 255), (0, 70, 256, 122))
    pygame.image.save(pic, str(tmp_path / "battle" / "field-dry.png"))
    root = str(tmp_path)
    sky, ground = _BACKDROPS["field"]
    assert battle_fx.picture_ground("field", root) is None
    assert battle_fx.picture_ground("field-wet", root) is None
    own = battle_fx.picture_ground("field-dry", root)
    assert own == (90, 60, 200)

    def at(biome, sky, xy, platforms=None):
        img = battle_fx.backdrop(biome, sky, own, game_dir=root,
                                 platforms=platforms)
        assert img.get_width() == LOGICAL_W
        return img.get_at((xy[0] * SCALE, xy[1] * SCALE))[:3]
    clear, rain = (at("field-dry", c, (2, 40)) for c in (sky, _WEATHER_SKY["rain"]))
    assert clear != rain and (0, 0, 0) not in (clear, rain)
    assert at("field-dry", sky, (2, 100)) == own
    cx, cy, _w, _h = battle_fx.PLATFORM["foe"]
    r, g, b = at("field-dry", sky, (cx, cy), "single")
    assert b > r > g                               # a shade of the picture's
    # without a picture of its own: the plain backdrop
    assert at("field-wet", sky, (2, 100)) == at("field", sky, (2, 100))


def test_lint_names_unknown_backdrops_and_missing_pictures(tmp_path):
    import shutil

    from pkmn.cli.lint import Lint
    from pkmn.data.repository import GameData
    src = tmp_path / "game"
    shutil.copytree("examples/triad", src)
    path = src / "maps" / "route_shoreline.tmx"
    was = path.read_text()
    assert 'value="water"' in was

    def warned(bg):
        path.write_text(was.replace('value="water"', f'value="{bg}"'))
        lint = Lint(str(src), GameData(os.path.join("game", "data")))
        lint.load_maps()
        return [w for w in lint.warnings if "battle_bg" in str(w)]
    assert not warned("beach")
    assert "unknown battle_bg 'swamp'" in str(warned("swamp"))
    assert "battle/water-lagoon.png" in str(warned("water-lagoon"))
    (src / "battle").mkdir()
    (src / "battle" / "water-lagoon.png").write_bytes(b"")
    assert not warned("water-lagoon")


def test_idle_pose_keeps_the_feet_and_every_colour():
    import pygame

    from pkmn.game import idle
    from pkmn.game.config import SCALE as S
    img = pygame.Surface((8 * S, 20 * S), pygame.SRCALPHA)
    for y in range(20):                            # every art row its own colour
        img.fill((10 * y, 255 - 10 * y, 40, 255), (0, y * S, 8 * S, S))
    assert idle.pose(img, 0, 0) is img
    rows = lambda s: [s.get_at((S, y * S))[0] // 10    # noqa: E731
                      for y in range(s.get_height() // S)]
    for chest, head in ((1, 0), (0, 1), (1, 1)):
        up = idle.pose(img, chest, head)
        assert up.get_size() == (8 * S, (20 + chest + head) * S)
        got = rows(up)
        assert got == sorted(got) and set(got) == set(range(20))
        assert got[-6:] == [14, 15, 16, 17, 18, 19]    # planted
        assert up is idle.pose(img, chest, head)       # drawn once
    assert idle.floats("gastly") and idle.floats("deoxys-normal")
    assert idle.floats("ho-oh") and not idle.floats("pidgey")


@pytest.mark.skipif(not _REAL, reason="needs full game data + region")
def test_floaters_are_real_species():
    from pkmn.game.idle import FLOATERS
    have = {f[:-5].partition("-")[2] for f in os.listdir("game/data/species")}
    have |= {h.partition("-")[0] for h in have}
    assert not FLOATERS - have
