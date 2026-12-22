"""How a good trainer fights: heals with items, uses status and stat moves
when they pay off, and switches out of a bad match.

Every choice is scored in the same unit, the share of the foe's HP it is
worth, so a status move can be weighed against an attack. `GreedyAI` only
ever looks at damage; `TrainerAI` with `smart=False` is that plus items.

`style` gives a smart trainer habits (contract.TRAINER_STYLES):
    attacker   attacks and stays in, whatever happens
    setup      opens with weather, hazards, screens or a stat boost
    tricky     is fonder of ailments and of lowering stats
    risky      doesn't mind a move that may miss, or blowing itself up
    cautious   heals at half HP and leaves a bad match at once
"""
from __future__ import annotations

from ..data.models import STATUS
from . import moves as movex, passives, special
from .ai import GreedyAI
from .state import ItemAction, MoveAction, SwitchAction, other

LOW_HP = 0.25                   # below this share of HP a potion is due
CAREFUL_HP = 0.5                # the same for a cautious trainer
OPENING = 0.6                   # what setting up is worth to those who like it
KNOCK_OUT = 1.5                 # what finishing the foe off is worth
WEATHER = {"rain-dance": "rain", "sunny-day": "sun", "hail": "hail",
           "sandstorm": "sandstorm"}
HAZARDS = {"stealth-rock": ("stealth_rock", 1), "spikes": ("spikes", 3),
           "toxic-spikes": ("toxic_spikes", 2)}
SCREENS = {"reflect": "physical", "light-screen": "special"}
# what an ailment on a healthy foe is worth
AILMENTS = {"sleep": 0.6, "paralysis": 0.35, "burn": 0.3, "poison": 0.25,
            "toxic": 0.45, "confusion": 0.3, "leech-seed": 0.4, "yawn": 0.4}
GUARDS = {"protect", "detect", "endure"}


def parse_items(spec) -> list[str]:
    """'hyper-potion:2|full-heal' (or a list of ids) as a flat list."""
    if not spec:
        return []
    if not isinstance(spec, str):
        return list(spec)
    out = []
    for part in spec.split("|"):
        name, _, n = part.strip().partition(":")
        out += [name] * int(n or 1)
    return out


class TrainerAI(GreedyAI):
    def __init__(self, side, rng=None, *, items=(), smart: bool = True,
                 style=()):
        super().__init__(side, rng)
        self.style = set(parse_items(style))
        self.heal_at = CAREFUL_HP if "cautious" in self.style else LOW_HP
        self.items = parse_items(items)
        self.smart = smart
        self._boosted: set = set()       # battlers given an X item
        self._switched: dict = {}         # slot -> the turn of its last switch

    # ── items ────────────────────────────────────────────────────────
    def _wants(self, item, bp) -> bool:
        """Is this the moment to use the item on the battler?"""
        hp = bp.current_hp / bp.max_hp
        if item is None or item.revive or item.is_ball:
            return False
        if item.heal:
            return hp <= self.heal_at
        if item.cures:
            return bool(bp.status) and ("all" in item.cures
                                        or bp.status in item.cures)
        if item.stages or item.crit or item.guard:
            return hp > 0.7 and id(bp) not in self._boosted
        return False

    def _use_item(self, eng, slot: int = 0):
        index = eng.active_slots[self.side][slot]
        bp = eng.parties[self.side][index]
        v = bp.vol
        if bp.fainted or v.recharging or v.charging or v.rampage_move:
            return None
        for name in self.items:
            item = eng.data.item(name)
            if self._wants(item, bp):
                self.items.remove(name)
                if not (item.heal or item.cures):
                    self._boosted.add(id(bp))
                return ItemAction(name, index)
        return None

    # ── what a move is worth ─────────────────────────────────────────
    def _damage_share(self, eng, move, user, foe) -> float:
        """Expected damage as a share of the foe's full HP."""
        if not move.is_damaging:
            return 0.0
        return self._move_damage(eng, move.id, user, foe) / foe.max_hp

    @staticmethod
    def _ailment_lands(eng, ailment: str, move, foe) -> bool:
        side = eng.sides[eng.side_of(foe)]
        if ailment == "leech-seed":
            return "grass" not in foe.types and not foe.vol.leech_seeded
        if side.safeguard > 0:
            return False
        if ailment == "confusion":
            return foe.vol.confusion_turns <= 0 \
                and not passives.confusion_blocked(foe)
        if move.id == "thunder-wave" \
                and eng.data.effectiveness("electric", foe.types) == 0:
            return False
        status = "poison" if ailment == "yawn" else ailment
        return foe.status is None \
            and (ailment == "yawn" or not passives.status_blocked(foe, status)) \
            and not set(foe.types) & set(
                movex.STATUS_TYPE_IMMUNITY.get(ailment, ()))

    def _status_worth(self, eng, move, user, foe) -> float:
        mine, theirs = eng.sides[self.side], eng.sides[other(self.side)]
        hp, eff, name = user.current_hp / user.max_hp, move.effect, move.id
        if special.hopeless(user, foe, move):
            return 0.0
        if name == "memento" and hp > LOW_HP:
            return 0.0
        if name in HAZARDS:
            attr, most = HAZARDS[name]
            left = len(eng.bench(other(self.side)))
            if int(getattr(theirs, attr)) >= most:
                return 0.0
            return min(0.5, 0.15 * left) / (1 + int(getattr(theirs, attr)))
        if name in SCREENS:
            up = getattr(mine, name.replace("-", "_")) > 0
            hits = {eng.data.move(s.move_id).category for s in foe.moves}
            return 0.3 if not up and SCREENS[name] in hits else 0.0
        if name in WEATHER:
            return 0.2 if eng.weather != WEATHER[name] else 0.0
        if name in GUARDS:
            return 0.05
        if name == "rest" or eff.healing > 0:
            if hp > 0.5 or name == "rest" and user.status == "sleep":
                return 0.0
            return 0.9 * (1 - hp)
        worth = 0.0
        ailment = "toxic" if name in movex.TOXIC_MOVES else eff.ailment
        if ailment in AILMENTS and not move.targets_user:
            if not self._ailment_lands(eng, ailment, move, foe):
                return 0.0
            worth = AILMENTS[ailment]
            slower = user.effective_speed(eng.weather) \
                < foe.effective_speed(eng.weather)
            if ailment == "paralysis" and slower:
                worth += 0.15
            worth *= min(1.0, foe.current_hp / foe.max_hp + 0.3)
        for sc in eff.stat_changes:
            if move.targets_user:
                room = user.stages[sc.stat] < 2 and sc.change > 0
                worth += 0.18 * sc.change if room and hp > 0.6 else 0.0
            elif sc.change < 0 and foe.stages[sc.stat] > -2 \
                    and theirs.mist <= 0:
                worth += 0.09 * -sc.change
        if worth == 0.0 and not eff.stat_changes and not eff.ailment:
            worth = 0.04                    # who knows: better than nothing
        return worth * (move.accuracy or 100) / 100

    def _hardest(self, eng, user, foe) -> float:
        """The best attack of `user` as a share of the foe's full HP."""
        return max((self._damage_share(eng, eng.data.move(s.move_id), user, foe)
                    for s in user.moves if s.pp > 0), default=0.0)

    def _time_for_it(self, eng, user, foe) -> float:
        """0..1: does a status move have the turns it takes to pay off?
        Not if the foe falls to the next hits anyway, nor if we do."""
        mine = self._hardest(eng, user, foe)
        theirs = self._hardest(eng, foe, user)
        hits = foe.current_hp / foe.max_hp / max(mine, 0.01)
        lasts = user.current_hp / user.max_hp / max(theirs, 0.01)
        return max(0.0, min(1.0, (hits - 1) / 2)) \
            * max(0.0, min(1.0, (lasts - 0.7) / 1.5))

    def _worth(self, eng, move_id: str, user, foe) -> float:
        if move_id in ("struggle", "recharge"):
            return 0.0
        move = eng.data.move(move_id)
        if move.category == STATUS:
            worth = self._status_worth(eng, move, user, foe)
            if "attacker" in self.style:
                return worth * 0.01
            if move.effect.healing > 0 or move_id == "rest":
                return worth
            worth *= self._time_for_it(eng, user, foe)
            return self._habit(move, user, worth) if self.style else worth
        share = self._damage_share(eng, move, user, foe)
        left = foe.current_hp / foe.max_hp
        sure = (move.accuracy or 100) / 100
        if "risky" in self.style:
            share, sure = share / sure, 1.0
        if share >= left * sure > 0:
            worth = (KNOCK_OUT + (0.3 if move.priority > 0 else 0)) * sure
        else:
            worth = min(share, left)
        if move_id in ("explosion", "self-destruct", "final-gambit") \
                and user.current_hp > user.max_hp * (
                    0.6 if "risky" in self.style else LOW_HP):
            worth -= 1.0
        if move.effect.drain < 0:
            worth -= 0.1
        if move_id == "focus-punch":            # likely to be hit first
            worth *= 0.4
        elif move_id == "bide":
            worth = 0.1
        elif move_id in special.DELAYED:        # it comes, but not yet
            worth = min(worth, 0.6) * 0.7
        return worth

    def _habit(self, move, user, worth: float) -> float:
        """A status move as a trainer of this style sees it. One that has
        nothing to do is worth no more to them than to anyone."""
        if worth <= 0.05:
            return worth
        at_foe = not move.targets_user and (
            move.effect.ailment or any(sc.change < 0
                                       for sc in move.effect.stat_changes))
        if "tricky" in self.style and at_foe:
            worth *= 1.6
        if "setup" in self.style and not at_foe and not user.vol.last_move:
            worth += OPENING
        return worth

    # ── switching ────────────────────────────────────────────────────
    @staticmethod
    def _threat(eng, foe, bp) -> float:
        """How hard the foe's own types hit this battler."""
        return max(eng.data.effectiveness(t, bp.types) for t in foe.types)

    def _match(self, eng, bp, *foes) -> float:
        """How well a creature would do against the foe, or two at once:
        its best attack on either, less the harder of their hits."""
        return min(max(self._hardest(eng, bp, f) for f in foes), 1.0) \
            - 0.25 * max(self._threat(eng, f, bp) for f in foes) \
            + 0.2 * bp.current_hp / bp.max_hp

    def _facing(self, eng) -> list:
        """The foes on the field that can still fight."""
        foes = eng.actives(other(self.side))
        return [f for f in foes if not f.fainted] or foes[:1]

    def _switch(self, eng, best: float, slot: int = 0, taken=()):
        """A better match on the bench, if staying in is a bad idea.
        `best` is what the battler's best move is worth; `taken` are
        those going in for its partner this turn."""
        outs = [a for a in eng.legal_actions(self.side, slot)
                if isinstance(a, SwitchAction) and a.party_index not in taken]
        if not outs or eng.turn - self._switched.get(slot, -9) < 3:
            return None
        me, foes = eng.actives(self.side)[slot], self._facing(eng)
        doomed = me.vol.perish_count == 1
        if taken and not doomed:            # one at a time, if there's a choice
            return None
        if "attacker" in self.style and not doomed:
            return None
        careful = "cautious" in self.style
        stuck = best < 0.05
        outmatched = max(self._threat(eng, f, me) for f in foes) >= 2 \
            and best < (0.5 if careful else 0.35) \
            and me.current_hp > me.max_hp * 0.4
        weakened = min(me.stages["attack"], me.stages["special_attack"]) <= -3 \
            and best < 0.25
        if not (doomed or stuck or outmatched or weakened):
            return None
        if not (doomed or stuck or careful) and self.rng.random() < 0.5:
            return None
        party = eng.parties[self.side]
        go = max(outs, key=lambda a: self._match(
            eng, party[a.party_index], *foes))
        if not doomed and self._match(eng, party[go.party_index], *foes) \
                < self._match(eng, me, *foes) + 0.2:
            return None
        self._switched[slot] = eng.turn
        return go

    def _ally_harm(self, eng, move_id: str, user, slot: int) -> float:
        """Damage to the partner next to the user, a little more dearly
        than the same to a foe."""
        if not self.smart:
            return 0.0
        move = passives.retyped(user, eng.data.move(move_id), eng.weather)
        return 1.2 * 0.75 * sum(
            self._expected_damage(eng, move_id, user, bp)
            for i, bp in enumerate(eng.actives(self.side))
            if i != slot and not bp.fainted
            and not passives.immunity_or_absorb(bp, move, user))

    # ── the choice ───────────────────────────────────────────────────
    def choose_action(self, eng):
        item = self._use_item(eng)
        if item is not None:
            return item
        if not self.smart:
            return super().choose_action(eng)
        user, foe = eng.active(self.side), eng.active(other(self.side))
        moves = [a for a in eng.legal_actions(self.side)
                 if isinstance(a, MoveAction)]
        scored = [(self._worth(eng, a.move_id, user, foe), a) for a in moves]
        best = max(w for w, _ in scored)
        out = self._switch(eng, best)
        if out is not None:
            return out
        # not a machine: near-equal choices vary from turn to turn
        return max(scored, key=lambda s: s[0] * self.rng.uniform(0.9, 1.0)
                   + self.rng.random() * 0.01)[1]

    def choose_actions(self, eng, n: int = 1, slots=None) -> list:
        """Doubles: attacks are planned as GreedyAI does, sparing the
        partner, then a battler whose attack is worth less than a status
        move uses that instead, and one with nothing good to do makes way
        for a better match. One item and one such switch a turn."""
        slots = range(n) if slots is None else slots
        out = super().choose_actions(eng, n, slots)
        for k, slot in enumerate(slots):
            item = self._use_item(eng, slot)
            if item is not None:
                out[k] = item
                break
        if self.smart:
            aimed: set = set()            # (move, foe): once a turn is enough
            for k, slot in enumerate(slots):
                if isinstance(out[k], MoveAction):
                    out[k] = self._maybe_status(eng, slot, out[k], aimed)
            taken: list = []
            for k, slot in enumerate(slots):
                me = eng.actives(self.side)[slot]
                if not isinstance(out[k], MoveAction) or me.fainted:
                    continue
                go = self._switch(eng, self._best(eng, slot, out[k]), slot,
                                  taken)
                if go is not None:
                    out[k] = go
                    taken.append(go.party_index)
        return out

    def _best(self, eng, slot: int, plan) -> float:
        """What a planned move is worth, on whichever foe it does best:
        two battlers finishing off one foe is no reason to leave."""
        user = eng.actives(self.side)[slot]
        return max(self._worth(eng, plan.move_id, user, f)
                   for f in self._facing(eng))

    def _maybe_status(self, eng, slot: int, plan, aimed: set):
        user = eng.actives(self.side)[slot]
        foes = eng.actives(other(self.side))
        t = plan.target_slot
        if user.fainted or not 0 <= t < len(foes) or foes[t].fainted:
            return plan
        foe, pick = foes[t], plan
        best = self._worth(eng, plan.move_id, user, foe)
        for a in eng.legal_actions(self.side, slot):
            if not isinstance(a, MoveAction) or a.target_slot >= 0 \
                    or a.move_id in ("struggle", "recharge") \
                    or eng.data.move(a.move_id).category != STATUS \
                    or (a.move_id, t) in aimed:
                continue
            worth = self._worth(eng, a.move_id, user, foe)
            if worth > best:
                best, pick = worth, MoveAction(a.move_id, target_slot=t)
        if pick is not plan:
            aimed.add((pick.move_id, t))
        return pick

    def choose_replacement(self, eng, slot: int = 0) -> int:
        if not self.smart:
            return super().choose_replacement(eng, slot)
        party, foes = eng.parties[self.side], self._facing(eng)
        return max(eng.bench(self.side, slot),
                   key=lambda i: self._match(eng, party[i], *foes))
