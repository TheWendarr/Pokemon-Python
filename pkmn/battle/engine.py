"""BattleEngine: a pure, deterministic Gen 5-style battle resolver.

Properties that matter:
  * No disk I/O, no printing. Inputs are Actions; outputs are Events.
  * All randomness flows through one injected random.Random, so battles
    are seedable and tests are deterministic.
  * Phase machine: WAITING_ACTIONS -> (maybe WAITING_REPLACEMENT) ->
    ... -> OVER. The caller drives it; the engine never blocks.

Phase 2 adds: abilities, held items, weather, entry hazards, screens,
Protect, two-turn / recharge / rampage moves, partial trapping, Leech
Seed, choice locks, and forced switching. See docs/ROADMAP.md.
"""
from __future__ import annotations

import random
from enum import Enum
from typing import Optional

from ..core import obedience
from ..core.pokemon import PokemonState
from ..core.stats import crit_chance
from ..data.repository import GameData
from . import moves as movex
from . import passives, special
from .events import E, Event
from .field import SideState
from .state import (BattlePokemon, CatchAction, ItemAction, MoveAction, P1,
                    P2, RunAction, SIDES, SwitchAction, other)


class Phase(str, Enum):
    WAITING_ACTIONS = "waiting_actions"
    WAITING_REPLACEMENT = "waiting_replacement"
    OVER = "over"


class BattleError(Exception):
    pass


class BattleEngine:
    def __init__(self, data: GameData, party1: list, party2: list, *,
                 wild: bool = False, rng: Optional[random.Random] = None,
                 dex_caught: int = 0, format: str = "single",
                 owners: Optional[dict] = None):
        """`owners`: when two trainers share a side of a double battle,
        {side: [whose each party member is, 0 or 1]}. Slot 0 then belongs
        to owner 0 and slot 1 to owner 1, and each sends in only their
        own. Side p1 loses once owner 0 (the player) has nobody left."""
        if not party1 or not party2:
            raise BattleError("Both sides need at least one Pokemon")
        self.data = data
        self.rng = rng or random.Random()
        self.wild = wild
        self.format = format
        self.parties = {P1: [BattlePokemon(data, s) for s in party1],
                        P2: [BattlePokemon(data, s) for s in party2]}
        for bp in self.parties[P1] + self.parties[P2]:
            bp.eng = self
        n_slots = 2 if format == "double" else 1
        self.owners = (owners or {}) if n_slots == 2 else {}
        self.active_slots: dict[str, list[int]] = {}
        for side in SIDES:
            able = [i for i, bp in enumerate(self.parties[side]) if not bp.fainted]
            if not able:
                raise BattleError("Both sides need at least one able Pokemon")
            who = self.owners.get(side)
            if who:                        # the first able one of each
                able = [next((i for i in able if who[i] == o), None)
                        for o in (0, 1)]
                if None in able:
                    raise BattleError("Both partners need an able Pokemon")
            self.active_slots[side] = able[:n_slots]
        self.active_idx = {P1: self.active_slots[P1][0],
                           P2: self.active_slots[P2][0]}
        self.phase = Phase.WAITING_ACTIONS
        self.pending_replacements: set = set()
        self.winner: Optional[str] = None   # 'p1' | 'p2' | 'draw' | 'escaped' | 'caught'
        self.turn = 0
        self.run_attempts = 0
        self.caught_pokemon: Optional[PokemonState] = None
        self.dex_caught = dex_caught         # species owned -> critical-capture rate
        self.obey_cap: Optional[int] = None    # see core/obedience.py
        self.raw_weather: Optional[str] = None  # rain, sun, sandstorm, hail
        self.weather_turns = 0              # -1 == ability weather (no expiry)
        self.sides = {P1: SideState(), P2: SideState()}
        self.sport = {"mud": 0, "water": 0}   # Mud/Water Sport (5 turns)
        self.trick_room: int = 0
        self.gravity_turns: int = 0
        self.magic_room: int = 0
        self.wonder_room: int = 0
        self.log: list[Event] = []
        # The real field while _do_move_doubles points slot 0 at the actor.
        self._true_slots: dict[str, list[int]] = {}
        self._acting_slot: Optional[int] = None
        self._queue: list = []              # (side, slot, action, battler)
        self._pivot: Optional[tuple] = None   # who leaves: (battler, carry)
        self.acting = False                 # in the middle of a turn
        self.again = self.more = False      # a move on several targets
        self.used: list = []                # (battler, move id) this turn
        self.last_used: Optional[str] = None
        self.terrain = "indoor"             # the backdrop: Nature Power
        self.coins = 0                      # Pay Day
        self.taken: list = []               # (battler, item): Knock Off
        ev = [Event(E.BATTLE_START, None, {"wild": wild})]
        for side in SIDES:
            for slot in range(len(self.active_slots[side])):
                ev.append(self._send_in_event(side, slot))
        sendin = [(side, slot) for side in SIDES
                  for slot in range(len(self.active_slots[side]))]
        sendin.sort(key=lambda ss: self.actives(ss[0])[ss[1]].effective_speed(),
                    reverse=True)
        for side, slot in sendin:
            passives.switch_in(self, side, self.actives(side)[slot], ev)
        self.log.extend(ev)
        self._start_events = ev

    # ── helpers ──────────────────────────────────────────────────────
    def _first_able(self, side):
        for i, bp in enumerate(self.parties[side]):
            if not bp.fainted:
                return i
        return None

    def active(self, side: str) -> BattlePokemon:
        return self.parties[side][self.active_idx[side]]

    def actives(self, side: str) -> list[BattlePokemon]:
        return [self.parties[side][i] for i in self.active_slots[side]]

    def _set_active(self, side: str, party_index: int, slot: int = 0) -> None:
        """Point a slot at a new party member, keeping active_idx (slot 0
        mirror) and active_slots in sync. During a doubles move, when slot
        0 stands in for the actor, `slot` is still the real slot: the
        change goes to the real field and to the stand-in if it is the
        actor's."""
        if side in self._true_slots:
            self._true_slots[side][slot] = party_index
            if slot == self._acting_slot:
                self.active_slots[side][0] = party_index
                self.active_idx[side] = party_index
            if slot != 0:
                self.active_slots[side][slot] = party_index
            return
        self.active_slots[side][slot] = party_index
        if slot == 0:
            self.active_idx[side] = party_index

    def swap_slots(self, side: str) -> None:
        """The two battlers of `side` trade places, also while slot 0
        stands in for the one acting."""
        slots = self.field(side)
        slots.reverse()
        if side in self._true_slots:
            self._acting_slot = 1 - self._acting_slot
        else:
            self.active_idx[side] = slots[0]

    def side_of(self, bp: BattlePokemon) -> str:
        for side in SIDES:
            if self.active(side) is bp:
                return side
        for side in SIDES:
            if bp in self.parties[side]:
                return side
        return "?"

    def field(self, side: str) -> list[int]:
        """Party indexes on the field by slot. Unlike `active_slots`, it
        is right during a doubles move, when slot 0 stands in for the
        actor."""
        return self._true_slots.get(side) or self.active_slots[side]

    def slot_of(self, bp: BattlePokemon, side: Optional[str] = None) -> Optional[int]:
        """The field slot `bp` stands in, or None if it isn't on the field."""
        side = side or self.side_of(bp)
        party = self.parties.get(side, [])
        for slot, idx in enumerate(self.field(side) if party else []):
            if party[idx] is bp:
                return slot
        return None

    def event(self, type: E, bp: BattlePokemon, data: Optional[dict] = None,
              side: Optional[str] = None) -> Event:
        """An event about battler `bp`, with its side and slot filled in.
        Pass `side` when the event belongs to a different side than the
        battler (the slot is then left out)."""
        own = self.side_of(bp)
        side = own if side is None else side
        slot = self.slot_of(bp, own) if side == own else None
        return Event(type, side, data if data is not None else {}, slot)

    def _send_in_event(self, side: str, slot: int = 0) -> Event:
        idx = self.field(side)[slot]
        bp = self.parties[side][idx]
        passives.disguise(self, side, bp)
        return Event(E.SEND_IN, side, {"pokemon": bp.name, "level": bp.level,
                                       "hp": bp.current_hp, "max_hp": bp.max_hp,
                                       "party_index": idx, "slot": slot,
                                       "bench": len(self.bench(side)),
                                       **passives.looks(bp)}, slot)

    def crit_chance_for(self, user: BattlePokemon, move,
                        defender: Optional[BattlePokemon] = None) -> float:
        if defender is not None and \
                self.sides[self.side_of(defender)].lucky_chant > 0:
            return 0.0
        if defender is not None and \
                passives.abil(defender) in ("battle-armor", "shell-armor"):
            return 0.0
        if move.id in special.ALWAYS_CRIT:
            return 2.0
        return crit_chance(move.crit_stage + passives.crit_bonus(user))

    def speed_of(self, side: str) -> int:
        return self._side_speed(side, self.active(side))

    def _side_speed(self, side: str, bp) -> int:
        s = bp.effective_speed(self.weather)
        if self.sides[side].tailwind > 0:
            s *= 2
        if self.sides[side].swamp > 0:
            s //= 4
        return s

    def speed_of_slot(self, side: str, slot: int) -> int:
        bp = self.parties[side][self.active_slots[side][slot]]
        return self._side_speed(side, bp)

    def announce_faint(self, bp: BattlePokemon, events) -> None:
        if bp.fainted and not getattr(bp, "_faint_announced", False):
            bp._faint_announced = True
            events.append(self.event(E.FAINT, bp, {"pokemon": bp.name}))
            self.sides[self.side_of(bp)].fell_turn = self.turn

    def bench(self, side: str, slot: Optional[int] = None) -> list[int]:
        """Who can still come in, into `slot` if given (partners only send
        in their own)."""
        who = self.owners.get(side)
        return [i for i, bp in enumerate(self.parties[side])
                if i not in self.field(side) and not bp.fainted
                and (not who or slot is None or who[i] == slot)]

    def screened(self, defender_side: str, move) -> bool:
        ss = self.sides[defender_side]
        return ((move.category == "physical" and ss.reflect > 0)
                or (move.category == "special" and ss.light_screen > 0))

    @property
    def weather(self) -> Optional[str]:
        """The weather as it is felt: Cloud Nine and Air Lock switch its
        effects off (`raw_weather` goes on all the same)."""
        if self.raw_weather and passives.suppress_weather(self):
            return None
        return self.raw_weather

    @weather.setter
    def weather(self, kind: Optional[str]) -> None:
        self.raw_weather = kind

    def set_weather(self, kind: str, turns: int, events) -> None:
        self.weather = kind
        self.weather_turns = turns
        events.append(Event(E.WEATHER_START, None, {"weather": kind}))
        passives.weather_changed(self, events)

    def legal_actions(self, side: str, slot: int = 0) -> list:
        if self.phase != Phase.WAITING_ACTIONS:
            return []
        if slot >= len(self.active_slots[side]):
            return []
        bp = self.parties[side][self.active_slots[side][slot]]
        v = bp.vol
        if v.recharging:
            return [MoveAction("recharge")]
        if v.charging:
            return [MoveAction(v.charging)]
        if v.rampage_move:
            return [MoveAction(v.rampage_move)]
        usable = bp.usable_moves()
        if v.choice_lock:
            usable = [s for s in usable if s.move_id == v.choice_lock]
        if v.encore_move:
            usable = [s for s in usable if s.move_id == v.encore_move]
        if v.tormented and v.last_move:
            usable = [s for s in usable if s.move_id != v.last_move]
        if v.disable_turns > 0 and v.disabled_move:
            usable = [s for s in usable if s.move_id != v.disabled_move]
        foe = self.active(other(side))
        if foe.vol.imprison:
            sealed = {s.move_id for s in foe.state.moves}
            usable = [s for s in usable if s.move_id not in sealed]
        if v.taunt_turns > 0:
            usable = [s for s in usable
                      if self.data.move(s.move_id).is_damaging]
        actions: list = ([MoveAction(s.move_id) for s in usable]
                         if usable else [MoveAction("struggle")])
        # Check ability-based trapping by the foe
        _trapped_by_foe = False
        shed_shell = passives.held(bp) == "shed-shell"
        if v.lifted_by is not None:
            pass                            # up in the air: no way out
        elif v.trap_turns <= 0 and not v.no_escape and not v.ingrained:
            _trapped_by_foe = passives.trapped(self, bp)
            if not _trapped_by_foe:
                actions += [SwitchAction(i) for i in self.bench(side, slot)]
        elif v.trap_turns > 0 and shed_shell:
            # Shed Shell escapes partial trapping too
            actions += [SwitchAction(i) for i in self.bench(side, slot)]
        if self.wild and side == P1 and (
                not _trapped_by_foe or passives.abil(bp) == "run-away"):
            actions.append(RunAction())
        return actions

    # ── action ordering ──────────────────────────────────────────────
    def _category_priority(self, action, side: str | None = None,
                           slot: int = 0) -> int:
        if isinstance(action, RunAction):       # a wild foe flees in its turn
            return 8 if side != P2 else 0
        if isinstance(action, (ItemAction, CatchAction)):
            return 7
        if isinstance(action, SwitchAction):
            return 6
        move = self._resolve_move(action)
        p = move.priority
        # Prankster: status moves gain +1 priority
        if side is not None and not move.is_damaging:
            if passives.abil(self.actives(side)[slot]) == "prankster":
                p += 1
        return p

    def _resolve_move(self, action: MoveAction):
        if action.move_id == "struggle":
            return movex.STRUGGLE
        if action.move_id == "recharge":
            return movex.RECHARGE_PSEUDO
        return self.data.move(action.move_id)

    # ── public API ───────────────────────────────────────────────────
    def submit_turn(self, p1_action, p2_action) -> list[Event]:
        if self.phase != Phase.WAITING_ACTIONS:
            raise BattleError(f"Cannot submit actions in phase {self.phase}")
        if isinstance(p1_action, list):
            return self._submit_turn_doubles(p1_action, p2_action)
        self.turn += 1
        events: list[Event] = [Event(E.TURN_START, None, {"turn": self.turn})]
        for side in SIDES:
            self.sides[side].new_turn()
            for bp in self.actives(side):
                self._new_turn(bp)

        pairs = [(P1, p1_action), (P2, p2_action)]
        spd_sign = -1 if self.trick_room > 0 else 1
        # Pre-compute speed overrides for order items (Quick Claw, Custap Berry,
        # Lagging Tail, Full Incense) so the RNG is consumed in consistent order
        speed_override = {}
        for s, a in pairs:
            if not isinstance(a, MoveAction):
                continue
            bp = self.active(s)
            it = passives.held(bp)
            if it == "quick-claw" and self.rng.randint(1, 16) <= 3:
                speed_override[s] = 999999
            elif it == "custap-berry" and bp.current_hp * 4 <= bp.max_hp:
                bp.state.held_item = None
                passives.on_item_consumed(bp, "custap-berry")
                events.append(self.event(E.ITEM_HELD, bp,
                                         {"item": "custap-berry", "pokemon": bp.name}, side=s))
                speed_override[s] = 999999
            elif it in ("lagging-tail", "full-incense"):
                speed_override[s] = -999999
            elif passives.abil(bp) == "stall":
                speed_override[s] = -999998

        def _sort_key(pa):
            s, a = pa
            cat = self._category_priority(a, s)
            spd = speed_override.get(s, spd_sign * self.speed_of(s))
            return (cat, spd, self.rng.random())

        pairs.sort(key=_sort_key, reverse=True)

        self._queue = [(side, 0, action, self.active(side))
                       for side, action in pairs]
        self._run_queue(events)
        self.log.extend(events)
        return events

    def _new_turn(self, bp) -> None:
        v = bp.vol
        v.has_moved = v.flinched = v.protected = v.endured = False
        v.last_hit, v.magic_coat_active = None, False
        v.hurt = v.roosting = v.helped = v.chasing = False
        v.hit_by, v.turns = [], v.turns + 1
        by = v.lifted_by
        if by is not None and (by.fainted or self.slot_of(by) is None
                               or by.vol.charging != "sky-drop"):
            v.lifted_by = v.semi_invulnerable = None

    # ── the turn as a queue: moves may reorder it, and it stops while
    #    someone chooses who comes in for U-turn or Baton Pass ─────────
    def _run_queue(self, events) -> None:
        self.acting = True
        while self._queue and self.phase != Phase.OVER:
            entry = self._queue.pop(0)
            side, _slot, action, bp = entry
            if bp.fainted or bp not in self.actives(side):
                continue            # down, or dragged out: no turn any more
            if isinstance(action, SwitchAction):
                self._pursue(side, bp, events)
                if bp.fainted or self.phase == Phase.OVER:
                    continue
            self._act(entry, events)
            if self._pivot and self._leave(events):
                return
        self.acting, self._queue, self.used = False, [], []
        if self.phase != Phase.OVER:
            self._end_of_turn(events)
        self._resolve_faints(events)

    def _act(self, entry, events) -> None:
        side, slot, action, bp = entry
        if self.format == "double":
            self._execute_action_doubles(side, slot, action, bp, events)
        else:
            self._execute_action(side, action, events)

    def _pursue(self, side: str, bp, events) -> None:
        """Pursuit catches `bp` on its way out."""
        for entry in list(self._queue):
            foe_side, _slot, action, foe = entry
            if foe_side == side or foe.fainted or bp.fainted \
                    or not isinstance(action, MoveAction) \
                    or action.move_id != "pursuit" \
                    or foe not in self.actives(foe_side) \
                    or action.target_slot not in (-1, self.slot_of(bp, side)):
                continue
            self._queue.remove(entry)
            foe.vol.chasing = True
            self._act(entry, events)
            foe.vol.chasing = False

    def planned(self, bp):
        """The move `bp` is still going to use this turn, or None."""
        for _side, _slot, action, who in self._queue:
            if who is bp and isinstance(action, MoveAction):
                return self._resolve_move(action)
        return None

    def reorder(self, bp, first: bool) -> bool:
        """Let `bp` act next, or last. False if it has acted."""
        for entry in self._queue:
            if entry[3] is bp and isinstance(entry[2], MoveAction):
                self._queue.remove(entry)
                self._queue.insert(0 if first else len(self._queue), entry)
                return True
        return False

    def pivot(self, bp, carry=None) -> bool:
        """After this move `bp` makes way for a benched Pokemon its trainer
        chooses. `carry`: (stages, volatiles) to pass on."""
        side = self.side_of(bp)
        slot = self.slot_of(bp, side)
        if slot is None or not self.bench(side, slot):
            return False
        self._pivot = (bp, carry)
        return True

    def _leave(self, events) -> bool:
        """Take the pivoting battler back and wait for the choice, as for
        a fainted one. False if it can't leave any more."""
        bp, carry = self._pivot
        side = self.side_of(bp)
        slot = self.slot_of(bp, side)
        if carry is None and slot is not None and not bp.fainted \
                and self.phase != Phase.OVER:
            self._pursue(side, bp, events)
        if slot is None or bp.fainted or self.phase == Phase.OVER \
                or not self.bench(side, slot):
            self._pivot = None
            return False
        passives.on_switch_out(bp, events, side, slot)
        events.append(self.event(E.SWITCH_OUT, bp, {"pokemon": bp.name}, side=side))
        self.pending_replacements = {
            (side, slot) if self.format == "double" else side}
        self.phase = Phase.WAITING_REPLACEMENT
        events.append(Event(E.REPLACEMENT_NEEDED, side, {"pivot": True}))
        return True

    def start_side(self, side: str, name: str, turns: int, events) -> None:
        """A condition over one side of the field, for so many turns."""
        setattr(self.sides[side], name, turns)
        events.append(Event(E.SCREEN_START, side,
                            {"screen": name.replace("_", "-")}))

    def _submit_turn_doubles(self, p1_actions: list, p2_actions: list) -> list[Event]:
        self.turn += 1
        events: list[Event] = [Event(E.TURN_START, None, {"turn": self.turn})]
        for side in SIDES:
            self.sides[side].new_turn()
            for bp in self.actives(side):
                self._new_turn(bp)

        # One actor per (side, slot). Capture the BattlePokemon so a slot's
        # action still resolves against the right mon if active_slots mutate.
        actors = []
        for side, acts in ((P1, p1_actions), (P2, p2_actions)):
            for slot in range(len(self.active_slots[side])):
                action = acts[slot] if slot < len(acts) else MoveAction("struggle")
                actors.append((side, slot, action,
                               self.parties[side][self.active_slots[side][slot]]))
        spd_sign = -1 if self.trick_room > 0 else 1
        actors.sort(key=lambda a: (self._category_priority(a[2], a[0], a[1]),
                                   -999998 if passives.abil(a[3]) == "stall"
                                   else spd_sign * self.speed_of_slot(a[0], a[1]),
                                   self.rng.random()),
                    reverse=True)

        self._queue = actors
        self._run_queue(events)
        self.log.extend(events)
        return events

    def _execute_action_doubles(self, side, slot, action, bp, events) -> None:
        if isinstance(action, MoveAction):
            self._do_move_doubles(side, slot, action, bp, events)
        elif isinstance(action, SwitchAction):
            self._do_switch_slot(side, slot, action.party_index, events)
        else:
            # Item/Catch/Run fall back to the singles path (slot-agnostic).
            self._execute_action(side, action, events)

    def submit_replacement(self, side: str, party_index: int,
                           slot: int = 0) -> list[Event]:
        token = (side, slot) if self.format == "double" else side
        if self.phase != Phase.WAITING_REPLACEMENT \
                or token not in self.pending_replacements:
            raise BattleError(f"No replacement pending for {side}")
        if party_index not in self.bench(side, slot):
            raise BattleError("Replacement must be an able, benched Pokemon")
        pivot, self._pivot = self._pivot, None
        if pivot:                           # U-turn, Baton Pass: mid-turn
            pivot[0].on_switch_out()
        self._set_active(side, party_index, slot)
        bp = self.parties[side][party_index]
        bp._faint_announced = False
        bp.on_switch_out()  # fresh volatiles
        if pivot and pivot[1]:
            stages, carry = pivot[1]
            bp.stages.update(stages)
            for name, value in carry.items():
                setattr(bp.vol, name, value)
        ev = [self._send_in_event(side, slot)]
        self._switch_in_effects(side, ev, slot)
        self.pending_replacements.discard(token)
        if pivot:
            if self.phase != Phase.OVER:
                self.phase = Phase.WAITING_ACTIONS
            self._run_queue(ev)
            self.log.extend(ev)
            return ev
        if self.format == "double":
            if self.phase != Phase.OVER and bp.fainted:
                # Re-derive pending from the board (handles a hazard KO on
                # switch-in and depleted benches without ending the battle).
                self._resolve_faints_doubles(ev)
            # Drop any pending slots whose side has nothing left to send.
            self.pending_replacements = {
                (s, sl) for (s, sl) in self.pending_replacements
                if self.bench(s, sl)}
        elif self.phase != Phase.OVER and bp.fainted:
            if self.bench(side):
                self.pending_replacements.add(token)
                ev.append(Event(E.REPLACEMENT_NEEDED, side, {}))
            else:
                self._end_battle(other(side), ev)
        if not self.pending_replacements and self.phase != Phase.OVER:
            self.phase = Phase.WAITING_ACTIONS
        self.log.extend(ev)
        return ev

    # ── switch-in pipeline (hazards, then abilities) ─────────────────
    def _switch_in_effects(self, side: str, events, slot: int = 0) -> None:
        bp = self.parties[side][self.field(side)[slot]]
        ss = self.sides[side]
        if ss.stealth_rock and not bp.fainted and not passives.magic_guard(bp):
            eff = self.data.effectiveness("rock", bp.types)
            if eff > 0:
                dmg = max(1, int(bp.max_hp * eff) // 8)
                bp.take_damage(dmg)
                events.append(self.event(E.HAZARD_DAMAGE, bp,
                                         {"hazard": "stealth-rock", "pokemon": bp.name,
                                          "amount": dmg, "remaining_hp": bp.current_hp}, side=side))
                self.announce_faint(bp, events)
        grounded = (self.gravity_turns > 0
                    or ("flying" not in bp.types
                        and passives.abil(bp) != "levitate"
                        and bp.vol.magnet_rise_turns <= 0))
        if not bp.fainted and grounded and ss.spikes > 0 and not passives.magic_guard(bp):
            dmg = max(1, bp.max_hp // {1: 8, 2: 6}.get(ss.spikes, 4))
            bp.take_damage(dmg)
            events.append(self.event(E.HAZARD_DAMAGE, bp,
                                     {"hazard": "spikes", "pokemon": bp.name,
                                      "amount": dmg, "remaining_hp": bp.current_hp}, side=side))
            self.announce_faint(bp, events)
        if not bp.fainted and grounded and ss.toxic_spikes > 0:
            if "poison" in bp.types:
                ss.toxic_spikes = 0
                events.append(self.event(E.HAZARD_CLEARED, bp,
                                         {"hazard": "toxic-spikes", "pokemon": bp.name}, side=side))
            else:
                movex.apply_status(self, bp,
                                   "poison" if ss.toxic_spikes == 1 else "toxic",
                                   events)
        if not bp.fainted and ss.healing_wish:
            ss.healing_wish = False
            bp.status = None
            bp.vol.toxic_counter = 0
            healed = bp.heal(bp.max_hp)
            if healed:
                events.append(self.event(E.HEAL, bp,
                                         {"pokemon": bp.name, "amount": healed,
                                          "remaining_hp": bp.current_hp,
                                          "healing_wish": True}, side=side))
        if not bp.fainted and ss.lunar_dance:
            ss.lunar_dance = False
            bp.status = None
            bp.vol.toxic_counter = 0
            healed = bp.heal(bp.max_hp)
            if healed:
                events.append(self.event(E.HEAL, bp,
                                         {"pokemon": bp.name, "amount": healed,
                                          "remaining_hp": bp.current_hp,
                                          "lunar_dance": True}, side=side))
            # Also restore all PP
            for slot in bp.state.moves:
                slot.pp = slot.pp_max
        if not bp.fainted:
            passives.switch_in(self, side, bp, events)

    # ── action execution ─────────────────────────────────────────────
    def _execute_action(self, side: str, action, events) -> None:
        if isinstance(action, MoveAction):
            self._do_move(side, action, events)
        elif isinstance(action, SwitchAction):
            self._do_switch(side, action.party_index, events)
        elif isinstance(action, ItemAction):
            self._do_item(side, action, events)
        elif isinstance(action, CatchAction):
            self._do_catch(side, action, events)
        elif isinstance(action, RunAction):
            self._do_run(side, events)
        else:
            raise BattleError(f"Unknown action: {action!r}")

    def _do_move(self, side: str, action: MoveAction, events,
                 targets=None) -> None:
        user = self.active(side)
        # `targets`: optional [(BattlePokemon, power_mult), ...] override used
        # by the doubles path. None -> singles default (the lone foe).
        target = targets[0][0] if targets else self.active(other(side))

        if user.vol.recharging:
            user.vol.recharging = False
            user.vol.has_moved = True
            events.append(self.event(E.RECHARGING, user, {"pokemon": user.name}, side=side))
            return

        if targets is None and target.fainted:
            return  # nothing to hit; mainline skips the second move

        move = self._resolve_move(action)
        releasing = user.vol.charging is not None and user.vol.charging == move.id
        rampaging = user.vol.rampage_move == move.id

        if move.id not in ("struggle", "recharge"):
            slot = user.state.move_slot(move.id)
            if slot is None:
                raise BattleError(f"{user.name} does not know {move.id}")
            if slot.pp <= 0 and not (releasing or rampaging):
                if user.usable_moves():     # Spite took the last of it
                    user.vol.has_moved = True
                    events.append(self.event(E.MOVE_FAILED, user,
                                             {"move": move.name}, side=side))
                    return
                move = movex.STRUGGLE

        if not self._can_act(side, user, move, events):
            user.vol.has_moved = True
            return

        if self.obey_cap is not None and not (releasing or rampaging) \
                and move.id not in ("struggle", "recharge"):
            move = self._obeyed(side, user, move, events)
            if move is None:
                user.vol.has_moved = True
                return

        if move.id not in ("protect", "detect", "endure", "wide-guard",
                           "quick-guard"):
            user.vol.protect_count = 0
        if user.vol.last_move != move.id:
            user.vol.chain = 0
        user.vol.raging = move.id == "rage"

        # Two-turn charge initiation (Solar Beam fires instantly in sun)
        if move.id in movex.CHARGE_MOVES and not releasing \
                and not (move.id == "solar-beam" and self.weather == "sun"):
            user.state.move_slot(move.id).pp -= 1
            if move.id == "sky-drop":
                prey = targets[0][0] if targets else target
                if prey.vol.semi_invulnerable or prey.vol.substitute_hp > 0 \
                        or prey.vol.protected or prey.fainted:
                    user.vol.has_moved = True
                    events.append(self.event(E.MOVE_FAILED, user,
                                             {"move": move.name}, side=side))
                    return
                prey.vol.lifted_by, prey.vol.semi_invulnerable = user, "fly"
            user.vol.charging = move.id
            user.vol.semi_invulnerable = movex.CHARGE_MOVES[move.id]
            user.vol.has_moved = True
            events.append(self.event(E.CHARGING, user, {"pokemon": user.name,
                                                        "move": move.name}, side=side))
            if move.id == "skull-bash":
                applied = user.modify_stage("defense", 1)
                if applied:
                    events.append(self.event(E.STAT_CHANGE, user,
                                             {"pokemon": user.name, "stat": "defense",
                                              "change": applied,
                                              "stage": user.stages["defense"]}, side=side))
            return

        if releasing:
            user.vol.charging = None
            user.vol.semi_invulnerable = None
            if move.id == "sky-drop":           # only where it carried it
                prey = next((b for b in passives.foes(self, user)
                             if b.vol.lifted_by is user), None)
                if prey is None:
                    user.vol.has_moved = True
                    events.append(self.event(E.MOVE_FAILED, user,
                                             {"move": move.name}, side=side))
                    return
                prey.vol.lifted_by = prey.vol.semi_invulnerable = None
                target = prey
                targets = targets and [(prey, 1.0)]
        elif not rampaging and move.id not in ("struggle", "recharge"):
            slot = user.state.move_slot(move.id)
            if slot is not None:
                slot.pp -= 1  # PP spent even on a miss

        locks = move.id in movex.RAMPAGE_MOVES or move.id in special.LOCKS
        if locks:
            if user.vol.rampage_move != move.id:
                user.vol.rampage_move = move.id
                user.vol.rampage_turns = special.LOCKS.get(move.id) \
                    or self.rng.randint(2, 3)
            user.vol.rampage_turns -= 1

        if passives.held(user) in passives.CHOICE_ITEMS \
                and move.id not in ("struggle", "recharge"):
            user.vol.choice_lock = move.id

        # Pressure: foe uses 2 PP per move (extra -1 PP)
        if move.id not in ("struggle", "recharge") and not releasing and not rampaging:
            hit = [t for t, _ in targets] if targets else [target]
            for t in hit:
                slot = user.state.move_slot(move.id)
                if passives.abil(t) == "pressure" and self.side_of(t) != side \
                        and slot is not None and slot.pp > 0:
                    slot.pp -= 1

        # Leppa Berry: restore 10 PP to any slot that reached 0
        if move.id not in ("struggle", "recharge"):
            passives.check_leppa_berry(self, user, events)

        # Metronome item: track consecutive same-move streak for power bonus
        if passives.held(user) == "metronome" \
                and move.id not in ("struggle", "recharge") and move.is_damaging:
            if user.vol.metronome_move == move.id:
                user.vol.metronome_streak = min(user.vol.metronome_streak + 1, 6)
            else:
                user.vol.metronome_streak = 1
                user.vol.metronome_move = move.id

        user.vol.has_moved = True
        if move.id not in ("struggle", "recharge"):
            user.vol.last_move = move.id
            user.vol.used.add(move.id)
        self.used.append((user, move.id))
        v = user.vol                    # what it had, if it leaves the field
        # Analytic: set flag if the foe has already moved this turn
        foe_for_analytic = targets[0][0] if targets else self.active(other(side))
        user.vol.analytic_active = foe_for_analytic.vol.has_moved
        if targets is None:
            movex.execute_move(self, side, move, events)
        else:
            for n, (t, pmult) in enumerate(targets):
                rest = [b for b, _ in targets[n + 1:] if not b.fainted]
                if t.fainted or user.fainted or self.over:
                    continue
                self.more = bool(rest)
                movex.execute_move(self, side, move, events,
                                   power_mult=pmult, target=t)
                self.again = True
            self.again = self.more = False
        self.last_used = move.id
        user.vol.micle_next = False  # Micle Berry effect lapses after move
        if move.id in special.CHAINED:
            v.chain = v.chain + 1 if v.landed else 0
        if move.id in special.LOCKS and v.rampage_move == move.id and (
                v.rampage_turns <= 0
                or move.id in special.CHAINED and not v.landed):
            v.rampage_move, v.chain = None, 0
            if move.id == "uproar" and not user.fainted:
                special.note(self, user, "{} calmed down.", events)
        if move.id == "round" and self.format == "double":
            mate = passives.ally(user)          # the partner joins in at once
            plan = self.planned(mate) if mate else None
            if plan is not None and plan.id == "round":
                self.reorder(mate, first=True)

        # Rampage fatigue -> confusion
        if move.id in movex.RAMPAGE_MOVES and user.vol.rampage_move \
                and user.vol.rampage_turns <= 0:
            user.vol.rampage_move = None
            if not user.fainted and user.vol.confusion_turns <= 0 \
                    and not passives.confusion_blocked(user):
                user.vol.confusion_turns = self.rng.randint(2, 5)
                events.append(self.event(E.CONFUSED, user, {"pokemon": user.name,
                                                            "start": True,
                                                            "fatigue": True}, side=side))

    def _obeyed(self, side, user: BattlePokemon, move, events):
        """The move a creature from another trainer really uses: the one
        it was told to, another it knows, or None."""
        who = self.owners.get(side)
        if side != P1 or not user.state.ot \
                or who and who[self.parties[side].index(user)]:
            return move                      # the player's alone may refuse
        how = obedience.decide(
            user.level, self.obey_cap, self.rng,
            can_sleep=user.status is None
            and not passives.status_blocked(user, "sleep"))
        if how == "obey":
            return move
        others = [s.move_id for s in user.usable_moves()
                  if s.move_id != move.id]
        if how == "other" and others:
            events.append(self.event(E.DISOBEYED, user, {
                "pokemon": user.name, "text": "{} ignored orders!"}, side=side))
            return self.data.move(self.rng.choice(others))
        text = {"nap": "{} began to nap!", "hurt": "{} won't obey!"}.get(
            how) or self.rng.choice(obedience.LOAFING)
        events.append(self.event(E.DISOBEYED, user, {
            "pokemon": user.name, "text": text}, side=side))
        if how == "nap":
            movex.apply_status(self, user, "sleep", events)
        elif how == "hurt":
            self._hit_itself(side, user, events)
        return None

    def _hit_itself(self, side, user: BattlePokemon, events) -> None:
        from .damage import calc_damage
        dmg, _ = calc_damage(self.data, user, user, movex.CONFUSION_HIT,
                             rng=self.rng, crit=False)
        user.take_damage(dmg)
        events.append(self.event(E.CONFUSION_SELF_HIT, user,
                                 {"pokemon": user.name, "amount": dmg,
                                  "remaining_hp": user.current_hp}, side=side))
        self.announce_faint(user, events)

    def _can_act(self, side, user: BattlePokemon, move, events) -> bool:
        """Can it move? If not, Rollout and Ice Ball come to an end."""
        if user.vol.lifted_by is not None:
            special.note(self, user, "{} can't move in mid-air!", events)
            return False
        if self._able(side, user, move, events):
            return True
        if user.vol.rampage_move in special.CHAINED:
            user.vol.rampage_move, user.vol.chain = None, 0
        return False

    def _able(self, side, user: BattlePokemon, move, events) -> bool:
        """Pre-move incapacity gauntlet: truant -> sleep/freeze -> flinch ->
        confusion -> paralysis."""
        # Truant: loaf every other turn
        if passives.abil(user) == "truant":
            if user.vol.truant_resting:
                user.vol.truant_resting = False
                events.append(self.event(E.ABILITY, user,
                                         {"ability": "truant", "pokemon": user.name,
                                          "loafing": True}, side=side))
                return False
            else:
                user.vol.truant_resting = True
        if user.status == "sleep":
            # sleep_turns == failed turns remaining; -1 means re-entered
            # while asleep, so the counter re-rolls (Gen 5 behavior).
            if user.vol.sleep_turns < 0:
                base = self.rng.randint(1, 3)
                # Early Bird: halves sleep counter
                if passives.abil(user) == "early-bird":
                    base = max(1, base // 2)
                user.vol.sleep_turns = base
            if user.vol.sleep_turns > 0:
                user.vol.sleep_turns -= 1
                events.append(self.event(E.ASLEEP, user, {"pokemon": user.name}, side=side))
                if move.id not in ("sleep-talk", "snore"):
                    return False
                # Sleep Talk fires while asleep; fall through to execute
            else:
                user.status = None
                events.append(self.event(E.WOKE_UP, user, {"pokemon": user.name}, side=side))
        elif user.status == "freeze":
            if "defrost" in move.flags or self.rng.random() < 0.20:
                user.status = None
                events.append(self.event(E.THAWED, user, {"pokemon": user.name}, side=side))
            else:
                events.append(self.event(E.FROZEN, user, {"pokemon": user.name}, side=side))
                return False

        if user.vol.flinched:
            events.append(self.event(E.FLINCHED, user, {"pokemon": user.name}, side=side))
            # Steadfast: flinch causes +1 Speed
            if passives.abil(user) == "steadfast":
                applied = user.modify_stage("speed", 1)
                if applied:
                    events.append(self.event(E.ABILITY, user,
                                             {"ability": "steadfast", "pokemon": user.name}, side=side))
                    events.append(self.event(E.STAT_CHANGE, user,
                                             {"pokemon": user.name, "stat": "speed",
                                              "change": applied,
                                              "stage": user.stages["speed"]}, side=side))
            return False

        if user.vol.confusion_turns > 0:
            user.vol.confusion_turns -= 1
            if user.vol.confusion_turns == 0:
                events.append(self.event(E.CONFUSION_ENDED, user, {"pokemon": user.name}, side=side))
            else:
                events.append(self.event(E.CONFUSED, user, {"pokemon": user.name, "start": False}, side=side))
                if self.rng.random() < 0.5:  # Gen 5: 50% self-hit
                    self._hit_itself(side, user, events)
                    return False

        if user.vol.infatuated and self.rng.random() < 0.5:
            events.append(self.event(E.CONFUSED, user, {"pokemon": user.name,
                                                        "start": False,
                                                        "infatuated": True}, side=side))
            return False

        if user.status == "paralysis" and self.rng.random() < 0.25:
            events.append(self.event(E.FULLY_PARALYZED, user, {"pokemon": user.name}, side=side))
            return False
        return True

    def _do_switch(self, side: str, new_index: int, events) -> None:
        if new_index not in self.bench(side):
            raise BattleError(f"Illegal switch to index {new_index}")
        old = self.active(side)
        passives.on_switch_out(old, events, side, 0)
        old.on_switch_out()
        events.append(self.event(E.SWITCH_OUT, old, {"pokemon": old.name}, side=side))
        self._set_active(side, new_index)
        events.append(self._send_in_event(side))
        self._switch_in_effects(side, events)

    def _do_switch_slot(self, side: str, slot: int, new_index: int, events) -> None:
        if new_index not in self.bench(side, slot):
            raise BattleError(f"Illegal switch to index {new_index}")
        old = self.parties[side][self.active_slots[side][slot]]
        passives.on_switch_out(old, events, side, slot)
        old.on_switch_out()
        events.append(self.event(E.SWITCH_OUT, old, {"pokemon": old.name}, side=side))
        self._set_active(side, new_index, slot)
        events.append(self._send_in_event(side, slot))
        self._switch_in_effects(side, events, slot)

    def _do_move_doubles(self, side: str, slot: int, action: MoveAction,
                         bp: BattlePokemon, events) -> None:
        # The slot's mon may have moved to a different position via earlier
        # switches; re-resolve its current slot index. If it's no longer
        # active (switched out / replaced), skip.
        try:
            cur_slot = self.active_slots[side].index(
                next(i for i in self.active_slots[side]
                     if self.parties[side][i] is bp))
        except StopIteration:
            return
        move = self._resolve_move(action)
        foe = other(side)
        live_foes = [b for b in self.actives(foe) if not b.fainted]
        if move.target == "all-other-pokemon":
            targets = live_foes + [b for b in self.actives(side)
                                   if b is not bp and not b.fainted]
            targets = [(b, 0.75 if len(targets) > 1 else 1.0)
                       for b in targets]
        elif move.target == "all-opponents":
            targets = [(b, 0.75 if len(live_foes) > 1 else 1.0)
                       for b in live_foes]
        elif move.target == "all-pokemon":
            targets = [(bp, 1.0)]
        elif move.targets_user or move.target in ("user", "users-field",
                                                   "user-and-allies",
                                                   "entire-field", "user-side"):
            targets = [(bp, 1.0)]
        elif move.target == "ally":
            ally = [b for b in self.actives(side) if b is not bp and not b.fainted]
            targets = [(ally[0], 1.0)] if ally else [(bp, 1.0)]
        else:
            # Single-target foe move: pick the requested foe slot, falling
            # back to any live foe.
            want = action.target_slot
            chosen = None
            if 0 <= want < len(self.active_slots[foe]):
                cand = self.parties[foe][self.active_slots[foe][want]]
                if not cand.fainted:
                    chosen = cand
            if chosen is None:
                chosen = live_foes[0] if live_foes else None
            if chosen is None:
                return  # no foe to hit
            pull = {"electric": "lightning-rod", "water": "storm-drain"}.get(
                passives.retyped(bp, move, self.weather).type)
            chosen = next((b for b in live_foes
                           if passives.abil(b) == pull), chosen)
            if self.sides[foe].follow in live_foes:    # Follow Me
                chosen = self.sides[foe].follow
            targets = [(chosen, 1.0)]

        # Point slot 0 at this actor so the existing _do_move bookkeeping
        # (user = self.active(side), PP, choice lock, etc.) operates on it.
        self._true_slots = {side: list(self.active_slots[side])}
        self._acting_slot = cur_slot
        self.active_slots[side][0] = self.active_slots[side][cur_slot]
        self.active_idx[side] = self.active_slots[side][0]
        try:
            self._do_move(side, action, events, targets=targets)
        finally:
            # Put the real field back, with any switch made during the move.
            self.active_slots[side] = self._true_slots[side]
            self.active_idx[side] = self.active_slots[side][0]
            self._true_slots = {}
            self._acting_slot = None

    def _do_item(self, side: str, action: ItemAction, events) -> None:
        item = self.data.item(action.item_id)
        if item is None:
            events.append(Event(E.ITEM_FAILED, side, {"item": action.item_id,
                                                      "reason": "unknown_item"}))
            return
        if item.is_ball:
            self._do_catch(side, CatchAction(item.id), events)
            return
        idx = action.target_index if action.target_index >= 0 else self.active_idx[side]
        target = self.parties[side][idx]
        if item.revive:
            # default to the first fainted party member when untargeted
            if not target.fainted:
                target = next((bp for bp in self.parties[side] if bp.fainted),
                              target)
            if not target.fainted:
                events.append(Event(E.ITEM_FAILED, side,
                                    {"item": item.name, "reason": "no_effect"}))
                return
            events.append(self.event(E.ITEM_USED, target, {"item": item.name,
                                                         "pokemon": target.name}, side=side))
            target.state.current_hp = max(1, int(target.max_hp * item.revive))
            target.status = None
            target._faint_announced = False
            events.append(self.event(E.HEAL, target, {"pokemon": target.name,
                                                    "amount": target.current_hp,
                                                    "remaining_hp": target.current_hp}, side=side))
            return
        events.append(self.event(E.ITEM_USED, target, {"item": item.name,
                                                     "pokemon": target.name}, side=side))
        did = False
        # X items act on a battler: the one named, if it is on the field
        active = target if idx in self.field(side) else self.active(side)
        for stat, change in item.stages:
            applied = active.modify_stage(stat, change)
            if applied:
                events.append(self.event(E.STAT_CHANGE, active,
                                         {"pokemon": active.name, "stat": stat,
                                          "change": applied,
                                          "stage": active.stages[stat]}, side=side))
                did = True
        if item.crit and active.vol.crit_bonus < item.crit:
            active.vol.crit_bonus = item.crit
            events.append(self.event(E.STAT_CHANGE, active,
                                     {"pokemon": active.name, "stat": "crit_rate",
                                      "change": item.crit, "stage": item.crit}, side=side))
            did = True
        if item.guard and self.sides[side].mist <= 0:
            self.sides[side].mist = 5
            events.append(Event(E.SCREEN_START, side, {"screen": "mist"}))
            did = True
        if item.heal and not target.fainted:
            amount = target.max_hp if item.heal == -1 else item.heal
            healed = target.heal(amount)
            if healed:
                events.append(self.event(E.HEAL, target, {"pokemon": target.name,
                                                        "amount": healed,
                                                        "remaining_hp": target.current_hp}, side=side))
                did = True
        if item.cures and target.status and ("all" in item.cures or target.status in item.cures):
            cured = target.status
            target.status = None
            target.vol.toxic_counter = 0
            events.append(self.event(E.STATUS_CURED, target, {"pokemon": target.name,
                                                            "status": cured}, side=side))
            did = True
        if not did:
            events.append(Event(E.ITEM_FAILED, side, {"item": item.name,
                                                      "reason": "no_effect"}))

    def can_flee(self, side: str) -> bool:
        """Is nothing holding this side's battler in the fight?"""
        bp = self.active(side)
        v = bp.vol
        return passives.abil(bp) == "run-away" or not (
            v.trap_turns > 0 or v.no_escape or v.ingrained
            or passives.trapped(self, bp))

    def _do_run(self, side: str, events) -> None:
        if side == P2:                          # the wild Pokemon leaves
            foe = self.active(P2)
            if self.wild and self.can_flee(P2):
                events.append(self.event(E.RUN_SUCCESS, foe,
                                         {"pokemon": foe.name}, side=side))
                self._end_battle("escaped", events)
            return
        events.append(Event(E.RUN_ATTEMPT, side, {}))
        if not self.wild:
            events.append(Event(E.RUN_FAIL, side, {"reason": "trainer_battle"}))
            return
        self.run_attempts += 1
        a = self.active(side).stats["speed"]
        b = max(1, self.active(other(side)).stats["speed"])
        if a >= b or passives.abil(self.active(side)) == "run-away":
            ok = True
        else:
            f = ((a * 128) // b + 30 * self.run_attempts) % 256
            ok = self.rng.randint(0, 255) < f
        if ok:
            events.append(Event(E.RUN_SUCCESS, side, {}))
            self._end_battle("escaped", events)
        else:
            events.append(Event(E.RUN_FAIL, side, {"attempts": self.run_attempts}))

    catch_mult = 1.0            # the Safari Zone's bait and mud (safari.py)

    def _do_catch(self, side: str, action: CatchAction, events) -> None:
        item = self.data.item(action.ball_id)
        ball_rate = item.ball_rate if item else 1.0
        target = next((bp for bp in self.actives(other(side))
                       if not bp.fainted), self.active(other(side)))
        events.append(Event(E.CATCH_ATTEMPT, side, {"ball": action.ball_id,
                                                    "target": target.name}))
        if not self.wild:
            events.append(Event(E.CATCH_FAIL, side, {"reason": "trainer_battle"}))
            return
        m, h = target.max_hp, max(1, target.current_hp)
        status_bonus = {"sleep": 2.5, "freeze": 2.5, "paralysis": 1.5,
                        "burn": 1.5, "poison": 1.5, "toxic": 1.5}.get(target.status, 1.0)
        a = ((3 * m - 2 * h) * target.species.catch_rate * ball_rate) / (3 * m)
        a *= status_bonus * self.catch_mult
        # Gen 5 critical capture: likelier the more species you've caught.
        c_mult = (0.0 if self.dex_caught <= 30 else 0.5 if self.dex_caught <= 150
                  else 1.0 if self.dex_caught <= 300 else 1.5 if self.dex_caught <= 450
                  else 2.0 if self.dex_caught <= 600 else 2.5)
        critical = False
        if a >= 255:
            caught, shakes = True, 3
        else:
            b = int(65536 / ((255 / max(a, 1e-9)) ** 0.1875))
            crit_chance = min(255, int(a * c_mult) // 6)
            critical = self.rng.randint(0, 255) < crit_chance
            if critical:                       # one decisive shake, then resolve
                caught = self.rng.randint(0, 65535) < b
                shakes = 1
            else:
                shakes, caught = 0, True
                for _ in range(4):
                    if self.rng.randint(0, 65535) < b:
                        shakes += 1
                    else:
                        caught = False
                        break
        for s in range(min(shakes, 3)):
            events.append(Event(E.CATCH_SHAKE, side,
                                {"shake": s + 1, "critical": critical}))
        if caught:
            events.append(self.event(E.CATCH_SUCCESS, target, {"pokemon": target.name}, side=side))
            self.caught_pokemon = target.state
            self._end_battle("caught", events)
        else:
            events.append(Event(E.CATCH_FAIL, side, {"shakes": shakes}))

    # ── end of turn ──────────────────────────────────────────────────
    def _end_of_turn(self, events) -> None:
        order = sorted(SIDES, key=self.speed_of, reverse=True)
        # 1. weather chip + expiry
        if self.weather in ("sandstorm", "hail"):
            for side in order:
                for bp in self.actives(side):
                    if bp.fainted:
                        continue
                    if self.weather == "sandstorm" and passives.sand_immune(bp):
                        continue
                    if self.weather == "hail" and passives.hail_immune(bp):
                        continue
                    if passives.magic_guard(bp):
                        continue
                    dmg = max(1, bp.max_hp // 16)
                    bp.take_damage(dmg)
                    events.append(self.event(E.WEATHER_DAMAGE, bp,
                                             {"weather": self.weather, "pokemon": bp.name,
                                              "amount": dmg, "remaining_hp": bp.current_hp}, side=side))
                    self.announce_faint(bp, events)
        if self.raw_weather and self.weather_turns > 0:
            self.weather_turns -= 1
            if self.weather_turns == 0:
                events.append(Event(E.WEATHER_END, None,
                                    {"weather": self.raw_weather}))
                self.raw_weather = None
                passives.weather_changed(self, events)
        # 1b. Wish healing
        for side in SIDES:
            ss = self.sides[side]
            if ss.wish_turns > 0:
                ss.wish_turns -= 1
                if ss.wish_turns == 0:
                    bp = self.active(side)
                    if not bp.fainted and bp.current_hp < bp.max_hp \
                            and bp.vol.heal_block_turns <= 0:
                        healed = bp.heal(ss.wish_hp)
                        if healed:
                            events.append(self.event(E.HEAL, bp,
                                                     {"pokemon": bp.name, "amount": healed,
                                                      "remaining_hp": bp.current_hp,
                                                      "wish": True}, side=side))
        # 1c. Future Sight and Doom Desire arrive; the sea of fire burns
        special.strike_later(self, events)
        for side in order:
            for bp in self.actives(side):
                if self.sides[side].sea_of_fire > 0 and not bp.fainted \
                        and "fire" not in bp.types \
                        and not passives.magic_guard(bp):
                    dmg = max(1, bp.max_hp // 8)
                    bp.take_damage(dmg)
                    events.append(self.event(E.STATUS_DAMAGE, bp, {
                        "pokemon": bp.name, "status": "sea of fire",
                        "amount": dmg, "remaining_hp": bp.current_hp}))
                    self.announce_faint(bp, events)
        # 2. item/ability residuals (Leftovers, berries, Speed Boost)
        for side in order:
            for bp in self.actives(side):
                passives.end_of_turn(self, side, bp, events)
        # 2b. Ingrain / Aqua Ring heal (Big Root increases healing)
        for side in order:
            for bp in self.actives(side):
                if not bp.fainted and (bp.vol.ingrained or bp.vol.aqua_ring) \
                        and bp.current_hp < bp.max_hp:
                    mult = passives.drain_mult(bp)
                    healed = bp.heal(max(1, int(bp.max_hp * mult // 16)))
                    events.append(self.event(E.HEAL, bp,
                                             {"pokemon": bp.name, "amount": healed,
                                              "remaining_hp": bp.current_hp,
                                              "ingrain": True}, side=side))
        # 3. Leech Seed
        for side in order:
            for bp in self.actives(side):
                if bp.fainted or not bp.vol.leech_seeded:
                    continue
                if passives.magic_guard(bp):
                    continue
                foe = next((b for b in self.actives(other(side))
                            if not b.fainted), None)
                dmg = max(1, bp.max_hp // 8)
                dealt = bp.take_damage(dmg)
                events.append(self.event(E.LEECH_DRAIN, bp,
                                         {"pokemon": bp.name, "amount": dealt,
                                          "remaining_hp": bp.current_hp}, side=side))
                self.announce_faint(bp, events)
                if foe is not None and dealt and passives.abil(bp) == "liquid-ooze":
                    foe.take_damage(dealt)
                    events.append(self.event(E.RECOIL, foe, {
                        "pokemon": foe.name, "amount": dealt,
                        "remaining_hp": foe.current_hp}))
                    self.announce_faint(foe, events)
                elif foe is not None and not foe.fainted and dealt:
                    healed = foe.heal(passives.drained_hp(foe, dealt))
                    if healed:
                        events.append(self.event(E.HEAL, foe,
                                                 {"pokemon": foe.name, "amount": healed,
                                                  "remaining_hp": foe.current_hp}, side=other(side)))
        # 4. status damage
        for side in order:
            for bp in self.actives(side):
                if bp.fainted:
                    continue
                self._status_chip(side, bp, events)
        # 4b. Curse chip
        for side in order:
            for bp in self.actives(side):
                if bp.fainted or not bp.vol.cursed:
                    continue
                if passives.magic_guard(bp):
                    continue
                dmg = max(1, bp.max_hp // 4)
                bp.take_damage(dmg)
                events.append(self.event(E.STATUS_DAMAGE, bp,
                                         {"pokemon": bp.name, "status": "curse",
                                          "amount": dmg, "remaining_hp": bp.current_hp}, side=side))
                self.announce_faint(bp, events)
        # 5. partial trapping
        for side in order:
            for bp in self.actives(side):
                if bp.fainted or bp.vol.trap_turns <= 0:
                    continue
                if not passives.magic_guard(bp):
                    divisor = 8 if bp.vol.binding_band else 16
                    dmg = max(1, bp.max_hp // divisor)
                    bp.take_damage(dmg)
                    events.append(self.event(E.TRAP_DAMAGE, bp,
                                             {"pokemon": bp.name, "move": bp.vol.trap_name,
                                              "amount": dmg, "remaining_hp": bp.current_hp}, side=side))
                    self.announce_faint(bp, events)
                bp.vol.trap_turns -= 1
                if bp.vol.trap_turns == 0:
                    events.append(self.event(E.TRAP_END, bp, {"pokemon": bp.name}, side=side))
        # 6. side-condition + volatile countdowns
        for side in SIDES:
            ss = self.sides[side]
            for attr in ("reflect", "light_screen", "safeguard", "mist",
                         "lucky_chant", "tailwind", "rainbow", "sea_of_fire",
                         "swamp"):
                turns = getattr(ss, attr)
                if turns > 0:
                    setattr(ss, attr, turns - 1)
                    if turns - 1 == 0:
                        events.append(Event(E.SCREEN_END, side,
                                            {"screen": attr.replace("_", "-")}))
            for bp in self.actives(side):
                v = bp.vol
                if v.taunt_turns > 0:
                    v.taunt_turns -= 1
                if v.charged > 0:
                    v.charged -= 1
                if v.telekinesis_turns > 0:
                    v.telekinesis_turns -= 1
                if v.heal_block_turns > 0:
                    v.heal_block_turns -= 1
                if v.embargo_turns > 0:
                    v.embargo_turns -= 1
                if v.encore_turns > 0:
                    v.encore_turns -= 1
                    if v.encore_turns == 0:
                        v.encore_move = None
                if v.disable_turns > 0:
                    v.disable_turns -= 1
                    if v.disable_turns == 0:
                        v.disabled_move = None
        for k in self.sport:
            if self.sport[k] > 0:
                self.sport[k] -= 1
        # Whole-field condition countdowns
        for field_attr, screen_name in (
                ("trick_room", "trick-room"),
                ("gravity_turns", "gravity"),
                ("magic_room", "magic-room"),
                ("wonder_room", "wonder-room")):
            turns = getattr(self, field_attr)
            if turns > 0:
                setattr(self, field_attr, turns - 1)
                if turns - 1 == 0:
                    events.append(Event(E.SCREEN_END, None, {"screen": screen_name}))

    def _status_chip(self, side, bp, events) -> None:
        if bp.status in ("poison", "toxic") and passives.abil(bp) == "poison-heal":
            # Poison Heal: heal 1/8 max HP instead of taking damage
            healed = bp.heal(max(1, bp.max_hp // 8))
            if healed:
                events.append(self.event(E.ABILITY, bp,
                                         {"ability": "poison-heal", "pokemon": bp.name}, side=side))
                events.append(self.event(E.HEAL, bp,
                                         {"pokemon": bp.name, "amount": healed,
                                          "remaining_hp": bp.current_hp}, side=side))
            if bp.status == "toxic":
                bp.vol.toxic_counter += 1
            return
        if passives.magic_guard(bp):
            # Magic Guard: immune to indirect damage; skip status damage
            if bp.status == "toxic":
                bp.vol.toxic_counter += 1
            return
        if bp.status == "burn":
            cool = passives.abil(bp) == "heatproof"
            dmg = max(1, bp.max_hp // (16 if cool else 8))
        elif bp.status == "poison":
            dmg = max(1, bp.max_hp // 8)
        elif bp.status == "toxic":
            bp.vol.toxic_counter += 1
            dmg = max(1, bp.max_hp * min(bp.vol.toxic_counter, 15) // 16)
        else:
            return
        bp.take_damage(dmg)
        events.append(self.event(E.STATUS_DAMAGE, bp,
                                 {"pokemon": bp.name, "status": bp.status,
                                  "amount": dmg, "remaining_hp": bp.current_hp}, side=side))
        self.announce_faint(bp, events)

    def _resolve_faints(self, events) -> None:
        if self.phase == Phase.OVER:
            return
        if self.format == "double":
            self._resolve_faints_doubles(events)
            return
        needed = {s for s in SIDES if self.active(s).fainted}
        if not needed:
            return
        no_bench = {s for s in needed if not self.bench(s)}
        if no_bench == set(SIDES):
            self._end_battle("draw", events)
            return
        if P1 in no_bench:
            self._end_battle(P2, events)
            return
        if P2 in no_bench:
            self._end_battle(P1, events)
            return
        self.pending_replacements = needed
        self.phase = Phase.WAITING_REPLACEMENT
        for s in needed:
            events.append(Event(E.REPLACEMENT_NEEDED, s, {}))

    def _able_count(self, side: str) -> int:
        who = self.owners.get(side) if side == P1 else None
        return sum(1 for i, bp in enumerate(self.parties[side])
                   if not bp.fainted and (not who or who[i] == 0))

    def _resolve_faints_doubles(self, events) -> None:
        # A side loses only when it has no able Pokemon at all (active or
        # benched). Otherwise, every empty active slot that can be refilled
        # becomes a pending replacement.
        wiped = {s for s in SIDES if self._able_count(s) == 0}
        if wiped == set(SIDES):
            self._end_battle("draw", events)
            return
        if P1 in wiped:
            self._end_battle(P2, events)
            return
        if P2 in wiped:
            self._end_battle(P1, events)
            return
        pending = set()
        for s in SIDES:
            for slot, idx in enumerate(self.active_slots[s]):
                if self.parties[s][idx].fainted and self.bench(s, slot):
                    pending.add((s, slot))
        if not pending:
            return
        self.pending_replacements = pending
        self.phase = Phase.WAITING_REPLACEMENT
        for s, _slot in sorted(pending):
            events.append(Event(E.REPLACEMENT_NEEDED, s, {}))

    def _end_battle(self, winner: str, events) -> None:
        self.phase = Phase.OVER
        self.winner = winner
        self._queue, self._pivot = [], None
        self.acting = False
        for bp, item in self.taken:      # what foes took from the player
            if winner == "caught" and self.caught_pokemon is not None \
                    and self.caught_pokemon.held_item == item:
                self.caught_pokemon.held_item = None
            if not bp.state.held_item:
                bp.state.held_item = item
        self.taken = []
        # Gen 5: badly poisoned reverts to regular poison after battle.
        for side in SIDES:
            for bp in self.parties[side]:
                bp.revert()
                if bp.status == "toxic":
                    bp.status = "poison"
        events.append(Event(E.BATTLE_END, None, {"winner": winner}))

    @property
    def over(self) -> bool:
        return self.phase == Phase.OVER
