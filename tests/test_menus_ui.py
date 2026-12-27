"""Full-screen bag and party screens, in the field and in battle."""
import os

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pygame = pytest.importorskip("pygame")

from pkmn.battle.engine import Phase                      # noqa: E402
from pkmn.battle.state import ItemAction                  # noqa: E402
from pkmn.core.pokemon import PokemonState                # noqa: E402
from pkmn.game.battle_scene import BattleScene            # noqa: E402
from pkmn.game.config import A, B, RIGHT                  # noqa: E402
from pkmn.game.config import LOGICAL_H, LOGICAL_W  # noqa: E402
from pkmn.game.menus import (BagScene, PartyScene, PokedexScene,  # noqa: E402
                             SummaryScene)
from pkmn.game.menus.item_icons import item_icon          # noqa: E402
from pkmn.game.scene import Game                          # noqa: E402

needs_data = pytest.mark.skipif(
    not os.path.exists("game/data/species"),
    reason="needs the generated full dataset")


@pytest.fixture
def game():
    g = Game(headless=True, seed=11, mute=True)
    st = g.state
    st.party.append(PokemonState.generate(g.data, "pidgey", 8, rng=st.rng))
    st.bag.update({"potion": 3, "poke-ball": 2})
    yield g
    pygame.quit()


def press(g, key):
    g.input.press(key)
    g.tick()
    g.input.release(key)


def to_menu(g, bs):
    for _ in range(3000):
        if bs.mode == "menu" and g.top is bs:
            return
        press(g, A) if bs.cur and bs.cur.get("kind") == "text" else g.tick()
    raise AssertionError("battle never reached the menu")


def open_battle_bag(g, wild=True):
    foe = PokemonState.generate(g.data, "rattata", 3, rng=g.state.rng)
    bs = BattleScene(g, [foe], wild=wild,
                     trainer_name=None if wild else "Youngster")
    g.push(bs)
    to_menu(g, bs)
    press(g, RIGHT)                         # FIGHT -> BAG
    press(g, A)
    assert isinstance(g.top, BagScene) and g.top.battle is bs
    return bs, g.top


def pocket(bag, name):
    while bag.pockets[bag.pocket][0] != name:
        press(bag.game, RIGHT)


def test_battle_bag_heals_a_benched_pokemon(game, monkeypatch):
    bench = game.state.party[1]
    bench.current_hp = 3
    bs, bag = open_battle_bag(game)
    sent = []
    monkeypatch.setattr(bs, "_submit", sent.append)
    pocket(bag, "MEDICINE")
    press(game, A)                           # potion -> party picker
    picker = game.top
    assert isinstance(picker, PartyScene) and picker.purpose == "item"
    assert picker.active == 0                # the battler is marked
    press(game, A)                           # lead is at full HP
    assert "won't have any effect" in picker.note and game.top is picker
    assert game.state.bag["potion"] == 3     # nothing spent
    press(game, RIGHT)
    press(game, A)                           # the benched pidgey
    assert game.top is bs
    assert sent == [ItemAction("potion", 1)]
    assert game.state.bag["potion"] == 2


def test_battle_bag_only_lists_usable_items(game):
    game.state.bag["escape-rope"] = 1
    _, bag = open_battle_bag(game)
    names = {k for i in range(len(bag.pockets)) for k, _ in bag.items(i)}
    assert "escape-rope" not in names and {"potion", "poke-ball"} <= names


def test_no_balls_in_trainer_battles(game):
    _, bag = open_battle_bag(game, wild=False)
    pocket(bag, "BALLS")
    press(game, A)
    assert game.top is bag and "another trainer" in bag.note
    assert game.state.bag["poke-ball"] == 2


def test_forced_switch_cannot_be_cancelled(game):
    foe = PokemonState.generate(game.data, "rattata", 3, rng=game.state.rng)
    bs = BattleScene(game, [foe], wild=True)
    game.push(bs)
    to_menu(game, bs)
    bs.eng.phase = Phase.WAITING_REPLACEMENT       # as after a faint
    bs.eng.pending_replacements = ["p1"]
    game.state.party[0].current_hp = 0
    bs.mode = "party"
    press(game, A)
    ps = game.top
    assert isinstance(ps, PartyScene) and not ps.can_cancel
    press(game, B)
    assert game.top is ps                    # B does nothing here
    press(game, A); press(game, A)           # SHIFT the fainted lead
    assert "no energy" in ps.note


def test_field_bag_gives_a_held_item(game):
    game.state.bag["leftovers"] = 1
    game.push(BagScene(game))
    bag = game.top
    pocket(bag, "ITEMS")
    while bag.items()[bag.cursor][0] != "leftovers":
        bag.cursor += 1
    press(game, A)
    assert isinstance(game.top, PartyScene)
    press(game, A)
    assert game.state.party[0].held_item == "leftovers"
    assert game.state.bag["leftovers"] == 0


@needs_data
def test_every_item_has_an_icon(game):
    import json
    with open("game/data/items.json") as f:
        ids = list(json.load(f))
    for k in ids:
        assert item_icon(game.data, k, 48).get_size() == (48, 48)


def test_menus_draw(game):
    game.state.party[0].status = "paralysis"
    for scene in (BagScene(game), PartyScene(game, active=0),
                  SummaryScene(game, game.state.party[0])):
        game.push(scene)
        for page in range(3):
            if isinstance(scene, SummaryScene):
                scene.page = page
            scene.update()
            scene.draw(game.canvas)
        game.pop()


def test_each_game_has_its_own_save(tmp_path):
    """A Triad save must not crash Velmire: it's left alone and Velmire
    uses its own save-velmire.json beside it."""
    import json
    from pkmn.game.play import default_save_path
    from pkmn.game.config import DEFAULT_GAME_DIR
    from pkmn.game.save import save_game
    assert default_save_path(DEFAULT_GAME_DIR, DEFAULT_GAME_DIR) == "save.json"
    assert default_save_path("examples/velmire", DEFAULT_GAME_DIR) \
        == "save-velmire.json"
    triad = Game(headless=True, seed=1, mute=True)
    triad.state.map_id = "route_canopy"
    path = tmp_path / "save.json"
    save_game(triad.state, str(path))
    g = Game(headless=True, seed=1, mute=True, game_dir="examples/velmire",
             save_path=str(path))
    assert not g.has_save and g.save_path == str(tmp_path / "save-velmire.json")
    assert "another game" in g.save_note            # refused, with a reason
    assert json.loads(path.read_text())["state"]["map_id"] == "route_canopy"
    from pkmn.game.title import TitleScene
    assert not TitleScene(g)._has_save


@needs_data
def test_dex_numbers_are_national_or_the_regions_own(game, monkeypatch):
    """`regional_numbers`: the place in the game's `dex`, on the summary and
    in the Pokedex, and no number for one from somewhere else."""
    st = game.state
    st.regiondex = ["zubat", "pidgey"]
    st.seen, st.caught = {"zubat", "pidgey", "rattata"}, set()
    font, drawn = game.assets.font, []

    class Font:
        def __getattr__(self, name):
            return getattr(font, name)

        def render(self, text, *a):
            drawn.append(text)
            return font.render(text, *a)

    monkeypatch.setattr(game.assets, "font", Font())

    def shown(scene):
        drawn.clear()
        game.push(scene)
        game.draw()
        game.pop()
        return [t for t in drawn if t.startswith("#")]

    zubat = PokemonState.generate(game.data, "zubat", 5, rng=st.rng)
    rattata = PokemonState.generate(game.data, "rattata", 5, rng=st.rng)
    assert shown(SummaryScene(game, zubat)) == ["#041"]
    names = [t.split()[0] for t in shown(PokedexScene(game))]
    assert names == ["#016", "#019", "#041"]
    game.manifest["features"] = {"regional_numbers": True}
    assert shown(SummaryScene(game, zubat)) == ["#001"]
    assert shown(SummaryScene(game, rattata)) == ["#---"]
    names = [t.split()[0] for t in shown(PokedexScene(game))]
    assert names == ["#001", "#002", "#---"]


@needs_data
def test_long_names_are_whole_on_the_party_screen(game, monkeypatch):
    from pkmn.game.menus import party
    st, cut, fit = game.state, [], party.fit_text

    def watched(font, text, width):
        out = fit(font, text, width)
        if out != text:
            cut.append(text)
        return out

    monkeypatch.setattr(party, "fit_text", watched)
    st.party[:] = [PokemonState.generate(st.data, s, 60, rng=st.rng)
                   for s in ("charmander", "charmeleon", "electabuzz",
                             "misdreavus", "chandelure", "abomasnow")]
    party.PartyScene(game).draw(pygame.Surface((LOGICAL_W, LOGICAL_H)))
    assert not cut
