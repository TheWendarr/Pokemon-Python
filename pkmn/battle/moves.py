"""Move execution.

Two layers:

1. A data-driven interpreter that executes any move from its MoveEffect
   metadata (damage, multi-hit, drain/recoil, ailments, stat changes,
   flinch, healing, fixed damage, OHKO, traps, force-switch).
2. A handler registry (`@handler("rest")`) for moves whose behavior
   can't be expressed in metadata: Protect, weather moves, screens,
   hazards, Explosion, Rapid Spin... Unknown effect kinds emit an
   EFFECT_SKIPPED event instead of silently misbehaving.
"""
from __future__ import annotations

from ..data.models import MoveData, MoveEffect, STATUS
from dataclasses import replace

from . import passives, special
from .damage import accuracy_check, calc_damage, matchup
from .events import E, Event
from .passives import SOUND_MOVES, POWDER_MOVES
from .state import BattlePokemon, SIDES, other

# ── Built-in pseudo-moves ────────────────────────────────────────────

SPREAD = {"all-opponents", "all-other-pokemon"}    # hit everyone at once

STRUGGLE = MoveData(id="struggle", name="Struggle", type="typeless",
                    category="physical", power=50, accuracy=None, pp=1,
                    effect=MoveEffect(kind="damage"))

CONFUSION_HIT = MoveData(id="confusion-self-hit", name="confusion", type="typeless",
                         category="physical", power=40, accuracy=None, pp=1)

RECHARGE_PSEUDO = MoveData(id="recharge", name="Recharge", type="typeless",
                           category="status", power=None, accuracy=None, pp=1)

# ── Tables ───────────────────────────────────────────────────────────

FIXED_DAMAGE = {"sonic-boom": 20, "dragon-rage": 40}
LEVEL_DAMAGE = {"seismic-toss", "night-shade"}
TOXIC_MOVES = {"toxic", "poison-fang"}

# Two-turn moves: value is the semi-invulnerable state (or None = charge
# in place). Solar Beam skips its charge turn in sun.
CHARGE_MOVES = {"fly": "fly", "bounce": "bounce", "dig": "dig", "dive": "dive",
                "solar-beam": None, "razor-wind": None, "sky-attack": None,
                "skull-bash": None, "freeze-shock": None, "ice-burn": None,
                "shadow-force": "vanish", "sky-drop": "fly"}
# Moves that can hit a semi-invulnerable target: power multiplier applied.
SEMI_HIT = {
    "fly": {"gust": 2.0, "twister": 2.0, "thunder": 1.0, "hurricane": 1.0,
            "sky-uppercut": 1.0, "smack-down": 1.0},
    "bounce": {"gust": 2.0, "twister": 2.0, "thunder": 1.0, "hurricane": 1.0,
               "sky-uppercut": 1.0, "smack-down": 1.0},
    "dig": {"earthquake": 2.0, "magnitude": 2.0},
    "dive": {"surf": 2.0, "whirlpool": 2.0},
}
RECHARGE_MOVES = {"hyper-beam", "giga-impact", "blast-burn", "frenzy-plant",
                  "hydro-cannon", "rock-wrecker", "roar-of-time"}
RAMPAGE_MOVES = {"thrash", "outrage", "petal-dance"}

# Gen 2-5 status immunities by defender type.
STATUS_TYPE_IMMUNITY = {
    "burn": {"fire"},
    "poison": {"poison", "steel"},
    "toxic": {"poison", "steel"},
    "freeze": {"ice"},
    "paralysis": set(),  # Electric immunity is Gen 6+
    "sleep": set(),
}

VOLATILE_AILMENTS = {"confusion"}
NONVOLATILE_AILMENTS = {"paralysis", "sleep", "freeze", "burn", "poison"}

MULTI_HIT_WEIGHTS = ((2, 2), (3, 2), (4, 1), (5, 1))

HANDLERS: dict = {}


def handler(move_id: str):
    def deco(fn):
        HANDLERS[move_id] = fn
        return fn
    return deco


# ── Status application ───────────────────────────────────────────────

def _hits(eng, user, target, move) -> bool:
    """Accuracy gate with Lock-On / Telekinesis sure-hit handling."""
    if user.vol.lock_on:
        user.vol.lock_on = False
        return True
    if target.vol.telekinesis_turns > 0:
        return True
    return accuracy_check(move, user, target, rng=eng.rng, weather=eng.weather)


def apply_status(eng, target: BattlePokemon, status: str, events, *,
                 turns: int | None = None, from_attacker: BattlePokemon | None = None) -> bool:
    """Apply a non-volatile status with Gen 5 rules. Returns success."""
    if target.fainted or target.status is not None:
        return False
    immune_types = STATUS_TYPE_IMMUNITY.get(status, set())
    if any(t in immune_types for t in target.types):
        return False
    if passives.status_blocked(target, status):
        return False
    # Leaf Guard: immune to all status in sun
    if passives.abil(target) == "leaf-guard" and eng.weather == "sun":
        return False
    target.status = status
    if status == "toxic":
        target.vol.toxic_counter = 0
    if status == "sleep":
        if turns is not None:
            rolled = turns
        else:
            rolled = eng.rng.randint(1, 3)
            if passives.abil(target) == "early-bird":
                rolled = max(1, rolled // 2)
        target.vol.sleep_turns = rolled
    events.append(eng.event(E.STATUS_APPLIED, target,
                            {"status": status, "pokemon": target.name}))
    passives.check_lum(eng, target, events)
    passives.check_status_berry(eng, target, events)
    # Synchronize: mirror status back to attacker
    if from_attacker is not None and not from_attacker.fainted \
            and passives.abil(target) == "synchronize" \
            and status in ("burn", "poison", "toxic", "paralysis"):
        mirror = "poison" if status == "toxic" else status
        if not from_attacker.status:
            from_attacker.status = mirror
            events.append(eng.event(E.ABILITY, target,
                                    {"ability": "synchronize", "pokemon": target.name}))
            events.append(eng.event(E.STATUS_APPLIED, from_attacker,
                                    {"status": mirror, "pokemon": from_attacker.name}))
    return True


def apply_ailment(eng, user: BattlePokemon, target: BattlePokemon,
                  move: MoveData, events) -> None:
    ailment = move.effect.ailment
    if not ailment or ailment == "none":
        return
    if target is not user and ailment in NONVOLATILE_AILMENTS | {"confusion"} \
            and eng.sides[eng.side_of(target)].safeguard > 0:
        if move.category == STATUS:
            events.append(eng.event(E.MOVE_FAILED, user,
                                    {"move": move.name, "safeguard": True}))
        return
    if ailment == "confusion":
        if target.vol.confusion_turns <= 0 and not target.fainted \
                and not passives.confusion_blocked(target):
            target.vol.confusion_turns = eng.rng.randint(2, 5)
            events.append(eng.event(E.CONFUSED, target,
                                    {"pokemon": target.name, "start": True}))
            passives.check_lum(eng, target, events)
        return
    if ailment in NONVOLATILE_AILMENTS:
        status = "toxic" if (ailment == "poison" and move.id in TOXIC_MOVES) else ailment
        attacker_ref = user if target is not user else None
        ok = apply_status(eng, target, status, events, from_attacker=attacker_ref)
        if not ok and move.category == STATUS:
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    if ailment == "leech-seed":
        if "grass" in target.types or target.vol.leech_seeded:
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        else:
            target.vol.leech_seeded = True
            events.append(eng.event(E.LEECH_SEED, target,
                                    {"pokemon": target.name}))
        return
    if ailment == "infatuation":
        # Oblivious is immune to infatuation
        if passives.abil(target) == "oblivious":
            return
        if not passives.opposite(user, target):
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
            return
        if not target.vol.infatuated and not target.fainted:
            target.vol.infatuated = True
            events.append(eng.event(E.CONFUSED, target,
                                    {"pokemon": target.name, "start": True,
                                     "infatuated": True}))
        return
    if ailment == "trap":
        if target.vol.trap_turns <= 0 and not target.fainted:
            if passives.held(user) == "grip-claw":
                target.vol.trap_turns = 5
            else:
                target.vol.trap_turns = eng.rng.randint(4, 5)
            target.vol.trap_name = move.name
            target.vol.binding_band = (passives.held(user) == "binding-band")
            events.append(eng.event(E.TRAPPED, target,
                                    {"pokemon": target.name, "move": move.name}))
        return
    # disable / encore / infatuation / etc. -- later phases
    events.append(eng.event(E.EFFECT_SKIPPED, user,
                            {"move": move.id, "effect": ailment}))


def apply_stat_changes(eng, user, target, move: MoveData, events, *,
                       chance_mult: float = 1.0) -> None:
    eff = move.effect
    if not eff.stat_changes:
        return
    # PokeAPI convention: for damaging moves, 'damage+raise' stat changes
    # apply to the USER (incl. Superpower/Overheat's self-drops), while
    # 'damage+lower' applies to the TARGET. Status moves follow move.target.
    kind = eff.kind.replace("+", "-")
    if move.is_damaging:
        recipient = user if kind == "damage-raise" else target
    else:
        recipient = user if move.targets_user else target
    chance = eff.stat_chance or 100
    if chance < 100:
        mult = passives.secondary_mult(user, recipient is target, target)
        chance = chance * mult
    if eng.rng.randint(1, 100) > chance:
        return
    misted = (recipient is target and recipient is not user
              and eng.sides[eng.side_of(recipient)].mist > 0)
    lowering_target = (recipient is target and recipient is not user)
    # Clear Body / White Smoke: no stat lowering by foes at all
    # Hyper Cutter: only Attack cannot be lowered by foes
    # Big Pecks: only Defense cannot be lowered by foes
    foe_lowering = lowering_target
    _ra = passives.abil(recipient) if lowering_target else ""
    _stat_block_all = _ra in ("clear-body", "white-smoke")
    for sc in eff.stat_changes:
        if recipient.fainted:
            continue
        if misted and sc.change < 0:
            events.append(eng.event(E.MOVE_FAILED, user,
                                    {"move": move.name, "mist": True}))
            continue
        # Ability-based stat lower immunity
        if foe_lowering and sc.change < 0:
            if _stat_block_all:
                continue
            if _ra == "hyper-cutter" and sc.stat == "attack":
                continue
            if _ra == "big-pecks" and sc.stat == "defense":
                continue
            if _ra == "keen-eye" and sc.stat == "accuracy":
                continue
        applied = recipient.modify_stage(sc.stat, sc.change)
        side = eng.side_of(recipient)
        if applied == 0:
            events.append(eng.event(E.STAT_CHANGE_FAILED, recipient,
                                    {"pokemon": recipient.name, "stat": sc.stat,
                                     "direction": "raise" if sc.change > 0 else "lower"}, side=side))
        else:
            events.append(eng.event(E.STAT_CHANGE, recipient,
                                    {"pokemon": recipient.name, "stat": sc.stat,
                                     "change": applied,
                                     "stage": recipient.stages[sc.stat]}, side=side))
        # Defiant / Competitive: triggered when foe lowers our stat
        if lowering_target and sc.change < 0 and not recipient.fainted:
            passives.on_defiant_competitive(eng, recipient, sc.stat, sc.change,
                                            True, events)
    # White Herb: restore cleared after any stat drop
    if not recipient.fainted:
        passives.check_white_herb(eng, recipient, events)
    # Mental Herb: clear volatile afflictions
    if not recipient.fainted:
        passives.check_mental_herb(eng, recipient, events)


# ── Damage application helpers ───────────────────────────────────────

def deal_damage(eng, target: BattlePokemon, amount: int, events,
                detail: dict | None = None) -> int:
    if amount >= target.current_hp and target.vol.endured:
        amount = target.current_hp - 1
        events.append(eng.event(E.PROTECTED, target,
                                {"pokemon": target.name, "setup": False,
                                 "endure": True}))
    if amount >= target.current_hp:
        survive = passives.survives_lethal(target)
        if survive:
            kind, name = survive
            amount = target.current_hp - 1
            if kind == "item":
                target.state.held_item = None
                events.append(eng.event(E.ITEM_HELD, target,
                                        {"item": name, "pokemon": target.name,
                                         "endure": True}))
            else:
                events.append(eng.event(E.ABILITY, target,
                                        {"ability": name, "pokemon": target.name,
                                         "endure": True}))
    dealt = target.take_damage(amount)
    unmasked = target.disguise is not None and dealt > 0
    if unmasked:                              # a hit breaks an Illusion
        target.disguise = None
    ev = {"pokemon": target.name, "amount": dealt,
          "remaining_hp": target.current_hp, "max_hp": target.max_hp}
    if detail:
        ev.update({"crit": detail.get("crit", False),
                   "effectiveness": detail.get("effectiveness", 1.0)})
    events.append(eng.event(E.DAMAGE, target, ev))
    if unmasked:
        events.append(eng.event(E.ABILITY, target, {
            "ability": "illusion", "pokemon": target.name,
            "looks": target.species.id}))
    eng.announce_faint(target, events)
    if not target.fainted:
        passives.check_hp_berry(eng, target, events)
        passives.check_pinch_berry(eng, target, events)
        passives.check_flavor_berry(eng, target, events)
    return dealt


def strike(eng, target: BattlePokemon, amount: int, events,
           detail: dict | None = None, *, through: bool = False):
    """A move's hit, taken by the substitute if there is one (and the move
    doesn't go `through` it). Returns (damage dealt, was it a substitute)."""
    detail = detail or {"effectiveness": 1.0, "crit": False}
    v = target.vol
    if v.substitute_hp <= 0 or through:
        return deal_damage(eng, target, amount, events, detail), False
    amount = min(amount, v.substitute_hp)
    v.substitute_hp -= amount
    events.append(eng.event(E.DAMAGE, target, {
        "pokemon": target.name, "amount": amount,
        "remaining_hp": target.current_hp, "max_hp": target.max_hp,
        "substitute": True, "crit": detail.get("crit", False),
        "effectiveness": detail.get("effectiveness", 1.0)}))
    if v.substitute_hp == 0:
        events.append(eng.event(E.SUBSTITUTE_BROKEN, target,
                                {"pokemon": target.name}))
    return amount, True


def flat_damage(user, target, move, rng=None):
    """Damage no formula decides (Night Shade, Endeavor), or None."""
    if move.id in FIXED_DAMAGE:
        return FIXED_DAMAGE[move.id]
    if move.id in LEVEL_DAMAGE:
        return user.level
    return special.fixed(user, target, move, rng)


def _still_there(eng, user, foe):
    """`foe` if it is still up and facing the user."""
    return foe if foe is not None and foe in passives.foes(eng, user) else None


def roll_hits(eng, eff: MoveEffect, user=None) -> int:
    if not eff.min_hits:
        return 1
    if eff.min_hits == eff.max_hits:
        return eff.min_hits
    # Skill Link: always hit the maximum number of times
    if user is not None and passives.abil(user) == "skill-link":
        return eff.max_hits
    if (eff.min_hits, eff.max_hits) == (2, 5):
        pool = [n for n, w in MULTI_HIT_WEIGHTS for _ in range(w)]
        return eng.rng.choice(pool)
    return eng.rng.randint(eff.min_hits, eff.max_hits)


def force_switch(eng, target_side: str, events, target=None) -> bool:
    """Roar/Whirlwind/Dragon Tail. Wild battles end; trainer battles drag
    a random able benched Pokemon in, in the slot `target` stood in."""
    target = target or eng.active(target_side)
    if passives.abil(target) == "suction-cups":
        return False
    if eng.wild:
        events.append(Event(E.RUN_SUCCESS, target_side, {"forced": True}))
        eng._end_battle("escaped", events)
        return True
    slot = eng.slot_of(target, target_side) or 0
    bench = eng.bench(target_side, slot)
    if not bench:
        return False
    target.on_switch_out()
    new_index = eng.rng.choice(bench)
    eng._set_active(target_side, new_index, slot)
    incoming = eng.parties[target_side][new_index]
    events.append(Event(E.DRAGGED, target_side, {"pokemon": incoming.name}, slot))
    events.append(eng._send_in_event(target_side, slot))
    eng._switch_in_effects(target_side, events, slot)
    return True


# ── Main entry ───────────────────────────────────────────────────────

def execute_move(eng, side: str, move: MoveData, events,
                 power_mult: float = 1.0,
                 target: BattlePokemon | None = None) -> None:
    """Execute `move` by the active Pokemon on `side`. Incapacity checks,
    PP, and two-turn/rampage bookkeeping happen in the engine before this.
    `target` defaults to the lone foe (singles); the doubles path passes an
    explicit target."""
    user = eng.active(side)
    if target is None:
        target = eng.active(other(side))

    # Mold Breaker: suppress the target's abilities for this move's duration
    _mb = (passives.abil(user) in passives.MOLD_BREAKERS
           and not move.targets_user and target is not None)
    if _mb:
        passives.mb_suppress(target)

    try:
        if not eng.again:
            user.vol.landed = False
        _execute_move_inner(eng, side, move, events, power_mult, user, target)
    finally:
        if _mb:
            passives.mb_clear(target)
    v = user.vol
    if move.id in special.CRASH and not v.landed and not user.fainted \
            and not passives.magic_guard(user):
        special.note(eng, user, "{} kept going and crashed!", events)
        deal_damage(eng, user, max(1, user.max_hp // 2), events)
    if not eng.more:                         # that was the last target
        v.roll, v.thrown = None, ""
        if move.id in special.BLASTS and not user.fainted \
                and not passives.damp(eng):
            special.faint(eng, user, events)


def _absorbed(eng, target, move, how: str, events) -> None:
    """An ability takes the move in: heals, or raises something."""
    if how == "flash-fire":
        passives.on_flash_fire(eng, eng.side_of(target), target, move, events)
    elif how == "absorb-raise":
        passives.on_absorb_raise(eng, eng.side_of(target), target, move, events)
    else:
        events.append(eng.event(E.ABILITY, target,
                                {"ability": passives.abil(target),
                                 "pokemon": target.name}))
        healed = target.heal(max(1, target.max_hp // 4))
        if healed:
            events.append(eng.event(E.HEAL, target,
                                    {"pokemon": target.name, "amount": healed,
                                     "remaining_hp": target.current_hp}))


def _execute_move_inner(eng, side, move, events, power_mult, user, target):
    # Normalize, Judgment, Weather Ball and Techno Blast change the type
    move = passives.retyped(user, move, eng.weather)
    if move.id == "growth" and eng.weather == "sun":
        move = replace(move, effect=replace(move.effect, stat_changes=tuple(
            replace(sc, change=sc.change * 2)
            for sc in move.effect.stat_changes)))
    if not eng.again:                        # once, however many it hits
        events.append(eng.event(E.MOVE_USED, user, {
                "pokemon": user.name, "move": move.name, "move_id": move.id,
                "type": move.type, "category": move.category,
                "self": move.targets_user}, side=side))
    if special.fails(eng, user, target, move, events):
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    if not eng.again:
        special.begin(eng, user, target, move, events)
    if move.id.endswith("-pledge"):
        move = special.pledge(eng, user, move, events)
        if move is None:
            user.vol.landed = True
            return

    targets_foe = not move.targets_user
    there = eng.sides[eng.side_of(target)]
    if move.id in special.LIFTS_GUARD:
        target.vol.protected = there.wide_guard = there.quick_guard = False

    # Protection blocks foe-targeted moves carrying the 'protect' flag.
    guarded = (target.vol.protected or there.wide_guard and move.target in SPREAD
               or there.quick_guard and move.priority > 0)
    if targets_foe and target is not user and guarded \
            and "protect" in move.flags:
        events.append(eng.event(E.PROTECTED, target,
                                {"pokemon": target.name, "setup": False}))
        return

    # Semi-invulnerable target (Fly/Dig/...): auto-miss unless excepted.
    semi = target.vol.semi_invulnerable
    if targets_foe and semi and move.id not in special.DELAYED:
        mult = SEMI_HIT.get(semi, {}).get(move.id)
        if mult is None:
            events.append(eng.event(E.MOVE_MISSED, user, {"move": move.name}, side=side))
            return
        power_mult *= mult

    # Soundproof: immune to sound-based moves
    if targets_foe and move.id in SOUND_MOVES and passives.soundproof_immune(target):
        events.append(eng.event(E.ABILITY, target,
                                {"ability": "soundproof", "pokemon": target.name}))
        events.append(eng.event(E.MOVE_IMMUNE, target,
                                {"pokemon": target.name}))
        return

    # Overcoat: immune to powder / spore moves
    if targets_foe and move.id in POWDER_MOVES and passives.powder_immune(target):
        events.append(eng.event(E.ABILITY, target,
                                {"ability": "overcoat", "pokemon": target.name}))
        events.append(eng.event(E.MOVE_IMMUNE, target,
                                {"pokemon": target.name}))
        return

    if move.id in HANDLERS:
        HANDLERS[move.id](eng, user, target, move, events)
        return

    kind = move.effect.kind.replace("+", "-")

    # ── OHKO moves ──
    if kind == "ohko":
        if eng.data.effectiveness(move.type, target.types) == 0:
            events.append(eng.event(E.MOVE_IMMUNE, target, {"pokemon": target.name}))
            return
        blocked = passives.immunity_or_absorb(target, move, user)
        if blocked or passives.abil(target) == "sturdy":
            events.append(eng.event(E.ABILITY, target,
                                    {"ability": passives.abil(target),
                                     "pokemon": target.name}))
            events.append(eng.event(E.MOVE_IMMUNE, target, {"pokemon": target.name}))
            return
        if target.level > user.level:
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
            return
        acc = (move.accuracy or 30) + (user.level - target.level)
        if eng.rng.randint(1, 100) > acc:
            events.append(eng.event(E.MOVE_MISSED, user, {"move": move.name}, side=side))
            return
        deal_damage(eng, target, target.current_hp, events,
                    {"effectiveness": 1.0, "crit": False})
        return

    # ── Damaging moves ──
    if move.is_damaging:
        absorb = passives.immunity_or_absorb(target, move, user)
        if absorb == "immune":
            events.append(eng.event(E.ABILITY, target,
                                    {"ability": passives.abil(target),
                                     "pokemon": target.name}))
            events.append(eng.event(E.MOVE_IMMUNE, target,
                                    {"pokemon": target.name}))
            return
        if absorb:
            _absorbed(eng, target, move, absorb, events)
            return
        eff_mult = matchup(eng.data, user, target, move)
        if eff_mult == 0:
            events.append(eng.event(E.MOVE_IMMUNE, target, {"pokemon": target.name}))
            return
        if not _hits(eng, user, target, move):
            events.append(eng.event(E.MOVE_MISSED, user, {"move": move.name}, side=side))
            return
        if move.id == "present" and user.vol.roll == 0:
            if not special.heal(eng, target, target.max_hp // 4, events):
                events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
            return
        if move.id == "brick-break":
            for name in ("reflect", "light_screen"):
                if getattr(there, name) > 0:
                    setattr(there, name, 0)
                    events.append(Event(E.SCREEN_END, eng.side_of(target),
                                        {"screen": name.replace("_", "-")}))

        if move.type == "electric" and eng.sport["mud"] > 0:
            power_mult *= 0.33
        if move.type == "fire" and eng.sport["water"] > 0:
            power_mult *= 0.33

        # Infiltrator: bypass Light Screen, Reflect
        screened = (eng.screened(eng.side_of(target), move)
                    and passives.abil(user) != "infiltrator")
        sub_was_hit = False
        flat = flat_damage(user, target, move, eng.rng)
        hits = 1 if flat is not None else len(special.beaters(user)) \
            if move.id == "beat-up" else roll_hits(eng, move.effect, user)
        total, landed = 0, 0
        resist_berry_used = False
        for n in range(hits):
            if target.fainted or user.fainted:
                break
            if n and move.id == "triple-kick" \
                    and not _hits(eng, user, target, move):
                break
            user.vol.hit = n
            if flat is not None:
                dmg, detail = flat, None
            else:
                crit = eng.rng.random() < eng.crit_chance_for(user, move, target)
                dmg, detail = calc_damage(eng.data, user, target, move,
                                          rng=eng.rng, crit=crit,
                                          weather=eng.weather, screened=screened,
                                          power_mult=power_mult,
                                          wonder_room=eng.wonder_room > 0)
            through = target is user or move.id in SOUND_MOVES
            if target.vol.substitute_hp <= 0 or through:
                # Resist berry: halve damage on first SE hit (or neutral for Chilan)
                if flat is None and not resist_berry_used:
                    berry_mult = passives.resist_berry_mod(
                        eng, target, move.type, eff_mult, events)
                    if berry_mult < 1.0:
                        dmg = max(1, int(dmg * berry_mult))
                        resist_berry_used = True
                if move.id == "false-swipe":
                    dmg = min(dmg, max(0, target.current_hp - 1))
                target.vol.last_received_move = move.id
            dealt, sub_was_hit = strike(eng, target, dmg, events, detail,
                                        through=through)
            total += dealt
            landed += 1
        user.vol.hit = 0
        user.vol.landed = user.vol.landed or landed > 0
        if hits > 1:
            events.append(eng.event(E.MULTI_HIT, user, {"hits": landed}, side=side))
        if total > 0 and not sub_was_hit:
            v = target.vol
            v.last_hit = (move.category, total)
            v.last_foe = user
            v.hit_by.append(user)
            v.bide_damage += total

        # Shell Bell: heal 1/8 of damage dealt (non-substitute)
        if total > 0 and not sub_was_hit:
            passives.on_damage_dealt(eng, user, total, events)

        if target.status == "freeze" and move.type == "fire" and not target.fainted:
            target.status = None
            events.append(eng.event(E.THAWED, target, {"pokemon": target.name}))

        # Dry Skin: fire hits do extra 25% damage
        if move.type == "fire" and not target.fainted and landed:
            passives.on_dry_skin_fire(eng, target, total, events)

        # Justified: hit by dark move -> +1 Atk
        if move.type == "dark" and not target.fainted and landed \
                and passives.abil(target) == "justified":
            events.append(eng.event(E.ABILITY, target,
                                    {"ability": "justified", "pokemon": target.name}))
            applied = target.modify_stage("attack", 1)
            if applied:
                events.append(eng.event(E.STAT_CHANGE, target,
                                        {"pokemon": target.name, "stat": "attack",
                                         "change": applied,
                                         "stage": target.stages["attack"]}))

        # Weak Armor: hit by physical move -> -1 Def, +1 Speed (Gen 5)
        if move.category == "physical" and not target.fainted and landed \
                and passives.abil(target) == "weak-armor":
            events.append(eng.event(E.ABILITY, target,
                                    {"ability": "weak-armor", "pokemon": target.name}))
            for stat, change in (("defense", -1), ("speed", 1)):
                applied = target.modify_stage(stat, change)
                if applied:
                    events.append(eng.event(E.STAT_CHANGE, target,
                                            {"pokemon": target.name, "stat": stat,
                                             "change": applied,
                                             "stage": target.stages[stat]}))

        # Drain / recoil
        drain = move.effect.drain
        if drain > 0 and user.vol.heal_block_turns > 0:
            drain = 0
        if drain > 0 and total > 0 and not user.fainted:
            amount = passives.drained_hp(user, total, drain)
            if passives.liquid_ooze_reverses(target):
                # Liquid Ooze: drain deals damage to the drainer instead
                user.take_damage(amount)
                events.append(eng.event(E.ABILITY, target,
                                        {"ability": "liquid-ooze", "pokemon": target.name}))
                events.append(eng.event(E.RECOIL, user,
                                        {"pokemon": user.name, "amount": amount,
                                         "remaining_hp": user.current_hp}, side=side))
                eng.announce_faint(user, events)
            else:
                healed = user.heal(amount)
                if healed:
                    events.append(eng.event(E.DRAIN, user, {"pokemon": user.name, "amount": healed,
                                                            "remaining_hp": user.current_hp}, side=side))
        elif drain < 0 and total > 0 and not user.fainted:
            if passives.abil(user) != "rock-head" \
                    and not passives.magic_guard(user):
                rec = max(1, total * (-drain) // 100)
                user.take_damage(rec)
                events.append(eng.event(E.RECOIL, user, {"pokemon": user.name, "amount": rec,
                                                         "remaining_hp": user.current_hp}, side=side))
                eng.announce_faint(user, events)

        # Contact abilities punish the attacker (but not through a substitute)
        if landed and "contact" in move.flags and not user.fainted and not sub_was_hit:
            passives.on_contact(eng, user, target, events)
        if landed and total > 0 and not sub_was_hit:
            passives.on_hit(eng, user, target, move, events)

        # Reactive held items after all hits
        if landed and total > 0 and not target.fainted:
            passives.on_damage_received_item(
                eng, user, target, total, move, events,
                sub_was_hit=sub_was_hit, eff=eff_mult)

        if landed:
            special.after(eng, user, target, move, sub_was_hit, events)

        # Rattled: hit by Dark/Ghost/Bug -> +1 Speed
        if landed and not target.fainted and passives.abil(target) == "rattled" \
                and move.type in ("dark", "ghost", "bug"):
            events.append(eng.event(E.ABILITY, target,
                                    {"ability": "rattled", "pokemon": target.name}))
            applied = target.modify_stage("speed", 1)
            if applied:
                events.append(eng.event(E.STAT_CHANGE, target,
                                        {"pokemon": target.name, "stat": "speed",
                                         "change": applied,
                                         "stage": target.stages["speed"]}))

        # Anger Point: critical hit -> maximize attack
        if landed and not target.fainted and passives.abil(target) == "anger-point":
            last_detail = None
            for ev in reversed(events):
                if ev.type == E.DAMAGE and ev.side == eng.side_of(target):
                    last_detail = ev.data
                    break
            if last_detail and last_detail.get("crit"):
                events.append(eng.event(E.ABILITY, target,
                                        {"ability": "anger-point", "pokemon": target.name}))
                applied = target.modify_stage("attack", 12)  # max out at +6
                if applied:
                    events.append(eng.event(E.STAT_CHANGE, target,
                                            {"pokemon": target.name, "stat": "attack",
                                             "change": applied,
                                             "stage": target.stages["attack"]}))

        # Moxie: user KOs foe -> +1 Attack
        if target.fainted and not user.fainted and passives.abil(user) == "moxie":
            events.append(eng.event(E.ABILITY, user,
                                    {"ability": "moxie", "pokemon": user.name}, side=side))
            applied = user.modify_stage("attack", 1)
            if applied:
                events.append(eng.event(E.STAT_CHANGE, user,
                                        {"pokemon": user.name, "stat": "attack",
                                         "change": applied,
                                         "stage": user.stages["attack"]}, side=side))

        # Secondary effects only land if the target is still standing and wasn't
        # fully behind a substitute; Sheer Force removes all secondaries
        sheer = passives.abil(user) == "sheer-force" and passives._has_secondary(move)
        if not target.fainted and landed and not sheer and not sub_was_hit:
            sec_mult = passives.secondary_mult(user, True, target)
            ail_chance = move.effect.ailment_chance or (100 if move.effect.ailment else 0)
            if ail_chance < 100:
                ail_chance *= sec_mult
            if move.effect.ailment and eng.rng.randint(1, 100) <= ail_chance:
                apply_ailment(eng, user, target, move, events)
            flinch = move.effect.flinch_chance * sec_mult
            # Kings Rock / Razor Fang add 10% flinch chance on damaging moves
            if total > 0 and passives.held(user) in ("kings-rock", "razor-fang"):
                flinch = max(flinch, 10 * sec_mult)
            if flinch and not target.vol.has_moved \
                    and passives.abil(target) != "inner-focus":
                if eng.rng.randint(1, 100) <= flinch:
                    target.vol.flinched = True
        if not sheer and move.id != "rapid-spin":    # Speed: only since Gen 8
            apply_stat_changes(eng, user, target, move, events)

        # Force-switch riders (Dragon Tail / Circle Throw)
        if kind == "force-switch" and not target.fainted and not eng.over:
            force_switch(eng, other(side), events, target)

        # Life Orb recoil
        if user.vol.landed and not eng.more \
                and passives.held(user) == "life-orb" \
                and not user.fainted and not passives.magic_guard(user):
            rec = max(1, user.max_hp // 10)
            user.take_damage(rec)
            events.append(eng.event(E.ITEM_HELD, user, {"item": "life-orb",
                                                        "pokemon": user.name}, side=side))
            events.append(eng.event(E.RECOIL, user, {"pokemon": user.name, "amount": rec,
                                                     "remaining_hp": user.current_hp}, side=side))
            eng.announce_faint(user, events)

        if move.id == "struggle" and not user.fainted:
            rec = max(1, user.max_hp // 4)
            user.take_damage(rec)
            events.append(eng.event(E.RECOIL, user, {"pokemon": user.name, "amount": rec,
                                                     "remaining_hp": user.current_hp}, side=side))
            eng.announce_faint(user, events)

        if move.id in RECHARGE_MOVES and landed and not user.fainted:
            user.vol.recharging = True

        # Destiny Bond: if target fainted and had destiny-bond, user also faints
        if target.fainted and target.vol.destiny_bond and not user.fainted:
            user.take_damage(user.current_hp)
            events.append(eng.event(E.ABILITY, target,
                                    {"ability": "destiny-bond", "pokemon": target.name}))
            eng.announce_faint(user, events)

        # Grudge: if target fainted and had grudge, KO move PP -> 0
        if target.fainted and target.vol.grudge:
            slot = user.state.move_slot(move.id)
            if slot is not None:
                slot.pp = 0
                events.append(eng.event(E.ABILITY, target,
                                        {"ability": "grudge", "pokemon": target.name,
                                         "move": move.id}))
        return

    # ── Status moves ──
    # Snatch: steal user-targeted buffing moves
    if move.targets_user and not move.is_damaging \
            and move.id != "ally-switch":
        foe = eng.active(other(side))
        if foe.vol.snatch_active:
            foe.vol.snatch_active = False
            events.append(eng.event(E.ABILITY, foe,
                                    {"ability": "snatch", "pokemon": foe.name,
                                     "stolen": move.name}))
            # Execute the stolen move for the snatcher
            execute_move(eng, eng.side_of(foe), move, events)
            return
    # Assault Vest: user cannot use status moves
    if passives.held(user) == "assault-vest" and not move.is_damaging:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name,
                                                       "reason": "assault-vest"}, side=side))
        return
    if targets_foe and target is not user:     # Volt Absorb and its like
        absorb = passives.immunity_or_absorb(target, move, user)
        if absorb and absorb != "immune":
            _absorbed(eng, target, move, absorb, events)
            return
    if move.effect.ailment and move.effect.ailment in NONVOLATILE_AILMENTS:
        if eng.data.effectiveness(move.type, target.types) == 0:
            events.append(eng.event(E.MOVE_IMMUNE, target, {"pokemon": target.name}))
            return
    if targets_foe and not _hits(eng, user, target, move):
        events.append(eng.event(E.MOVE_MISSED, user, {"move": move.name}, side=side))
        return

    # Substitute: block foe-targeted non-damaging moves (not sound moves)
    if targets_foe and not move.is_damaging and kind != "force-switch" \
            and target.vol.substitute_hp > 0 and move.id not in SOUND_MOVES:
        events.append(eng.event(E.PROTECTED, target,
                                {"pokemon": target.name, "setup": False, "substitute": True}))
        return

    # Magic Bounce / Magic Coat: reflect foe-targeted status moves back at the user
    if targets_foe and not move.is_damaging and kind != "force-switch" \
            and (passives.abil(target) == "magic-bounce"
                 or target.vol.magic_coat_active):
        ability_name = ("magic-bounce" if passives.abil(target) == "magic-bounce"
                        else "magic-coat")
        events.append(eng.event(E.ABILITY, target,
                                {"ability": ability_name, "pokemon": target.name}))
        # Apply the move's ailment/stat effects to the original user instead
        if move.effect.ailment:
            apply_ailment(eng, target, user, move, events)
        if move.effect.stat_changes:
            apply_stat_changes(eng, target, user, move, events)
        return

    if kind == "force-switch":
        if not force_switch(eng, other(side), events, target):
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return

    did_something = False
    if move.effect.ailment:
        apply_ailment(eng, user, target, move, events)
        did_something = True
    if move.effect.stat_changes:
        apply_stat_changes(eng, user, target, move, events)
        did_something = True
    if move.effect.healing:
        recipient = user if move.targets_user else target
        if recipient.vol.heal_block_turns > 0:
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name,
                                                          "heal_block": True}, side=side))
            return
        healed = recipient.heal(max(1, int(
            recipient.max_hp * special.healing(eng, user, move))))
        if healed:
            events.append(eng.event(E.HEAL, recipient,
                                    {"pokemon": recipient.name, "amount": healed,
                                     "remaining_hp": recipient.current_hp}))
        else:
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
            return
        did_something = True
    if not did_something:
        events.append(eng.event(E.EFFECT_SKIPPED, user,
                                {"move": move.id, "effect": move.effect.kind}, side=side))
        return
    special.boosted(eng, user, target, move, events)


# ── Special-case handlers (the Phase 2 extension point) ──────────────

@handler("rest")
def _rest(eng, user, target, move, events):
    if user.current_hp == user.max_hp or user.status == "sleep" \
            or passives.status_blocked(user, "sleep"):
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    user.status = None
    user.vol.toxic_counter = 0
    healed = user.heal(user.max_hp)
    user.status = "sleep"
    user.vol.sleep_turns = 2
    events.append(eng.event(E.HEAL, user,
                            {"pokemon": user.name, "amount": healed,
                             "remaining_hp": user.current_hp}))
    events.append(eng.event(E.STATUS_APPLIED, user,
                            {"status": "sleep", "pokemon": user.name, "rest": True}))


def _protect(eng, user, target, move, events):
    side = eng.side_of(user)
    ok = user.vol.protect_count == 0 or \
        eng.rng.random() < 0.5 ** user.vol.protect_count
    if ok:
        user.vol.protected = True
        user.vol.protect_count += 1
        events.append(eng.event(E.PROTECTED, user, {"pokemon": user.name,
                                                    "setup": True}, side=side))
    else:
        user.vol.protect_count = 0
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))


HANDLERS["protect"] = _protect
HANDLERS["detect"] = _protect


def _weather_move(kind):
    def fn(eng, user, target, move, events):
        if eng.raw_weather == kind:
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        else:
            duration = 8 if passives.WEATHER_ROCKS.get(passives.held(user)) == kind else 5
            eng.set_weather(kind, duration, events)
    return fn


HANDLERS["rain-dance"] = _weather_move("rain")
HANDLERS["sunny-day"] = _weather_move("sun")
HANDLERS["sandstorm"] = _weather_move("sandstorm")
HANDLERS["hail"] = _weather_move("hail")


def _failed(eng, user, move, events) -> None:
    events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))


def call(eng, user, target, move, events, power_mult=1.0) -> None:
    """Use another move on the spot (Metronome, Copycat, Me First)."""
    side = eng.side_of(user)
    if move.targets_user or move.target in ("user-and-allies", "ally"):
        aim = user if eng.format == "double" else eng.active(other(side))
    else:
        there = passives.foes(eng, user)
        aim = target if target in there else there[0] if there else None
        if aim is None:
            _failed(eng, user, move, events)
            return
    execute_move(eng, side, move, events, power_mult, aim)


def _screen(attr):
    def fn(eng, user, target, move, events):
        side = eng.side_of(user)
        ss = eng.sides[side]
        if getattr(ss, attr) > 0:
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
            return
        duration = 8 if passives.held(user) == "light-clay" else 5
        setattr(ss, attr, duration)
        events.append(Event(E.SCREEN_START, side, {"screen": attr.replace("_", "-")}))
    return fn


HANDLERS["reflect"] = _screen("reflect")
HANDLERS["light-screen"] = _screen("light_screen")


def _hazard(attr, maximum):
    def fn(eng, user, target, move, events):
        side = eng.side_of(user)
        foe_side = other(side)
        ss = eng.sides[foe_side]
        cur = getattr(ss, attr)
        if cur is True or cur == maximum:
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
            return
        setattr(ss, attr, True if maximum is True else cur + 1)
        events.append(Event(E.HAZARD_SET, foe_side,
                            {"hazard": attr.replace("_", "-"),
                             "layers": 1 if maximum is True else cur + 1}))
    return fn


HANDLERS["stealth-rock"] = _hazard("stealth_rock", True)
HANDLERS["spikes"] = _hazard("spikes", 3)
HANDLERS["toxic-spikes"] = _hazard("toxic_spikes", 2)


@handler("focus-energy")
def _focus_energy(eng, user, target, move, events):
    side = eng.side_of(user)
    if user.vol.crit_bonus > 0:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    user.vol.crit_bonus = 2
    events.append(eng.event(E.STAT_CHANGE, user,
                            {"pokemon": user.name, "stat": "crit_rate",
                             "change": 2, "stage": 2}, side=side))


@handler("defog")
def _defog(eng, user, target, move, events):
    """Lowers evasion, blows away what protects or lies in wait on the
    target's side, and lifts deep fog."""
    apply_stat_changes(eng, user, target, move, events)
    where = eng.side_of(target)
    side = eng.sides[where]
    gone = side.clear_hazards()
    for name in ("reflect", "light_screen", "safeguard", "mist"):
        if getattr(side, name):
            setattr(side, name, 0)
            gone.append(name.replace("_", "-"))
    for name in gone:
        events.append(Event(E.HAZARD_CLEARED, where, {"hazard": name}))
    if eng.weather == "fog":
        events.append(Event(E.WEATHER_END, None, {"weather": "fog"}))
        eng.weather, eng.weather_turns = None, 0


@handler("haze")
def _haze(eng, user, target, move, events):
    for side in SIDES:
        for bp in passives.on_field(eng, side):
            bp.stages = {k: 0 for k in bp.stages}
    events.append(Event(E.STAGES_RESET, None, {}))


# ── Phase 2 status-move handlers (coverage batch) ────────────────────

@handler("splash")
def _always_fails(eng, user, target, move, events):
    events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))


def _endure(eng, user, target, move, events):
    side = eng.side_of(user)
    ok = user.vol.protect_count == 0 or \
        eng.rng.random() < 0.5 ** user.vol.protect_count
    if ok:
        user.vol.endured = True
        user.vol.protect_count += 1
        events.append(eng.event(E.PROTECTED, user, {"pokemon": user.name,
                                                    "setup": True, "endure": True}, side=side))
    else:
        user.vol.protect_count = 0
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))


HANDLERS["endure"] = _endure


def _side_condition(attr, turns):
    def fn(eng, user, target, move, events):
        side = eng.side_of(user)
        ss = eng.sides[side]
        if getattr(ss, attr) > 0:
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
            return
        setattr(ss, attr, turns)
        events.append(Event(E.SCREEN_START, side,
                            {"screen": attr.replace("_", "-")}))
    return fn


HANDLERS["safeguard"] = _side_condition("safeguard", 5)
HANDLERS["mist"] = _side_condition("mist", 5)
HANDLERS["lucky-chant"] = _side_condition("lucky_chant", 5)
HANDLERS["tailwind"] = _side_condition("tailwind", 4)


def _lock_on(eng, user, target, move, events):
    user.vol.lock_on = True
    events.append(eng.event(E.STAT_CHANGE, user,
                            {"pokemon": user.name, "stat": "accuracy",
                             "change": 0, "stage": 0, "lock_on": True}))


HANDLERS["lock-on"] = _lock_on
HANDLERS["mind-reader"] = _lock_on


@handler("psych-up")
def _psych_up(eng, user, target, move, events):
    user.stages = dict(target.stages)
    events.append(eng.event(E.STAGES_RESET, user, {"copied": True}))


@handler("taunt")
def _taunt(eng, user, target, move, events):
    if target.vol.taunt_turns > 0:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    target.vol.taunt_turns = 3
    events.append(eng.event(E.TRAPPED, target,
                            {"pokemon": target.name, "move": move.name, "taunt": True}))


def _mean_look(eng, user, target, move, events):
    if target.vol.no_escape:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    target.vol.no_escape = True
    events.append(eng.event(E.TRAPPED, target,
                            {"pokemon": target.name, "move": move.name}))


for _m in ("mean-look", "block", "spider-web"):
    HANDLERS[_m] = _mean_look


@handler("gastro-acid")
def _gastro_acid(eng, user, target, move, events):
    if target.vol.ability_suppressed:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    target.vol.ability_suppressed = True
    events.append(eng.event(E.ABILITY, target,
                            {"ability": "suppressed", "pokemon": target.name}))


@handler("ingrain")
def _ingrain(eng, user, target, move, events):
    if user.vol.ingrained:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    user.vol.ingrained = True
    events.append(eng.event(E.LEECH_SEED, user,
                            {"pokemon": user.name, "ingrain": True}))


@handler("telekinesis")
def _telekinesis(eng, user, target, move, events):
    if target.vol.telekinesis_turns > 0:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    target.vol.telekinesis_turns = 3
    events.append(eng.event(E.STAT_CHANGE, target,
                            {"pokemon": target.name, "stat": "evasion",
                             "change": 0, "stage": 0, "telekinesis": True}))


@handler("refresh")
def _refresh(eng, user, target, move, events):
    if user.status in ("burn", "paralysis", "poison", "toxic"):
        cured = user.status
        user.status = None
        user.vol.toxic_counter = 0
        events.append(eng.event(E.STATUS_CURED, user,
                                {"pokemon": user.name, "status": cured}))
    else:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))


def _heal_bell(eng, user, target, move, events):
    side = eng.side_of(user)
    any_cured = False
    for bp in eng.parties[side]:
        if bp.status and not bp.fainted:
            cured = bp.status
            bp.status = None
            bp.vol.toxic_counter = 0
            events.append(eng.event(E.STATUS_CURED, bp,
                                    {"pokemon": bp.name, "status": cured}, side=side))
            any_cured = True
    if not any_cured:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))


HANDLERS["heal-bell"] = _heal_bell
HANDLERS["aromatherapy"] = _heal_bell


@handler("curse")
def _curse(eng, user, target, move, events):
    side = eng.side_of(user)
    if "ghost" in user.types:
        if target.vol.cursed:
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
            return
        cost = max(1, user.max_hp // 2)
        user.take_damage(cost)
        events.append(eng.event(E.DAMAGE, user, {"pokemon": user.name, "amount": cost,
                                                 "remaining_hp": user.current_hp,
                                                 "max_hp": user.max_hp,
                                                 "crit": False, "effectiveness": 1.0}, side=side))
        eng.announce_faint(user, events)
        target.vol.cursed = True
        events.append(eng.event(E.LEECH_SEED, target,
                                {"pokemon": target.name, "curse": True}))
    else:
        for stat, delta in (("attack", 1), ("defense", 1), ("speed", -1)):
            applied = user.modify_stage(stat, delta)
            if applied:
                events.append(eng.event(E.STAT_CHANGE, user,
                                        {"pokemon": user.name, "stat": stat,
                                         "change": applied,
                                         "stage": user.stages[stat]}, side=side))


@handler("pain-split")
def _pain_split(eng, user, target, move, events):
    avg = (user.current_hp + target.current_hp) // 2
    for bp in (user, target):
        s = eng.side_of(bp)
        if avg < bp.current_hp:
            bp.take_damage(bp.current_hp - avg)
            events.append(eng.event(E.DAMAGE, bp, {"pokemon": bp.name,
                                                  "amount": bp.current_hp - avg,
                                                  "remaining_hp": bp.current_hp,
                                                  "max_hp": bp.max_hp,
                                                  "crit": False, "effectiveness": 1.0}, side=s))
        elif avg > bp.current_hp:
            healed = bp.heal(avg - bp.current_hp)
            events.append(eng.event(E.HEAL, bp, {"pokemon": bp.name, "amount": healed,
                                                "remaining_hp": bp.current_hp}, side=s))


@handler("teleport")
def _teleport(eng, user, target, move, events):
    side = eng.side_of(user)
    if eng.wild:
        events.append(Event(E.RUN_SUCCESS, side, {}))
        eng._end_battle("escaped", events)
    else:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))


def _counter(category, mult):
    def fn(eng, user, target, move, events):
        """Pays back the last hit of this turn, to whoever dealt it."""
        hit = user.vol.last_hit
        if not hit or category not in (None, hit[0]) or hit[1] <= 0:
            _failed(eng, user, move, events)
            return
        target = _still_there(eng, user, user.vol.last_foe) or target
        if matchup(eng.data, user, target, move) == 0:
            events.append(eng.event(E.MOVE_IMMUNE, target,
                                    {"pokemon": target.name}))
            return
        strike(eng, target, int(hit[1] * mult), events)
    return fn


HANDLERS["counter"] = _counter("physical", 2)
HANDLERS["mirror-coat"] = _counter("special", 2)
HANDLERS["metal-burst"] = _counter(None, 1.5)


# ── Phase 2 status-move handlers (second coverage batch) ─────────────

@handler("aqua-ring")
def _aqua_ring(eng, user, target, move, events):
    if user.vol.aqua_ring:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    user.vol.aqua_ring = True
    events.append(eng.event(E.LEECH_SEED, user,
                            {"pokemon": user.name, "aqua_ring": True}))


def _ability_override(which):
    """Worry Seed / Entrainment / Simple Beam set a volatile ability
    override (the underlying PokemonState is untouched)."""
    def fn(eng, user, target, move, events):
        new = which if which else passives.abil(user)
        now = passives.abil(target)
        if not new or now == new or now in passives.BOUND + ("truant",) \
                or not which and new in passives.UNCOPIED:
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
            return
        target.vol.ability_override = new
        events.append(eng.event(E.ABILITY, target,
                                {"ability": new, "pokemon": target.name,
                                 "overridden": True}))
    return fn


HANDLERS["worry-seed"] = _ability_override("insomnia")
HANDLERS["simple-beam"] = _ability_override("simple")
HANDLERS["entrainment"] = _ability_override(None)


@handler("encore")
def _encore(eng, user, target, move, events):
    last = target.vol.last_move
    slot = target.state.move_slot(last) if last else None
    if not last or target.vol.encore_move or slot is None or slot.pp <= 0:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    target.vol.encore_move = last
    target.vol.encore_turns = 3
    events.append(eng.event(E.TRAPPED, target,
                            {"pokemon": target.name, "move": move.name,
                             "encore": last}))


@handler("torment")
def _torment(eng, user, target, move, events):
    if target.vol.tormented:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    target.vol.tormented = True
    events.append(eng.event(E.TRAPPED, target,
                            {"pokemon": target.name, "move": move.name,
                             "torment": True}))


@handler("imprison")
def _imprison(eng, user, target, move, events):
    if user.vol.imprison:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    user.vol.imprison = True
    events.append(eng.event(E.TRAPPED, user,
                            {"pokemon": user.name, "move": move.name,
                             "imprison": True}))


@handler("copycat")
def _copycat(eng, user, target, move, events):
    last = eng.used[-2][1] if len(eng.used) > 1 else eng.last_used
    if not last or last == "copycat" or not eng.data.has_move(last):
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    call(eng, user, target, eng.data.move(last), events)


@handler("bestow")
def _bestow(eng, user, target, move, events):
    if not user.state.held_item or target.state.held_item:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    item = user.state.held_item
    user.state.held_item = None
    target.state.held_item = item
    events.append(eng.event(E.ITEM_HELD, target,
                            {"item": item, "pokemon": target.name, "bestow": True}))


@handler("healing-wish")
def _healing_wish(eng, user, target, move, events):
    side = eng.side_of(user)
    if not eng.bench(side, eng.slot_of(user, side)):
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    eng.sides[side].healing_wish = True
    user.take_damage(user.current_hp)
    eng.announce_faint(user, events)


@handler("heal-block")
def _heal_block(eng, user, target, move, events):
    if target.vol.heal_block_turns > 0:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    target.vol.heal_block_turns = 5
    events.append(eng.event(E.TRAPPED, target,
                            {"pokemon": target.name, "move": move.name,
                             "heal_block": True}))


@handler("embargo")
def _embargo(eng, user, target, move, events):
    if target.vol.embargo_turns > 0:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    target.vol.embargo_turns = 5
    events.append(eng.event(E.TRAPPED, target,
                            {"pokemon": target.name, "move": move.name,
                             "embargo": True}))


def _sport(kind):
    def fn(eng, user, target, move, events):
        if eng.sport[kind] > 0:
            events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
            return
        eng.sport[kind] = 5  # simplification: 5 turns (Gen 5 ties it to
        # the user staying in; documented in ARCHITECTURE.md)
        events.append(Event(E.SCREEN_START, None, {"screen": f"{kind}-sport"}))
    return fn


HANDLERS["mud-sport"] = _sport("mud")
HANDLERS["water-sport"] = _sport("water")


@handler("baton-pass")
def _baton_pass(eng, user, target, move, events):
    """Stages and the volatiles that pass on go to whoever comes in."""
    v = user.vol
    carry = {k: getattr(v, k) for k in (
        "crit_bonus", "leech_seeded", "confusion_turns", "ingrained",
        "aqua_ring", "no_escape", "substitute_hp", "cursed", "perish_count",
        "magnet_rise_turns", "lock_on")}
    if not eng.pivot(user, (dict(user.stages), carry)):
        _failed(eng, user, move, events)


@handler("belly-drum")
def _belly_drum(eng, user, target, move, events):
    side = eng.side_of(user)
    if user.stages["attack"] >= 6 or user.current_hp * 2 <= user.max_hp:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    cost = user.max_hp // 2
    user.take_damage(cost)
    events.append(eng.event(E.DAMAGE, user, {"pokemon": user.name, "amount": cost,
                                             "remaining_hp": user.current_hp,
                                             "max_hp": user.max_hp,
                                             "crit": False, "effectiveness": 1.0}, side=side))
    user.modify_stage("attack", 12)
    events.append(eng.event(E.STAT_CHANGE, user, {"pokemon": user.name,
                                                  "stat": "attack", "change": 12,
                                                  "stage": user.stages["attack"]}, side=side))


@handler("spite")
def _spite(eng, user, target, move, events):
    side = eng.side_of(user)
    last = target.vol.last_move
    slot = target.state.move_slot(last) if last else None
    if slot is None or slot.pp <= 0:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    slot.pp = max(0, slot.pp - 4)
    events.append(eng.event(E.TRAPPED, target,
                            {"pokemon": target.name, "move": move.name,
                             "spite": last}))


@handler("role-play")
def _role_play(eng, user, target, move, events):
    new = passives.abil(target)
    if not new or passives.abil(user) == new or new in passives.UNCOPIED \
            or passives.abil(user) in passives.BOUND:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    user.vol.ability_override = new
    events.append(eng.event(E.ABILITY, user,
                            {"ability": new, "pokemon": user.name,
                             "overridden": True}))


# ── Phase B move handlers ──────────────────────────────────────────────

@handler("destiny-bond")
def _destiny_bond(eng, user, target, move, events):
    user.vol.destiny_bond = True
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "destiny-bond", "pokemon": user.name}))


@handler("grudge")
def _grudge(eng, user, target, move, events):
    user.vol.grudge = True
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "grudge", "pokemon": user.name}))


@handler("snatch")
def _snatch(eng, user, target, move, events):
    user.vol.snatch_active = True
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "snatch", "pokemon": user.name}))


@handler("magnet-rise")
def _magnet_rise(eng, user, target, move, events):
    side = eng.side_of(user)
    if user.vol.magnet_rise_turns > 0 or passives.abil(user) == "levitate":
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    user.vol.magnet_rise_turns = 5
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "magnet-rise", "pokemon": user.name}, side=side))


@handler("guard-swap")
def _guard_swap(eng, user, target, move, events):
    for stat in ("defense", "special_defense"):
        user.stages[stat], target.stages[stat] = target.stages[stat], user.stages[stat]
    events.append(eng.event(E.STAGES_RESET, user,
                            {"pokemon": user.name, "swap": "guard"}))


@handler("power-swap")
def _power_swap(eng, user, target, move, events):
    for stat in ("attack", "special_attack"):
        user.stages[stat], target.stages[stat] = target.stages[stat], user.stages[stat]
    events.append(eng.event(E.STAGES_RESET, user,
                            {"pokemon": user.name, "swap": "power"}))


@handler("yawn")
def _yawn(eng, user, target, move, events):
    side = eng.side_of(user)
    if target.status == "sleep" or target.vol.yawn_turns > 0 \
            or passives.status_blocked(target, "sleep"):
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    target.vol.yawn_turns = 2
    events.append(eng.event(E.ABILITY, target,
                            {"ability": "yawn", "pokemon": target.name}))


@handler("perish-song")
def _perish_song(eng, user, target, move, events):
    side = eng.side_of(user)
    heard = [bp for bp in passives.on_field(eng, side)
             + passives.on_field(eng, other(side)) if bp.vol.perish_count <= 0
             and (bp is user or not passives.soundproof_immune(bp))]
    if not heard:
        _failed(eng, user, move, events)
        return
    for bp in heard:
        bp.vol.perish_count = 3
        events.append(eng.event(E.ABILITY, bp,
                                {"ability": "perish-song", "pokemon": bp.name,
                                 "count": 3}))


@handler("transform")
def _transform(eng, user, target, move, events):
    side = eng.side_of(user)
    if user.vol.transformed or target.vol.transformed \
            or target.disguise is not None:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    user.transform_into(target)
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "transform", "pokemon": user.name,
                             "target": target.name, **passives.looks(user)},
                            side=side))


@handler("metronome")
def _metronome(eng, user, target, move, events):
    import os
    side = eng.side_of(user)
    moves_dir = os.path.join(eng.data.data_dir, "moves")
    exclude = {"metronome", "struggle", "after-you", "assist", "belch",
               "bestow", "chatter", "copycat", "counter", "covet",
               "destiny-bond", "detect", "endure", "feint",
               "focus-punch", "follow-me", "helping-hand", "me-first",
               "mimic", "mirror-coat", "mirror-move", "protect",
               "rage-powder", "sketch", "sleep-talk", "snatch",
               "snore", "spite", "transform"}
    try:
        available = [f[:-5] for f in os.listdir(moves_dir)
                     if f.endswith(".json") and f[:-5] not in exclude]
    except Exception:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    if not available:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    chosen_id = eng.rng.choice(sorted(available))
    try:
        chosen = eng.data.move(chosen_id)
    except Exception:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "metronome", "pokemon": user.name,
                             "chosen": chosen_id}, side=side))
    call(eng, user, target, chosen, events)


_ACUPRESSURE_STATS = ["attack", "defense", "special_attack", "special_defense",
                       "speed", "accuracy", "evasion"]


@handler("acupressure")
def _acupressure(eng, user, target, move, events):
    side = eng.side_of(user)
    available = [s for s in _ACUPRESSURE_STATS if user.stages.get(s, 0) < 6]
    if not available:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    chosen = eng.rng.choice(available)
    applied = user.modify_stage(chosen, 2)
    if applied:
        events.append(eng.event(E.STAT_CHANGE, user,
                                {"pokemon": user.name, "stat": chosen,
                                 "change": applied,
                                 "stage": user.stages[chosen]}, side=side))


@handler("nightmare")
def _nightmare(eng, user, target, move, events):
    side = eng.side_of(user)
    if target.status != "sleep":
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    if target.vol.nightmare:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    target.vol.nightmare = True
    events.append(eng.event(E.ABILITY, target,
                            {"ability": "nightmare", "pokemon": target.name}))


@handler("wonder-room")
def _wonder_room(eng, user, target, move, events):
    if eng.wonder_room > 0:
        eng.wonder_room = 0
        events.append(Event(E.SCREEN_END, None, {"screen": "wonder-room"}))
    else:
        eng.wonder_room = 5
        events.append(Event(E.SCREEN_START, None, {"screen": "wonder-room"}))


# ── Batch: remaining Gen 5 moves ─────────────────────────────────────

# Foresight / Odor Sleuth — allow Normal/Fighting to hit Ghost
def _foresight(eng, user, target, move, events):
    if target.vol.foresight_active:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    target.vol.foresight_active = True
    events.append(eng.event(E.ABILITY, target,
                            {"ability": "foresight", "pokemon": target.name}))

HANDLERS["foresight"] = _foresight
HANDLERS["odor-sleuth"] = _foresight


@handler("miracle-eye")
def _miracle_eye(eng, user, target, move, events):
    if target.vol.miracle_eye_active:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}))
        return
    target.vol.miracle_eye_active = True
    events.append(eng.event(E.ABILITY, target,
                            {"ability": "miracle-eye", "pokemon": target.name}))


@handler("disable")
def _disable(eng, user, target, move, events):
    side = eng.side_of(user)
    last = target.vol.last_move
    slot = target.state.move_slot(last) if last else None
    if not last or target.vol.disable_turns > 0 or slot is None or slot.pp <= 0:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    target.vol.disabled_move = last
    target.vol.disable_turns = 4
    events.append(eng.event(E.TRAPPED, target,
                            {"pokemon": target.name, "move": move.name,
                             "disabled": last}))


@handler("wish")
def _wish(eng, user, target, move, events):
    side = eng.side_of(user)
    ss = eng.sides[side]
    if ss.wish_turns > 0:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    ss.wish_turns = 2
    ss.wish_hp = max(1, user.max_hp // 2)
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "wish", "pokemon": user.name}, side=side))


@handler("substitute")
def _substitute(eng, user, target, move, events):
    side = eng.side_of(user)
    if user.vol.substitute_hp > 0:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    cost = max(1, user.max_hp // 4)
    if user.current_hp <= cost:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    user.take_damage(cost)
    user.vol.substitute_hp = cost
    events.append(eng.event(E.DAMAGE, user,
                            {"pokemon": user.name, "amount": cost,
                             "remaining_hp": user.current_hp, "max_hp": user.max_hp,
                             "substitute_set": True, "crit": False, "effectiveness": 1.0}, side=side))
    events.append(eng.event(E.PROTECTED, user,
                            {"pokemon": user.name, "setup": True, "substitute": True}, side=side))


@handler("sleep-talk")
def _sleep_talk(eng, user, target, move, events):
    side = eng.side_of(user)
    if user.status != "sleep":
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    exclude = {"sleep-talk", "snore", "focus-punch", "uproar"}
    usable = [s for s in user.state.moves if s.move_id not in exclude and s.pp > 0]
    if not usable:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    chosen_slot = eng.rng.choice(usable)
    if not eng.data.has_move(chosen_slot.move_id):
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    chosen = eng.data.move(chosen_slot.move_id)
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "sleep-talk", "pokemon": user.name,
                             "chosen": chosen.id}, side=side))
    call(eng, user, target, chosen, events)


def _trick_swap(eng, user, target, move, events):
    side = eng.side_of(user)
    if passives.abil(target) == "sticky-hold":
        events.append(eng.event(E.ABILITY, target,
                                {"ability": "sticky-hold", "pokemon": target.name}))
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    user_item = user.state.held_item
    target_item = target.state.held_item
    if user_item == target_item:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    user.state.held_item = target_item
    target.state.held_item = user_item
    events.append(eng.event(E.ITEM_HELD, user,
                            {"item": target_item or "none",
                             "pokemon": user.name, "trick": True}, side=side))
    events.append(eng.event(E.ITEM_HELD, target,
                            {"item": user_item or "none",
                             "pokemon": target.name, "trick": True}))

HANDLERS["trick"] = _trick_swap
HANDLERS["switcheroo"] = _trick_swap


@handler("skill-swap")
def _skill_swap(eng, user, target, move, events):
    side = eng.side_of(user)
    user_abil = passives.abil(user)
    target_abil = passives.abil(target)
    if not user_abil or not target_abil or user_abil == target_abil \
            or {user_abil, target_abil} & {*passives.BOUND, "wonder-guard"}:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    user.vol.ability_override = target_abil
    target.vol.ability_override = user_abil
    events.append(eng.event(E.ABILITY, user,
                            {"ability": user_abil, "pokemon": user.name,
                             "swapped_to": target_abil}, side=side))
    events.append(eng.event(E.ABILITY, target,
                            {"ability": target_abil, "pokemon": target.name,
                             "swapped_to": user_abil}))


@handler("psycho-shift")
def _psycho_shift(eng, user, target, move, events):
    side = eng.side_of(user)
    if not user.status or target.status:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    status = user.status
    user.status = None
    user.vol.toxic_counter = 0
    transferred = "poison" if status == "toxic" else status
    ok = apply_status(eng, target, transferred, events)
    if not ok:
        user.status = status
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))


@handler("heart-swap")
def _heart_swap(eng, user, target, move, events):
    user.stages, target.stages = dict(target.stages), dict(user.stages)
    events.append(eng.event(E.STAGES_RESET, user,
                            {"pokemon": user.name, "swap": "heart"}))


def _stat_split(stat_list):
    def fn(eng, user, target, move, events):
        side = eng.side_of(user)
        for stat in stat_list:
            avg = (user.stats[stat] + target.stats[stat]) // 2
            user.vol.stats = {**user.stats, stat: avg}
            target.vol.stats = {**target.stats, stat: avg}
        events.append(eng.event(E.STAGES_RESET, user,
                                {"pokemon": user.name, "split": stat_list}, side=side))
    return fn

HANDLERS["guard-split"] = _stat_split(["defense", "special_defense"])
HANDLERS["power-split"] = _stat_split(["attack", "special_attack"])


@handler("power-trick")
def _power_trick(eng, user, target, move, events):
    side = eng.side_of(user)
    user.vol.stats = {**user.stats, "attack": user.stats["defense"],
                      "defense": user.stats["attack"]}
    user.vol.power_trick_swapped = not user.vol.power_trick_swapped
    events.append(eng.event(E.STAT_CHANGE, user,
                            {"pokemon": user.name, "power_trick": True,
                             "swapped": user.vol.power_trick_swapped}, side=side))


@handler("soak")
def _soak(eng, user, target, move, events):
    target.vol.type_override = ["water"]
    events.append(eng.event(E.ABILITY, target,
                            {"ability": "soak", "pokemon": target.name,
                             "type": "water"}))


@handler("reflect-type")
def _reflect_type(eng, user, target, move, events):
    side = eng.side_of(user)
    user.vol.type_override = list(target.types)
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "reflect-type", "pokemon": user.name,
                             "types": list(target.types)}, side=side))


@handler("conversion")
def _conversion(eng, user, target, move, events):
    side = eng.side_of(user)
    types_available = list({
        eng.data.move(s.move_id).type
        for s in user.state.moves
        if eng.data.has_move(s.move_id)
        and eng.data.move(s.move_id).type not in ("typeless", None)
    })
    if not types_available:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    chosen = eng.rng.choice(sorted(types_available))
    user.vol.type_override = [chosen]
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "conversion", "pokemon": user.name,
                             "type": chosen}, side=side))


_ALL_TYPES = ["normal", "fire", "water", "electric", "grass", "ice",
              "fighting", "poison", "ground", "flying", "psychic",
              "bug", "rock", "ghost", "dragon", "dark", "steel"]


@handler("conversion-2")
def _conversion2(eng, user, target, move, events):
    side = eng.side_of(user)
    last = target.vol.last_move
    if not last or not eng.data.has_move(last):
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    last_type = eng.data.move(last).type
    if last_type in ("typeless", None):
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    resistant = [t for t in _ALL_TYPES
                 if eng.data.effectiveness(last_type, [t]) < 1.0]
    if not resistant:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    chosen = eng.rng.choice(resistant)
    user.vol.type_override = [chosen]
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "conversion-2", "pokemon": user.name,
                             "type": chosen}, side=side))


@handler("camouflage")
def _camouflage(eng, user, target, move, events):
    side = eng.side_of(user)
    new_type = special.TERRAIN.get(eng.terrain, special.INDOORS)[2]
    user.vol.type_override = [new_type]
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "camouflage", "pokemon": user.name,
                             "type": new_type}, side=side))


@handler("nature-power")
def _nature_power(eng, user, target, move, events):
    side = eng.side_of(user)
    chosen_id = special.TERRAIN.get(eng.terrain, special.INDOORS)[0]
    if not eng.data.has_move(chosen_id):
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    chosen = eng.data.move(chosen_id)
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "nature-power", "pokemon": user.name,
                             "chosen": chosen_id}, side=side))
    call(eng, user, target, chosen, events)


@handler("lunar-dance")
def _lunar_dance(eng, user, target, move, events):
    side = eng.side_of(user)
    if not eng.bench(side, eng.slot_of(user, side)):
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    eng.sides[side].lunar_dance = True
    user.take_damage(user.current_hp)
    eng.announce_faint(user, events)


@handler("recycle")
def _recycle(eng, user, target, move, events):
    side = eng.side_of(user)
    item = user.vol.last_used_item
    if not item or user.state.held_item:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    user.state.held_item = item
    user.vol.last_used_item = None
    events.append(eng.event(E.ITEM_HELD, user,
                            {"item": item, "pokemon": user.name, "recycle": True}, side=side))


@handler("mirror-move")
def _mirror_move(eng, user, target, move, events):
    side = eng.side_of(user)
    last = user.vol.last_received_move
    if not last or not eng.data.has_move(last):
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    chosen = eng.data.move(last)
    call(eng, user, target, chosen, events)


@handler("trick-room")
def _trick_room(eng, user, target, move, events):
    side = eng.side_of(user)
    if eng.trick_room > 0:
        eng.trick_room = 0
        events.append(Event(E.SCREEN_END, None, {"screen": "trick-room"}))
    else:
        eng.trick_room = 5
        events.append(Event(E.SCREEN_START, None, {"screen": "trick-room"}))


@handler("gravity")
def _gravity(eng, user, target, move, events):
    side = eng.side_of(user)
    if eng.gravity_turns > 0:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    eng.gravity_turns = 5
    events.append(Event(E.SCREEN_START, None, {"screen": "gravity"}))
    # Cancel Magnet Rise and Telekinesis for all active Pokémon
    for s in SIDES:
        for bp in eng.actives(s):
            if bp.vol.magnet_rise_turns > 0:
                bp.vol.magnet_rise_turns = 0
            if bp.vol.telekinesis_turns > 0:
                bp.vol.telekinesis_turns = 0


@handler("magic-room")
def _magic_room(eng, user, target, move, events):
    if eng.magic_room > 0:
        eng.magic_room = 0
        events.append(Event(E.SCREEN_END, None, {"screen": "magic-room"}))
    else:
        eng.magic_room = 5
        events.append(Event(E.SCREEN_START, None, {"screen": "magic-room"}))


_ASSIST_EXCLUDE = {
    "assist", "chatter", "copycat", "counter", "covet", "destiny-bond",
    "detect", "endure", "feint", "focus-punch", "follow-me", "helping-hand",
    "me-first", "metronome", "mimic", "mirror-coat", "mirror-move",
    "protect", "rage-powder", "sketch", "sleep-talk", "snatch",
    "snore", "spite", "struggle", "transform",
}


@handler("assist")
def _assist(eng, user, target, move, events):
    side = eng.side_of(user)
    available = []
    for bp in eng.parties[side]:
        if bp is not user:
            for slot in bp.state.moves:
                if slot.move_id not in _ASSIST_EXCLUDE \
                        and eng.data.has_move(slot.move_id):
                    available.append(slot.move_id)
    if not available:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    chosen_id = eng.rng.choice(sorted(set(available)))
    chosen = eng.data.move(chosen_id)
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "assist", "pokemon": user.name,
                             "chosen": chosen_id}, side=side))
    call(eng, user, target, chosen, events)


@handler("sketch")
def _sketch(eng, user, target, move, events):
    side = eng.side_of(user)
    last = target.vol.last_move
    if not last or last == "sketch" or not eng.data.has_move(last):
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    slot = user.state.move_slot("sketch")
    if slot is None:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    new_mv = eng.data.move(last)
    slot.move_id = last
    slot.pp = new_mv.pp
    slot.pp_max = new_mv.pp
    events.append(eng.event(E.ABILITY, user,
                            {"ability": "sketch", "pokemon": user.name,
                             "move": last}, side=side))


@handler("mimic")
def _mimic(eng, user, target, move, events):
    """The foe's last move takes Mimic's place until the user leaves."""
    last, slot = target.vol.last_move, user.state.move_slot("mimic")
    if not last or slot is None or not eng.data.has_move(last) \
            or last in ("mimic", "sketch", "struggle", "chatter") \
            or user.state.move_slot(last) or user.vol.transformed:
        _failed(eng, user, move, events)
        return
    new = eng.data.move(last)
    user.vol.mimicked = (slot, slot.move_id, slot.pp, slot.pp_max)
    slot.move_id, slot.pp, slot.pp_max = last, min(5, new.pp), min(5, new.pp)
    events.append(eng.event(E.ABILITY, user, {
        "ability": "mimic", "pokemon": user.name, "move": last}))


@handler("magic-coat")
def _magic_coat(eng, user, target, move, events):
    side = eng.side_of(user)
    if user.vol.magic_coat_active:
        events.append(eng.event(E.MOVE_FAILED, user, {"move": move.name}, side=side))
        return
    user.vol.magic_coat_active = True
    events.append(eng.event(E.PROTECTED, user,
                            {"pokemon": user.name, "setup": True, "magic_coat": True}, side=side))


# ── moves that need the rest of the turn ─────────────────────────────
@handler("me-first")
def _me_first(eng, user, target, move, events):
    """The foe's own attack, before it gets to it and half as hard again."""
    plan = eng.planned(target)
    if plan is None or not plan.is_damaging or plan.id in (
            "chatter", "counter", "covet", "focus-punch", "mirror-coat",
            "metal-burst", "struggle", "thief"):
        _failed(eng, user, move, events)
        return
    call(eng, user, target, plan, events, 1.5)


@handler("after-you")
def _after_you(eng, user, target, move, events):
    if not eng.reorder(target, first=True):
        _failed(eng, user, move, events)
        return
    special.note(eng, target, "{} took the kind offer!", events)


@handler("quash")
def _quash(eng, user, target, move, events):
    if not eng.reorder(target, first=False):
        _failed(eng, user, move, events)
        return
    special.note(eng, target, "{}'s move was postponed!", events)


@handler("helping-hand")
def _helping_hand(eng, user, target, move, events):
    mate = passives.ally(user)
    if mate is None or mate.vol.helped or eng.planned(mate) is None:
        _failed(eng, user, move, events)
        return
    mate.vol.helped = True
    special.note(eng, user, "{} is ready to help " + mate.name + "!", events)


@handler("ally-switch")
def _ally_switch(eng, user, target, move, events):
    """The two trade places: what was aimed at one meets the other."""
    mate, side = passives.ally(user), eng.side_of(user)
    was = eng.slot_of(user, side)
    eng.swap_slots(side)
    events.append(eng.event(E.SWAPPED, user, {
        "pokemon": user.name, "other": mate.name, "from": was}))


def _draw_attacks(eng, user, target, move, events):
    if eng.format != "double":
        _failed(eng, user, move, events)
        return
    eng.sides[eng.side_of(user)].follow = user
    special.note(eng, user, "{} became the center of attention!", events)


HANDLERS["follow-me"] = _draw_attacks
HANDLERS["rage-powder"] = _draw_attacks


def _guard(attr, text):
    def fn(eng, user, target, move, events):
        """Like Protect, for the whole side, against some moves."""
        v = user.vol
        if v.protect_count and eng.rng.random() >= 0.5 ** v.protect_count:
            v.protect_count = 0
            _failed(eng, user, move, events)
            return
        v.protect_count += 1
        setattr(eng.sides[eng.side_of(user)], attr, True)
        special.note(eng, user, text + " protected {}'s side!", events)
    return fn


HANDLERS["wide-guard"] = _guard("wide_guard", "Wide Guard")
HANDLERS["quick-guard"] = _guard("quick_guard", "Quick Guard")


# ── moves that strike later ──────────────────────────────────────────
@handler("bide")
def _bide(eng, user, target, move, events):
    """Two turns of taking it, then twice the damage back."""
    v = user.vol
    if v.rampage_turns == special.LOCKS["bide"] - 1:
        v.bide_damage = 0
    if v.rampage_turns > 0:
        special.note(eng, user, "{} is storing energy!", events)
        return
    special.note(eng, user, "{} unleashed energy!", events)
    foes = passives.foes(eng, user)
    if v.bide_damage <= 0 or not foes:
        _failed(eng, user, move, events)
        return
    foe = _still_there(eng, user, v.last_foe) or foes[0]
    if foe.vol.protected:
        events.append(eng.event(E.PROTECTED, foe,
                                {"pokemon": foe.name, "setup": False}))
        return
    strike(eng, foe, 2 * v.bide_damage, events)
    v.landed, v.bide_damage = True, 0


def _foresee(text):
    def fn(eng, user, target, move, events):
        side = eng.side_of(target)
        eng.sides[side].future[eng.slot_of(target, side) or 0] = (3, user, move)
        special.note(eng, user, text, events)
    return fn


HANDLERS["future-sight"] = _foresee("{} foresaw an attack!")
HANDLERS["doom-desire"] = _foresee("{} chose Doom Desire as its destiny!")
