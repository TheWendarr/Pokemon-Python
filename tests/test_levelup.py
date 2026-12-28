"""Growing in battle, a level at a time: the bar, the number, the text, that
level's moves, then the rest of the EXP. And the screen to choose a move on."""
import os
import random
from types import SimpleNamespace

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

import pytest

pytest.importorskip("pygame")

import pygame  # noqa: E402

from pkmn.battle.state import P1, P2, MoveAction  # noqa: E402
from pkmn.core.experience import exp_total  # noqa: E402
from pkmn.core.pokemon import PokemonState, gain_exp, moves_due  # noqa: E402
from pkmn.game.battle_scene import BattleScene  # noqa: E402
from pkmn.game.config import A, B, DOWN, RIGHT, UP  # noqa: E402
from pkmn.game.dialog import wrap_text  # noqa: E402
from pkmn.game.menus.learn import LearnMoveScene, teach  # noqa: E402
from pkmn.game.overworld import OverworldScene  # noqa: E402
from pkmn.game.pixelfont import PixelFont  # noqa: E402
from pkmn.game.scene import Game  # noqa: E402

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")
FOUR = ["quick-attack", "foresight", "endure", "counter"]


@pytest.fixture
def game():
    g = Game(headless=True, seed=5)
    g.daynight = "day"
    g.push(OverworldScene(g))
    yield g
    pygame.quit()


def make(g, species, level, **kw):
    return PokemonState.generate(g.data, species, level,
                                 rng=random.Random(1), **kw)


def press(g, *keys):
    for k in keys:
        g.top.handle(SimpleNamespace(held=set(), pressed={k}))
        g.tick()


def up_to(mon, level, more=0):
    """The EXP that brings it to `level`."""
    return exp_total(mon.species.growth_rate, level) + more - mon.exp


def battle(g, *party, foes=1, fmt="single"):
    g.state.party[:] = party
    b = BattleScene(g, [make(g, "patrat", 5) for _ in range(foes)],
                    wild=foes == 1, format=fmt)
    g.push(b)
    until(b, lambda: b.mode == "menu")
    return b


def until(b, cond, frames=8000):
    """Let the battle play; what each step was and showed, in order."""
    seen, last = [], None
    for _ in range(frames):
        if b.cur is not None and b.cur is not last:
            last = b.cur
            seen.append((last["kind"], " ".join(last.get("lines", ())),
                         b._grown_to(b.eng.active(P1).state)[0]))
        if cond():
            return seen
        b.game.tick()
    raise AssertionError(f"stuck in {b.mode} on {b.cur}")


def give(b, mon, amount):
    b._give_exp(mon, amount, b.eng.active(P2).state)
    b.mode, b.cur = "anim", None


def asked(b):
    return lambda: b.mode == "learn" and b.reveal.done and b.message \
        and b.reveal.lines == b.message


# ── the order in battle ──────────────────────────────────────────────
def test_each_level_shows_its_moves_before_the_rest_of_the_exp(game):
    mon = make(game, "riolu", 13, moves=FOUR)
    mon.current_hp -= 3
    b = battle(game, mon)
    hp, top = mon.current_hp, mon.max_hp
    amount = up_to(mon, 20, 10)                      # 15 and 19 bring a move
    give(b, mon, amount)
    assert mon.level == 20                           # it counts at once
    seen = until(b, asked(b))
    assert [s[:1] + s[2:] for s in seen] == [
        ("text", 13), ("exp", 13), ("levelup", 14), ("text", 14),
        ("exp", 14), ("levelup", 15), ("text", 15), ("teach", 15)]
    assert seen[0][1] == f"Riolu gained {amount} EXP!"
    assert seen[-2][1] == "Riolu grew to Lv15!"
    assert b.message == ["Riolu wants to learn Force Palm!",
                         "Should it forget a move to learn it?"]
    assert b.disp_exp[P1] == 0.0                    # empty again
    level, max_hp, _ = b._grown_to(mon)
    assert level == 15 and top < max_hp < mon.max_hp
    assert b.disp_hp[P1] - hp == max_hp - top        # HP grows along
    game.draw()
    press(game, A)
    assert isinstance(game.top, LearnMoveScene)
    game.draw()
    press(game, RIGHT, A, A)
    assert game.top is b and mon.moves[1].move_id == "force-palm"
    seen = until(b, asked(b))
    assert [t for k, t, _ in seen if k == "text"][:3] == [
        "1, 2, and... poof!", "Riolu forgot Foresight.",
        "And... Riolu learned Force Palm!"]
    assert [k for k, _, _ in seen if k != "text"][:2] == ["exp", "levelup"]
    assert b.message[0] == "Riolu wants to learn Copycat!"
    assert b._grown_to(mon)[0] == 19
    press(game, DOWN, A)                             # NO
    until(b, asked(b))
    assert b.message == ["Give up on learning Copycat?"]
    press(game, B)                                   # on second thoughts
    until(b, asked(b))
    assert b.message[0] == "Riolu wants to learn Copycat!"
    press(game, B)
    until(b, asked(b))
    press(game, A)
    seen = until(b, lambda: b.mode == "menu")
    assert [t for k, t, _ in seen if k == "text"] == [
        "Riolu did not learn Copycat.", "Riolu grew to Lv20!"]
    assert seen[-1][0] == "exp" and b.disp_exp[P1] == b._exp_frac(mon)
    assert not b._behind and b.disp_hp[P1] == mon.current_hp
    assert [m.move_id for m in mon.moves] == [
        "quick-attack", "force-palm", "endure", "counter"]


def test_a_free_slot_is_filled_at_its_level(game):
    mon = make(game, "riolu", 13, moves=FOUR[:3])
    b = battle(game, mon)
    give(b, mon, up_to(mon, 16))
    said = [t for k, t, _ in until(b, lambda: b.mode == "menu") if k == "text"]
    assert said[1:] == ["Riolu grew to Lv14!", "Riolu grew to Lv15!",
                        "Riolu learned Force Palm!", "Riolu grew to Lv16!"]
    assert mon.moves[3].move_id == "force-palm"


def test_without_the_feature_a_full_set_stays(game):
    game.manifest = {**game.manifest, "features": {
        **game.manifest.get("features", {}), "move_replacement": False}}
    mon = make(game, "riolu", 14, moves=FOUR)
    b = battle(game, mon)
    give(b, mon, up_to(mon, 15))
    said = [t for k, t, _ in until(b, lambda: b.mode == "menu") if k == "text"]
    assert said[-1] == "Riolu couldn't learn Force Palm..."


def test_the_bench_grows_without_a_bar(game):
    out, mon = make(game, "tepig", 20), make(game, "riolu", 14, moves=FOUR)
    b = battle(game, out, mon)
    give(b, mon, up_to(mon, 15, 30))
    seen = until(b, asked(b))
    assert [k for k, _, _ in seen] == ["text", "text", "teach"]
    assert b.disp_exp[P1] == b._exp_frac(out)
    press(game, A, UP, A, A)
    until(b, lambda: b.mode == "menu")
    assert mon.moves[0].move_id == "force-palm" and mon.level == 15


def test_both_battlers_of_a_double_have_a_bar_of_their_own(game):
    a = make(game, "riolu", 14)
    c = make(game, "tepig", 14, moves=["tackle"])
    c.exp += up_to(c, 15) // 2
    b = battle(game, a, c, foes=2, fmt="double")
    left, right = (P1, 0), (P1, 1)
    half = b._exp_frac(c)
    assert b.disp_exp == {left: 0.0, right: half} and half > 0.4
    b._give_exp(c, up_to(c, 15, 60), b.eng.actives(P2)[0].state)
    b.mode, b.cur = "anim", None
    bars = [s for s in b.steps if s["kind"] == "exp"]
    assert [(s["key"], s["from"], s["to"]) for s in bars] == [
        (right, half, 1.0), (right, 0.0, b._exp_frac(c))]
    until(b, lambda: b.anim and b.anim["type"] == "exp_fill"
          and b.anim["t"] > 5)
    assert half < b.disp_exp[right] < 1 and b.disp_exp[left] == 0
    game.draw()
    until(b, lambda: b.mode == "menu")
    assert b.disp_exp == {left: 0.0, right: b._exp_frac(c)}


def test_whoever_comes_into_a_double_brings_their_bar(game):
    a, c, d = (make(game, "riolu", 14, moves=FOUR) for _ in range(3))
    d.exp += up_to(d, 15) // 2
    b = battle(game, a, c, d, foes=2, fmt="double")
    b._doubles_switch_pick(2)
    b._commit_doubles(MoveAction("foresight", target_slot=0))
    until(b, lambda: b.mode == "menu")
    assert b.disp_exp[P1, 0] == b._exp_frac(d) > 0.4


def test_a_partners_creature_earns_nothing_and_has_no_bar(game):
    game.state.party[:] = [make(game, "riolu", 14)]
    b = BattleScene(game, [make(game, "patrat", 5) for _ in range(2)],
                    wild=False, format="double",
                    partner={"name": "Ann", "party": "tepig:14"})
    game.push(b)
    until(b, lambda: b.mode == "menu")
    game.draw()
    assert list(b.disp_exp) == [(P1, 0)]


def test_doubles_show_the_level_when_it_is_said(game):
    a, c = make(game, "riolu", 14, moves=FOUR), make(game, "tepig", 14)
    b = battle(game, a, c, foes=2, fmt="double")
    b._give_exp(a, up_to(a, 16), b.eng.actives(P2)[0].state)
    b.mode, b.cur = "anim", None
    assert b._grown_to(a)[0] == 14
    until(b, asked(b))
    assert b._grown_to(a)[0] == 15
    game.draw()
    press(game, B)
    until(b, asked(b))
    press(game, A)
    until(b, lambda: b.mode == "menu")
    assert b._grown_to(a)[0] == 16


def test_the_exp_bar_belongs_to_whoever_is_out(game):
    a, c = make(game, "riolu", 14), make(game, "tepig", 14)
    c.exp += up_to(c, 15) // 2
    b = battle(game, a, c)
    assert b.disp_exp[P1] == 0.0
    b._party_switch(1)
    until(b, lambda: b.mode == "menu")
    assert b.disp_exp[P1] == b._exp_frac(c) > 0.4


def test_a_move_chosen_on_the_way_can_make_it_evolve(game):
    mon = make(game, "aipom", 31, moves=["scratch", "tail-whip", "swift",
                                         "screech"])
    b = battle(game, mon)
    b.eng.active(P2).state.current_hp = 1
    mon.exp += up_to(mon, 32) - 1                    # Double Hit at 32
    b._submit(MoveAction("swift"))
    until(b, asked(b))
    press(game, A, A, A)
    until(b, lambda: game.top is not b or b.mode == "done")
    assert mon.move_slot("double-hit")
    assert type(game.top).__name__ == "EvolutionScene"


# ── moves covered up by Transform and Mimic ──────────────────────────
def test_transform_leaves_its_own_moves_to_choose_from(game):
    mon = make(game, "riolu", 14, moves=FOUR)
    b = battle(game, mon)
    me = b.eng.active(P1)
    me.transform_into(b.eng.active(P2))
    give(b, mon, up_to(mon, 15))
    until(b, asked(b))
    press(game, A)
    assert [s.move_id for s in game.top.slots] == FOUR
    press(game, A, A)
    assert "force-palm" not in [s.move_id for s in mon.moves]
    me.revert()
    assert [s.move_id for s in mon.moves] == ["force-palm", *FOUR[1:]]


def test_mimic_is_itself_again_on_the_screen(game):
    mon = make(game, "riolu", 14, moves=["mimic", *FOUR[1:]])
    b = battle(game, mon)
    me, slot = b.eng.active(P1), mon.moves[0]
    me.vol.mimicked = (slot, slot.move_id, slot.pp, slot.pp_max)
    slot.move_id = "tackle"
    assert [s.move_id for s in me.own_moves()][0] == "mimic"
    give(b, mon, up_to(mon, 15))
    until(b, asked(b))
    press(game, A, A, A)
    me.revert()
    assert [s.move_id for s in mon.moves] == ["force-palm", *FOUR[1:]]


# ── the screen ───────────────────────────────────────────────────────
def test_the_screen_goes_over_all_five_and_asks_first(game):
    mon, got = make(game, "riolu", 15, moves=FOUR), []
    game.push(LearnMoveScene(game, mon, "force-palm", got.append))
    s = game.top
    seen = []
    for key in (RIGHT, DOWN, DOWN, UP, UP, UP):
        seen.append(s.shown(s.cursor)[0].id)
        s.draw(game.canvas)
        press(game, key)
    assert seen == ["quick-attack", "foresight", "counter", "force-palm",
                    "endure", "quick-attack"]
    press(game, A)
    assert s.sure == 0
    s.draw(game.canvas)
    press(game, DOWN, A)                             # NO: still choosing
    assert game.top is s and s.sure is None and not got
    press(game, B)                                   # give the new one up?
    assert s.on_new and s.sure == 0
    press(game, B)
    assert game.top is s
    press(game, B, A)
    assert game.top is not s and got == [None]
    assert [m.move_id for m in mon.moves] == FOUR    # the caller's to change


def test_a_level_from_a_candy_asks_too(game):
    mon, got = make(game, "riolu", 15, moves=FOUR), []
    teach(game, mon, "force-palm", got.append, ask=True)
    assert "wants to learn Force Palm" in game.top.prompt
    press(game, B)                                   # NO
    assert "Give up" in game.top.prompt
    press(game, B)                                   # NO
    press(game, A)
    assert isinstance(game.top, LearnMoveScene)
    press(game, A, A)
    while not got:
        press(game, A)
    assert got == [True] and mon.moves[0].move_id == "force-palm"


def test_every_description_fits_and_can_be_drawn(game):
    font, room = PixelFont(4), (256 - 12 - 16) * 4
    for name in os.listdir("game/data/moves"):
        move = game.data.move(name[:-5])
        assert move.short_effect, name
        assert len(wrap_text(font, move.short_effect, room)) <= 3, name
    assert font.size("it’s") == font.size("it's")


# ── the EXP itself ───────────────────────────────────────────────────
def test_gain_exp_can_leave_the_moves_to_the_caller(game):
    a, c = (make(game, "riolu", 13, moves=FOUR[:3]) for _ in range(2))
    amount = up_to(a, 16)
    left, full = gain_exp(a, game.data, amount, learn=False), \
        gain_exp(c, game.data, amount)
    assert left["levels"] == full["levels"] == [14, 15, 16]
    assert left["hp"][-1] == full["hp"][-1] == (a.current_hp, a.max_hp)
    assert not left["moves"] and full["moves"] == ["force-palm"]
    assert (a.stats, a.friendship) == (c.stats, c.friendship)
    assert moves_due(a, game.data, 15) == ["force-palm"]
    assert moves_due(c, game.data, 15) == []
