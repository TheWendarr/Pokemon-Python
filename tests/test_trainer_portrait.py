"""Trainer battle art: found by sprite name, shown on the foe's platform
for the intro (or large, before a banner), slid off before the foe
sends out its Pokemon."""
import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pygame = pytest.importorskip("pygame")
pytest.importorskip("pytmx")

from pkmn.game.config import A, SCALE  # noqa: E402

RED = (220, 30, 30)


@pytest.fixture(scope="module", autouse=True)
def _display():
    pygame.init()
    pygame.display.set_mode((1, 1))
    yield


def _game(tmp_path):
    from pkmn.game.scene import Game
    g = Game(headless=True, seed=5, mute=True, saves_dir=str(tmp_path / "saves"))
    os.makedirs(tmp_path / "trainers", exist_ok=True)
    art = pygame.Surface((20, 30), pygame.SRCALPHA)
    art.fill((*RED, 255))
    pygame.image.save(art, str(tmp_path / "trainers" / "ace.png"))
    g.assets.root = str(tmp_path)
    return g


def test_portrait_lookup_by_sprite_name_or_path(tmp_path):
    g = _game(tmp_path)
    a = g.assets
    for name in ("npc-ace", "ace", "trainers/ace.png", "trainers/ace"):
        img = a.trainer_portrait(name)
        assert img is not None and img.get_size() == (20 * SCALE, 30 * SCALE), name
    assert a.trainer_portrait("npc-nobody") is None
    assert a.trainer_portrait("") is None and a.trainer_portrait(None) is None


def test_trainer_art_shows_then_slides_off_before_the_send_out(tmp_path):
    from pkmn.battle.state import P2
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import INTRO_DUR, BattleScene
    from pkmn.game.overworld import OverworldScene
    g = _game(tmp_path)
    g.push(OverworldScene(g))
    g.draw()
    foe = PokemonState.generate(g.data, "patrat", 3, rng=g.state.rng)
    g.push(BattleScene(g, [foe], wild=False, trainer_name="Ace",
                       portrait="npc-ace"))
    bs = g.top
    assert bs.portrait is not None and bs.portrait_off == 0.0
    kinds = [s["kind"] for s in bs.steps]
    assert kinds.index("trainer_slide") < kinds.index("throw" if "throw" in kinds
                                                       else "send")
    for _ in range(INTRO_DUR + 40):
        g.tick()
    g.draw()
    ax, ay = bs._anchor(P2)
    assert tuple(g.canvas.get_at((ax, ay - 5 * SCALE)))[:3] == RED
    for _ in range(3000):
        if bs.mode == "menu":
            break
        g.input.press(A); g.tick(); g.input.release(A)
    assert bs.mode == "menu" and bs.portrait_off == 1.0
    g.draw()
    assert tuple(g.canvas.get_at((ax, ay - 5 * SCALE)))[:3] != RED


def test_a_banner_shows_the_trainer_large_until_the_text_is_dismissed(tmp_path):
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import INTRO_DUR, BattleScene
    from pkmn.game.config import LOGICAL_H, LOGICAL_W
    from pkmn.game.overworld import OverworldScene
    g = _game(tmp_path)
    BLUE = (20, 40, 200)
    strip = pygame.Surface((256, 48))
    strip.fill(BLUE)
    pygame.image.save(strip, str(tmp_path / "trainers" / "ace-banner.png"))
    for name in ("npc-ace", "ace", "trainers/ace.png"):
        assert g.assets.trainer_banner(name).get_size() == (256 * SCALE,
                                                            48 * SCALE), name
    assert g.assets.trainer_banner("npc-nobody") is None
    g.push(OverworldScene(g))
    g.draw()
    foe = PokemonState.generate(g.data, "patrat", 3, rng=g.state.rng)
    foe2 = PokemonState.generate(g.data, "patrat", 3, rng=g.state.rng)
    for fmt, party in (("single", [foe]), ("double", [foe, foe2])):
        g.push(BattleScene(g, party, wild=False, trainer_name="Ace",
                           portrait="npc-ace", format=fmt))
        bs = g.top
        px = lambda x, y: tuple(g.canvas.get_at((x, y)))[:3]
        feet = (LOGICAL_W // 2, LOGICAL_H - 60 * SCALE)
        on_banner = [(5, 20 * SCALE), (LOGICAL_W - 5, 20 * SCALE)]
        for _ in range(INTRO_DUR + 900):             # nobody presses: it waits
            g.tick()
        g.draw()
        assert bs.portrait_off == 0.0 and not any(bs.revealed.values())
        assert px(*feet) == RED                      # in the middle, not on
        assert [px(*p) for p in on_banner] == [BLUE, BLUE]   # the platform
        assert px(5, 4 * SCALE) != BLUE              # the field above it
        assert px(5, 60 * SCALE) != BLUE             # and below
        g.input.press(A); g.tick(); g.input.release(A)
        while bs.portrait_off < 1.0:                 # the trainer goes first
            assert bs.banner_size == 1.0
            g.tick()
        g.draw()
        assert px(*feet) != RED
        assert [px(*p) for p in on_banner] == [BLUE, BLUE]
        for _ in range(4):
            g.tick()
        g.draw()                                     # then the banner shrinks
        mid = 32 * SCALE
        assert px(5, 10 * SCALE) != BLUE and px(5, mid) == BLUE
        assert not any(bs.revealed.values())         # Pokemon come after it
        for _ in range(3000):
            if bs.mode == "menu":
                break
            g.input.press(A); g.tick(); g.input.release(A)
        assert bs.mode == "menu" and bs.portrait_off == 1.0
        assert bs.banner_size == 0.0
        g.draw()
        assert BLUE not in [px(*p) for p in on_banner]
        bs.portrait_off, bs.banner_size = 0.0, 1.0   # back when they lose
        g.draw()
        assert [px(*p) for p in on_banner] == [BLUE, BLUE]
        assert px(*feet) == RED
        g.pop()


def test_wild_battles_and_missing_art_show_no_portrait(tmp_path):
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.overworld import OverworldScene
    g = _game(tmp_path)
    g.push(OverworldScene(g))
    foe = PokemonState.generate(g.data, "patrat", 3, rng=g.state.rng)
    wild = BattleScene(g, [foe], wild=True, portrait="npc-ace")
    assert wild.portrait is None
    plain = BattleScene(g, [foe], wild=False, trainer_name="Bo",
                        portrait="npc-nobody")
    assert plain.portrait is None
    assert all(s["kind"] != "trainer_slide" for s in plain.steps)


def test_a_window_with_alpha_leaves_no_box_round_the_shadow(tmp_path,
                                                            monkeypatch):
    """A Mac's window has an alpha channel, and so has every surface made
    like it. After the night wash the shadow was a black box there."""
    from pkmn.core.pokemon import PokemonState
    from pkmn.game.battle_scene import INTRO_DUR, BattleScene
    plain = pygame.Surface

    class MacSurface(plain):
        def __init__(self, size, flags=0, depth=0, masks=None):
            if masks is None and not flags:
                depth, masks = 32, (0xff0000, 0xff00, 0xff, 0xff000000)
            if masks is None:
                super().__init__(size, flags)
            else:
                super().__init__(size, flags, depth, masks)

    def intro():
        g = _game(tmp_path)
        pygame.image.save(plain((256, 48)),
                          str(tmp_path / "trainers" / "ace-banner.png"))
        g.time_phase = lambda: "night"
        foe = PokemonState.generate(g.data, "patrat", 3, rng=g.state.rng)
        g.push(BattleScene(g, [foe], wild=False, trainer_name="Ace",
                           portrait="npc-ace"))
        for _ in range(INTRO_DUR + 60):
            g.tick()
        g.draw()
        return pygame.image.tobytes(g.canvas, "RGB")

    here = intro()
    monkeypatch.setattr(pygame, "Surface", MacSurface)
    assert pygame.Surface((4, 4)).get_masks()[3]
    assert intro() == here
