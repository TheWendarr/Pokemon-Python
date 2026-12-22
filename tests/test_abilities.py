"""The abilities that change what a battler is, whom it faces or what the
weather does, on the full dataset."""
from __future__ import annotations

import json
import os

import pytest

from pkmn.battle import passives
from pkmn.battle.ai import GreedyAI
from pkmn.battle.damage import power_of
from pkmn.battle.engine import BattleEngine
from pkmn.battle.events import E
from pkmn.battle.state import MoveAction, SwitchAction
from pkmn.core.pokemon import PokemonState
from pkmn.data.repository import GameData

from .conftest import MaxRoll, NoChance

DATA = os.path.join(os.path.dirname(__file__), "..", "game", "data")


@pytest.fixture(scope="module")
def full():
    return GameData(DATA)


def mon(full, species, ability=None, moves=("splash",), item=None, level=50,
        gender="male", **kw):
    p = PokemonState.generate(full, species, level, rng=MaxRoll(),
                              moves=list(moves), ability=ability or "no-ability")
    p.held_item, p.gender = item, gender
    for k, v in kw.items():
        setattr(p, k, v)
    return p


def fight(full, mine, theirs, rng=None, **kw):
    mine = mine if isinstance(mine, list) else [mine]
    theirs = theirs if isinstance(theirs, list) else [theirs]
    return BattleEngine(full, mine, theirs, rng=rng or NoChance(), **kw)


def turn(eng, a="splash", b="splash"):
    return eng.submit_turn(MoveAction(a), MoveAction(b))


def lost(eng, side="p2"):
    bp = eng.active(side)
    return bp.max_hp - bp.current_hp


def hit(full, attacker, defender, move, weather=None, rng=None):
    """Damage of one `move` from p1 to p2."""
    eng = fight(full, attacker, defender, rng)
    if weather:
        eng.set_weather(weather, -1, [])
    turn(eng, move)
    return lost(eng)


def names(events, ability):
    return [e for e in events if e.type == E.ABILITY
            and e.data["ability"] == ability]


def test_every_ability_does_something():
    with open(os.path.join(DATA, "abilities.json"), encoding="utf-8") as f:
        assert set(json.load(f)) <= passives.IMPLEMENTED_ABILITIES


# ── weather ──────────────────────────────────────────────────────────
@pytest.mark.parametrize("ability", ["cloud-nine", "air-lock"])
def test_weather_has_no_effect_beside(full, ability):
    eng = fight(full, mon(full, "golduck", ability), mon(full, "pidgey"))
    eng.set_weather("sandstorm", 2, [])
    assert eng.weather is None and eng.raw_weather == "sandstorm"
    turn(eng)
    assert lost(eng) == 0
    turn(eng)
    assert eng.raw_weather is None              # it still runs out


def test_solar_power_and_flower_gift_need_sun(full):
    foe = lambda: mon(full, "snorlax")          # noqa: E731
    sun = mon(full, "charizard", "solar-power", ["hyper-voice"])
    plain = mon(full, "charizard", None, ["hyper-voice"])
    assert hit(full, sun, foe(), "hyper-voice") \
        == hit(full, plain, foe(), "hyper-voice")
    assert hit(full, mon(full, "charizard", "solar-power", ["hyper-voice"]),
               foe(), "hyper-voice", "sun") \
        > 1.4 * hit(full, mon(full, "charizard", None, ["hyper-voice"]),
                    foe(), "hyper-voice", "sun")
    assert hit(full, mon(full, "cherrim", "flower-gift", ["tackle"]),
               foe(), "tackle", "sun") \
        > 1.3 * hit(full, mon(full, "cherrim", None, ["tackle"]), foe(),
                    "tackle", "sun")


def test_forecast_follows_the_weather(full):
    eng = fight(full, mon(full, "castform", "forecast",
                          ["weather-ball", "splash"]),
                mon(full, "snorlax"))
    bp, ev = eng.active("p1"), []
    assert bp.types == ("normal",)
    eng.set_weather("rain", 2, ev)
    assert bp.types == ("water",) and names(ev, "forecast")
    used = [e for e in turn(eng, "weather-ball") if e.type == E.MOVE_USED][0]
    assert used.data["type"] == "water"
    turn(eng)
    assert bp.types == ("normal",)


def test_hail_spares_ice_body(full):
    eng = fight(full, mon(full, "walrein", "ice-body"),
                mon(full, "pidgey", "overcoat"))
    eng.set_weather("hail", -1, [])
    turn(eng)
    assert lost(eng, "p1") == lost(eng, "p2") == 0


# ── what it is ───────────────────────────────────────────────────────
def test_multitype_and_judgment(full):
    eng = fight(full, mon(full, "arceus", "multitype", ["judgment"],
                          "flame-plate"), mon(full, "snorlax"))
    assert eng.active("p1").types == ("fire",)
    used = [e for e in turn(eng, "judgment") if e.type == E.MOVE_USED][0]
    assert used.data["type"] == "fire"


def test_normalize(full):
    ghost = mon(full, "gastly")
    assert hit(full, mon(full, "skitty", "normalize", ["shadow-ball"]), ghost,
               "shadow-ball") == 0


def test_color_change(full):
    eng = fight(full, mon(full, "squirtle", None, ["water-gun"]),
                mon(full, "kecleon", "color-change"))
    turn(eng, "water-gun")
    assert tuple(eng.active("p2").types) == ("water",)


def test_zen_mode(full):
    p = mon(full, "darmanitan", "zen-mode")
    eng = fight(full, p, mon(full, "snorlax"))
    bp, before = eng.active("p1"), dict(p.stats)
    bp.take_damage(bp.max_hp * 3 // 4)
    assert names(turn(eng), "zen-mode")
    assert bp.types == ("fire", "psychic")
    assert bp.stats["special_attack"] > bp.stats["attack"]
    bp.heal(bp.max_hp)
    turn(eng)
    assert bp.stats == before == p.stats and bp.types == ("fire",)


def test_illusion_until_hit(full):
    last = mon(full, "pidgey", nickname="Birdy")
    eng = fight(full, [mon(full, "zoroark", "illusion"), last],
                mon(full, "rattata", None, ["tackle"]))
    sent = [e for e in eng._start_events if e.type == E.SEND_IN][0]
    assert sent.data["pokemon"] == "Birdy" and sent.data["looks"] == "pidgey"
    events = turn(eng, "splash", "tackle")
    assert names(events, "illusion")[0].data["looks"] == "zoroark"
    assert eng.active("p1").name == "Zoroark"


def test_illusion_not_when_alone(full):
    eng = fight(full, mon(full, "zoroark", "illusion"), mon(full, "rattata"))
    assert eng.active("p1").disguise is None


@pytest.mark.parametrize("ability,move", [("imposter", None),
                                          ("limber", "transform")])
def test_transforming_doesnt_last(full, ability, move):
    p = mon(full, "ditto", ability, ["transform"])
    eng = fight(full, [p, mon(full, "pidgey")],
                mon(full, "machamp", "guts", ["karate-chop", "splash"]))
    stats, species = dict(p.stats), p.species_id
    if move:
        turn(eng, move)
    bp = eng.active("p1")
    assert bp.types == ("fighting",) and passives.abil(bp) == "guts"
    assert [(s.move_id, s.pp_max) for s in bp.state.moves] \
        == [("karate-chop", 5), ("splash", 5)]
    assert bp.stats["attack"] == eng.active("p2").stats["attack"]
    assert bp.max_hp == stats["hp"]
    eng.submit_turn(SwitchAction(1), MoveAction("karate-chop"))
    assert [s.move_id for s in p.moves] == ["transform"]
    assert p.stats == stats and p.species_id == species


def test_battle_end_undoes_transform(full):
    p = mon(full, "ditto", "imposter", ["transform"])
    eng = fight(full, p, mon(full, "rattata", None, ["tackle"], level=2))
    while not eng.over:
        turn(eng, "tackle", "tackle")
    assert [s.move_id for s in p.moves] == ["transform"]


def test_power_trick_and_split_leave_the_stats_alone(full):
    p = mon(full, "shuckle", None, ["power-trick", "power-split"])
    foe = mon(full, "machamp")
    eng = fight(full, p, foe)
    mine, theirs = dict(p.stats), dict(foe.stats)
    turn(eng, "power-trick")
    assert eng.active("p1").stats["attack"] == mine["defense"]
    turn(eng, "power-split")
    assert eng.active("p2").stats["attack"] != theirs["attack"]
    assert p.stats == mine and foe.stats == theirs


# ── hitting harder, or not ───────────────────────────────────────────
def test_slow_start_lasts_five_turns(full):
    eng = fight(full, mon(full, "regigigas", "slow-start"),
                mon(full, "snorlax"))
    bp = eng.active("p1")
    slow = bp.effective_speed(None)
    for _ in range(5):
        turn(eng)
    assert bp.effective_speed(None) in (2 * slow, 2 * slow + 1)


@pytest.mark.parametrize("ability,status,move", [
    ("flare-boost", "burn", "swift"), ("toxic-boost", "poison", "tackle")])
def test_boosted_by_a_status(full, ability, status, move):
    got = [hit(full, mon(full, "zangoose", a, [move], status=status),
               mon(full, "snorlax"), move) for a in (ability, None)]
    assert got[0] > 1.35 * got[1]


def test_defeatist(full):
    p = mon(full, "archeops", "defeatist", ["tackle"])
    p.current_hp //= 2
    whole = hit(full, mon(full, "archeops", "defeatist", ["tackle"]),
                mon(full, "snorlax"), "tackle")
    assert hit(full, p, mon(full, "snorlax"), "tackle") < 0.6 * whole


def test_heatproof(full):
    got = [hit(full, mon(full, "charmander", None, ["ember"]),
               mon(full, "bronzong", a), "ember") for a in ("heatproof", None)]
    assert got[0] < 0.65 * got[1]
    eng = fight(full, mon(full, "pidgey"),
                mon(full, "bronzong", "heatproof", status="burn"))
    turn(eng)
    assert lost(eng) == eng.active("p2").max_hp // 16


def test_rivalry(full):
    dmg = [hit(full, mon(full, "luxray", "rivalry", ["tackle"]),
               mon(full, "snorlax", gender=g), "tackle")
           for g in ("male", "genderless", "female")]
    assert dmg[0] > dmg[1] > dmg[2]


def test_wonder_guard(full):
    sheddy = lambda: mon(full, "shedinja", "wonder-guard")  # noqa: E731
    assert hit(full, mon(full, "squirtle", None, ["water-gun"]), sheddy(),
               "water-gun") == 0
    assert hit(full, mon(full, "charmander", None, ["ember"]), sheddy(),
               "ember") > 0
    eng = fight(full, mon(full, "squirtle", None, ["water-gun", "bite"]),
                sheddy())
    assert GreedyAI("p1", MaxRoll()).choose_action(eng).move_id == "bite"


def test_mold_breaker_kin_ignore_abilities(full):
    for a in ("mold-breaker", "teravolt", "turboblaze"):
        eng = fight(full, mon(full, "haxorus", a, ["earthquake"]),
                    mon(full, "gengar", "levitate"))
        assert names(eng._start_events, a)      # says so on entry, once
        assert not names(turn(eng, "earthquake"), a)
        assert lost(eng) > 0


def test_weights(full):
    eng = fight(full, mon(full, "pidgey"), mon(full, "snorlax"))
    kick, foe = full.move("low-kick"), eng.active("p2")
    assert passives.weight(foe) == 460
    assert power_of(eng.active("p1"), foe, kick) == 120
    foe = fight(full, mon(full, "pidgey"),
                mon(full, "aron", "light-metal")).active("p2")      # 60 kg
    assert power_of(foe, foe, kick) == 60
    foe.vol.ability_override = "heavy-metal"
    assert power_of(foe, foe, kick) == 100
    assert hit(full, mon(full, "machop", None, ["low-kick"]),
               mon(full, "snorlax"), "low-kick") > 0


# ── between battlers ─────────────────────────────────────────────────
def test_stall_goes_last(full):
    eng = fight(full, mon(full, "ninjask", "stall"), mon(full, "slowpoke"))
    order = [e.side for e in turn(eng) if e.type == E.MOVE_USED]
    assert order == ["p2", "p1"]


def test_intimidate_is_blocked(full):
    for a, stage in ((None, -1), ("clear-body", 0), ("hyper-cutter", 0),
                     ("defiant", 1)):
        eng = fight(full, mon(full, "gyarados", "intimidate"),
                    mon(full, "bisharp", a))
        assert eng.active("p2").stages["attack"] == stage, a


def test_bad_dreams(full):
    eng = fight(full, mon(full, "darkrai", "bad-dreams"),
                mon(full, "snorlax", status="sleep", status_counter=3))
    events = turn(eng)
    assert names(events, "bad-dreams")
    assert lost(eng) == eng.active("p2").max_hp // 8


def test_poison_touch_and_stench_are_the_attackers(full):
    eng = fight(full, mon(full, "croagunk", "poison-touch", ["pound"]),
                mon(full, "snorlax"), MaxRoll())
    turn(eng, "pound")
    assert eng.active("p2").status == "poison"
    eng = fight(full, mon(full, "ninjask", "stench", ["tackle"]),
                mon(full, "snorlax"), MaxRoll())
    assert any(e.type == E.FLINCHED for e in turn(eng, "tackle"))


def test_cursed_body_disables(full):
    eng = fight(full, mon(full, "pidgey", None, ["swift", "splash"]),
                mon(full, "frillish", "cursed-body"), MaxRoll())
    eng.active("p2").vol.type_override = ["water"]
    turn(eng, "swift")
    moves = [a.move_id for a in eng.legal_actions("p1")
             if isinstance(a, MoveAction)]
    assert moves == ["splash"]


def test_absorbing_abilities_take_status_moves(full):
    eng = fight(full, mon(full, "pikachu", None, ["thunder-wave"]),
                mon(full, "lanturn", "volt-absorb"))
    turn(eng, "thunder-wave")
    assert eng.active("p2").status is None
    eng = fight(full, mon(full, "pikachu", None, ["thunder-wave"]),
                mon(full, "electivire", "motor-drive"))
    turn(eng, "thunder-wave")
    assert eng.active("p2").stages["speed"] == 1


def test_magic_guard_takes_no_recoil(full):
    eng = fight(full, mon(full, "clefable", "magic-guard", ["double-edge"],
                          "life-orb"), mon(full, "ferrothorn", "iron-barbs"))
    turn(eng, "double-edge")
    assert lost(eng, "p1") == 0


def test_sturdy_stops_one_hit_knockouts(full):
    p = mon(full, "geodude", "sturdy")
    p.current_hp -= 5
    eng = fight(full, mon(full, "sandslash", None, ["fissure"]), p, MaxRoll())
    turn(eng, "fissure")
    assert lost(eng) == 5


def test_run_away_always_gets_away(full):
    eng = fight(full, mon(full, "rattata", "run-away", level=2),
                mon(full, "wobbuffet", "shadow-tag", level=80), wild=True)
    from pkmn.battle.state import RunAction
    assert any(isinstance(a, RunAction) for a in eng.legal_actions("p1"))
    eng.submit_turn(RunAction(), MoveAction("splash"))
    assert eng.over


def test_trace_runs_what_it_copied(full):
    eng = fight(full, mon(full, "ralts", "trace"),
                mon(full, "gyarados", "intimidate"))
    assert eng.active("p2").stages["attack"] == -1
    eng = fight(full, mon(full, "ralts", "trace"),
                mon(full, "arceus", "multitype"))
    assert passives.abil(eng.active("p1")) == "trace"


def test_some_abilities_cant_be_swapped(full):
    eng = fight(full, mon(full, "ralts", "synchronize", ["skill-swap"]),
                mon(full, "shedinja", "wonder-guard"))
    turn(eng, "skill-swap")
    assert passives.abil(eng.active("p1")) == "synchronize"


def test_attract_needs_opposite_genders(full):
    for g, taken in (("female", True), ("male", False), ("genderless", False)):
        eng = fight(full, mon(full, "ralts", None, ["attract"]),
                    mon(full, "snorlax", gender=g))
        turn(eng, "attract")
        assert eng.active("p2").vol.infatuated is taken


# ── double battles ───────────────────────────────────────────────────
def pair(full, mine, theirs, rng=None):
    return fight(full, mine, theirs, rng, format="double")


def test_partners_help(full):
    eng = pair(full, [mon(full, "plusle", "plus"), mon(full, "minun", "minus")],
               [mon(full, "snorlax"), mon(full, "victini", "victory-star")])
    a, b = eng.actives("p1")
    move = full.move("thunderbolt")
    helped = passives.attack_stat_mod(a, move)
    b.vol.ability_override = "static"
    assert helped == 1.5 * passives.attack_stat_mod(a, move)
    assert passives.ally_has(eng.actives("p2")[0], "victory-star")


def test_friend_guard_and_healer(full):
    eng = pair(full, [mon(full, "snorlax", status="burn"),
                      mon(full, "audino", "friend-guard")],
               [mon(full, "pidgey"), mon(full, "pidgey")], MaxRoll())
    lax = eng.actives("p1")[0]
    assert passives.defender_damage_mod(lax, 1) == 0.75
    eng.actives("p1")[1].vol.ability_override = "healer"
    ev = []
    passives.end_of_turn(eng, "p1", eng.actives("p1")[1], ev)
    assert lax.status is None


def test_telepathy_and_intimidate_in_doubles(full):
    eng = pair(full, [mon(full, "ralts", "telepathy"), mon(full, "golem")],
               [mon(full, "gyarados", "intimidate"), mon(full, "pidgey")])
    a, b = eng.actives("p1")
    assert a.stages["attack"] == b.stages["attack"] == -1
    quake = full.move("earthquake")
    assert passives.immunity_or_absorb(a, quake, b) == "immune"
    assert passives.immunity_or_absorb(a, quake, eng.actives("p2")[0]) is None


# ── found by random battles ──────────────────────────────────────────
def test_dragged_in_has_no_turn_yet(full):
    eng = fight(full, mon(full, "ninjask", None, ["whirlwind"]),
                [mon(full, "slowpoke", None, ["whirlwind"]),
                 mon(full, "gigalith")])
    turn(eng, "whirlwind", "whirlwind")
    assert eng.active("p2").name == "Gigalith"
    assert not eng.active("p2").vol.has_moved


def test_spite_on_the_last_pp(full):
    p = mon(full, "ambipom", None, ["tackle", "splash"])
    eng = fight(full, mon(full, "ninjask", None, ["spite", "splash"]), p)
    eng.active("p2").vol.last_move = "tackle"
    p.moves[0].pp = 1
    events = turn(eng, "spite", "tackle")
    assert any(e.type == E.MOVE_FAILED for e in events)


def test_power_trick_reads(full):
    from pkmn.cli.battle_demo import format_event
    eng = fight(full, mon(full, "shuckle", None, ["power-trick"]),
                mon(full, "machamp"))
    assert any("switched its Attack" in (format_event(e) or "")
               for e in turn(eng, "power-trick"))
