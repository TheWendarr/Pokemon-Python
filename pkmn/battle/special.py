"""Moves that need more than their data says.

moves.py runs every move from its MoveEffect; what a move does on top of
that is here, by the moment it matters:

    typed    another type or power (Hidden Power, Natural Gift)
    power    power worked out from the battle (Eruption, Payback, Rollout)
    fixed    damage that isn't worked out at all (Endeavor, Psywave)
    fails    when it does nothing (Fake Out, Sucker Punch, Dream Eater)
    begin    once per use, before the first hit (Magnitude, Fling)
    after    once a hit has landed (Knock Off, U-turn, Pluck)
    boosted  once a status move has worked (Stockpile, Charge, Roost)

`power`, `fixed` and `hopeless` need no engine state that a trainer
couldn't know, so the AI uses them as well.
"""
from __future__ import annotations

from dataclasses import replace

from . import passives
from .events import E
from .state import P1, other

# ── tables ───────────────────────────────────────────────────────────
HIDDEN_TYPES = ("fighting", "flying", "poison", "ground", "rock", "bug",
                "ghost", "steel", "fire", "water", "grass", "electric",
                "psychic", "ice", "dragon", "dark")
HIDDEN_IVS = ("hp", "attack", "defense", "speed", "special_attack",
              "special_defense")

# Natural Gift: power, then the berries for each type
_GIFTS = {
    60: "fire cheri occa|water chesto passho|electric pecha wacan|"
        "grass rawst rindo|ice aspear yache|fighting leppa chople|"
        "poison oran kebia|ground persim shuca|flying lum coba|"
        "psychic sitrus payapa|bug figy tanga|rock wiki charti|"
        "ghost mago kasib|dragon aguav haban|dark iapapa colbur|"
        "steel razz babiri|normal chilan",
    70: "fire bluk|water nanab|electric wepear|grass pinap|ice pomeg|"
        "fighting kelpsy|poison qualot|ground hondew|flying grepa|"
        "psychic tamato|bug cornn|rock magost|ghost rabuta|dragon nomel|"
        "dark spelon|steel pamtre",
    80: "fire watmel|water durin|electric belue|grass liechi|ice ganlon|"
        "fighting salac|poison petaya|ground apicot|flying lansat|"
        "psychic starf|bug enigma|rock micle|ghost custap|dragon jaboca|"
        "dark rowap"}
NATURAL_GIFT = {f"{berry}-berry": (row.split()[0], power)
                for power, rows in _GIFTS.items() for row in rows.split("|")
                for berry in row.split()[1:]}

# (magnitude, power, chance in 20)
MAGNITUDES = ((4, 10, 1), (5, 30, 2), (6, 50, 4), (7, 70, 6), (8, 90, 4),
              (9, 110, 2), (10, 150, 1))
PRESENTS = ((40, 8), (80, 6), (120, 2), (0, 4))        # power (0 heals), of 20
TRUMP_POWER = {0: 200, 1: 80, 2: 60, 3: 50}            # by the PP left
LOCKS = {"rollout": 5, "ice-ball": 5, "uproar": 3, "bide": 3}   # turns
CHAINED = {"rollout": 16, "ice-ball": 16, "fury-cutter": 8}  # most x power
BLASTS = {"explosion", "self-destruct"}
CRASH = {"jump-kick", "high-jump-kick"}
ALWAYS_CRIT = {"storm-throw", "frost-breath"}
ON_DEFENSE = {"psyshock", "psystrike", "secret-sword"}
IGNORES_STAGES = {"chip-away", "sacred-sword"}
LIFTS_GUARD = {"feint", "shadow-force"}
FUSION = {"fusion-bolt": "fusion-flare", "fusion-flare": "fusion-bolt"}
DELAYED = {"future-sight", "doom-desire"}
PIVOTS = {"u-turn", "volt-switch"}
BY_WEATHER = {"moonlight", "morning-sun", "synthesis"}

# What the ground does, by the battle's backdrop:
# (Nature Power's move, Secret Power's effect, Camouflage's type)
TERRAIN = {
    "field": ("seed-bomb", "poison", "grass"),
    "forest": ("seed-bomb", "poison", "grass"),
    "cave": ("rock-slide", "flinch", "rock"),
    "water": ("hydro-pump", ("attack", -1), "water"),
    "sand": ("earthquake", ("accuracy", -1), "ground"),
    "beach": ("earthquake", ("accuracy", -1), "ground"),
    "mountain": ("rock-slide", "flinch", "rock"),
    "snow": ("blizzard", "freeze", "ice")}
INDOORS = ("tri-attack", "paralysis", "normal")

# Two pledges at once: the type of the hit and what it leaves behind
PLEDGES = {frozenset(("fire-pledge", "water-pledge")): ("water", "rainbow"),
           frozenset(("fire-pledge", "grass-pledge")): ("fire", "sea_of_fire"),
           frozenset(("water-pledge", "grass-pledge")): ("grass", "swamp")}


# ── small helpers ────────────────────────────────────────────────────
def note(eng, bp, text: str, events) -> None:
    """Say something about a battler; `{}` is its name."""
    events.append(eng.event(E.NOTE, bp, {"pokemon": bp.name, "text": text}))


def stage(eng, bp, stat: str, change: int, events) -> None:
    applied = bp.modify_stage(stat, change)
    if applied:
        events.append(eng.event(E.STAT_CHANGE, bp, {
            "pokemon": bp.name, "stat": stat, "change": applied,
            "stage": bp.stages[stat]}))


def heal(eng, bp, amount: int, events) -> int:
    healed = bp.heal(max(1, int(amount)))
    if healed:
        events.append(eng.event(E.HEAL, bp, {
            "pokemon": bp.name, "amount": healed,
            "remaining_hp": bp.current_hp}))
    return healed


def cure(eng, bp, events) -> None:
    status, bp.status, bp.vol.toxic_counter = bp.status, None, 0
    events.append(eng.event(E.STATUS_CURED, bp, {
        "pokemon": bp.name, "status": status}))


def faint(eng, bp, events) -> None:
    bp.take_damage(bp.current_hp)
    eng.announce_faint(bp, events)


def _gemless(bp) -> str:
    """What it holds once a type gem has gone up in smoke."""
    item = passives.held(bp)
    return "" if item in passives.TYPE_GEMS else item


# ── type and power ───────────────────────────────────────────────────
def hidden_power(ivs: dict) -> tuple[str, int]:
    """(type, power) by the lowest two bits of each IV."""
    low = sum((ivs.get(s, 0) & 1) << i for i, s in enumerate(HIDDEN_IVS))
    high = sum((ivs.get(s, 0) >> 1 & 1) << i for i, s in enumerate(HIDDEN_IVS))
    return HIDDEN_TYPES[low * 15 // 63], high * 40 // 63 + 30


def typed(user, move):
    """The move as this user has it."""
    if move.id == "hidden-power":
        kind, power = hidden_power(user.state.ivs)
        return replace(move, type=kind, power=power)
    if move.id == "natural-gift":
        kind, power = NATURAL_GIFT.get(passives.held(user), (move.type, 0))
        return replace(move, type=kind, power=power)
    return move


def _doubled(user, foe, move) -> bool:
    """Is this the moment the move hits twice as hard?"""
    i, v, f, eng = move.id, user.vol, foe.vol, user.eng
    if i == "facade":
        return user.status in ("burn", "paralysis", "poison", "toxic")
    if i == "acrobatics":
        return not _gemless(user)
    if i == "brine":
        return foe.current_hp * 2 <= foe.max_hp
    if i == "venoshock":
        return foe.status in ("poison", "toxic")
    if i == "hex":
        return bool(foe.status)
    if i == "smelling-salts":
        return foe.status == "paralysis" and f.substitute_hp <= 0
    if i == "wake-up-slap":
        return foe.status == "sleep" and f.substitute_hp <= 0
    if i in ("stomp", "steamroller"):
        return f.minimized
    if i == "pursuit":
        return v.chasing
    if eng is None or not eng.acting:           # the rest is up to this turn
        return False
    if i == "payback":
        return f.has_moved
    if i in ("revenge", "avalanche"):
        return any(bp is foe for bp in v.hit_by)
    if i == "assurance":
        return f.hurt
    if i == "retaliate":
        return eng.sides[eng.side_of(user)].fell_turn == eng.turn - 1
    if i == "round":
        return any(m == "round" for bp, m in eng.used if bp is not user)
    if i in FUSION:
        return any(m == FUSION[i] for bp, m in eng.used if bp is not user)
    return False


def power(user, foe, move) -> int:
    """The power of a move, for those whose data doesn't say."""
    i, v = move.id, getattr(user, "vol", None)
    base = move.power or 0
    if v is None:                       # not in a battle
        return base
    if i in ("eruption", "water-spout"):
        return max(1, base * user.current_hp // user.max_hp)
    if i == "stored-power":
        return 20 + 20 * sum(max(0, n) for n in user.stages.values())
    if i in CHAINED:
        out = base * min(2 ** v.chain, CHAINED[i])
        return out * 2 if v.curled and i != "fury-cutter" else out
    if i == "echoed-voice":
        return min(200, base * (1 + v.echo))
    if i == "triple-kick":
        return base * (1 + v.hit)
    if i == "beat-up":
        gang = beaters(user)
        who = gang[min(v.hit, len(gang) - 1)]
        return who.species.base_stats["attack"] // 10 + 5
    if i == "magnitude":
        return 71 if v.roll is None else v.roll
    if i == "present":
        return 52 if v.roll is None else v.roll
    if i == "trump-card":
        slot = user.state.move_slot(i)
        spent = user.eng is not None and user.eng.acting
        left = max(0, slot.pp - (not spent)) if slot else 4
        return TRUMP_POWER.get(left, 40)
    if i == "spit-up":
        return 100 * v.stockpile
    if i == "fling":
        item = user.data.item(v.thrown or passives.held(user))
        return item.fling_power if item else 0
    return base * 2 if base and _doubled(user, foe, move) else base


def beaters(user) -> list:
    """Beat Up: the user and everyone at its side fit to join in."""
    eng = user.eng
    party = eng.parties[eng.side_of(user)] if eng else [user]
    return [bp for bp in party if bp is user
            or not bp.fainted and not bp.status and not bp.state.egg]


def fixed(user, foe, move, rng=None):
    """Damage that no formula decides, or None. Without `rng`, what to
    expect of it."""
    i = move.id
    if i == "psywave":
        part = rng.randint(50, 150) if rng else 100
        return max(1, user.level * part // 100)
    if i == "endeavor":
        return max(0, foe.current_hp - user.current_hp)
    if i == "final-gambit":
        return user.current_hp
    if i == "super-fang":
        return max(1, foe.current_hp // 2)
    return None


# ── when it fails ────────────────────────────────────────────────────
def hopeless(user, foe, move) -> bool:
    """Would the move do nothing, as anyone can see beforehand?"""
    i, v, eng = move.id, user.vol, user.eng
    if i == "dream-eater":
        return foe.status != "sleep" or foe.vol.substitute_hp > 0
    if i == "snore":
        return user.status != "sleep"
    if i == "fake-out":
        return v.turns > (1 if eng is not None and eng.acting else 0)
    if i == "last-resort":
        others = {s.move_id for s in user.moves} - {i}
        return not others or not others <= v.used
    if i == "spit-up" or i == "swallow":
        return v.stockpile == 0
    if i == "stockpile":
        return v.stockpile >= 3
    if i == "natural-gift":
        return passives.held(user) not in NATURAL_GIFT
    if i == "fling":
        return power(user, foe, move) <= 0 or bound(user)
    if i == "endeavor":
        return foe.current_hp <= user.current_hp
    if i == "synchronoise":
        return not set(user.types) & set(foe.types)
    if i == "captivate":
        return not passives.opposite(user, foe) \
            or passives.abil(foe) == "oblivious"
    if i == "sky-drop":
        return "flying" in foe.types
    if i == "ally-switch":          # nobody trades with another trainer's
        return passives.ally(user) is None \
            or bool(eng.owners.get(eng.side_of(user)))
    if i in BLASTS:
        return eng is not None and passives.damp(eng)
    if i in DELAYED and eng is not None:
        side = eng.side_of(foe)
        return eng.slot_of(foe, side) in eng.sides[side].future
    return False


def fails(eng, user, target, move, events) -> bool:
    if hopeless(user, target, move):
        return True
    if move.id == "sucker-punch":
        plan = eng.planned(target)
        return plan is None or not plan.is_damaging
    if move.id == "focus-punch" and user.vol.last_hit:
        note(eng, user, "{} lost its focus!", events)
        return True
    return False


# ── once per use ─────────────────────────────────────────────────────
def begin(eng, user, target, move, events) -> None:
    i, v = move.id, user.vol
    if i == "magnitude":
        roll = eng.rng.randint(1, 20)
        for size, strength, chance in MAGNITUDES:
            roll -= chance
            if roll <= 0:
                break
        v.roll = strength
        note(eng, user, f"Magnitude {size}!", events)
    elif i == "present":
        roll = eng.rng.randint(1, 20)
        for strength, chance in PRESENTS:
            roll -= chance
            if roll <= 0:
                break
        v.roll = strength
    elif i in ("fling", "natural-gift"):
        v.thrown = user.state.held_item
        user.state.held_item = None
        passives.on_item_consumed(user, v.thrown)
        if i == "fling":
            name = user.data.item(v.thrown).name
            note(eng, user, "{} flung its " + name + "!", events)
    elif i == "echoed-voice":
        side = eng.sides[eng.side_of(user)]
        if side.echo_turn < eng.turn - 1:
            side.echo = 0
        elif side.echo_turn == eng.turn - 1:
            side.echo += 1
        side.echo_turn, v.echo = eng.turn, side.echo
    elif i == "uproar" and v.rampage_turns == LOCKS[i] - 1:
        note(eng, user, "{} caused an uproar!", events)
        for side in eng.sides:
            for bp in passives.on_field(eng, side):
                if bp.status == "sleep" and passives.abil(bp) != "soundproof":
                    bp.status = None
                    events.append(eng.event(E.WOKE_UP, bp,
                                            {"pokemon": bp.name}))


def pledge(eng, user, move, events):
    """Pledges by two partners in one turn become a single, stronger one.
    The move to use, or None while the first waits for the second."""
    mate, side = passives.ally(user), eng.sides[eng.side_of(user)]
    if side.pledge and frozenset((side.pledge, move.id)) in PLEDGES:
        kind, left = PLEDGES[frozenset((side.pledge, move.id))]
        side.pledge, user.vol.leaves = "", left
        note(eng, user, "The two moves have become one!", events)
        return replace(move, type=kind, power=150)
    plan = eng.planned(mate) if mate else None
    if plan is not None and frozenset((plan.id, move.id)) in PLEDGES:
        side.pledge = move.id
        note(eng, user, "{} is waiting for its partner's move...", events)
        return None
    return move


# ── once it has landed ───────────────────────────────────────────────
def bound(bp) -> bool:
    """Does what it holds belong to it (Arceus's Plate, say)?"""
    item = bp.state.held_item or ""
    return (passives.abil(bp) == "multitype" and item.endswith("-plate")
            or bp.species.id.startswith("giratina") and item == "griseous-orb"
            or bp.species.id.startswith("genesect") and item.endswith("-drive"))


def take_item(eng, bp, events, taker=None) -> str:
    """A foe's move takes the held item away; "" if it can't. What the
    player's side loses this way comes back after the battle."""
    item = bp.state.held_item
    if not item or bound(bp):
        return ""
    if passives.abil(bp) == "sticky-hold" and not bp.fainted:
        events.append(eng.event(E.ABILITY, bp, {
            "ability": "sticky-hold", "pokemon": bp.name}))
        return ""
    bp.state.held_item = None
    passives.on_item_consumed(bp)
    if eng.side_of(bp) == P1:
        eng.taken.append((bp, item))
    elif taker is not None:                 # taking back what was taken
        for lost in eng.taken:
            if lost[1] == item:
                eng.taken.remove(lost)
                break
    return item


def _knock_off(eng, user, target, move, events):
    item = take_item(eng, target, events)
    if item:
        note(eng, target, "{} lost its " + _name(eng, item) + "!", events)


def _thief(eng, user, target, move, events):
    if user.state.held_item or user.vol.thrown:
        return
    item = take_item(eng, target, events, user)
    if item:
        user.state.held_item = item
        note(eng, user, "{} stole the " + _name(eng, item) + "!", events)


def _pluck(eng, user, target, move, events):
    if (target.state.held_item or "").endswith("-berry"):
        berry = take_item(eng, target, events)
        if berry:
            note(eng, user, "{} stole and ate the " + _name(eng, berry) + "!",
                 events)
            eat(eng, user, berry, events)


def _incinerate(eng, user, target, move, events):
    if (target.state.held_item or "").endswith("-berry"):
        berry = take_item(eng, target, events)
        if berry:
            note(eng, target, "{}'s " + _name(eng, berry) + " was burned up!",
                 events)


def _name(eng, item: str) -> str:
    found = eng.data.item(item)
    return found.name if found else item.replace("-", " ").title()


def _status(status):
    def fn(eng, user, target, move, events):
        from .moves import apply_status
        apply_status(eng, target, status, events, from_attacker=user)
    return fn


def _flinch(eng, user, target, move, events):
    if not target.vol.has_moved and passives.abil(target) != "inner-focus":
        target.vol.flinched = True


FLUNG = {"flame-orb": _status("burn"), "toxic-orb": _status("toxic"),
         "poison-barb": _status("poison"), "light-ball": _status("paralysis"),
         "kings-rock": _flinch, "razor-fang": _flinch}


def _fling(eng, user, target, move, events):
    item = user.vol.thrown
    if item in FLUNG:
        FLUNG[item](eng, user, target, move, events)
    elif item in ("mental-herb", "white-herb"):
        own, target.state.held_item = target.state.held_item, item
        passives.check_white_herb(eng, target, events)
        passives.check_mental_herb(eng, target, events)
        target.state.held_item = own
    elif item.endswith("-berry"):
        eat(eng, target, item, events)


def _tri_attack(eng, user, target, move, events):
    if _lucky(eng, user, target, move.effect.ailment_chance or 20):
        _status(eng.rng.choice(("burn", "freeze", "paralysis")))(
            eng, user, target, move, events)


def _lucky(eng, user, target, chance: int) -> bool:
    return eng.rng.randint(1, 100) \
        <= chance * passives.secondary_mult(user, True, target)


def _secret_power(eng, user, target, move, events):
    if not _lucky(eng, user, target, move.effect.ailment_chance or 30):
        return
    does = TERRAIN.get(eng.terrain, INDOORS)[1]
    if isinstance(does, tuple):
        stage(eng, target, *does, events)
    elif does == "flinch":
        _flinch(eng, user, target, move, events)
    else:
        _status(does)(eng, user, target, move, events)


def _cured(status):
    def fn(eng, user, target, move, events):
        if target.status == status:
            cure(eng, target, events)
    return fn


def _clear_smog(eng, user, target, move, events):
    target.stages = {k: 0 for k in target.stages}
    events.append(eng.event(E.STAGES_RESET, target, {"pokemon": target.name}))


def _smack_down(eng, user, target, move, events):
    v = target.vol
    if passives.is_grounded(target, eng.gravity_turns) \
            and v.semi_invulnerable not in ("fly", "bounce"):
        return
    v.grounded, v.magnet_rise_turns, v.telekinesis_turns = True, 0, 0
    if v.semi_invulnerable in ("fly", "bounce"):
        v.semi_invulnerable = v.charging = None
    note(eng, target, "{} fell straight down!", events)


def _flame_burst(eng, user, target, move, events):
    mate = passives.ally(target)
    if mate is not None and not passives.magic_guard(mate):
        from .moves import deal_damage
        deal_damage(eng, mate, max(1, mate.max_hp // 16), events)


# what a landed hit does to a target still standing, not to a substitute
ON_TARGET = {
    "smelling-salts": _cured("paralysis"), "wake-up-slap": _cured("sleep"),
    "clear-smog": _clear_smog, "smack-down": _smack_down, "fling": _fling,
    "tri-attack": _tri_attack, "secret-power": _secret_power}
# the same, but also as the target goes down
ON_ITEM = {"knock-off": _knock_off, "thief": _thief, "covet": _thief,
           "pluck": _pluck, "bug-bite": _pluck, "incinerate": _incinerate}
SECONDARY = {"tri-attack", "secret-power"}      # Sheer Force trades these in


def after(eng, user, target, move, sub: bool, events) -> None:
    """A hit has landed; `sub` if a substitute took it."""
    i, side = move.id, eng.side_of(user)
    if not sub:
        if i in ON_ITEM:
            ON_ITEM[i](eng, user, target, move, events)
        if i in ON_TARGET and not target.fainted and not (
                i in SECONDARY and passives.abil(user) == "sheer-force"):
            ON_TARGET[i](eng, user, target, move, events)
        if i == "flame-burst":
            _flame_burst(eng, user, target, move, events)
        if target.vol.raging and not target.fainted:
            stage(eng, target, "attack", 1, events)
    if i == "spit-up":
        spend_stockpile(eng, user, events)
    elif i == "final-gambit" and not user.fainted:
        faint(eng, user, events)
    elif i == "pay-day" and side == P1:
        eng.coins += 5 * user.level
        note(eng, user, "Coins were scattered everywhere!", events)
    elif i == "rapid-spin" and not user.fainted:
        from .events import Event
        for hazard in eng.sides[side].clear_hazards():
            events.append(Event(E.HAZARD_CLEARED, side, {"hazard": hazard}))
        user.vol.leech_seeded = False
        if user.vol.trap_turns > 0:
            user.vol.trap_turns = 0
            events.append(eng.event(E.TRAP_END, user, {"pokemon": user.name}))
    elif i in PIVOTS and not user.fainted:
        eng.pivot(user)
    if user.vol.leaves:
        left, user.vol.leaves = user.vol.leaves, ""
        where = side if left == "rainbow" else other(side)
        eng.start_side(where, left, 4, events)


def spend_stockpile(eng, user, events) -> int:
    n, user.vol.stockpile = user.vol.stockpile, 0
    for stat in ("defense", "special_defense"):
        stage(eng, user, stat, -n, events)
    return n


# ── status moves ─────────────────────────────────────────────────────
def healing(eng, user, move) -> float:
    """The share of its HP a healing move gives back."""
    if move.id in BY_WEATHER:
        return 1 / 2 if not eng.weather or eng.weather == "fog" \
            else 2 / 3 if eng.weather == "sun" else 1 / 4
    if move.id == "swallow":
        return {1: 1 / 4, 2: 1 / 2}.get(user.vol.stockpile, 1.0)
    return move.effect.healing / 100


def boosted(eng, user, target, move, events) -> None:
    """A status move has worked: what else it leaves behind."""
    i, v = move.id, user.vol
    if i == "stockpile":
        v.stockpile += 1
        note(eng, user, "{} stockpiled " + str(v.stockpile) + "!", events)
    elif i == "swallow":
        spend_stockpile(eng, user, events)
    elif i == "charge":
        v.charged = 2
        note(eng, user, "{} began charging power!", events)
    elif i == "defense-curl":
        v.curled = True
    elif i == "minimize":
        v.minimized = True
    elif i == "autotomize":
        v.lighter += 100
        note(eng, user, "{} became nimble!", events)
    elif i == "roost":
        v.roosting = True
    elif i == "memento":
        faint(eng, user, events)


# ── berries ──────────────────────────────────────────────────────────
def eat(eng, bp, berry: str, events) -> None:
    """What a berry does to whoever gets to eat it, hungry or not."""
    if bp.fainted:
        return
    if berry == "oran-berry":
        heal(eng, bp, 10, events)
    elif berry in ("sitrus-berry", "enigma-berry"):
        heal(eng, bp, bp.max_hp // 4, events)
    elif berry in passives.FLAVOR_BERRIES:
        heal(eng, bp, bp.max_hp // 8, events)
    elif berry in passives.PINCH_BERRIES:
        passives.berry_boost(eng, bp, berry, events)
    elif berry == "micle-berry":
        bp.vol.micle_next = True
    elif berry == "leppa-berry":
        slot = min(bp.state.moves, key=lambda s: s.pp - s.pp_max, default=None)
        if slot is not None:
            slot.pp = min(slot.pp_max, slot.pp + 10)
    cures = "all" if berry == "lum-berry" else \
        passives.STATUS_BERRIES.get(berry)
    if bp.status and (cures == "all" or cures == bp.status
                      or cures == "poison" and bp.status == "toxic"):
        cure(eng, bp, events)
    if berry in ("lum-berry", "persim-berry") and bp.vol.confusion_turns > 0:
        bp.vol.confusion_turns = 0
        events.append(eng.event(E.CONFUSION_ENDED, bp, {"pokemon": bp.name}))


# ── moves that strike later ──────────────────────────────────────────
def strike_later(eng, events) -> None:
    """End of turn: Future Sight and Doom Desire arrive."""
    from .damage import accuracy_check, calc_damage
    from .moves import deal_damage
    for side, ss in eng.sides.items():
        for slot, (turns, user, move) in list(ss.future.items()):
            if turns > 1:
                ss.future[slot] = (turns - 1, user, move)
                continue
            del ss.future[slot]
            target = eng.actives(side)[slot]
            if target.fainted:
                continue
            note(eng, target, "{} took the " + move.name + " attack!", events)
            eff = eng.data.effectiveness(move.type, target.types)
            if eff == 0 or passives.immunity_or_absorb(
                    target, move, user) == "immune":
                events.append(eng.event(E.MOVE_IMMUNE, target,
                                        {"pokemon": target.name}))
                continue
            if not accuracy_check(move, user, target, rng=eng.rng,
                                  weather=eng.weather):
                events.append(eng.event(E.MOVE_MISSED, user,
                                        {"move": move.name}))
                continue
            crit = eng.rng.random() < eng.crit_chance_for(user, move, target)
            dmg, detail = calc_damage(
                eng.data, user, target, move, rng=eng.rng, crit=crit,
                weather=eng.weather, screened=eng.screened(side, move),
                wonder_room=eng.wonder_room > 0)
            deal_damage(eng, target, dmg, events, detail)
