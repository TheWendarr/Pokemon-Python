"""How a good trainer fights: heals with items, uses status and stat moves
when they pay off, and switches out of a bad match.

Every choice is scored in the same unit, the share of the foe's HP it is
worth, so a status move can be weighed against an attack. `GreedyAI` only
ever looks at damage; `TrainerAI` with `smart=False` is that plus items.
"""
from __future__ import annotations

from ..data.models import STATUS
from . import moves as movex, passives
from .ai import GreedyAI
from .state import ItemAction, MoveAction, SwitchAction, other

LOW_HP = 0.25                   # below this share of HP a potion is due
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
    def __init__(self, side, rng=None, *, items=(), smart: bool = True):
        super().__init__(side, rng)
        self.items = parse_items(items)
        self.smart = smart
        self._boosted: set = set()       # battlers given an X item
        self._switched = -9               # the turn of the last switch

    # ── items ────────────────────────────────────────────────────────
    def _wants(self, item, bp) -> bool:
        """Is this the moment to use the item on the battler?"""
        hp = bp.current_hp / bp.max_hp
        if item is None or item.revive or item.is_ball:
            return False
        if item.heal:
            return hp <= LOW_HP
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
        if not move.is_damaging or move.power is None \
                or move.type != "typeless" \
                and eng.data.effectiveness(move.type, foe.types) == 0:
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
            if move.effect.healing > 0 or move_id == "rest":
                return worth
            return worth * self._time_for_it(eng, user, foe)
        share = self._damage_share(eng, move, user, foe)
        left = foe.current_hp / foe.max_hp
        sure = (move.accuracy or 100) / 100
        if share >= left * sure > 0:
            worth = (KNOCK_OUT + (0.3 if move.priority > 0 else 0)) * sure
        else:
            worth = min(share, left)
        if move_id in ("explosion", "self-destruct") \
                and user.current_hp > user.max_hp * LOW_HP:
            worth -= 1.0
        if move.effect.drain < 0:
            worth -= 0.1
        return worth

    # ── switching ────────────────────────────────────────────────────
    @staticmethod
    def _threat(eng, foe, bp) -> float:
        """How hard the foe's own types hit this battler."""
        return max(eng.data.effectiveness(t, bp.types) for t in foe.types)

    def _match(self, eng, bp, foe) -> float:
        """How well a creature would do against the foe."""
        return min(self._hardest(eng, bp, foe), 1.0) - 0.25 * self._threat(eng, foe, bp) \
            + 0.2 * bp.current_hp / bp.max_hp

    def _switch(self, eng, best: float):
        """A better match on the bench, if staying in is a bad idea."""
        outs = [a for a in eng.legal_actions(self.side)
                if isinstance(a, SwitchAction)]
        if not outs or eng.turn - self._switched < 3:
            return None
        me, foe = eng.active(self.side), eng.active(other(self.side))
        doomed = me.vol.perish_count == 1
        stuck = best < 0.05
        outmatched = self._threat(eng, foe, me) >= 2 and best < 0.35 \
            and me.current_hp > me.max_hp * 0.4
        weakened = min(me.stages["attack"], me.stages["special_attack"]) <= -3 \
            and best < 0.25
        if not (doomed or stuck or outmatched or weakened):
            return None
        if not (doomed or stuck) and self.rng.random() < 0.5:
            return None
        party = eng.parties[self.side]
        go = max(outs, key=lambda a: self._match(eng, party[a.party_index], foe))
        if not doomed and self._match(eng, party[go.party_index], foe) \
                < self._match(eng, me, foe) + 0.2:
            return None
        self._switched = eng.turn
        return go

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
        """Doubles: attacks are planned as GreedyAI does, then a battler
        whose attack is worth less than a status move uses that instead;
        one item a turn."""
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
        return out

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
        foe = next((bp for bp in eng.actives(other(self.side))
                    if not bp.fainted), eng.active(other(self.side)))
        party = eng.parties[self.side]
        return max(eng.bench(self.side, slot),
                   key=lambda i: self._match(eng, party[i], foe))
