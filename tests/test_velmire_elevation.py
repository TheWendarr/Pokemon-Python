"""Velmire's elevation layers, generated from its terrace heights by
tools/velmire_maps.py (engine rules: tests/test_elevation.py)."""
import os

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from pkmn.game.nav import Nav, Pos  # noqa: E402
from pkmn.game.tilemap import World  # noqa: E402
VELMIRE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                       "examples", "velmire")


@pytest.fixture(scope="module")
def velmire():
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield World(VELMIRE)
    pygame.quit()


def test_velmire_heights_only_refuse_the_sides_of_staircases(velmire):
    """Velmire's cliffs were already solid tiles, so its elevation layers
    change one thing: you can't step onto or off a staircase sideways."""
    flags = {"can_surf", "can_cut", "can_rock_smash", "can_waterfall"}
    nav = Nav(velmire, flags, clear_obstacles=True)

    class NoHeights(Nav):
        def level_ok(self, a, d, b):
            return True
    flat = NoHeights(velmire, flags, clear_obstacles=True)
    layered = 0
    for f in sorted(os.listdir(os.path.join(VELMIRE, "maps"))):
        tm = velmire.get(f[:-4])
        if tm.elev_layer is None:
            continue
        layered += 1
        for y in range(tm.height):
            for x in range(tm.width):
                p = Pos(tm.id, x, y)
                if nav.blocked(p) and not nav.is_surf(p):
                    continue                        # nobody stands here
                for d in ("up", "down", "left", "right"):
                    a, b = flat.step(p, d), nav.step(p, d)
                    if a.ok and not b.ok:
                        ends = (nav.cell(p), nav.cell(a.dest))
                        assert any(c and c.is_stairs for c in ends), (tm.id, x, y, d)
                        assert d in ("left", "right")    # all its stairs run N-S
    assert layered >= 9


def test_velmire_stairs_slow_the_walk_and_sound(velmire):
    from pkmn.game.overworld import OverworldScene
    from pkmn.game.scene import Game
    g = Game(headless=True, seed=3, game_dir=VELMIRE, mute=True)
    ow = OverworldScene(g)
    g.push(ow)
    ow.load_map("ferrows_landing", (15, 10))     # foot of the quay stairs
    ow.script = None
    ow._pending_entry = None
    sfx = []
    g.audio.play_sfx = lambda name: sfx.append(name)
    from pkmn.game.config import UP

    def frames_for_step():
        inp = type("I", (), {"pressed": set(), "held": {UP}})()
        g.state.facing = "up"
        ow.turn_cool = 0
        ow.handle(inp)
        assert ow.moving, "step refused"
        n = 0
        lifted = False
        while ow.moving:
            base_y = g.state.tile[1] * 64
            dy = ow.move_px                        # moving up: y shrinks by move_px
            if base_y - dy - ow._player_px()[1] > 0:
                lifted = True
            ow.update()
            n += 1
        return n, lifted
    n_stairs, lifted = frames_for_step()          # onto the staircase
    assert "stairs" in sfx and lifted
    assert n_stairs > 8                            # slower than an 8-frame walk
    ow.load_map("ferrows_landing", (12, 14))     # flat ground
    ow.script = None
    sfx.clear()
    n_flat, lifted = frames_for_step()
    assert n_flat == 8 and not lifted and "stairs" not in sfx
    pygame.quit()
