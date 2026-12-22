"""Baseline battle AIs.

RandomAI: picks any legal move (wild-Pokemon behavior).
GreedyAI: picks the move with the highest expected damage (no crit,
average roll), switching only when forced. Roughly "good trainer class"
strength. Phase 2 adds smarter tiers (status valuation, switch logic,
setup awareness).
"""
from __future__ import annotations

import random
from typing import Optional

from . import moves as movex, passives, special
from .damage import calc_damage, matchup
from .engine import BattleEngine
from .state import MoveAction, RunAction, SwitchAction, other


class _AvgRoll(random.Random):
    """RNG stub that returns the average damage roll and never crits."""
    def randint(self, a, b):
        return (a + b) // 2
    def random(self):
        return 1.0


def _live_foe_slots(eng: BattleEngine, side: str) -> list[int]:
    foe = other(side)
    return [i for i, bp in enumerate(eng.actives(foe)) if not bp.fainted]


class RandomAI:
    def __init__(self, side: str, rng: Optional[random.Random] = None):
        self.side = side
        self.rng = rng or random.Random()

    def choose_action(self, eng: BattleEngine):
        moves = [a for a in eng.legal_actions(self.side) if isinstance(a, MoveAction)]
        return self.rng.choice(moves)

    def choose_actions(self, eng: BattleEngine, n: int = 1) -> list:
        """Return n actions (1 for singles, 2 for doubles). Doubles picks
        a random move aimed at a random standing foe."""
        out = []
        for slot in range(n):
            moves = [a for a in eng.legal_actions(self.side, slot)
                     if isinstance(a, MoveAction)]
            foes = _live_foe_slots(eng, self.side) or [0]
            if not moves:
                out.append(MoveAction("struggle", target_slot=foes[0]))
                continue
            a = self.rng.choice(moves)
            out.append(MoveAction(a.move_id, target_slot=self.rng.choice(foes))
                       if a.target_slot < 0 else a)
        return out

    def choose_replacement(self, eng: BattleEngine, slot: int = 0) -> int:
        return self.rng.choice(eng.bench(self.side, slot))


class FleeingAI(RandomAI):
    """A roaming Pokemon: runs at its first chance, fights if it can't."""

    def choose_action(self, eng: BattleEngine):
        if eng.can_flee(self.side):
            return RunAction()
        return super().choose_action(eng)


class GreedyAI:
    def __init__(self, side: str, rng: Optional[random.Random] = None):
        self.side = side
        self.rng = rng or random.Random()
        self._avg = _AvgRoll()

    def _expected_damage(self, eng, move_id: str, user=None, target=None,
                         hp_left=None) -> float:
        """Average damage of `move_id` from `user` (default: the side's
        active) into `target` (default: the foe's active), with a big
        bonus for a likely knock-out. `hp_left` is the target's HP after
        damage already planned for it this turn: damage beyond that is
        wasted, and a target already finished is worth nothing."""
        if move_id == "recharge":
            return 0.0
        move = movex.STRUGGLE if move_id == "struggle" else eng.data.move(move_id)
        user = user or eng.active(self.side)
        target = target or eng.active(other(self.side))
        hp = target.current_hp if hp_left is None else hp_left
        if hp <= 0:
            return 0.0
        if not move.is_damaging:
            return 0.0
        move = passives.retyped(user, move, eng.weather)
        if passives.abil(target) == "wonder-guard" \
                and passives.immunity_or_absorb(target, move, user) == "immune":
            return 0.0
        dmg = self._raw_damage(eng, move, user, target)
        if dmg <= 0:
            return 0.0
        hit_rate = (move.accuracy or 100) / 100
        score = min(dmg, hp) * hit_rate
        if dmg >= hp:                   # prefer finishing the target off
            score += 1000 * hit_rate
        return score

    def _raw_damage(self, eng, move, user, target) -> float:
        """What a move that connects does on average, all hits together."""
        if matchup(eng.data, user, target, move) == 0 \
                or special.hopeless(user, target, move):
            return 0.0
        flat = movex.flat_damage(user, target, move)
        if flat is not None:
            return flat
        dmg, _ = calc_damage(eng.data, user, target, move, rng=self._avg,
                             crit=move.id in special.ALWAYS_CRIT,
                             weather=eng.weather)
        return dmg * (len(special.beaters(user)) if move.id == "beat-up"
                      else move.effect.min_hits or 1)

    def _move_damage(self, eng, move_id: str, user, target) -> float:
        """Plain expected damage (no KO bonus), for planning."""
        if move_id in ("recharge", "struggle"):
            return 0.0
        move = eng.data.move(move_id)
        if not move.is_damaging:
            return 0.0
        move = passives.retyped(user, move, eng.weather)
        return self._raw_damage(eng, move, user, target) \
            * (move.accuracy or 100) / 100

    def choose_action(self, eng: BattleEngine):
        moves = [a for a in eng.legal_actions(self.side) if isinstance(a, MoveAction)]
        scored = [(self._expected_damage(eng, a.move_id), self.rng.random(), a)
                  for a in moves]
        scored.sort(reverse=True, key=lambda t: (t[0], t[1]))
        best_dmg, _, best = scored[0]
        if best_dmg <= 0:  # nothing damaging: pick a random (likely status) move
            return self.rng.choice(moves)
        return best

    def _ally_harm(self, eng, move_id: str, user, slot: int) -> float:
        """What a move that hits everyone costs the side itself, in the
        units of `_expected_damage`. The simple AI doesn't look."""
        return 0.0

    def choose_actions(self, eng: BattleEngine, n: int = 1,
                       slots=None) -> list:
        """Return n actions (1 for singles, 2 for doubles), or one for each
        of `slots` when someone else commands the rest. In doubles each
        battler scores every move against every standing foe, from its
        own stats, and takes the best (move, target). Damage planned by
        the battlers before it counts against the target, so a foe about
        to be knocked out isn't hit twice and the attacks spread out."""
        foe_side = other(self.side)
        foes = eng.actives(foe_side)
        left = {i: bp.current_hp for i, bp in enumerate(foes)}
        out = []
        for slot in range(n) if slots is None else slots:
            user = eng.actives(self.side)[slot]
            moves = [a for a in eng.legal_actions(self.side, slot)
                     if isinstance(a, MoveAction)]
            live = [i for i in left if left[i] > 0 and not foes[i].fainted]
            live = live or _live_foe_slots(eng, self.side) or [0]
            if not moves:
                out.append(MoveAction("struggle", target_slot=live[0]))
                continue
            scored = []
            for a in moves:
                mv = (None if a.move_id in ("struggle", "recharge")
                      else eng.data.move(a.move_id))
                if mv is not None and mv.target in movex.SPREAD:
                    # hits every foe, at 3/4 power if that is more than one
                    around = mv.target == "all-other-pokemon"
                    sc = self._shared(eng, mv, slot, live) \
                        * sum(self._expected_damage(
                            eng, a.move_id, user, foes[i], left[i])
                            for i in live)
                    if around:
                        sc -= self._ally_harm(eng, a.move_id, user, slot)
                    scored.append((sc, self.rng.random(), a, -1))
                    continue
                for i in live:
                    sc = self._expected_damage(eng, a.move_id, user, foes[i],
                                               left[i])
                    scored.append((sc, self.rng.random(), a, i))
            scored.sort(reverse=True, key=lambda t: (t[0], t[1]))
            best_sc, _, best, tgt = scored[0]
            if best_sc <= 0:            # nothing damaging: any move, any foe
                safe = [a for a in moves
                        if not any(s[2] is a and s[0] < 0 for s in scored)]
                best, tgt = self.rng.choice(safe or moves), self.rng.choice(live)
            if best.target_slot >= 0:   # forced (charging / locked) move
                out.append(best)
                continue
            hit = [i for i in live] if tgt < 0 else [tgt]
            for i in hit:
                dmg = self._move_damage(eng, best.move_id, user, foes[i])
                left[i] -= dmg * (self._shared(
                    eng, eng.data.move(best.move_id), slot, live)
                    if tgt < 0 else 1)
            out.append(MoveAction(best.move_id,
                                  target_slot=tgt if tgt >= 0 else live[0]))
        return out

    def _shared(self, eng, move, slot: int, live) -> float:
        """How much of a spread move's power each of its targets gets."""
        mates = [i for i, bp in enumerate(eng.actives(self.side))
                 if i != slot and not bp.fainted]
        n = len(live) + (len(mates) if move.target == "all-other-pokemon"
                         else 0)
        return 0.75 if n > 1 else 1.0

    def choose_replacement(self, eng: BattleEngine, slot: int = 0) -> int:
        # Send the benched Pokemon with the highest remaining HP fraction.
        bench = eng.bench(self.side, slot)
        return max(bench, key=lambda i: eng.parties[self.side][i].current_hp
                   / eng.parties[self.side][i].max_hp)
