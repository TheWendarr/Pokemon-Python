"""Phase C: double battle resolves through the pure engine."""
import random

import pytest

from pkmn.battle.ai import RandomAI
from pkmn.battle.engine import BattleEngine
from pkmn.battle.events import E
from pkmn.battle.state import MoveAction, P1, P2


@pytest.fixture
def double_engine(data, make_mon):
    p1 = [make_mon("bulbasaur", 20), make_mon("charmander", 20)]
    p2 = [make_mon("squirtle", 20), make_mon("pikachu", 20)]
    return BattleEngine(data, p1, p2, format="double", rng=random.Random(42))


def _drive_replacements(eng):
    pending = list(eng.pending_replacements)
    for item in pending:
        s, slot = item if isinstance(item, tuple) else (item, 0)
        bench = eng.bench(s)
        if bench:
            eng.submit_replacement(s, bench[0], slot=slot)


def test_double_battle_resolves(double_engine):
    eng = double_engine
    ai1 = RandomAI(P1, random.Random(1))
    ai2 = RandomAI(P2, random.Random(2))
    for _ in range(200):
        if eng.over:
            break
        if eng.phase.value == "waiting_replacement":
            _drive_replacements(eng)
            continue
        actions_p1 = ai1.choose_actions(eng, n=2)
        actions_p2 = ai2.choose_actions(eng, n=2)
        eng.submit_turn(actions_p1, actions_p2)
    assert eng.over
    assert eng.winner in (P1, P2, "draw", "escaped", "caught")


def test_double_both_slots_act(double_engine):
    """Both sides field two active Pokemon at the start of a double battle."""
    eng = double_engine
    assert len(eng.actives(P1)) == 2
    assert len(eng.actives(P2)) == 2


def test_double_spread_move(data, make_mon):
    """Earthquake in doubles hits both foes (and the partner)."""
    p1 = [make_mon("geodude", 50, moves=["earthquake", "tackle"]),
          make_mon("charmander", 20)]
    p2 = [make_mon("squirtle", 20), make_mon("pikachu", 20)]
    eng = BattleEngine(data, p1, p2, format="double", rng=random.Random(99))
    # P1 slot 0 uses earthquake (spread); slot 1 tackles foe slot 0.
    actions_p1 = [MoveAction("earthquake"), MoveAction("tackle", target_slot=0)]
    actions_p2 = [MoveAction("tackle"), MoveAction("tackle")]
    events = eng.submit_turn(actions_p1, actions_p2)
    damage_events = [e for e in events if e.type == E.DAMAGE]
    # Earthquake should hit both P2 targets at minimum.
    assert len(damage_events) >= 2


def test_double_single_target_slot(data, make_mon):
    """A single-target move respects the requested foe slot."""
    p1 = [make_mon("pikachu", 50, moves=["tackle"]), make_mon("charmander", 20)]
    p2 = [make_mon("squirtle", 20), make_mon("pikachu", 20)]
    eng = BattleEngine(data, p1, p2, format="double", rng=random.Random(7))
    foe1_before = eng.actives(P2)[1].current_hp
    eng.submit_turn(
        [MoveAction("tackle", target_slot=1), MoveAction("tackle", target_slot=1)],
        [MoveAction("tackle"), MoveAction("tackle")],
    )
    # Foe slot 1 took damage from at least the slot-0 attacker.
    assert eng.actives(P2)[1].current_hp < foe1_before


def test_singles_unchanged(data, make_mon):
    """Existing singles behavior is unchanged."""
    p1 = [make_mon("bulbasaur", 20)]
    p2 = [make_mon("charmander", 20)]
    eng = BattleEngine(data, p1, p2, rng=random.Random(1))
    assert eng.format == "single"
    assert len(eng.actives(P1)) == 1
    assert len(eng.actives(P2)) == 1
    assert eng.active(P1) is eng.actives(P1)[0]


def test_doubles_replacement_slot(data, make_mon):
    """When a slot faints, its replacement targets that slot."""
    p1 = [make_mon("pikachu", 50, moves=["tackle"]), make_mon("charmander", 50),
          make_mon("bulbasaur", 50)]
    # Two paper-thin foes so they faint quickly.
    p2 = [make_mon("squirtle", 5), make_mon("pikachu", 5)]
    eng = BattleEngine(data, p1, p2, format="double", rng=random.Random(3))
    safety = 0
    while not eng.over and safety < 50:
        safety += 1
        if eng.phase.value == "waiting_replacement":
            # Replacement tokens are (side, slot) tuples in doubles.
            for item in list(eng.pending_replacements):
                assert isinstance(item, tuple)
                s, slot = item
                bench = eng.bench(s)
                if bench:
                    eng.submit_replacement(s, bench[0], slot=slot)
            continue
        eng.submit_turn(
            [MoveAction("tackle", target_slot=0),
             MoveAction("tackle", target_slot=1)],
            [MoveAction("tackle"), MoveAction("tackle")],
        )
    assert eng.over


def test_greedy_ai_spreads_its_attacks(data, make_mon):
    """The foe doesn't send both attacks at a battler the first attack
    already knocks out: the second goes to the other one."""
    from pkmn.battle.ai import GreedyAI
    p1 = [make_mon("bulbasaur", 30, moves=["tackle"]),
          make_mon("charmander", 30, moves=["scratch"])]
    p2 = [make_mon("squirtle", 30, moves=["tackle"]),
          make_mon("squirtle", 30, moves=["tackle"])]
    eng = BattleEngine(data, p1, p2, format="double", rng=random.Random(5))
    eng.actives(P1)[0].state.current_hp = 1          # one tackle finishes it
    acts = GreedyAI(P2, random.Random(1)).choose_actions(eng, n=2)
    assert sorted(a.target_slot for a in acts) == [0, 1]


def test_random_ai_aims_at_standing_foes(data, make_mon):
    p1 = [make_mon("bulbasaur", 30), make_mon("charmander", 30)]
    p2 = [make_mon("squirtle", 30), make_mon("squirtle", 30)]
    eng = BattleEngine(data, p1, p2, format="double", rng=random.Random(5))
    eng.actives(P1)[0].state.current_hp = 0
    ai = RandomAI(P2, random.Random(2))
    for _ in range(20):
        assert all(a.target_slot == 1 for a in ai.choose_actions(eng, n=2))


# ── slot-aware events ────────────────────────────────────────────────

def _play_doubles(eng, seed, turns=200):
    ai1, ai2 = RandomAI(P1, random.Random(seed)), RandomAI(P2, random.Random(seed + 1))
    for _ in range(turns):
        if eng.over:
            break
        if eng.phase.value == "waiting_replacement":
            _drive_replacements(eng)
            continue
        eng.submit_turn(ai1.choose_actions(eng, n=2), ai2.choose_actions(eng, n=2))


MOVESETS = [
    ["earthquake", "roar", "stealth-rock", "explosion"],
    ["surf", "protect", "toxic", "leech-seed"],
    ["thunderbolt", "thunder-wave", "reflect", "quick-attack"],
    ["flamethrower", "will-o-wisp", "confuse-ray", "outrage"],
    ["giga-drain", "hypnosis", "spikes", "rapid-spin"],
    ["shadow-ball", "transform", "destiny-bond", "haze"],
    ["double-kick", "fury-swipes", "wrap", "dig"],
    ["seismic-toss", "yawn", "rest", "metronome"],
]
TEAMS = [
    (["bulbasaur", "charmander", "geodude"], ["squirtle", "pikachu", "gengar"]),
    (["squirtle", "squirtle", "squirtle"], ["squirtle", "squirtle", "pikachu"]),
    (["gengar", "geodude", "pikachu", "charmander"], ["gengar", "gengar", "bulbasaur"]),
]


@pytest.mark.parametrize("team", range(len(TEAMS)))
@pytest.mark.parametrize("seed", [1, 7, 42, 99])
def test_every_battler_event_carries_its_slot(data, make_mon, team, seed):
    """Every event that names a battler says which slot it stands in, and
    the slot holds that battler (followed through SEND_IN)."""
    rng = random.Random(seed)
    side = lambda names: [make_mon(s, 30, moves=rng.choice(MOVESETS)) for s in names]
    p1, p2 = TEAMS[team]
    eng = BattleEngine(data, side(p1), side(p2), format="double",
                       rng=random.Random(seed))
    _play_doubles(eng, seed)
    board, missing = {}, []
    for ev in eng.log:
        if ev.side not in (P1, P2) or "pokemon" not in ev.data:
            continue
        if ev.type in (E.SEND_IN, E.DRAGGED):      # DRAGGED names the incoming one
            board[(ev.side, ev.slot)] = ev.data["pokemon"]
        if ev.slot is None:
            missing.append(ev)
        else:
            assert board.get((ev.side, ev.slot)) == ev.data["pokemon"], ev
    assert not missing, missing[:5]


class _Keys:
    """Just enough of a battle scene to run the doubles event tagging."""
    from pkmn.game.battle_doubles import DoublesMixin as _M
    doubles = True
    _event_keys = _M._event_keys
    _guess_key = _M._guess_key


def test_mirror_match_events_name_the_right_slot(data, make_mon):
    """Two Squirtle on the foe side: a hit on slot 1 is about slot 1, and
    the scene's event tagging agrees without guessing by name."""
    p1 = [make_mon("geodude", 12, moves=["tackle"]),
          make_mon("geodude", 12, moves=["tackle"])]
    p2 = [make_mon("squirtle", 30, moves=["growl"]),
          make_mon("squirtle", 30, moves=["growl"])]
    eng = BattleEngine(data, p1, p2, format="double", rng=random.Random(5))
    start = list(eng.log)
    eng.submit_turn([MoveAction("tackle", target_slot=1),
                     MoveAction("tackle", target_slot=1)],
                    [MoveAction("growl"), MoveAction("growl")])
    turn = eng.log[len(start):]
    hits = [ev for ev in turn if ev.type == E.DAMAGE and ev.side == P2]
    assert hits and all(ev.slot == 1 for ev in hits)
    foe0, foe1 = eng.actives(P2)
    assert foe0.current_hp == foe0.max_hp and foe1.current_hp < foe1.max_hp
    users = sorted((ev.side, ev.slot) for ev in turn if ev.type == E.MOVE_USED)
    assert users == [(P1, 0), (P1, 1), (P2, 0), (P2, 1)]

    scene = _Keys()
    events = start + turn
    for ev, k in zip(events, scene._event_keys(events)):
        if ev.slot is not None and ev.side in (P1, P2):
            assert k == (ev.side, ev.slot)
    assert getattr(scene, "slot_fallbacks", 0) == 0
    assert any(ev.to_dict().get("slot") == 1 for ev in hits)


def test_roar_drags_out_the_slot_it_was_aimed_at(data, make_mon):
    """Roar from slot 1 at foe slot 1 replaces foe slot 1, not slot 0,
    and the field is right after the move's slot-0 stand-in is undone."""
    p1 = [make_mon("geodude", 30, moves=["splash"]),
          make_mon("geodude", 30, moves=["roar"])]
    p2 = [make_mon("squirtle", 30, moves=["growl"]),
          make_mon("pikachu", 30, moves=["growl"]),
          make_mon("charmander", 30, moves=["growl"])]
    eng = BattleEngine(data, p1, p2, format="double", rng=random.Random(3))
    n = len(eng.log)
    eng.submit_turn([MoveAction("splash"), MoveAction("roar", target_slot=1)],
                    [MoveAction("growl"), MoveAction("growl")])
    assert [bp.name for bp in eng.actives(P2)] == ["Squirtle", "Charmander"]
    assert [bp.name for bp in eng.actives(P1)] == ["Geodude", "Geodude"]
    assert eng.active_slots[P1] == [0, 1]
    turn = eng.log[n:]
    dragged = [ev for ev in turn if ev.type == E.DRAGGED]
    assert [(ev.side, ev.slot, ev.data["pokemon"]) for ev in dragged] == [
        (P2, 1, "Charmander")]
    sent = [ev for ev in turn if ev.type == E.SEND_IN]
    assert [(ev.side, ev.slot) for ev in sent] == [(P2, 1)]
