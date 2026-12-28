"""Moves with something of their own (pkmn/battle/special.py), moves that
need the rest of the turn, and moves on several targets."""
import json
import os
import random

import pytest

from pkmn.battle.damage import matchup, power_of
from pkmn.battle.engine import BattleEngine, Phase
from pkmn.battle.events import E
from pkmn.battle.passives import retyped
from pkmn.battle.special import HIDDEN_TYPES, NATURAL_GIFT, hidden_power
from pkmn.battle.state import P1, P2, MoveAction, SwitchAction
from pkmn.battle.tactics import TrainerAI
from pkmn.cli.battle_demo import format_event
from pkmn.data.repository import GameData

from .conftest import MaxRoll, NoChance

pytestmark = pytest.mark.skipif(not os.path.exists("game/data/species"),
                                reason="needs the generated dataset")


class Fair(NoChance):
    """Nothing out of the ordinary: moves of 60% and more hit, side
    effects below that don't happen."""

    def randint(self, a, b):
        return 60 if (a, b) == (1, 100) else super().randint(a, b)


@pytest.fixture(scope="module")
def data():
    return GameData("game/data")


@pytest.fixture
def fight(data, make_mon):
    """fight((species, moves...), (species, moves...), ...): singles; the
    first is ours, the second the foe's, `bench` / `foes` more of each."""
    def mon(spec, **kw):
        name, *moves = spec
        m = make_mon(name, 50, moves=moves or ["splash"], **kw)
        m.held_item, m.ability = None, None
        return m

    def start(me, foe, bench=(), foes=(), rng=None, format="single", **kw):
        return BattleEngine(
            data, [mon(me)] + [mon(b) for b in bench],
            [mon(foe)] + [mon(f) for f in foes],
            rng=rng or Fair(), format=format, **kw)
    start.mon = mon
    return start


def go(eng, *moves, foe="splash"):
    """One turn; more moves for more battlers in a double."""
    def acts(names):
        return [m if not isinstance(m, str) else MoveAction(m) for m in names]
    foe = [foe] if isinstance(foe, (str, SwitchAction, MoveAction)) else foe
    if eng.format == "double":
        return eng.submit_turn(acts(moves), acts(list(foe) * (3 - len(foe))))
    return eng.submit_turn(acts(moves)[0], acts(foe)[0])


def hurt(events, side=P2):
    return sum(e.data["amount"] for e in events
               if e.type == E.DAMAGE and e.side == side)


def has(events, kind, side=None):
    return any(e.type == kind and (side is None or e.side == side)
               for e in events)


def power(eng, move):
    move = retyped(eng.active(P1), eng.data.move(move), eng.weather)
    return power_of(eng.active(P1), eng.active(P2), move, eng.weather)


# ── moves that did no damage ─────────────────────────────────────────
def test_beat_up_counts_who_is_fit(fight):
    eng = fight(("sneasel", "beat-up"), ("snorlax",),
                bench=[("machamp",), ("abra",)])
    eng.parties[P1][2].status = "burn"
    ev = go(eng, "beat-up")
    hits = [e for e in ev if e.type == E.DAMAGE and e.side == P2]
    assert len(hits) == 2 and hits[1].data["amount"] > hits[0].data["amount"]


def test_bide_waits_two_turns_and_pays_back_double(fight):
    eng = fight(("snorlax", "bide"), ("steelix", "tackle", "splash"))
    go(eng, "bide", foe="splash")
    assert eng.legal_actions(P1) == [MoveAction("bide")]
    took = hurt(go(eng, "bide", foe="tackle"), P1)
    ev = go(eng, "bide")
    assert hurt(ev) == 2 * took > 0 and eng.active(P1).vol.rampage_move is None
    eng = fight(("snorlax", "bide"), ("machop",))
    go(eng, "bide"), go(eng, "bide")
    assert has(go(eng, "bide"), E.MOVE_FAILED)


def test_endeavor_final_gambit_and_psywave(fight):
    eng = fight(("rattata", "endeavor"), ("snorlax",))
    eng.active(P1).state.current_hp = 5
    go(eng, "endeavor")
    assert eng.active(P2).current_hp == 5
    assert has(go(eng, "endeavor"), E.MOVE_FAILED)
    eng = fight(("lucario", "final-gambit"), ("snorlax",), bench=[("abra",)])
    hp = eng.active(P1).current_hp
    ev = go(eng, "final-gambit")
    assert hurt(ev) == hp and eng.active(P1).fainted
    eng = fight(("lucario", "final-gambit"), ("gengar",))
    assert not has(go(eng, "final-gambit"), E.FAINT)
    eng = fight(("abra", "psywave"), ("snorlax",))
    assert hurt(go(eng, "psywave")) == 25          # half its level, at worst


def test_fling_throws_what_it_holds(fight):
    eng = fight(("snorlax", "fling"), ("machop",))
    assert has(go(eng, "fling"), E.MOVE_FAILED)
    me, foe = eng.active(P1), eng.active(P2)
    me.state.held_item = "iron-ball"
    assert power(eng, "fling") == 130
    assert hurt(go(eng, "fling")) > 0 and me.state.held_item is None
    me.state.held_item = "flame-orb"
    go(eng, "fling")
    assert foe.status == "burn"
    foe.status, foe.state.current_hp = "poison", 1 + foe.max_hp // 2
    me.state.held_item = "lum-berry"
    ev = go(eng, "fling")
    assert foe.status is None and has(ev, E.STATUS_CURED, P2)


def test_natural_gift_has_a_type_and_power_for_every_berry(data, fight):
    assert set(NATURAL_GIFT) == set(data.berry_ids())
    eng = fight(("snorlax", "natural-gift"), ("charizard",))
    eng.active(P1).state.held_item = "wacan-berry"
    ev = go(eng, "natural-gift")
    used = next(e for e in ev if e.type == E.MOVE_USED and e.side == P1)
    assert used.data["type"] == "electric" and hurt(ev) > 0
    assert has(go(eng, "natural-gift"), E.MOVE_FAILED)


def test_magnitude_and_present_roll_once(fight):
    class Roll(Fair):
        twenty = 20

        def randint(self, a, b):
            return self.twenty if (a, b) == (1, 20) else super().randint(a, b)
    rng = Roll()
    eng = fight(("golem", "magnitude", "present"), ("snorlax",), rng=rng)
    ev = go(eng, "magnitude")
    assert "Magnitude 10!" in [format_event(e) for e in ev]
    strong = hurt(ev)
    rng.twenty = 1
    assert 0 < hurt(go(eng, "magnitude")) < strong / 5
    foe = eng.active(P2)
    foe.state.current_hp = 10
    rng.twenty = 20
    go(eng, "present")
    assert foe.current_hp == 10 + foe.max_hp // 4


def test_metal_burst(fight):
    eng = fight(("bastiodon", "metal-burst"), ("alakazam", "psychic"))
    ev = go(eng, "metal-burst", foe="psychic")
    assert hurt(ev) == int(hurt(ev, P1) * 1.5)
    eng = fight(("bastiodon", "metal-burst"), ("alakazam",))
    assert has(go(eng, "metal-burst"), E.MOVE_FAILED)


def test_stockpile_spit_up_and_swallow(fight):
    eng = fight(("swalot", "stockpile", "spit-up", "swallow"), ("snorlax",))
    me = eng.active(P1)
    assert has(go(eng, "spit-up"), E.MOVE_FAILED)
    for _ in range(3):
        go(eng, "stockpile")
    assert me.vol.stockpile == 3 and me.stages["defense"] == 3
    assert has(go(eng, "stockpile"), E.MOVE_FAILED)
    assert power(eng, "spit-up") == 300 and hurt(go(eng, "spit-up")) > 0
    assert me.vol.stockpile == 0 and me.stages["defense"] == 0
    go(eng, "stockpile"), go(eng, "stockpile")
    me.state.current_hp = 1
    go(eng, "swallow")
    assert me.current_hp == 1 + me.max_hp // 2


def test_trump_card_and_hidden_power(fight):
    eng = fight(("eevee", "trump-card"), ("snorlax",))
    slot = eng.active(P1).state.moves[0]
    slot.pp = 1
    assert power(eng, "trump-card") == 200         # what the AI sees
    last = hurt(go(eng, "trump-card"))
    slot.pp = 9
    assert last > 4 * hurt(go(eng, "trump-card"))
    full = dict.fromkeys(("hp", "attack", "defense", "speed",
                          "special_attack", "special_defense"), 31)
    assert hidden_power(full) == ("dark", 70)
    # the well-known spreads
    assert hidden_power({**full, "attack": 30, "special_attack": 30}) \
        [0] == HIDDEN_TYPES[(63 - 2 - 16) * 15 // 63]
    assert hidden_power({**full, "attack": 30, "defense": 30}) == ("ice", 70)
    assert hidden_power(dict.fromkeys(full, 0)) == ("fighting", 30)


# ── power by circumstance ────────────────────────────────────────────
def test_doubled_power(fight):
    eng = fight(("snorlax",), ("machop",))
    me, foe = eng.active(P1), eng.active(P2)
    base = {m: power(eng, m) for m in (
        "facade", "brine", "venoshock", "hex", "smelling-salts",
        "wake-up-slap", "stomp", "acrobatics", "eruption")}
    assert base["acrobatics"] == 110 and base["eruption"] == 150
    me.status, foe.status = "burn", "poison"
    foe.state.current_hp //= 2
    foe.vol.minimized = True
    me.state.held_item = "leftovers"
    me.state.current_hp //= 2
    for m in ("facade", "brine", "venoshock", "hex", "stomp"):
        assert power(eng, m) == 2 * base[m], m
    assert power(eng, "acrobatics") == 55 and power(eng, "eruption") <= 75
    foe.status = "sleep"
    assert power(eng, "wake-up-slap") == 2 * base["wake-up-slap"]
    me.stages["attack"] = 2
    assert power(eng, "stored-power") == 60


def test_payback_revenge_and_assurance(fight):
    def dealt(move, mine, theirs, answer):
        eng = fight((mine, move), (theirs, "tackle", "splash", "flare-blitz"))
        return hurt(go(eng, move, foe=answer))
    slow, quick = dealt("payback", "snorlax", "machop", "splash"), \
        dealt("payback", "jolteon", "machop", "splash")
    assert slow > quick
    assert dealt("avalanche", "snorlax", "machop", "tackle") \
        > 1.8 * dealt("avalanche", "snorlax", "machop", "splash")
    a = fight(("snorlax", "assurance"), ("machop", "take-down", "splash"))
    b = fight(("snorlax", "assurance"), ("machop", "take-down", "splash"))
    assert hurt(go(a, "assurance", foe="take-down")) \
        > 1.8 * hurt(go(b, "assurance"))


def test_moves_that_build_up(fight):
    eng = fight(("scizor", "fury-cutter", "splash"), ("wobbuffet",))
    first, second = hurt(go(eng, "fury-cutter")), hurt(go(eng, "fury-cutter"))
    assert second > 1.7 * first
    go(eng, "splash")
    assert hurt(go(eng, "fury-cutter")) == first
    eng = fight(("golem", "rollout", "defense-curl"), ("steelix",))
    dealt = [hurt(go(eng, "rollout"))]
    while eng.active(P1).vol.rampage_move:
        assert eng.legal_actions(P1) == [MoveAction("rollout")]
        dealt.append(hurt(go(eng, "rollout")))
    assert len(dealt) == 5 and dealt == sorted(dealt)
    go(eng, "defense-curl")
    assert power(eng, "rollout") == 60
    eng = fight(("hitmontop", "triple-kick"), ("steelix",))
    hits = [e.data["amount"] for e in go(eng, "triple-kick")
            if e.type == E.DAMAGE]
    assert hits == sorted(hits) and len(set(hits)) == 3


def test_whose_stats_count(fight):
    def dealt(move, tweak):
        eng = fight(("mew", move), ("snorlax",))
        tweak(eng.active(P1), eng.active(P2))
        return hurt(go(eng, move))

    def none(me, foe): pass
    assert dealt("psyshock", lambda m, f: f.stages.update(special_defense=6)) \
        == dealt("psyshock", none) > dealt(
            "psyshock", lambda m, f: f.stages.update(defense=6))
    assert dealt("foul-play", lambda m, f: f.stages.update(attack=6)) \
        > 2 * dealt("foul-play", lambda m, f: m.stages.update(attack=6))
    assert dealt("sacred-sword", lambda m, f: f.stages.update(defense=6)) \
        == dealt("sacred-sword", none)
    eng = fight(("machop", "storm-throw"), ("snorlax",))
    assert any(e.data.get("crit") for e in go(eng, "storm-throw"))


# ── when they fail ───────────────────────────────────────────────────
def test_moves_with_a_condition(fight):
    eng = fight(("mew", "fake-out", "dream-eater", "snore", "last-resort"),
                ("snorlax", "splash"))
    me, foe = eng.active(P1), eng.active(P2)
    assert has(go(eng, "last-resort"), E.MOVE_FAILED)
    assert has(go(eng, "fake-out"), E.MOVE_FAILED)          # the second turn
    assert has(go(eng, "dream-eater"), E.MOVE_FAILED)
    foe.status, foe.vol.sleep_turns = "sleep", 3
    me.state.current_hp //= 2
    assert has(go(eng, "dream-eater"), E.DRAIN)
    assert has(go(eng, "snore"), E.MOVE_FAILED)
    assert not has(go(eng, "last-resort"), E.MOVE_FAILED)
    me.status, me.vol.sleep_turns = "sleep", 3
    assert hurt(go(eng, "snore")) > 0
    eng = fight(("mew", "fake-out"), ("snorlax", "tackle"))
    assert has(go(eng, "fake-out", foe="tackle"), E.FLINCHED, P2)


def test_sucker_punch_and_focus_punch(fight):
    eng = fight(("absol", "sucker-punch"), ("jolteon", "tackle", "splash"))
    assert hurt(go(eng, "sucker-punch", foe="tackle")) > 0
    assert has(go(eng, "sucker-punch"), E.MOVE_FAILED)
    eng = fight(("machop", "focus-punch"), ("snorlax", "tackle", "splash"))
    ev = go(eng, "focus-punch", foe="tackle")
    assert "Machop lost its focus!" in [format_event(e) for e in ev]
    assert hurt(go(eng, "focus-punch")) > 0


def test_high_jump_kick_crashes(fight):
    eng = fight(("hitmonlee", "high-jump-kick"), ("gengar",))
    me = eng.active(P1)
    go(eng, "high-jump-kick")
    assert me.current_hp == me.max_hp - me.max_hp // 2


# ── what they do besides ─────────────────────────────────────────────
def test_moves_after_an_item(fight):
    eng = fight(("mew", "knock-off", "thief", "pluck", "incinerate"),
                ("snorlax", "thief", "splash"))
    me, foe = eng.active(P1), eng.active(P2)
    foe.state.held_item = "leftovers"
    go(eng, "knock-off")
    assert foe.state.held_item is None
    foe.state.held_item = "leftovers"
    go(eng, "thief")
    assert (me.state.held_item, foe.state.held_item) == ("leftovers", None)
    foe.state.held_item, me.state.current_hp = "sitrus-berry", 20
    go(eng, "pluck", foe="thief")               # it can't steal what it ate
    assert foe.state.held_item == "leftovers" and me.current_hp > 20
    foe.state.held_item = "oran-berry"
    go(eng, "incinerate")
    assert foe.state.held_item is None
    foe.state.held_item, foe.vol.ability_override = "leftovers", "sticky-hold"
    go(eng, "knock-off")
    assert foe.state.held_item == "leftovers"


def test_what_foes_take_comes_back_after_the_battle(fight):
    eng = fight(("abra",), ("snorlax", "thief"))
    abra = eng.active(P1)
    abra.state.held_item, abra.state.current_hp = "leftovers", 1
    abra.vol.endured = False
    go(eng, "splash", foe="thief")
    assert eng.over and eng.active(P2).state.held_item == "leftovers"
    assert abra.state.held_item == "leftovers"


def test_cures_and_clears(fight):
    eng = fight(("mew", "smelling-salts", "clear-smog", "brick-break",
                 "rapid-spin"), ("snorlax", "reflect", "splash"))
    me, foe = eng.active(P1), eng.active(P2)
    foe.status = "paralysis"
    go(eng, "smelling-salts")
    assert foe.status is None
    foe.stages["attack"] = 4
    go(eng, "clear-smog")
    assert foe.stages["attack"] == 0
    go(eng, "rapid-spin", foe="reflect")
    assert eng.sides[P2].reflect and me.stages["speed"] == 0
    go(eng, "brick-break")
    assert not eng.sides[P2].reflect
    eng.sides[P1].spikes = 2
    go(eng, "rapid-spin")
    assert eng.sides[P1].spikes == 0


def test_smack_down_and_roost(fight):
    eng = fight(("golem", "smack-down", "earthquake"),
                ("skarmory", "roost", "splash"))
    foe = eng.active(P2)
    assert has(go(eng, "earthquake"), E.MOVE_IMMUNE)
    foe.state.current_hp //= 2
    foe.stages["speed"] = 6
    assert hurt(go(eng, "earthquake", foe="roost")) > 0      # on the ground
    foe.state.current_hp = foe.max_hp
    assert has(go(eng, "earthquake"), E.MOVE_IMMUNE)
    go(eng, "smack-down")
    assert hurt(go(eng, "earthquake")) > 0


def test_lifted_immunities_give_full_damage(data, fight):
    eng = fight(("machamp", "karate-chop"), ("gengar",))
    me, foe = eng.active(P1), eng.active(P2)
    move = data.move("karate-chop")
    assert matchup(data, me, foe, move) == 0
    foe.vol.foresight_active = True
    assert matchup(data, me, foe, move) == 0.5
    assert hurt(go(eng, "karate-chop")) > 5


def test_rage_uproar_and_charge(fight):
    eng = fight(("mew", "rage", "charge", "thunderbolt"),
                ("snorlax", "tackle", "splash", "rest"))
    me = eng.active(P1)
    go(eng, "rage", foe="tackle")
    assert me.stages["attack"] == 1
    plain = hurt(go(eng, "thunderbolt"))
    go(eng, "charge")
    assert hurt(go(eng, "thunderbolt")) > 1.8 * plain
    assert abs(hurt(go(eng, "thunderbolt")) - plain) <= 1
    eng = fight(("mew", "uproar"), ("snorlax", "rest"))
    foe = eng.active(P2)
    foe.state.current_hp //= 3
    for _ in range(3):
        go(eng, "uproar", foe="rest")
        assert foe.status is None
    assert eng.active(P1).vol.rampage_move is None


def test_healing_by_weather_and_memento(fight):
    def back(weather):
        eng = fight(("mew", "synthesis"), ("snorlax",))
        me = eng.active(P1)
        me.state.current_hp = 1
        eng.raw_weather, eng.weather_turns = weather, 5
        go(eng, "synthesis")
        return round((me.current_hp - 1) / me.max_hp, 2)
    assert (back(None), back("sun"), back("rain")) == (0.5, 0.66, 0.25) \
        or (back(None), back("sun"), back("rain")) == (0.5, 0.67, 0.25)
    eng = fight(("mew", "memento"), ("snorlax",), bench=[("abra",)])
    go(eng, "memento")
    assert eng.active(P1).fainted and eng.active(P2).stages["attack"] == -2


def test_terrain(fight):
    eng = fight(("mew", "nature-power", "secret-power", "camouflage"),
                ("snorlax",), rng=MaxRoll())
    ev = go(eng, "nature-power")
    assert [e.data["move_id"] for e in ev if e.type == E.MOVE_USED][1] \
        == "tri-attack"
    eng.active(P2).status = None
    eng.terrain = "snow"
    go(eng, "camouflage")
    assert tuple(eng.active(P1).types) == ("ice",)
    go(eng, "secret-power")
    assert eng.active(P2).status == "freeze"


def test_future_sight_arrives_two_turns_later(fight):
    eng = fight(("mew", "future-sight", "splash"), ("machop",),
                foes=[("snorlax",)])
    assert hurt(go(eng, "future-sight")) == 0
    assert has(go(eng, "future-sight"), E.MOVE_FAILED)
    ev = go(eng, "splash", foe=SwitchAction(1))
    assert hurt(ev) > 0                              # whoever stands there


def test_shadow_force_and_sky_drop(fight):
    eng = fight(("giratina", "shadow-force"), ("machop", "tackle", "protect"))
    assert has(go(eng, "shadow-force", foe="tackle"), E.MOVE_MISSED, P2)
    assert hurt(go(eng, "shadow-force", foe="protect")) > 0
    eng = fight(("mew", "sky-drop"), ("machop", "tackle"), foes=[("abra",)])
    ev = go(eng, "sky-drop", foe="tackle")
    assert hurt(ev, P1) == 0
    assert not any(isinstance(a, SwitchAction) for a in eng.legal_actions(P2))
    assert hurt(go(eng, "sky-drop", foe="tackle")) > 0
    assert hurt(go(eng, "sky-drop", foe="tackle"), P1) == 0


def test_mimic_lasts_while_it_stays(fight):
    eng = fight(("mew", "mimic"), ("jolteon", "thunderbolt", "splash"),
                bench=[("abra",)])
    mew = eng.active(P1)
    go(eng, "mimic", foe="thunderbolt")
    assert mew.moves[0].move_id == "thunderbolt" and mew.moves[0].pp == 5
    go(eng, SwitchAction(1))
    assert mew.moves[0].move_id == "mimic"


# ── leaving in the middle of a turn ──────────────────────────────────
def test_u_turn_lets_the_trainer_choose(fight):
    eng = fight(("ninjask", "u-turn"), ("snorlax", "tackle"),
                bench=[("abra",), ("steelix",)])
    ev = go(eng, "u-turn", foe="tackle")
    assert eng.phase == Phase.WAITING_REPLACEMENT
    assert eng.pending_replacements == {P1} and hurt(ev) > 0
    assert has(ev, E.SWITCH_OUT, P1) and hurt(ev, P1) == 0
    rest = eng.submit_replacement(P1, 2)
    assert eng.active(P1).name == "Steelix" and hurt(rest, P1) > 0
    assert eng.phase == Phase.WAITING_ACTIONS
    eng = fight(("ninjask", "u-turn"), ("snorlax",))
    go(eng, "u-turn")                               # nobody to go to
    assert eng.phase == Phase.WAITING_ACTIONS


def test_baton_pass_hands_on_the_boosts(fight):
    eng = fight(("ninjask", "baton-pass"), ("snorlax", "splash"),
                bench=[("abra",), ("steelix",)])
    me = eng.active(P1)
    me.stages["attack"], me.vol.substitute_hp = 4, 20
    go(eng, "baton-pass")
    eng.submit_replacement(P1, 1)
    new = eng.active(P1)
    assert new.name == "Abra" and new.stages["attack"] == 4
    assert new.vol.substitute_hp == 20 and me.stages["attack"] == 0


def test_pursuit_strikes_whoever_leaves(fight):
    eng = fight(("absol", "pursuit"), ("abra", "splash"), foes=[("snorlax",)])
    ev = go(eng, "pursuit", foe=SwitchAction(1))
    assert has(ev, E.FAINT, P2) and not has(ev, E.SWITCH_OUT)
    eng = fight(("absol", "pursuit"), ("snorlax", "splash"), foes=[("abra",)])
    ev = go(eng, "pursuit", foe=SwitchAction(1))
    kinds, left = [e.type for e in ev], hurt(ev)
    assert kinds.index(E.DAMAGE) < kinds.index(E.SWITCH_OUT)
    eng = fight(("absol", "pursuit"), ("snorlax", "splash"), foes=[("abra",)])
    assert left > 1.8 * hurt(go(eng, "pursuit")) > 0


def test_me_first(fight):
    eng = fight(("jolteon", "me-first"), ("snorlax", "body-slam", "splash"))
    ev = go(eng, "me-first", foe="body-slam")
    assert [e.data["move_id"] for e in ev if e.type == E.MOVE_USED] \
        == ["me-first", "body-slam", "body-slam"]
    assert has(go(eng, "me-first"), E.MOVE_FAILED)


# ── double battles ───────────────────────────────────────────────────
@pytest.fixture
def pairs(fight):
    def start(a, b, c=("snorlax",), d=("steelix",), **kw):
        return fight(a, c, bench=[b], foes=[d], format="double", **kw)
    return start


def test_spread_moves_hit_both_foes(pairs):
    eng = pairs(("golem", "rock-slide", "growl"), ("abra",))
    ev = go(eng, "rock-slide", "splash")
    hit = {e.slot for e in ev if e.type == E.DAMAGE and e.side == P2}
    assert hit == {0, 1} and hurt(ev, P1) == 0
    assert sorted(e.data["move_id"] for e in ev if e.type == E.MOVE_USED
                  and e.side == P1) == ["rock-slide", "splash"]  # said once
    go(eng, "growl", "splash")
    assert [b.stages["attack"] for b in eng.actives(P2)] == [-1, -1]


def test_spread_power_drops_only_with_company(pairs):
    eng = pairs(("golem", "rock-slide"), ("abra",))
    two = [e.data["amount"] for e in go(eng, "rock-slide", "splash")
           if e.type == E.DAMAGE][0]
    eng = pairs(("golem", "rock-slide"), ("abra",))
    eng.actives(P2)[1].state.current_hp = 0
    one = hurt(go(eng, "rock-slide", "splash"))
    assert 1.2 < one / two < 1.45


def test_explosion_reaches_everyone(pairs):
    eng = pairs(("golem", "explosion"), ("steelix",), ("snorlax",),
                ("skarmory",))
    ev = go(eng, "explosion", "splash")
    assert {(e.side, e.slot) for e in ev if e.type == E.DAMAGE} \
        == {(P2, 0), (P2, 1), (P1, 1)}
    assert eng.actives(P1)[0].fainted


def test_helping_hand_and_follow_me(pairs):
    eng = pairs(("machop", "karate-chop"), ("jolteon", "helping-hand", "splash"))
    helped = hurt(go(eng, MoveAction("karate-chop", 0), "helping-hand"))
    eng = pairs(("machop", "karate-chop"), ("jolteon", "helping-hand", "splash"))
    assert helped > 1.4 * hurt(go(eng, MoveAction("karate-chop", 0), "splash"))
    eng = pairs(("abra",), ("clefable", "follow-me"), ("snorlax", "tackle"),
                ("steelix", "tackle"))
    ev = go(eng, "splash", "follow-me", foe=(MoveAction("tackle", 0),))
    assert {e.slot for e in ev if e.type == E.DAMAGE} == {1}


def test_guards_for_the_whole_side(pairs):
    eng = pairs(("abra", "splash"), ("hitmontop", "wide-guard", "quick-guard"),
                ("golem", "rock-slide"), ("rattata", "quick-attack"))
    ev = go(eng, "splash", "wide-guard",
            foe=(MoveAction("rock-slide"), MoveAction("quick-attack", 0)))
    assert {e.slot for e in ev if e.type == E.DAMAGE} == {0}
    assert hurt(ev, P1) > 0 and has(ev, E.PROTECTED, P1)


def test_after_you_and_quash(pairs):
    def order(ev):
        return [e.data["pokemon"] for e in ev if e.type == E.MOVE_USED]
    eng = pairs(("jolteon", "after-you", "quash"), ("shuckle",),
                ("snorlax",), ("machop",))
    # the partner is the target only when aimed at: it helps a foe here
    ev = go(eng, MoveAction("after-you", 0), "splash")
    assert order(ev)[:2] == ["Jolteon", "Snorlax"]
    ev = go(eng, MoveAction("quash", 1), "splash")
    assert order(ev)[-1] == "Machop"


def test_pledges_combine(pairs):
    eng = pairs(("charizard", "fire-pledge"), ("venusaur", "grass-pledge"))
    ev = go(eng, MoveAction("fire-pledge", 0), MoveAction("grass-pledge", 0))
    used = [e for e in ev if e.type == E.DAMAGE and e.side == P2]
    assert len(used) == 1 and eng.sides[P2].sea_of_fire > 0
    assert has(ev, E.STATUS_DAMAGE, P2)


def test_u_turn_in_a_double(fight):
    eng = fight(("steelix",), ("snorlax", "tackle"),
                bench=[("ninjask", "u-turn"), ("abra",)],
                foes=[("machop", "tackle")], format="double")
    go(eng, "splash", MoveAction("u-turn", 0),
       foe=(MoveAction("tackle", 1),))
    assert eng.pending_replacements == {(P1, 1)}
    rest = eng.submit_replacement(P1, 2, slot=1)
    assert [b.name for b in eng.actives(P1)] == ["Steelix", "Abra"]
    assert {e.slot for e in rest if e.type == E.DAMAGE} <= {1}
    assert eng.phase in (Phase.WAITING_ACTIONS, Phase.WAITING_REPLACEMENT)


# ── Ally Switch ──────────────────────────────────────────────────────
def test_ally_switch_puts_the_partner_in_the_way(fight):
    eng = fight(("abra", "ally-switch"), ("snorlax", "tackle"),
                bench=[("steelix", "splash"), ("machop",)],
                foes=[("machop",)], format="double")
    abra, steelix = eng.actives(P1)
    ev = go(eng, "ally-switch", "splash", foe=(MoveAction("tackle", 0), "splash"))
    assert eng.actives(P1) == [steelix, abra] and eng.active(P1) is steelix
    swap = next(e for e in ev if e.type == E.SWAPPED)
    assert (swap.side, swap.slot, swap.data["from"]) == (P1, 1, 0)
    assert format_event(swap) == "Abra and Steelix switched places!"
    hits = [e for e in ev if e.type == E.DAMAGE]     # aimed at Abra's place
    assert [(e.slot, e.data["pokemon"]) for e in hits] == [(0, "Steelix")]
    assert abra.current_hp == abra.max_hp
    # from the other place, and everyone keeps their own turn and moves
    ev = go(eng, "splash", "ally-switch", foe=(MoveAction("tackle", 0), "splash"))
    assert eng.actives(P1) == [abra, steelix] and eng.active(P1) is abra
    assert [e.data["pokemon"] for e in ev if e.type == E.DAMAGE] == ["Abra"]
    assert [e.data["pokemon"] for e in ev if e.type == E.MOVE_USED
            and e.side == P1] == ["Abra", "Steelix"]
    assert abra.state.move_slot("ally-switch").pp \
        == abra.state.move_slot("ally-switch").pp_max - 2


def test_ally_switch_moves_only_those_who_stand_there(fight):
    """A foresight stays with the place, boosts go along, and a fallen
    battler is replaced where it fell."""
    eng = fight(("abra", "ally-switch"), ("natu", "future-sight", "tackle"),
                bench=[("steelix", "splash"), ("machop",)],
                foes=[("machop",)], format="double")
    abra, steelix = eng.actives(P1)
    abra.stages["speed"] = 2
    go(eng, "ally-switch", "splash",
       foe=(MoveAction("future-sight", 1), "splash"))
    assert set(eng.sides[P1].future) == {1} and abra.stages["speed"] == 2
    abra.state.current_hp = 1
    go(eng, "splash", "ally-switch", foe=(MoveAction("tackle", 0), "splash"))
    assert abra.fainted and eng.pending_replacements == {(P1, 0)}
    eng.submit_replacement(P1, 2, slot=0)
    assert [b.name for b in eng.actives(P1)] == ["Machop", "Steelix"]


def test_ally_switch_needs_a_partner_of_ones_own(fight):
    eng = fight(("abra", "ally-switch"), ("snorlax",))
    assert has(go(eng, "ally-switch"), E.MOVE_FAILED, P1)       # a single
    eng = fight(("abra", "ally-switch"), ("snorlax",),
                bench=[("steelix",)], foes=[("machop",)], format="double")
    eng.actives(P1)[1].state.current_hp = 0
    ev = go(eng, "ally-switch", "splash")
    assert has(ev, E.MOVE_FAILED, P1) and not has(ev, E.SWAPPED)
    eng = fight(("abra", "ally-switch"), ("snorlax",),
                bench=[("steelix",)], foes=[("machop",)], format="double",
                owners={P1: [0, 1]})                # another trainer's
    ev = go(eng, "ally-switch", "splash")
    assert has(ev, E.MOVE_FAILED, P1) and not has(ev, E.SWAPPED)


def test_ally_switch_comes_before_most_moves_but_not_before_fake_out(
        fight, data):
    assert data.move("ally-switch").priority == 1             # +2 from Gen 7
    eng = fight(("mew", "ally-switch"), ("snorlax", "fake-out"),
                bench=[("steelix",)], foes=[("machop",)], format="double")
    ev = go(eng, "ally-switch", "splash",
            foe=(MoveAction("fake-out", 0), "splash"))
    assert has(ev, E.FLINCHED, P1) and not has(ev, E.SWAPPED)


# ── the trainer's view, and the data ─────────────────────────────────
def test_the_ai_knows_what_is_pointless(fight):
    def pick(me, foe, tweak=None):
        eng = fight(foe, me)
        if tweak:
            tweak(eng)
        return TrainerAI(P2, random.Random(1)).choose_action(eng).move_id
    assert pick(("hypno", "dream-eater", "confusion"), ("snorlax",)) \
        == "confusion"
    assert pick(("gengar", "night-shade", "lick"), ("skarmory",)) \
        == "night-shade"
    assert pick(("snorlax", "fling", "tackle"), ("machop",)) == "tackle"

    def second(eng):
        eng.active(P2).vol.turns = 1
    assert pick(("mew", "fake-out", "pound"), ("snorlax",), second) == "pound"
    assert pick(("abra", "ally-switch", "swift"), ("steelix",)) == "swift"


def test_every_move_does_something(data, fight):
    """No move of the dataset is without its effect; one always fails, as
    it should (Splash)."""
    for name in sorted(f[:-5] for f in os.listdir("game/data/moves")):
        for fmt in ("single", "double"):
            eng = fight(("mew", name, "splash"), ("snorlax", "tackle"),
                        bench=[("machop",), ("abra",)],
                        foes=[("steelix", "tackle"), ("abra",)],
                        format=fmt, rng=random.Random(4))
            ev = go(eng, name, "splash", foe="tackle")
            assert not has(ev, E.EFFECT_SKIPPED), name
            for e in ev:
                format_event(e)


def test_texts_name_what_happened(fight):
    eng = fight(("mew", "tailwind", "taunt", "aqua-ring", "wish"), ("snorlax",))
    def said(move):
        return [format_event(e) for e in go(eng, move)]
    assert "The tailwind blew from behind your side!" in said("tailwind")
    assert "Foe Snorlax fell for the taunt!" in said("taunt")
    assert "Mew made a wish!" in said("wish")


# ── in the game ──────────────────────────────────────────────────────
def test_the_player_picks_who_comes_in_and_gets_the_coins(data):
    os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"
    pygame = pytest.importorskip("pygame")
    from pkmn.core.pokemon import MoveSlot
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.scene import Game
    from pkmn.game.script import parse_party
    g = Game(headless=True, seed=5)
    st = g.state
    st.party[:] = parse_party("ninjask:60|snorlax:60", st.data, st.rng)
    for m, move in zip(st.party, ("u-turn", "pay-day")):
        m.moves = [MoveSlot(move, 20, 20)]
    foes = parse_party("magikarp:30|magikarp:30", st.data, st.rng)
    scene = BattleScene(g, foes, wild=False, trainer_name="Ann")
    g.push(scene)
    exp = [m.exp for m in st.party]
    scene._submit(MoveAction("u-turn"))
    assert scene.eng.phase in (Phase.WAITING_REPLACEMENT,
                               Phase.WAITING_ACTIONS)
    if P1 in scene.eng.pending_replacements:
        assert scene._party_switch(0)                # it is on its way out
        assert scene._party_switch(1) is None
        assert scene.eng.active(P1).state is st.party[1]
    money = st.money
    while not scene.eng.over:
        if scene.eng.phase == Phase.WAITING_REPLACEMENT:
            scene._party_switch(1)
            continue
        scene._submit(scene.eng.legal_actions(P1)[0])
    coins = scene.eng.coins
    scene._queue_post_battle()
    assert st.money == money + coins
    assert [m.exp for m in st.party] != exp
    pygame.quit()


def test_ally_switch_is_seen_on_the_screen(data):
    """The two walk over to each other's place; boxes, HP and EXP go
    along, and what follows happens to whoever stands there now."""
    os.environ["SDL_VIDEODRIVER"] = os.environ["SDL_AUDIODRIVER"] = "dummy"
    pygame = pytest.importorskip("pygame")
    from pkmn.core.pokemon import MoveSlot
    from pkmn.game.battle_scene import BattleScene
    from pkmn.game.scene import Game
    from pkmn.game.script import parse_party
    g = Game(headless=True, seed=5)
    st = g.state
    st.party[:] = parse_party("abra:30|steelix:40", st.data, st.rng)
    for m, move in zip(st.party, ("ally-switch", "splash")):
        m.moves = [MoveSlot(move, 20, 20)]
    abra, steelix = st.party
    abra.current_hp -= 3
    foes = parse_party("machop:12|machop:12", st.data, st.rng)
    for m in foes:
        m.moves = [MoveSlot("tackle", 20, 20)]
    scene = BattleScene(g, foes, wild=False, trainer_name="Ann",
                        format="double")
    g.push(scene)
    left, right = (P1, 0), (P1, 1)

    def until(cond, frames=6000):
        for _ in range(frames):
            if cond():
                return
            g.tick()
        raise AssertionError(f"stuck in {scene.mode} on {scene.cur}")

    def seen():
        return [(scene.display_mon[k].state, scene.disp_hp[k],
                 scene.disp_exp[k]) for k in (left, right)]
    until(lambda: scene.mode == "menu")
    before, spots = seen(), [scene._anchor(k) for k in (left, right)]
    scene.ai.choose_actions = lambda eng, n=2: [MoveAction("tackle", 0)] * 2
    scene._commit_doubles(MoveAction("ally-switch"))
    scene._commit_doubles(MoveAction("splash"))
    until(lambda: scene.cur and scene.cur["kind"] == "swap")
    assert seen() == before                      # still on their way
    until(lambda: scene.anim and scene.anim["t"] == scene.anim["dur"] // 2)
    x = [scene._anchor(k)[0] for k in (left, right)]
    assert spots[0][0] < min(x) <= max(x) < spots[1][0]
    g.draw()
    until(lambda: scene.cur and scene.cur["kind"] == "text")
    assert "switched places" in " ".join(scene.cur["lines"])
    assert seen() == before[::-1]
    assert [scene._anchor(k) for k in (left, right)] == spots
    until(lambda: scene.mode == "menu")
    assert scene.disp_hp[right] == abra.current_hp == abra.max_hp - 3
    assert scene.disp_hp[left] == steelix.current_hp < steelix.max_hp
    assert scene._cmd_mon().state is steelix      # the next command is his
    assert getattr(scene, "slot_fallbacks", 0) == 0
    pygame.quit()
