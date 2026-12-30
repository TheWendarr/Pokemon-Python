"""PC boxes (pkmn/game/boxes.py, menus/pc.py) and name entry."""
import os
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.core import breeding  # noqa: E402
from pkmn.core.pokemon import PokemonState  # noqa: E402
from pkmn.game.battle_scene import BattleScene  # noqa: E402
from pkmn.game.boxes import BOX_COUNT, BOX_SIZE, Boxes  # noqa: E402
from pkmn.game.config import A, B, DOWN, LEFT, RIGHT, START, UP  # noqa: E402
from pkmn.game.dialog import fill_text  # noqa: E402
from pkmn.game.menus import (ChoiceScene, NameEntryScene, PCScene,  # noqa: E402
                             SummaryScene)
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402
from pkmn.game.state import GameState  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


@pytest.fixture
def game():
    g = Game(headless=True, seed=5)
    g.push(OverworldScene(g))
    yield g
    pygame.quit()


def press(g, *keys):
    for k in keys:
        g.top.handle(SimpleNamespace(held=set(), pressed={k}))


def mon(g, species="patrat", level=5):
    return PokemonState.generate(g.data, species, level, rng=g.state.rng)


def test_boxes_fill_in_order_and_grow_when_full():
    mons = [SimpleNamespace(rest=lambda: None)
            for _ in range(BOX_COUNT * BOX_SIZE + 2)]
    b = Boxes(mons[:-2])
    assert len(b) == BOX_COUNT * BOX_SIZE and b[0] is mons[0]
    assert b.append(mons[-2]) == (BOX_COUNT, 0)      # nothing is ever lost
    b.boxes[2].slots[4] = None
    b.current = 2
    assert b.append(mons[-1]) == (2, 4)              # the open box first


def test_layout_survives_saving_and_old_saves_still_load(game):
    st = game.state
    a, b = mon(game), mon(game, "pidove")
    st.pc.boxes[3].slots[7] = a
    st.pc.boxes[0].slots[29] = b
    st.pc.boxes[3].name, st.pc.boxes[3].wallpaper = "Team", 5
    st.pc.current = 3
    d = st.to_dict()
    back = GameState.from_dict(game.data, d)
    assert back.pc.boxes[3].slots[7].species_id == "patrat"
    assert back.pc.boxes[0].slots[29].species_id == "pidove"
    assert (back.pc.boxes[3].name, back.pc.boxes[3].wallpaper) == ("Team", 5)
    assert back.pc.current == 3
    del d["pc_layout"]                               # a save from before boxes
    old = GameState.from_dict(game.data, d)
    assert [m.species_id for m in old.pc] == ["pidove", "patrat"]
    assert old.pc.boxes[0].count == 2


def test_storing_restores_and_the_last_able_member_stays(game):
    st = game.state
    hurt = mon(game)
    hurt.current_hp, hurt.status, hurt.moves[0].pp = 1, "poison", 0
    st.party.append(hurt)
    game.push(PCScene(game))
    press(game, RIGHT, A, A)
    assert list(st.pc) == [hurt]
    assert hurt.current_hp == hurt.max_hp and hurt.status is None
    assert hurt.moves[0].pp == hurt.moves[0].pp_max
    press(game, LEFT, A, A)                          # the only one left
    assert len(st.party) == 1 and "last able" in game.top.note


def hurt(g, **kw):
    m = mon(g, **kw)
    m.current_hp, m.status, m.moves[0].pp = 1, "poison", 0
    return m


def healthy(m):
    return m.current_hp == m.max_hp and m.status is None \
        and all(s.pp == s.pp_max for s in m.moves)


def test_a_catch_sent_to_a_box_is_healed(game):
    st = game.state
    st.party[:] = [mon(game) for _ in range(6)]
    caught = hurt(game, species="pidove")
    game.push(BattleScene(game, [caught]))
    game.top.eng.winner, game.top.eng.caught_pokemon = "caught", caught
    game.top._queue_post_battle()
    assert list(st.pc) == [caught] and healthy(caught)


def test_one_saved_hurt_in_a_box_comes_back_healed(game):
    st = game.state
    st.pc.append(mon(game)), st.party.append(hurt(game))
    d = st.to_dict()
    d["pc"][0].update(current_hp=0, status="burn")   # as older games saved it
    d["pc"][0]["moves"][0]["pp"] = 1
    back = GameState.from_dict(game.data, d)
    assert healthy(back.pc[0])
    assert back.party[-1].current_hp == 1            # the party is as it was
    assert back.party[-1].status == "poison"
    del d["pc_layout"]
    assert healthy(GameState.from_dict(game.data, d).pc[0])


def test_an_egg_in_a_box_still_cannot_battle(game):
    egg = breeding.as_egg(mon(game, "pichu", 1))
    game.state.pc.append(egg)
    assert egg.fainted
    assert GameState.from_dict(game.data, game.state.to_dict()).pc[0].fainted


def test_moving_swaps_and_b_puts_back(game):
    st = game.state
    lead = st.party[0]
    a, b = mon(game), mon(game, "pidove")
    st.pc.append(a), st.pc.append(b)
    pc = PCScene(game)
    game.push(pc)                                    # opens on the box
    press(game, A, DOWN, A)                          # MOVE
    assert pc.held is not None
    press(game, RIGHT, A)
    assert st.pc.boxes[0].slots[:2] == [b, a]
    press(game, A, DOWN, A, B)
    assert pc.held is None and st.pc.boxes[0].slots[:2] == [b, a]
    press(game, LEFT, A, DOWN, A, LEFT, LEFT, A)     # box <-> party
    assert st.party == [b] and st.pc.boxes[0].slots[0] is lead


def test_release_returns_the_item_and_asks_first(game):
    st = game.state
    a = mon(game)
    a.held_item = "oran-berry"
    before = st.bag.get("oran-berry", 0)
    st.pc.append(a)
    game.push(PCScene(game))
    press(game, A, UP, UP, A)
    assert isinstance(game.top, ChoiceScene)
    press(game, B)                                   # NO
    assert len(st.pc) == 1
    press(game, A, UP, UP, A, A)
    assert len(st.pc) == 0 and st.bag["oran-berry"] == before + 1


def test_box_header_changes_box_name_and_wallpaper(game):
    st = game.state
    st.pc.append(mon(game))
    pc = PCScene(game)
    game.push(pc)
    press(game, UP, RIGHT)
    assert st.pc.current == 1
    press(game, LEFT, LEFT)
    assert st.pc.current == BOX_COUNT - 1
    press(game, A, DOWN, A, DOWN, DOWN, A)
    assert game.top is pc and st.pc.boxes[-1].wallpaper == 2
    press(game, A, A)
    assert isinstance(game.top, NameEntryScene)
    for _ in range(8):
        press(game, B)
    press(game, A, START, A)
    assert game.top is pc and st.pc.boxes[-1].name == "A"


def test_every_box_screen_draws(game):
    st = game.state
    st.pc.append(mon(game))
    st.pc[0].held_item = "oran-berry"
    pc = PCScene(game)
    game.push(pc)
    surf = pygame.Surface((1024, 768))
    pc.draw(surf)
    press(game, A)
    pc.draw(surf)
    press(game, DOWN, A)
    pc.draw(surf)
    press(game, B, UP)
    pc.draw(surf)


def test_ask_name_names_the_player_the_rival_and_a_gift(game):
    ow = game.top
    ow.start_script([
        {"ask_name": {"for": "player"}},
        {"ask_name": {"for": "rival", "default": "Barry"}},
        {"give_pokemon": {"species": "pidove", "level": 3}},
        {"ask_name": {"for": "pokemon"}},
        {"set_flag": "named"}])
    assert isinstance(game.top, NameEntryScene)
    game.top.draw(pygame.Surface((1024, 768)))
    press(game, START, A)                            # a blank name won't do
    assert isinstance(game.top, NameEntryScene) and not game.state.player_name
    press(game, UP, UP, UP, UP)
    game.top.col = 0
    press(game, A, RIGHT, A, START, A)               # "Ab"
    assert game.state.player_name == "Ab"
    press(game, START, A)                            # blank: the default
    assert fill_text(game, "{player} and {rival}") == "Ab and Barry"
    press(game, DOWN, A, START, A)
    assert game.state.party[-1].nickname == "N"
    assert "named" in game.state.flags
    back = GameState.from_dict(game.data, game.state.to_dict())
    assert back.names == {"rival": "Barry"}


def test_naming_the_player_until_it_is_right(game):
    ow = game.top
    game.state.trainer_id = 42
    ow.start_script([
        {"label": "name"},
        {"ask_name": {"for": "player", "max": 7}},
        {"choice": {"prompt": "{player}, No. {trainer_id}?", "options": [
            {"label": "I'm {player}", "then": []},
            {"label": "NO", "then": [{"goto": "name"}]}]}},
        {"set_flag": "named"}])
    press(game, A, START, A)                         # "A"
    assert isinstance(game.top, ChoiceScene)
    assert game.top.prompt == "A, No. 00042?"
    assert game.top.labels == ["I'm A", "NO"]
    press(game, B)                                   # no: ask again
    assert isinstance(game.top, NameEntryScene) and game.top.text == ""
    press(game, RIGHT, *[A] * 9, START, A)           # seven letters at most
    assert game.state.player_name == "B" + "b" * 6
    press(game, A)
    assert "named" in game.state.flags


def test_text_without_a_name(game):
    assert fill_text(game, "{player} found it!") == "You found it!"
    assert fill_text(game, "Is that {player}?") == "Is that you?"


def test_the_summary_names_the_first_trainer(game):
    st = game.state
    st.player_name, st.trainer_id = "Wren", 7
    own, traded = mon(game), mon(game)
    traded.ot = "Kay"
    assert SummaryScene(game, own).owner() == [("OT", "Wren"), ("ID", "00007")]
    ot, number = SummaryScene(game, traded).owner()
    assert ot == ("OT", "Kay") and len(number[1]) == 5
    assert SummaryScene(game, traded).owner()[1] == number   # always the same
    SummaryScene(game, traded).draw(pygame.Surface((1024, 768)))
