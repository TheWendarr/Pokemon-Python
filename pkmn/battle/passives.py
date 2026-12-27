"""Passive effects: abilities and held items.

Pure hook functions consumed by damage.py, moves.py, and engine.py.
Adding an ability or item usually means touching only this file.
"""
from __future__ import annotations

import math
from dataclasses import replace

from ..core.stats import calc_all_stats
from .events import E, Event

CHOICE_ITEMS = ("choice-band", "choice-specs", "choice-scarf")
PINCH_ABILITIES = {"blaze": "fire", "torrent": "water",
                   "overgrow": "grass", "swarm": "bug"}
STATUS_BLOCK = {"limber": "paralysis", "immunity": "poison",
                "insomnia": "sleep", "vital-spirit": "sleep",
                "water-veil": "burn", "magma-armor": "freeze",
                "sweet-veil": "sleep"}
CONTACT_STATUS = {"static": "paralysis", "poison-point": "poison",
                  "flame-body": "burn"}
WEATHER_SETTERS = {"drizzle": "rain", "drought": "sun",
                   "sand-stream": "sandstorm", "snow-warning": "hail"}
WEATHER_SPEED = {"swift-swim": "rain", "chlorophyll": "sun",
                 "sand-rush": "sandstorm"}
SAND_IMMUNE_ABILITIES = ("sand-rush", "sand-veil", "sand-force", "overcoat",
                         "magic-guard")
HAIL_IMMUNE_ABILITIES = ("ice-body", "snow-cloak", "overcoat", "magic-guard")

# Sound moves: blocked by Soundproof
SOUND_MOVES = {
    "growl", "roar", "sing", "supersonic", "screech", "snore",
    "bug-buzz", "chatter", "echoed-voice", "round", "hyper-voice",
    "uproar", "perish-song", "grasswhistle", "heal-bell",
    "noble-roar", "relic-song", "boomburst", "sonic-boom",
}

# Powder moves: blocked by Overcoat and Grass types (Gen 6+; here just Overcoat)
POWDER_MOVES = {
    "stun-spore", "sleep-powder", "poison-powder", "cotton-spore",
    "spore", "powder", "rage-powder", "magic-powder",
}

# Absorb-and-raise family: type immunity + raise on hit
ABSORB_RAISE = {
    # ability: (immune_type, stat_to_raise, raise_amount)
    "motor-drive": ("electric", "speed", 1),
    "lightning-rod": ("electric", "special_attack", 1),
    "sap-sipper": ("grass", "attack", 1),
    "storm-drain": ("water", "special_attack", 1),
}

TYPE_BOOST_ITEMS = {
    "draco-plate": "dragon", "dread-plate": "dark", "earth-plate": "ground",
    "fist-plate": "fighting", "flame-plate": "fire", "icicle-plate": "ice",
    "insect-plate": "bug", "iron-plate": "steel", "meadow-plate": "grass",
    "mind-plate": "psychic", "pixie-plate": "fairy", "sky-plate": "flying",
    "splash-plate": "water", "spooky-plate": "ghost", "stone-plate": "rock",
    "toxic-plate": "poison", "zap-plate": "electric",
    "charcoal": "fire", "mystic-water": "water", "magnet": "electric",
    "miracle-seed": "grass", "never-melt-ice": "ice", "hard-stone": "rock",
    "silk-scarf": "normal", "twisted-spoon": "psychic", "black-belt": "fighting",
    "sharp-beak": "flying", "poison-barb": "poison", "soft-sand": "ground",
    "spell-tag": "ghost", "metal-coat": "steel", "black-glasses": "dark",
    "silver-powder": "bug", "dragon-fang": "dragon",
    # Incense type-boosters
    "sea-incense":  "water",
    "wave-incense": "water",
    "odd-incense":  "psychic",
    "rock-incense": "rock",
    "rose-incense": "grass",
}

TYPE_GEMS = {
    "fire-gem": "fire", "water-gem": "water", "electric-gem": "electric",
    "grass-gem": "grass", "ice-gem": "ice", "fighting-gem": "fighting",
    "poison-gem": "poison", "ground-gem": "ground", "flying-gem": "flying",
    "psychic-gem": "psychic", "bug-gem": "bug", "rock-gem": "rock",
    "ghost-gem": "ghost", "dragon-gem": "dragon", "dark-gem": "dark",
    "steel-gem": "steel", "normal-gem": "normal",
}

# Resist berries: halve super-effective damage for that type (chilan is neutral)
RESIST_BERRIES = {
    "occa-berry":   "fire",
    "passho-berry": "water",
    "wacan-berry":  "electric",
    "rindo-berry":  "grass",
    "yache-berry":  "ice",
    "chople-berry": "fighting",
    "kebia-berry":  "poison",
    "shuca-berry":  "ground",
    "coba-berry":   "flying",
    "payapa-berry": "psychic",
    "tanga-berry":  "bug",
    "charti-berry": "rock",
    "kasib-berry":  "ghost",
    "haban-berry":  "dragon",
    "colbur-berry": "dark",
    "babiri-berry": "steel",
    "chilan-berry": "normal",  # halves Normal even at neutral effectiveness
}

# Pinch berries: activate at ≤25% HP (or ≤50% with Gluttony)
PINCH_BERRIES = {
    "liechi-berry": ("attack",          1),
    "ganlon-berry": ("defense",         1),
    "salac-berry":  ("speed",           1),
    "petaya-berry": ("special_attack",  1),
    "apicot-berry": ("special_defense", 1),
    "lansat-berry": ("crit",            2),    # raises crit stage by 2
    "starf-berry":  ("random",          2),    # raises random stat by 2
}

# Flavor berries: heal 1/8 HP at ≤50% (nature-based confusion simplified away)
FLAVOR_BERRIES = {
    "figy-berry", "wiki-berry", "mago-berry", "aguav-berry", "iapapa-berry",
}

# Weather rocks: 8-turn weather when held by the move user
WEATHER_ROCKS = {
    "heat-rock":   "sun",
    "damp-rock":   "rain",
    "smooth-rock": "sandstorm",
    "icy-rock":    "hail",
}

# Drives: change Techno Blast's type when held by Genesect
DRIVES = {
    "douse-drive":  "water",
    "shock-drive":  "electric",
    "burn-drive":   "fire",
    "chill-drive":  "ice",
}

# Every ability id the battle hooks below act on. The audit CLI compares
# this against the full abilities.json catalog; anything not listed is
# inert in battle (data-only) until a hook is added.
IMPLEMENTED_ABILITIES = frozenset({
    "huge-power", "pure-power", "guts", "technician", "blaze", "torrent",
    "overgrow", "swarm", "thick-fat", "super-luck", "limber", "immunity",
    "insomnia", "vital-spirit", "water-veil", "magma-armor", "own-tempo",
    "levitate", "volt-absorb", "water-absorb", "shield-dust",
    "serene-grace", "sturdy", "rough-skin", "iron-barbs", "static",
    "poison-point", "flame-body", "intimidate", "drizzle", "drought",
    "sand-stream", "snow-warning", "swift-swim", "chlorophyll",
    "sand-rush", "sand-veil", "sand-force", "natural-cure", "speed-boost",
    # Phase B abilities
    "flash-fire", "motor-drive", "lightning-rod", "sap-sipper", "storm-drain",
    "dry-skin", "iron-fist", "reckless", "sheer-force", "adaptability",
    "tinted-lens", "filter", "solid-rock", "multiscale", "shadow-shield",
    "hustle", "marvel-scale", "compound-eyes", "no-guard", "wonder-skin",
    "scrappy", "download", "trace", "ice-body", "rain-dish", "solar-power",
    "poison-heal", "effect-spore", "mummy", "defiant", "competitive",
    "justified", "steadfast", "weak-armor", "synchronize", "early-bird",
    "magic-guard", "sweet-veil", "pressure", "unburden", "contrary",
    "eviolite", "assault-vest",
    # Additional Gen 5 catalog abilities
    "battle-armor", "shell-armor",   # immune to crits
    "clear-body", "hyper-cutter", "white-smoke",  # stat-lower immunity
    "big-pecks",    # Defense cannot be lowered
    "damp",         # explosion/selfdestruct fail
    # Batch: 58 newly implemented / registered abilities
    "inner-focus",      # prevents flinching
    "keen-eye",         # blocks accuracy drops; ignores foe evasion
    "run-away",         # wild-battle escape (trainer battles: no effect)
    "oblivious",        # blocks infatuation / attract
    "hydration",        # cures status in rain each turn
    "gluttony",         # registered (pinch berries not yet implemented)
    "rock-head",        # no self-recoil from recoil moves
    "unnerve",          # foe cannot eat berries
    "overcoat",         # immune to weather chip + powder moves
    "regenerator",      # heal 1/3 HP on switch-out
    "rivalry",          # registered (genders not modeled)
    "shed-skin",        # 33% chance to cure status each turn
    "frisk",            # reveals foe's held item on entry
    "leaf-guard",       # blocks status in sun
    "telepathy",        # doubles-only; registered
    "infiltrator",      # bypasses screens
    "soundproof",       # immune to sound moves
    "sniper",           # crits do 2.25× instead of 2×
    "mold-breaker",     # moves ignore target's abilities
    "analytic",         # +30% power if moving last
    "cute-charm",       # 30% infatuate on contact
    "rattled",          # +1 Speed hit by Dark/Ghost/Bug
    "prankster",        # status moves gain +1 priority
    "moxie",            # +1 Attack after KO
    "pickup",           # overworld only; registered
    "snow-cloak",       # +evasion in hail
    "stench",           # 10% flinch on contact
    "quick-feet",       # +50% Speed when statused; ignores paralysis penalty
    "sticky-hold",      # held item cannot be stolen
    "aftermath",        # 25% damage to attacker when holder faints from contact
    "plus",             # doubles-only; registered
    "klutz",            # cannot use held item in battle
    "anticipation",     # reveals dangerous moves on entry
    "unaware",          # ignores foe's stat stages
    "moody",            # +2 random stat, -1 another, each turn
    "anger-point",      # maxes Attack on critical hit taken
    "tangled-feet",     # evasion boost when confused
    "skill-link",       # always hits max times on multi-hit moves
    "cloud-nine",       # suppresses weather effects
    "cursed-body",      # 30% disable on contact
    "illuminate",       # overworld only; registered
    "forewarn",         # reveals foe's highest-power move on entry
    "minus",            # doubles-only; registered
    "heavy-metal",      # doubles weight (weight-based moves)
    "healer",           # doubles-only; registered
    "light-metal",      # halves weight
    "simple",           # doubles stat-stage changes
    "friend-guard",     # doubles-only; registered
    "poison-touch",     # 30% poison on contact
    "shadow-tag",       # prevents foe from switching
    "magnet-pull",      # prevents Steel-type foe from switching
    "pickpocket",       # steals attacker's item on contact
    "liquid-ooze",      # drain moves damage instead of heal
    "suction-cups",     # resists forced switching
    "arena-trap",       # traps non-Flying/Levitate foes
    "truant",           # can only act every other turn
    "magic-bounce",     # reflects status moves
    "harvest",          # regrows an eaten berry
    "air-lock", "bad-dreams", "color-change", "defeatist", "flare-boost",
    "flower-gift", "forecast", "heatproof", "illusion", "imposter",
    "multitype", "normalize", "slow-start", "stall", "teravolt",
    "toxic-boost", "turboblaze", "victory-star", "wonder-guard", "zen-mode",
    "honey-gather",     # finds honey after a battle (pkmn/game/field_abilities)
})

# Held items with battle behavior in this module / deal_damage.
IMPLEMENTED_HELD = frozenset({
    "choice-band", "choice-specs", "choice-scarf", "leftovers",
    "oran-berry", "sitrus-berry", "lum-berry", "life-orb", "focus-sash",
    "scope-lens", "razor-claw",
    # Phase B items
    "rocky-helmet", "assault-vest", "eviolite", "flame-orb", "toxic-orb",
    "expert-belt", "charcoal", "fire-gem",
    "cheri-berry", "chesto-berry", "pecha-berry", "rawst-berry", "aspear-berry",
    "persim-berry",
    # Type boost plates / items (all keys in TYPE_BOOST_ITEMS)
    "draco-plate", "dread-plate", "earth-plate", "fist-plate", "flame-plate",
    "icicle-plate", "insect-plate", "iron-plate", "meadow-plate", "mind-plate",
    "pixie-plate", "sky-plate", "splash-plate", "spooky-plate", "stone-plate",
    "toxic-plate", "zap-plate", "mystic-water", "magnet", "miracle-seed",
    "never-melt-ice", "hard-stone", "silk-scarf", "twisted-spoon", "black-belt",
    "sharp-beak", "poison-barb", "soft-sand", "spell-tag", "metal-coat",
    "black-glasses", "silver-powder", "dragon-fang",
    "sea-incense", "wave-incense", "odd-incense", "rock-incense", "rose-incense",
    "lax-incense",
    # All gems
    "water-gem", "electric-gem", "grass-gem", "ice-gem", "fighting-gem",
    "poison-gem", "ground-gem", "flying-gem", "psychic-gem", "bug-gem",
    "rock-gem", "ghost-gem", "dragon-gem", "dark-gem", "steel-gem",
    "normal-gem",
    # Batch A: damage passives
    "muscle-band", "wise-glasses", "shell-bell", "big-root", "binding-band",
    # Batch B: end-of-turn / on-switch
    "black-sludge", "sticky-barb", "white-herb", "mental-herb",
    "heat-rock", "damp-rock", "smooth-rock", "icy-rock", "light-clay",
    # Batch C: accuracy / speed / order
    "bright-powder", "wide-lens", "zoom-lens",
    "quick-claw", "lagging-tail", "full-incense",
    "iron-ball", "metronome", "kings-rock", "razor-fang",
    # Batch D: reactive items
    "air-balloon", "red-card", "eject-button", "ring-target",
    "absorb-bulb", "cell-battery", "destiny-knot", "shed-shell", "grip-claw",
    # Batch E: berries
    *RESIST_BERRIES.keys(),
    "liechi-berry", "ganlon-berry", "salac-berry", "petaya-berry", "apicot-berry",
    "lansat-berry", "starf-berry", "micle-berry", "custap-berry",
    *FLAVOR_BERRIES,
    "enigma-berry", "jaboca-berry", "rowap-berry", "leppa-berry",
    # Batch F: species items
    "light-ball", "thick-club", "lucky-punch", "stick",
    "deep-sea-tooth", "deep-sea-scale", "soul-dew",
    "adamant-orb", "lustrous-orb", "griseous-orb",
    "quick-powder", "metal-powder",
    "douse-drive", "shock-drive", "burn-drive", "chill-drive",
})


# Mold Breaker: set of id()s whose ability is suppressed for the current move
_mb_targets: set = set()


def abil(bp) -> str:
    v = getattr(bp, "vol", None)
    if v is not None:
        if v.ability_suppressed or id(bp) in _mb_targets:
            return ""
        if v.ability_override:
            return v.ability_override
    return (bp.state.ability or "").lower()


def mb_suppress(target) -> None:
    _mb_targets.add(id(target))


def mb_clear(target) -> None:
    _mb_targets.discard(id(target))


def held(bp) -> str:
    v = getattr(bp, "vol", None)
    if v is not None and v.embargo_turns > 0:
        return ""
    if abil(bp) == "klutz":
        return ""
    return bp.state.held_item or ""


# ── who else is on the field ─────────────────────────────────────────
def on_field(eng, side: str) -> list:
    return [bp for bp in (eng.parties[side][i] for i in eng.field(side))
            if not bp.fainted]


def foes(eng, bp) -> list:
    """The opponents standing on the field."""
    return on_field(eng, "p2" if eng.side_of(bp) == "p1" else "p1")


def ally(bp):
    """The partner standing beside `bp` in a double battle, or None."""
    eng = getattr(bp, "eng", None)
    if eng is None or eng.format != "double":
        return None
    return next((b for b in on_field(eng, eng.side_of(bp)) if b is not bp),
                None)


def ally_has(bp, *names) -> bool:
    mate = ally(bp)
    return mate is not None and abil(mate) in names


def weather_at(bp) -> str | None:
    """The weather `bp` feels; None outside a battle."""
    eng = getattr(bp, "eng", None)
    return eng.weather if eng is not None else None


def suppress_weather(eng) -> bool:
    """True if Cloud Nine or Air Lock suppresses weather effects."""
    return any(abil(bp) in ("cloud-nine", "air-lock")
               for side in ("p1", "p2") for bp in on_field(eng, side))


# ── what a battler is ────────────────────────────────────────────────
WEATHER_TYPES = {"sun": "fire", "rain": "water", "hail": "ice",
                 "sandstorm": "rock"}
# base stats of Zen Mode's other form (HP doesn't change)
ZEN_STATS = {"hp": 105, "attack": 30, "defense": 105, "special_attack": 140,
             "special_defense": 105, "speed": 55}
MOLD_BREAKERS = ("mold-breaker", "teravolt", "turboblaze")
# abilities that belong to their holder: never copied, swapped or replaced
BOUND = ("multitype", "illusion", "zen-mode")
UNCOPIED = BOUND + ("trace", "forecast", "flower-gift", "imposter",
                    "wonder-guard")


def own_types(bp):
    """The types an ability gives its holder, or None."""
    a = abil(bp)
    if a == "multitype":
        item = held(bp)
        return (TYPE_BOOST_ITEMS[item] if item.endswith("-plate")
                else "normal",)
    if a == "forecast" and bp.species.id == "castform":
        t = WEATHER_TYPES.get(weather_at(bp))
        return (t,) if t and t != "rock" else ("normal",)
    if bp.vol.zen:
        return tuple(dict.fromkeys((*bp.species.types, "psychic")))
    return None


def weight(bp) -> float:
    """In kg, as Heavy Metal and Light Metal leave it."""
    kg = bp.data.weight(bp.species)
    kg = max(0.1, kg - bp.vol.lighter)
    return kg * {"heavy-metal": 2, "light-metal": 0.5}.get(abil(bp), 1)


def retyped(user, move, weather=None):
    """`move` with the type (and for some the power) it has when `user`
    uses it."""
    from .special import typed
    move, t = typed(user, move), None
    if move.id == "techno-blast":
        t = techno_blast_type(user)
    elif move.id == "judgment" and held(user).endswith("-plate"):
        t = TYPE_BOOST_ITEMS[held(user)]
    elif move.id == "weather-ball":
        t = WEATHER_TYPES.get(weather)
    if abil(user) == "normalize" and move.type != "typeless":
        t = "normal"
    return replace(move, type=t) if t and t != move.type else move


def opposite(a, b) -> bool:
    """Of opposite genders: what Attract, Cute Charm and Rivalry look at."""
    return {a.state.gender, b.state.gender} == {"male", "female"}


def trapped(eng, bp) -> bool:
    """Does a foe's ability keep `bp` from switching out?"""
    if held(bp) == "shed-shell":
        return False
    for foe in foes(eng, bp):
        a = abil(foe)
        if a == "shadow-tag" and abil(bp) != "shadow-tag" \
                or a == "magnet-pull" and "steel" in bp.types \
                or a == "arena-trap" and is_grounded(bp, eng.gravity_turns):
            return True
    return False


def disguise(eng, side: str, bp) -> None:
    """Illusion: come out looking like the last able party member."""
    bp.disguise = None
    if abil(bp) != "illusion":
        return
    who, party = eng.owners.get(side), eng.parties[side]
    me = party.index(bp)
    able = [i for i, b in enumerate(party) if (not b.fainted or b is bp)
            and not b.state.egg and (not who or who[i] == who[me])]
    if able and able[-1] != me:
        bp.disguise = party[able[-1]].state


def looks(bp) -> dict:
    """For the renderer: whose picture to show, if not its own."""
    if bp.disguise is not None:
        return {"looks": bp.disguise.species_id}
    return {"looks": bp.species.id} if bp.vol.transformed else {}


def weather_changed(eng, events) -> None:
    """Forecast follows the weather."""
    for side in ("p1", "p2"):
        for bp in on_field(eng, side):
            if abil(bp) == "forecast" and bp.species.id == "castform":
                form = bp.types[0]
                if form != (bp.vol.form or "normal"):
                    events.append(eng.event(E.ABILITY, bp, {
                        "ability": "forecast", "pokemon": bp.name,
                        "type": form}))
                bp.vol.form = form


def powder_immune(bp) -> bool:
    """True if the Pokemon is immune to powder / spore moves."""
    return abil(bp) == "overcoat"


def soundproof_immune(bp) -> bool:
    """True if the Pokemon is immune to sound-based moves."""
    return abil(bp) == "soundproof"


def liquid_ooze_reverses(defender) -> bool:
    """True if drain moves deal damage to the drainer instead of healing."""
    return abil(defender) == "liquid-ooze"


def on_item_consumed(bp, item_id: str | None = None) -> None:
    """Call after any held item is consumed. Records item for Recycle, activates Unburden."""
    if item_id:
        bp.vol.last_used_item = item_id
    if abil(bp) == "unburden":
        bp.vol.unburden_active = True


# ── damage-formula hooks ─────────────────────────────────────────────

def attack_stat_mod(attacker, move) -> float:
    m, a, it = 1.0, abil(attacker), held(attacker)
    sid = getattr(attacker, "species", None)
    sid = getattr(sid, "id", "") if sid else ""
    if move.category == "physical":
        if a in ("huge-power", "pure-power"):
            m *= 2.0
        if a == "guts" and attacker.status:
            m *= 1.5
        if it == "choice-band":
            m *= 1.5
        if a == "hustle":
            m *= 1.5
        if a == "toxic-boost" and attacker.status in ("poison", "toxic"):
            m *= 1.5
        if a == "slow-start" and attacker.vol.slow_start > 0:
            m *= 0.5
        if weather_at(attacker) == "sun" and (
                a == "flower-gift" or ally_has(attacker, "flower-gift")):
            m *= 1.5
        if it == "muscle-band":
            m *= 1.1
        # Species items (physical attack)
        if it == "thick-club" and sid in ("cubone", "marowak"):
            m *= 2.0
        if it == "light-ball" and sid == "pikachu":
            m *= 2.0
        if it == "quick-powder" and sid == "ditto":
            pass  # handled in speed_mod
        if it == "griseous-orb" and sid == "giratina":
            m *= 1.2
        if it == "adamant-orb" and sid == "dialga" \
                and move.type in ("dragon", "steel"):
            m *= 1.2
        if it == "lustrous-orb" and sid == "palkia" \
                and move.type in ("water", "dragon"):
            m *= 1.2
    else:  # special
        if it == "choice-specs":
            m *= 1.5
        if a == "solar-power" and weather_at(attacker) == "sun":
            m *= 1.5
        if a == "flare-boost" and attacker.status == "burn":
            m *= 1.5
        if a in ("plus", "minus") and ally_has(attacker, "plus", "minus"):
            m *= 1.5
        if it == "wise-glasses":
            m *= 1.1
        if it == "deep-sea-tooth" and sid == "clamperl":
            m *= 2.0
        if it == "light-ball" and sid == "pikachu":
            m *= 2.0
        if it == "soul-dew" and sid in ("latios", "latias"):
            m *= 1.5
        if it == "griseous-orb" and sid == "giratina":
            m *= 1.2
        if it == "adamant-orb" and sid == "dialga" \
                and move.type in ("dragon", "steel"):
            m *= 1.2
        if it == "lustrous-orb" and sid == "palkia" \
                and move.type in ("water", "dragon"):
            m *= 1.2
    if a == "defeatist" and attacker.current_hp * 2 <= attacker.max_hp:
        m *= 0.5
    return m


def power_mod(attacker, defender, move, weather) -> float:
    m, a = 1.0, abil(attacker)
    if a == "technician" and (move.power or 0) <= 60:
        m *= 1.5
    if a in PINCH_ABILITIES and move.type == PINCH_ABILITIES[a] \
            and attacker.current_hp * 3 <= attacker.max_hp:
        m *= 1.5
    if abil(defender) == "thick-fat" and move.type in ("fire", "ice"):
        m *= 0.5
    if abil(defender) == "heatproof" and move.type == "fire":
        m *= 0.5
    if a == "rivalry" and "genderless" not in (attacker.state.gender,
                                               defender.state.gender):
        m *= 0.75 if opposite(attacker, defender) else 1.25
    if weather == "sun":
        if move.type == "fire":
            m *= 1.5
        elif move.type == "water":
            m *= 0.5
    elif weather == "rain":
        if move.type == "water":
            m *= 1.5
        elif move.type == "fire":
            m *= 0.5
    if attacker.vol.charged > 0 and move.type == "electric":
        m *= 2.0
    if attacker.vol.helped:
        m *= 1.5
    if move.id == "solar-beam" and weather in ("rain", "sandstorm", "hail"):
        m *= 0.5

    # Flash Fire: fire power x1.5 when active
    if a == "flash-fire" and move.type == "fire" and attacker.vol.flash_fire_active:
        m *= 1.5

    # Iron Fist: punch moves x1.2
    if a == "iron-fist" and "punch" in move.flags:
        m *= 1.2

    # Reckless: recoil moves x1.2
    if a == "reckless" and move.effect.drain < 0:
        m *= 1.2

    # Sand Force: Rock/Ground/Steel in sandstorm x1.3
    if a == "sand-force" and weather == "sandstorm" \
            and move.type in ("rock", "ground", "steel"):
        m *= 1.3

    # Analytic: +30% power when moving last (flag set by engine)
    if a == "analytic" and getattr(attacker.vol, "analytic_active", False):
        m *= 1.3

    # Sheer Force: secondary effect moves x1.3 (secondaries are skipped in execute_move)
    if a == "sheer-force" and _has_secondary(move):
        m *= 1.3

    # Type boost items x1.2
    item = held(attacker)
    boost_type = TYPE_BOOST_ITEMS.get(item)
    if boost_type and move.type == boost_type:
        m *= 1.2

    # Type gems x1.5 then consume
    gem_type = TYPE_GEMS.get(item)
    if gem_type and move.type == gem_type:
        m *= 1.5
        attacker.state.held_item = None
        on_item_consumed(attacker, item)

    # Metronome item: +20% per consecutive same-move (up to ×2.0 at 5 extra uses)
    if item == "metronome" and move.is_damaging:
        extra = min(attacker.vol.metronome_streak - 1, 5)
        if extra > 0:
            m *= 1.0 + 0.2 * extra

    return m


def _has_secondary(move) -> bool:
    """True if a move has secondary effects that Sheer Force would remove."""
    eff = move.effect
    return (eff.ailment_chance > 0 or eff.flinch_chance > 0
            or (eff.stat_chance > 0 and eff.stat_chance < 100))


def def_mod(defender, move) -> float:
    """Multiplier on physical Defense stat."""
    m = 1.0
    a, it = abil(defender), held(defender)
    if a == "marvel-scale" and defender.status:
        m *= 1.5
    if it == "eviolite" and defender.species.evolves_to:
        m *= 1.5
    sid = getattr(getattr(defender, "species", None), "id", "")
    if it == "metal-powder" and sid == "ditto":
        m *= 2.0
    if it == "deep-sea-scale" and sid == "clamperl":
        m *= 2.0
    return m


def spdef_mod(defender, move, weather) -> float:
    m = 1.0
    it = held(defender)
    if weather == "sandstorm" and move.category == "special" \
            and "rock" in defender.types:
        m *= 1.5
    if it == "assault-vest" and move.category == "special":
        m *= 1.5
    if it == "eviolite" and defender.species.evolves_to:
        m *= 1.5
    if weather == "sun" and (abil(defender) == "flower-gift"
                             or ally_has(defender, "flower-gift")):
        m *= 1.5
    sid = getattr(getattr(defender, "species", None), "id", "")
    if it == "soul-dew" and sid in ("latios", "latias") and move.category == "special":
        m *= 1.5
    return m


def defender_damage_mod(defender, eff: float) -> float:
    """Multiplier applied after effectiveness in calc_damage."""
    m = 1.0
    a = abil(defender)
    if eff > 1.0:
        if a in ("filter", "solid-rock"):
            m *= 0.75
        if held(defender) == "expert-belt":
            pass  # expert-belt is an attacker bonus; handled in attacker side
    if a in ("multiscale", "shadow-shield") \
            and defender.current_hp == defender.max_hp:
        m *= 0.5
    if ally_has(defender, "friend-guard"):
        m *= 0.75
    return m


def attacker_eff_bonus(attacker, eff: float) -> float:
    """Attacker-side multiplier based on effectiveness (expert-belt)."""
    m = 1.0
    if eff > 1.0 and held(attacker) == "expert-belt":
        m *= 1.2
    return m


def final_mod(attacker, crit: bool, screened: bool) -> float:
    m = 1.0
    if screened and not crit:
        m *= 0.5
    if held(attacker) == "life-orb":
        m *= 1.3
    return m


def burn_ignored(attacker) -> bool:
    return abil(attacker) == "guts"


def speed_mod(bp, weather) -> float:
    m = 1.0
    it = held(bp)
    if it == "choice-scarf":
        m *= 1.5
    if weather and WEATHER_SPEED.get(abil(bp)) == weather:
        m *= 2.0
    if getattr(bp.vol, "unburden_active", False):
        m *= 2.0
    if abil(bp) == "quick-feet" and bp.status:
        m *= 1.5
    if it == "iron-ball":
        m *= 0.5
    if abil(bp) == "slow-start" and bp.vol.slow_start > 0:
        m *= 0.5
    sid = getattr(getattr(bp, "species", None), "id", "")
    if it == "quick-powder" and sid == "ditto":
        m *= 2.0
    return m


def crit_bonus(bp) -> int:
    b = bp.vol.crit_bonus
    if abil(bp) == "super-luck":
        b += 1
    it = held(bp)
    if it in ("scope-lens", "razor-claw"):
        b += 1
    sid = getattr(getattr(bp, "species", None), "id", "")
    if it == "lucky-punch" and sid == "chansey":
        b += 2
    if it == "stick" and sid == "farfetchd":
        b += 2
    return b


# ── STAB modifier ────────────────────────────────────────────────────

def stab_mod(attacker, move) -> float:
    """Returns the STAB multiplier (1.5 normally, 2.0 with Adaptability)."""
    if move.type not in attacker.types:
        return 1.0
    if abil(attacker) == "adaptability":
        return 2.0
    return 1.5


# ── status / immunity hooks ──────────────────────────────────────────

def status_blocked(bp, status: str) -> bool:
    base = "poison" if status == "toxic" else status
    if base == "sleep" and uproar(bp) and abil(bp) != "soundproof":
        return True
    return STATUS_BLOCK.get(abil(bp)) == base


def uproar(bp) -> bool:
    """Is someone making too much noise to sleep?"""
    eng = getattr(bp, "eng", None)
    return eng is not None and any(
        b.vol.rampage_move == "uproar"
        for side in ("p1", "p2") for b in on_field(eng, side))


def confusion_blocked(bp) -> bool:
    return abil(bp) == "own-tempo"


def immunity_or_absorb(defender, move, attacker=None):
    """'immune' | 'absorb' | None, for ability/item-based type interactions."""
    a = abil(defender)
    if a == "wonder-guard" and move.is_damaging and move.type != "typeless" \
            and defender.data.effectiveness(move.type, defender.types) <= 1:
        return "immune"
    if a == "telepathy" and attacker is not None and ally(defender) is attacker:
        return "immune"
    it = held(defender)
    # Ring Target removes ALL type immunities for this defender
    ring_target = (it == "ring-target")
    # Iron Ball grounds the holder (negates Levitate/Magnet Rise immunity)
    iron_balled = (it == "iron-ball" or defender.vol.grounded
                   or defender.vol.ingrained)

    if move.type == "ground":
        # Air Balloon: ground immune while active
        if getattr(defender.vol, "air_balloon_active", False) and not ring_target:
            return "immune"
        # Levitate: ground immune (unless Iron Ball/Ring Target)
        if a == "levitate" and not iron_balled and not ring_target:
            return "immune"
        # Magnet Rise: ground immune (unless Iron Ball/Ring Target)
        if getattr(defender.vol, "magnet_rise_turns", 0) > 0 \
                and not iron_balled and not ring_target:
            return "immune"

    if a == "volt-absorb" and move.type == "electric":
        return "absorb"
    if a == "water-absorb" and move.type == "water":
        return "absorb"
    # Flash Fire: immune to fire
    if a == "flash-fire" and move.type == "fire":
        return "flash-fire"
    # Absorb-and-raise family type immunities
    if a in ABSORB_RAISE:
        immune_type, stat, amt = ABSORB_RAISE[a]
        if move.type == immune_type:
            return "absorb-raise"
    # Storm Drain: water immune + SpAtk raise
    if a == "storm-drain" and move.type == "water":
        return "absorb-raise"
    # Dry Skin: water heals 25%
    if a == "dry-skin" and move.type == "water":
        return "absorb"
    return None


def secondary_mult(attacker, defender_is_target: bool, defender) -> float:
    """Multiplier on secondary-effect chances (Serene Grace doubles;
    Shield Dust on the target blocks; Sheer Force removes secondaries)."""
    if abil(attacker) == "sheer-force":
        return 0.0
    if defender_is_target and abil(defender) == "shield-dust":
        return 0.0
    eng = getattr(attacker, "eng", None)
    rainbow = eng is not None and eng.sides[eng.side_of(attacker)].rainbow > 0
    return 2.0 if rainbow or abil(attacker) == "serene-grace" else 1.0


def survives_lethal(bp):
    """('ability'|'item', name) if a full-HP survival effect applies."""
    if bp.current_hp == bp.max_hp:
        if abil(bp) == "sturdy":
            return ("ability", "sturdy")
        if held(bp) == "focus-sash":
            return ("item", "focus-sash")
    return None


def weathers(kind: str, types, ability) -> bool:
    """Does a creature of these types stand "sandstorm" or "hail" unhurt?"""
    if kind == "hail":
        return "ice" in types or ability in HAIL_IMMUNE_ABILITIES
    return any(t in ("rock", "ground", "steel") for t in types) \
        or ability in SAND_IMMUNE_ABILITIES


def sand_immune(bp) -> bool:
    return weathers("sandstorm", bp.types, abil(bp))


def hail_immune(bp) -> bool:
    return weathers("hail", bp.types, abil(bp))


def magic_guard(bp) -> bool:
    """True if bp is immune to all indirect damage."""
    return abil(bp) == "magic-guard"


def is_grounded(bp, gravity_turns: int = 0) -> bool:
    """True if bp is grounded (affected by Ground moves and entry hazards)."""
    if getattr(bp.vol, "magnet_rise_turns", 0) > 0 and gravity_turns <= 0:
        return False
    if held(bp) == "iron-ball" or bp.vol.grounded or bp.vol.ingrained:
        return True
    if gravity_turns > 0:
        return True
    if "flying" in bp.types:
        return False
    if abil(bp) == "levitate":
        return False
    return True


def drain_mult(user) -> float:
    """Multiplier for drain healing (Big Root ×1.3)."""
    return 1.3 if held(user) == "big-root" else 1.0


def drained_hp(user, dealt: int, percent: int = 100) -> int:
    """HP a draining move gives back for `dealt` damage, as in Black and
    White: a half rounds up, then Big Root's bonus rounds a half down."""
    hp = max(1, (dealt * percent + 50) // 100)
    return math.ceil(hp * drain_mult(user) - 0.5)


def resist_berry_mod(eng, defender, move_type: str, eff: float, events) -> float:
    """Returns 0.5 and consumes the berry if holder's resist berry matches.
    Chilan Berry triggers even at neutral (eff==1.0) for Normal moves."""
    if _unnerved(eng, defender):
        return 1.0
    it = held(defender)
    berry_type = RESIST_BERRIES.get(it)
    if berry_type is None or berry_type != move_type:
        return 1.0
    if it == "chilan-berry":
        triggers = (move_type == "normal")
    else:
        triggers = (eff >= 2.0)
    if not triggers:
        return 1.0
    defender.state.held_item = None
    on_item_consumed(defender, it)
    events.append(eng.event(E.ITEM_HELD, defender,
                            {"item": it, "pokemon": defender.name}))
    return 0.5


def on_damage_dealt(eng, user, total: int, events) -> None:
    """Called after all damage hits (excluding substitutes). Shell Bell."""
    if total <= 0 or user.fainted or user.current_hp >= user.max_hp:
        return
    if held(user) == "shell-bell":
        healed = user.heal(max(1, total // 8))
        if healed:
            events.append(eng.event(E.ITEM_HELD, user,
                                    {"item": "shell-bell", "pokemon": user.name}))
            events.append(eng.event(E.HEAL, user,
                                    {"pokemon": user.name, "amount": healed,
                                     "remaining_hp": user.current_hp}))


def on_damage_received_item(eng, attacker, defender, total: int,
                            move, events, *, sub_was_hit=False, eff=1.0) -> None:
    """Called after all damage is received by defender (not through sub).
    Handles reactive held items: Air Balloon pop, Absorb Bulb, Cell Battery,
    Enigma Berry, Jaboca/Rowap Berry, Red Card, Eject Button, Sticky Barb."""
    if total <= 0 or sub_was_hit or not move.is_damaging:
        return

    it = held(defender)

    # Air Balloon: pop on any direct hit
    if it == "air-balloon" and getattr(defender.vol, "air_balloon_active", False):
        defender.vol.air_balloon_active = False
        defender.state.held_item = None
        on_item_consumed(defender, "air-balloon")
        events.append(eng.event(E.ITEM_HELD, defender,
                                {"item": "air-balloon", "pokemon": defender.name,
                                 "popped": True}))

    # Absorb Bulb: +1 SpAtk if hit by Water
    elif it == "absorb-bulb" and move.type == "water":
        defender.state.held_item = None
        on_item_consumed(defender, "absorb-bulb")
        events.append(eng.event(E.ITEM_HELD, defender,
                                {"item": "absorb-bulb", "pokemon": defender.name}))
        applied = defender.modify_stage("special_attack", 1)
        if applied:
            events.append(eng.event(E.STAT_CHANGE, defender,
                                    {"pokemon": defender.name, "stat": "special_attack",
                                     "change": applied,
                                     "stage": defender.stages["special_attack"]}))

    # Cell Battery: +1 Atk if hit by Electric
    elif it == "cell-battery" and move.type == "electric":
        defender.state.held_item = None
        on_item_consumed(defender, "cell-battery")
        events.append(eng.event(E.ITEM_HELD, defender,
                                {"item": "cell-battery", "pokemon": defender.name}))
        applied = defender.modify_stage("attack", 1)
        if applied:
            events.append(eng.event(E.STAT_CHANGE, defender,
                                    {"pokemon": defender.name, "stat": "attack",
                                     "change": applied, "stage": defender.stages["attack"]}))

    # Enigma Berry: heal 25% HP when hit by super-effective move
    elif it == "enigma-berry" and eff >= 2.0 and not _unnerved(eng, defender):
        defender.state.held_item = None
        on_item_consumed(defender, "enigma-berry")
        healed = defender.heal(max(1, defender.max_hp // 4))
        if healed:
            events.append(eng.event(E.ITEM_HELD, defender,
                                    {"item": "enigma-berry", "pokemon": defender.name}))
            events.append(eng.event(E.HEAL, defender,
                                    {"pokemon": defender.name, "amount": healed,
                                     "remaining_hp": defender.current_hp}))

    # Jaboca Berry: deal 1/8 damage to attacker on physical hit
    if it == "jaboca-berry" and move.category == "physical" \
            and not attacker.fainted and not _unnerved(eng, defender):
        defender.state.held_item = None
        on_item_consumed(defender, "jaboca-berry")
        dmg = max(1, attacker.max_hp // 8)
        attacker.take_damage(dmg)
        events.append(eng.event(E.ITEM_HELD, defender,
                                {"item": "jaboca-berry", "pokemon": defender.name}))
        events.append(eng.event(E.DAMAGE, attacker,
                                {"pokemon": attacker.name, "amount": dmg,
                                 "remaining_hp": attacker.current_hp,
                                 "max_hp": attacker.max_hp,
                                 "crit": False, "effectiveness": 1.0}))
        eng.announce_faint(attacker, events)

    # Rowap Berry: deal 1/8 damage to attacker on special hit
    elif it == "rowap-berry" and move.category == "special" \
            and not attacker.fainted and not _unnerved(eng, defender):
        defender.state.held_item = None
        on_item_consumed(defender, "rowap-berry")
        dmg = max(1, attacker.max_hp // 8)
        attacker.take_damage(dmg)
        events.append(eng.event(E.ITEM_HELD, defender,
                                {"item": "rowap-berry", "pokemon": defender.name}))
        events.append(eng.event(E.DAMAGE, attacker,
                                {"pokemon": attacker.name, "amount": dmg,
                                 "remaining_hp": attacker.current_hp,
                                 "max_hp": attacker.max_hp,
                                 "crit": False, "effectiveness": 1.0}))
        eng.announce_faint(attacker, events)

    # Red Card: force attacker to switch out
    if held(defender) == "red-card" and not attacker.fainted:
        defender.state.held_item = None
        on_item_consumed(defender, "red-card")
        events.append(eng.event(E.ITEM_HELD, defender,
                                {"item": "red-card", "pokemon": defender.name}))
        from .moves import force_switch
        force_switch(eng, eng.side_of(attacker), events, attacker)

    # Eject Button: force defender (holder) to switch out
    if held(defender) == "eject-button" and not defender.fainted:
        defender.state.held_item = None
        on_item_consumed(defender, "eject-button")
        events.append(eng.event(E.ITEM_HELD, defender,
                                {"item": "eject-button", "pokemon": defender.name}))
        from .moves import force_switch
        force_switch(eng, eng.side_of(defender), events, defender)


def check_pinch_berry(eng, bp, events) -> None:
    """Called after taking damage. Activates pinch berries at ≤25% HP
    (or ≤50% with Gluttony)."""
    if bp.fainted or _unnerved(eng, bp):
        return
    it = held(bp)
    threshold = 2 if abil(bp) == "gluttony" else 4
    if bp.current_hp * threshold > bp.max_hp:
        return

    berry_data = PINCH_BERRIES.get(it)
    if berry_data is None:
        return

    bp.state.held_item = None
    on_item_consumed(bp, it)
    events.append(eng.event(E.ITEM_HELD, bp,
                            {"item": it, "pokemon": bp.name}))
    berry_boost(eng, bp, it, events)


def berry_boost(eng, bp, it: str, events) -> None:
    """What eating one of the PINCH_BERRIES does."""
    stat, amount = PINCH_BERRIES[it]
    if stat == "crit":
        bp.vol.crit_bonus = min(6, bp.vol.crit_bonus + amount)
        events.append(eng.event(E.STAT_CHANGE, bp,
                                {"pokemon": bp.name, "stat": "crit_rate",
                                 "change": amount, "stage": bp.vol.crit_bonus}))
    elif stat == "random":
        from ..data.models import STAGE_KEYS
        # Exclude ACCURACY and EVASION for random boost selection
        boost_pool = [s for s in STAGE_KEYS if bp.stages.get(s, 0) < 6]
        if boost_pool:
            chosen = eng.rng.choice(boost_pool)
            applied = bp.modify_stage(chosen, amount)
            if applied:
                events.append(eng.event(E.STAT_CHANGE, bp,
                                        {"pokemon": bp.name, "stat": chosen,
                                         "change": applied,
                                         "stage": bp.stages[chosen]}))
    else:
        applied = bp.modify_stage(stat, amount)
        if applied:
            events.append(eng.event(E.STAT_CHANGE, bp,
                                    {"pokemon": bp.name, "stat": stat,
                                     "change": applied, "stage": bp.stages[stat]}))


def check_micle_berry(eng, bp, events) -> None:
    """Micle Berry: at ≤25% HP, set a flag giving +20% accuracy on next move."""
    if bp.fainted or _unnerved(eng, bp):
        return
    if held(bp) != "micle-berry":
        return
    threshold = 2 if abil(bp) == "gluttony" else 4
    if bp.current_hp * threshold > bp.max_hp:
        return
    bp.state.held_item = None
    on_item_consumed(bp, "micle-berry")
    bp.vol.micle_next = True
    events.append(eng.event(E.ITEM_HELD, bp,
                            {"item": "micle-berry", "pokemon": bp.name}))


def check_flavor_berry(eng, bp, events) -> None:
    """Figy/Wiki/Mago/Aguav/Iapapa: heal 1/8 HP at ≤50% HP."""
    if bp.fainted or _unnerved(eng, bp):
        return
    it = held(bp)
    if it not in FLAVOR_BERRIES:
        return
    if bp.current_hp * 2 > bp.max_hp:
        return
    bp.state.held_item = None
    on_item_consumed(bp, it)
    healed = bp.heal(max(1, bp.max_hp // 8))
    if healed:
        events.append(eng.event(E.ITEM_HELD, bp,
                                {"item": it, "pokemon": bp.name}))
        events.append(eng.event(E.HEAL, bp,
                                {"pokemon": bp.name, "amount": healed,
                                 "remaining_hp": bp.current_hp}))


def check_leppa_berry(eng, bp, events) -> None:
    """Called after PP is decremented. If Leppa Berry and a slot hits 0 PP,
    restore 10 PP for that slot and consume the berry."""
    if _unnerved(eng, bp) or bp.fainted:
        return
    if held(bp) != "leppa-berry":
        return
    for slot in bp.state.moves:
        if slot.pp == 0:
            slot.pp = min(slot.pp_max, slot.pp + 10)
            bp.state.held_item = None
            on_item_consumed(bp, "leppa-berry")
            events.append(eng.event(E.ITEM_HELD, bp,
                                    {"item": "leppa-berry", "pokemon": bp.name}))
            break


def techno_blast_type(user) -> str | None:
    """Returns the type Techno Blast should use based on the held Drive."""
    return DRIVES.get(held(user))


# ── event-driven hooks ───────────────────────────────────────────────

def on_contact(eng, attacker, defender, events) -> None:
    """Defender's contact abilities/items punish the attacker."""
    a = abil(defender)
    if a in ("rough-skin", "iron-barbs") and not attacker.fainted \
            and not magic_guard(attacker):
        dmg = max(1, attacker.max_hp // 8)
        attacker.take_damage(dmg)
        events.append(eng.event(E.ABILITY, defender,
                                {"ability": a, "pokemon": defender.name}))
        events.append(eng.event(E.DAMAGE, attacker,
                                {"pokemon": attacker.name, "amount": dmg,
                                 "remaining_hp": attacker.current_hp,
                                 "max_hp": attacker.max_hp,
                                 "crit": False, "effectiveness": 1.0}))
        eng.announce_faint(attacker, events)
    # Rocky Helmet: attacker takes 1/6 max HP
    if held(defender) == "rocky-helmet" and not attacker.fainted \
            and not magic_guard(attacker):
        dmg = max(1, attacker.max_hp // 6)
        attacker.take_damage(dmg)
        events.append(eng.event(E.ITEM_HELD, defender,
                                {"item": "rocky-helmet", "pokemon": defender.name}))
        events.append(eng.event(E.DAMAGE, attacker,
                                {"pokemon": attacker.name, "amount": dmg,
                                 "remaining_hp": attacker.current_hp,
                                 "max_hp": attacker.max_hp,
                                 "crit": False, "effectiveness": 1.0}))
        eng.announce_faint(attacker, events)
    if a in CONTACT_STATUS and not attacker.fainted \
            and eng.rng.randint(1, 100) <= 30:
        from .moves import apply_status
        if apply_status(eng, attacker, CONTACT_STATUS[a], events):
            events.insert(-1, eng.event(E.ABILITY, defender,
                                        {"ability": a, "pokemon": defender.name}))
    # Effect Spore: 30% total chance of random status (11%/10%/9%)
    if a == "effect-spore" and not attacker.fainted:
        roll = eng.rng.randint(1, 100)
        if roll <= 11:
            from .moves import apply_status
            if apply_status(eng, attacker, "sleep", events):
                events.insert(-1, eng.event(E.ABILITY, defender,
                                            {"ability": "effect-spore", "pokemon": defender.name}))
        elif roll <= 21:
            from .moves import apply_status
            if apply_status(eng, attacker, "paralysis", events):
                events.insert(-1, eng.event(E.ABILITY, defender,
                                            {"ability": "effect-spore", "pokemon": defender.name}))
        elif roll <= 30:
            from .moves import apply_status
            if apply_status(eng, attacker, "poison", events):
                events.insert(-1, eng.event(E.ABILITY, defender,
                                            {"ability": "effect-spore", "pokemon": defender.name}))
    # Mummy: attacker's ability becomes "mummy"
    if a == "mummy" and not attacker.fainted:
        if abil(attacker) != "mummy":
            attacker.vol.ability_override = "mummy"
            events.append(eng.event(E.ABILITY, defender,
                                    {"ability": "mummy", "pokemon": defender.name}))
            events.append(eng.event(E.ABILITY, attacker,
                                    {"ability": "mummy", "pokemon": attacker.name,
                                     "overridden": True}))
    # Cute Charm: 30% chance to infatuate the attacker
    if a == "cute-charm" and not attacker.fainted \
            and not attacker.vol.infatuated and abil(attacker) != "oblivious" \
            and opposite(attacker, defender):
        if eng.rng.randint(1, 100) <= 30:
            attacker.vol.infatuated = True
            events.append(eng.event(E.ABILITY, defender,
                                    {"ability": "cute-charm", "pokemon": defender.name}))
            events.append(eng.event(E.CONFUSED, attacker,
                                    {"pokemon": attacker.name, "start": True,
                                     "infatuated": True}))
    # Aftermath: if the defender fainted from this contact hit, deal 25% to attacker
    if a == "aftermath" and defender.fainted and not attacker.fainted \
            and not magic_guard(attacker) and not damp(eng):
        dmg = max(1, attacker.max_hp // 4)
        attacker.take_damage(dmg)
        events.append(eng.event(E.ABILITY, defender,
                                {"ability": "aftermath", "pokemon": defender.name}))
        events.append(eng.event(E.DAMAGE, attacker,
                                {"pokemon": attacker.name, "amount": dmg,
                                 "remaining_hp": attacker.current_hp,
                                 "max_hp": attacker.max_hp,
                                 "crit": False, "effectiveness": 1.0}))
        eng.announce_faint(attacker, events)
    # Poison Touch: the attacker's own touch poisons, 30% of the time
    if abil(attacker) == "poison-touch" and not defender.fainted \
            and not defender.status and eng.rng.randint(1, 100) <= 30:
        from .moves import apply_status
        if apply_status(eng, defender, "poison", events):
            events.insert(-1, eng.event(E.ABILITY, attacker, {
                "ability": "poison-touch", "pokemon": attacker.name}))
    # Pickpocket: steal attacker's item if defender has no item
    if a == "pickpocket" and not attacker.fainted \
            and not defender.state.held_item and attacker.state.held_item:
        if abil(attacker) != "sticky-hold":
            stolen = attacker.state.held_item
            attacker.state.held_item = None
            defender.state.held_item = stolen
            events.append(eng.event(E.ABILITY, defender,
                                    {"ability": "pickpocket", "pokemon": defender.name,
                                     "stolen_item": stolen}))
    # Sticky Barb: transfers from defender to attacker on contact
    if held(defender) == "sticky-barb" and not attacker.fainted \
            and not attacker.state.held_item \
            and abil(attacker) != "sticky-hold":
        defender.state.held_item = None
        on_item_consumed(defender, "sticky-barb")
        attacker.state.held_item = "sticky-barb"
        events.append(eng.event(E.ITEM_HELD, defender,
                                {"item": "sticky-barb", "pokemon": defender.name,
                                 "transferred_to": attacker.name}))
    # Destiny Knot: spread infatuation back to the attacker
    if held(defender) == "destiny-knot" and not attacker.fainted \
            and defender.vol.infatuated and not attacker.vol.infatuated:
        attacker.vol.infatuated = True
        events.append(eng.event(E.ITEM_HELD, defender,
                                {"item": "destiny-knot", "pokemon": defender.name}))
        events.append(eng.event(E.CONFUSED, attacker,
                                {"pokemon": attacker.name, "start": True,
                                 "infatuated": True}))


def damp(eng) -> bool:
    """Damp anywhere on the field: nothing explodes."""
    return any(abil(bp) == "damp" for side in ("p1", "p2")
               for bp in on_field(eng, side))


def on_hit(eng, attacker, defender, move, events) -> None:
    """Abilities that answer any damaging hit, contact or not."""
    a = abil(defender)
    if abil(attacker) == "stench" and not defender.fainted \
            and not defender.vol.has_moved and move.effect.flinch_chance == 0 \
            and abil(defender) != "inner-focus" \
            and eng.rng.randint(1, 100) <= 10:
        defender.vol.flinched = True
    if a == "cursed-body" and not attacker.fainted \
            and attacker.vol.disable_turns <= 0 and attacker.vol.last_move \
            and eng.rng.randint(1, 100) <= 30:
        attacker.vol.disabled_move = attacker.vol.last_move
        attacker.vol.disable_turns = 4
        events.append(eng.event(E.ABILITY, defender, {
            "ability": "cursed-body", "pokemon": defender.name,
            "disabled_move": attacker.vol.last_move}))
    if a == "color-change" and not defender.fainted \
            and move.type != "typeless" and tuple(defender.types) != (move.type,):
        defender.vol.type_override = [move.type]
        events.append(eng.event(E.ABILITY, defender, {
            "ability": "color-change", "pokemon": defender.name,
            "type": move.type}))


def switch_in(eng, side: str, bp, events) -> None:
    a = abil(bp)
    foe_side = "p2" if side == "p1" else "p1"
    if a == "slow-start":
        bp.vol.slow_start = 5
    if a in ("slow-start", "pressure") or a in MOLD_BREAKERS \
            or a in ("cloud-nine", "air-lock"):
        events.append(eng.event(E.ABILITY, bp,
                                {"ability": a, "pokemon": bp.name}, side=side))
    if a == "imposter":
        foe = next(iter(foes(eng, bp)), None)
        if foe is not None and not foe.vol.transformed \
                and foe.disguise is None and foe.vol.substitute_hp <= 0:
            bp.transform_into(foe)
            events.append(eng.event(E.ABILITY, bp, {
                "ability": "imposter", "pokemon": bp.name,
                "target": foe.name, **looks(bp)}, side=side))
            return
    if a == "intimidate":
        events.append(eng.event(E.ABILITY, bp,
                                {"ability": "intimidate", "pokemon": bp.name}, side=side))
        for foe in foes(eng, bp):
            if foe.vol.substitute_hp > 0:
                continue
            blocked = abil(foe) in ("clear-body", "white-smoke", "hyper-cutter")
            applied = 0 if blocked else foe.modify_stage("attack", -1)
            if applied:
                events.append(eng.event(E.STAT_CHANGE, foe,
                                        {"pokemon": foe.name, "stat": "attack",
                                         "change": applied,
                                         "stage": foe.stages["attack"]}))
            else:
                events.append(eng.event(E.STAT_CHANGE_FAILED, foe,
                                        {"pokemon": foe.name, "stat": "attack",
                                         "direction": "lower"}))
            if applied:
                on_defiant_competitive(eng, foe, "attack", -1, True, events)
    w = WEATHER_SETTERS.get(a)
    if w and eng.raw_weather != w:
        events.append(eng.event(E.ABILITY, bp, {"ability": a, "pokemon": bp.name}, side=side))
        eng.set_weather(w, -1, events)
    # Download: raises Atk if foe Def < SpDef, else SpAtk
    if a == "download":
        foe = eng.active(foe_side)
        if not foe.fainted:
            events.append(eng.event(E.ABILITY, bp,
                                    {"ability": "download", "pokemon": bp.name}, side=side))
            if foe.stats["defense"] < foe.stats["special_defense"]:
                stat = "attack"
            else:
                stat = "special_attack"
            applied = bp.modify_stage(stat, 1)
            if applied:
                events.append(eng.event(E.STAT_CHANGE, bp,
                                        {"pokemon": bp.name, "stat": stat,
                                         "change": applied,
                                         "stage": bp.stages[stat]}, side=side))
    # Trace: copy foe's ability
    if a == "trace":
        foe = eng.active(foe_side)
        if not foe.fainted:
            foe_abil = abil(foe)
            if foe_abil and foe_abil not in UNCOPIED:
                bp.vol.ability_override = foe_abil
                events.append(eng.event(E.ABILITY, bp,
                                        {"ability": "trace", "pokemon": bp.name,
                                         "traced": foe_abil}, side=side))
                switch_in(eng, side, bp, events)       # what it does on entry
                return
    # Frisk: reveal foe's held item
    if a == "frisk":
        foe = eng.active(foe_side)
        if not foe.fainted and foe.state.held_item:
            events.append(eng.event(E.ABILITY, bp,
                                    {"ability": "frisk", "pokemon": bp.name,
                                     "revealed_item": foe.state.held_item,
                                     "revealed_for": foe.name}, side=side))
    # Forewarn: reveal foe's highest-power move
    if a == "forewarn":
        foe = eng.active(foe_side)
        if not foe.fainted:
            best_move = None
            best_power = -1
            for slot in foe.state.moves:
                try:
                    mv = eng.data.move(slot.move_id)
                    p = mv.power or 0
                    if p > best_power:
                        best_power = p
                        best_move = mv.name
                except Exception:
                    pass
            if best_move:
                events.append(eng.event(E.ABILITY, bp,
                                        {"ability": "forewarn", "pokemon": bp.name,
                                         "warned_move": best_move,
                                         "warned_from": foe.name}, side=side))
    # Anticipation: warn if foe has SE or OHKO moves
    if a == "anticipation":
        foe = eng.active(foe_side)
        if not foe.fainted:
            found_threat = False
            for slot in foe.state.moves:
                try:
                    mv = eng.data.move(slot.move_id)
                    if mv.effect.kind == "ohko":
                        found_threat = True
                        break
                    eff = eng.data.effectiveness(mv.type, bp.types)
                    if eff > 1.0 and mv.is_damaging:
                        found_threat = True
                        break
                except Exception:
                    pass
            if found_threat:
                events.append(eng.event(E.ABILITY, bp,
                                        {"ability": "anticipation", "pokemon": bp.name}, side=side))
    # Unnerve: announce that foe cannot eat berries
    if a == "unnerve":
        foe = eng.active(foe_side)
        if not foe.fainted:
            events.append(eng.event(E.ABILITY, bp,
                                    {"ability": "unnerve", "pokemon": bp.name}, side=side))
    if a == "forecast":
        weather_changed(eng, events)
    # Air Balloon: activate ground immunity on switch-in
    if held(bp) == "air-balloon":
        bp.vol.air_balloon_active = True
        events.append(eng.event(E.ITEM_HELD, bp,
                                {"item": "air-balloon", "pokemon": bp.name,
                                 "floated": True}, side=side))


def check_white_herb(eng, bp, events) -> None:
    """White Herb: immediately clear all negative stat stages (used once)."""
    if held(bp) != "white-herb":
        return
    from ..data.models import STAGE_KEYS
    if not any(bp.stages.get(s, 0) < 0 for s in STAGE_KEYS):
        return
    bp.state.held_item = None
    on_item_consumed(bp, "white-herb")
    events.append(eng.event(E.ITEM_HELD, bp,
                            {"item": "white-herb", "pokemon": bp.name}))
    for s in STAGE_KEYS:
        if bp.stages.get(s, 0) < 0:
            bp.stages[s] = 0


def check_mental_herb(eng, bp, events) -> None:
    """Mental Herb: cures infatuation, encore, torment, disable, taunt,
    and heal block when they are active."""
    if held(bp) != "mental-herb":
        return
    v = bp.vol
    affected = (v.infatuated or v.encore_move is not None or v.tormented
                or v.disable_turns > 0 or v.taunt_turns > 0
                or v.heal_block_turns > 0)
    if not affected:
        return
    bp.state.held_item = None
    on_item_consumed(bp, "mental-herb")
    events.append(eng.event(E.ITEM_HELD, bp,
                            {"item": "mental-herb", "pokemon": bp.name}))
    v.infatuated = False
    v.encore_move = None
    v.encore_turns = 0
    v.tormented = False
    v.disable_turns = 0
    v.disabled_move = None
    v.taunt_turns = 0
    v.heal_block_turns = 0


def on_switch_out(bp, events, side, slot=None) -> None:
    if abil(bp) == "natural-cure" and bp.status:
        cured = bp.status
        bp.status = None
        events.append(Event(E.STATUS_CURED, side,
                            {"pokemon": bp.name, "status": cured,
                             "ability": "natural-cure"}, slot))
    if abil(bp) == "regenerator" and not bp.fainted:
        healed = bp.heal(max(1, bp.max_hp // 3))
        if healed:
            events.append(Event(E.ABILITY, side,
                                {"ability": "regenerator", "pokemon": bp.name}, slot))
            events.append(Event(E.HEAL, side,
                                {"pokemon": bp.name, "amount": healed,
                                 "remaining_hp": bp.current_hp}, slot))


def _unnerved(eng, bp) -> bool:
    """True if a foe with Unnerve is on the field, suppressing berry use."""
    return any(abil(foe) == "unnerve" for foe in foes(eng, bp))


def check_hp_berry(eng, bp, events) -> None:
    if _unnerved(eng, bp):
        return
    it = held(bp)
    if bp.fainted or it not in ("oran-berry", "sitrus-berry"):
        return
    if bp.current_hp * 2 <= bp.max_hp:
        bp.state.held_item = None
        on_item_consumed(bp, it)
        amount = 10 if it == "oran-berry" else max(1, bp.max_hp // 4)
        healed = bp.heal(amount)
        events.append(eng.event(E.ITEM_HELD, bp,
                                {"item": it, "pokemon": bp.name}))
        events.append(eng.event(E.HEAL, bp,
                                {"pokemon": bp.name, "amount": healed,
                                 "remaining_hp": bp.current_hp}))


def check_lum(eng, bp, events) -> None:
    if held(bp) != "lum-berry" or bp.fainted:
        return
    if bp.status or bp.vol.confusion_turns > 0:
        cured = bp.status or "confusion"
        bp.status = None
        bp.vol.confusion_turns = 0
        bp.vol.toxic_counter = 0
        bp.state.held_item = None
        on_item_consumed(bp, "lum-berry")
        events.append(eng.event(E.ITEM_HELD, bp,
                                {"item": "lum-berry", "pokemon": bp.name}))
        events.append(eng.event(E.STATUS_CURED, bp,
                                {"pokemon": bp.name, "status": cured}))


# Status berries: cure specific status on infliction
STATUS_BERRIES = {
    "cheri-berry":  "paralysis",
    "chesto-berry": "sleep",
    "pecha-berry":  "poison",
    "rawst-berry":  "burn",
    "aspear-berry": "freeze",
}


def check_status_berry(eng, bp, events) -> None:
    """Called after a non-volatile status is applied or confusion set.
    Cures specific status berries."""
    if bp.fainted or _unnerved(eng, bp):
        return
    it = held(bp)
    # Non-volatile status berries
    cures = STATUS_BERRIES.get(it)
    if cures and bp.status == cures:
        bp.status = None
        if cures == "toxic":
            bp.vol.toxic_counter = 0
        bp.state.held_item = None
        on_item_consumed(bp, it)
        events.append(eng.event(E.ITEM_HELD, bp,
                                {"item": it, "pokemon": bp.name}))
        events.append(eng.event(E.STATUS_CURED, bp,
                                {"pokemon": bp.name, "status": cures}))
        return
    # Persim Berry: cure confusion
    if it == "persim-berry" and bp.vol.confusion_turns > 0:
        bp.vol.confusion_turns = 0
        bp.state.held_item = None
        on_item_consumed(bp, "persim-berry")
        events.append(eng.event(E.ITEM_HELD, bp,
                                {"item": "persim-berry", "pokemon": bp.name}))
        events.append(eng.event(E.STATUS_CURED, bp,
                                {"pokemon": bp.name, "status": "confusion"}))


def end_of_turn(eng, side: str, bp, events) -> None:
    if bp.fainted:
        return
    it = held(bp)
    if it == "leftovers" and bp.current_hp < bp.max_hp:
        healed = bp.heal(max(1, bp.max_hp // 16))
        events.append(eng.event(E.ITEM_HELD, bp, {"item": "leftovers",
                                                    "pokemon": bp.name}, side=side))
        events.append(eng.event(E.HEAL, bp, {"pokemon": bp.name, "amount": healed,
                                               "remaining_hp": bp.current_hp}, side=side))
    # Black Sludge: heal Poison types, damage others
    elif it == "black-sludge" and not magic_guard(bp):
        if "poison" in bp.types:
            healed = bp.heal(max(1, bp.max_hp // 16))
            events.append(eng.event(E.ITEM_HELD, bp, {"item": "black-sludge",
                                                        "pokemon": bp.name}, side=side))
            events.append(eng.event(E.HEAL, bp, {"pokemon": bp.name, "amount": healed,
                                                   "remaining_hp": bp.current_hp}, side=side))
        else:
            dmg = max(1, bp.max_hp // 8)
            bp.take_damage(dmg)
            events.append(eng.event(E.ITEM_HELD, bp, {"item": "black-sludge",
                                                        "pokemon": bp.name}, side=side))
            events.append(eng.event(E.STATUS_DAMAGE, bp,
                                    {"pokemon": bp.name, "status": "black-sludge",
                                     "amount": dmg, "remaining_hp": bp.current_hp}, side=side))
            eng.announce_faint(bp, events)
    # Sticky Barb: holder takes 1/8 damage per turn
    if it == "sticky-barb" and not magic_guard(bp):
        dmg = max(1, bp.max_hp // 8)
        bp.take_damage(dmg)
        events.append(eng.event(E.ITEM_HELD, bp, {"item": "sticky-barb",
                                                    "pokemon": bp.name}, side=side))
        events.append(eng.event(E.STATUS_DAMAGE, bp,
                                {"pokemon": bp.name, "status": "sticky-barb",
                                 "amount": dmg, "remaining_hp": bp.current_hp}, side=side))
        eng.announce_faint(bp, events)
    check_hp_berry(eng, bp, events)
    check_flavor_berry(eng, bp, events)
    check_micle_berry(eng, bp, events)
    a = abil(bp)
    if a == "speed-boost":
        applied = bp.modify_stage("speed", 1)
        if applied:
            events.append(eng.event(E.ABILITY, bp, {"ability": "speed-boost",
                                                      "pokemon": bp.name}, side=side))
            events.append(eng.event(E.STAT_CHANGE, bp,
                                    {"pokemon": bp.name, "stat": "speed",
                                     "change": applied,
                                     "stage": bp.stages["speed"]}, side=side))
    # Ice Body: heal 1/16 in hail
    if a == "ice-body" and eng.weather == "hail":
        healed = bp.heal(max(1, bp.max_hp // 16))
        if healed:
            events.append(eng.event(E.ABILITY, bp, {"ability": "ice-body",
                                                      "pokemon": bp.name}, side=side))
            events.append(eng.event(E.HEAL, bp, {"pokemon": bp.name, "amount": healed,
                                                   "remaining_hp": bp.current_hp}, side=side))
    # Rain Dish: heal 1/16 in rain
    if a == "rain-dish" and eng.weather == "rain":
        healed = bp.heal(max(1, bp.max_hp // 16))
        if healed:
            events.append(eng.event(E.ABILITY, bp, {"ability": "rain-dish",
                                                      "pokemon": bp.name}, side=side))
            events.append(eng.event(E.HEAL, bp, {"pokemon": bp.name, "amount": healed,
                                                   "remaining_hp": bp.current_hp}, side=side))
    # Solar Power: take 1/8 chip in sun
    if a == "solar-power" and eng.weather == "sun" and not magic_guard(bp):
        dmg = max(1, bp.max_hp // 8)
        bp.take_damage(dmg)
        events.append(eng.event(E.ABILITY, bp, {"ability": "solar-power",
                                                  "pokemon": bp.name}, side=side))
        events.append(eng.event(E.WEATHER_DAMAGE, bp,
                                {"weather": "sun", "pokemon": bp.name,
                                 "amount": dmg, "remaining_hp": bp.current_hp}, side=side))
        eng.announce_faint(bp, events)
    # Dry Skin: heal 1/8 in rain, take 1/8 chip in sun
    if a == "dry-skin":
        if eng.weather == "rain":
            healed = bp.heal(max(1, bp.max_hp // 8))
            if healed:
                events.append(eng.event(E.ABILITY, bp, {"ability": "dry-skin",
                                                          "pokemon": bp.name}, side=side))
                events.append(eng.event(E.HEAL, bp, {"pokemon": bp.name,
                                                       "amount": healed,
                                                       "remaining_hp": bp.current_hp}, side=side))
        elif eng.weather == "sun" and not magic_guard(bp):
            dmg = max(1, bp.max_hp // 8)
            bp.take_damage(dmg)
            events.append(eng.event(E.ABILITY, bp, {"ability": "dry-skin",
                                                      "pokemon": bp.name}, side=side))
            events.append(eng.event(E.WEATHER_DAMAGE, bp,
                                    {"weather": "sun", "pokemon": bp.name,
                                     "amount": dmg, "remaining_hp": bp.current_hp}, side=side))
            eng.announce_faint(bp, events)
    # Shed Skin: 33% chance to cure status each turn
    if a == "shed-skin" and bp.status and not bp.fainted:
        if eng.rng.randint(1, 3) == 1:
            cured = bp.status
            bp.status = None
            bp.vol.toxic_counter = 0
            events.append(eng.event(E.ABILITY, bp, {"ability": "shed-skin",
                                                      "pokemon": bp.name}, side=side))
            events.append(eng.event(E.STATUS_CURED, bp,
                                    {"pokemon": bp.name, "status": cured,
                                     "ability": "shed-skin"}, side=side))
    # Hydration: cure status in rain each turn
    if a == "hydration" and bp.status and eng.weather == "rain" and not bp.fainted:
        cured = bp.status
        bp.status = None
        bp.vol.toxic_counter = 0
        events.append(eng.event(E.ABILITY, bp, {"ability": "hydration",
                                                  "pokemon": bp.name}, side=side))
        events.append(eng.event(E.STATUS_CURED, bp,
                                {"pokemon": bp.name, "status": cured,
                                 "ability": "hydration"}, side=side))
    # Healer: 30% chance to cure the partner's status
    if a == "healer" and ally(bp) is not None and ally(bp).status \
            and eng.rng.randint(1, 100) <= 30:
        mate = ally(bp)
        cured, mate.status, mate.vol.toxic_counter = mate.status, None, 0
        events.append(eng.event(E.ABILITY, bp, {"ability": "healer",
                                                "pokemon": bp.name}, side=side))
        events.append(eng.event(E.STATUS_CURED, mate, {"pokemon": mate.name,
                                                       "status": cured}))
    # Harvest: an eaten berry grows back, half the time (always in sun)
    if a == "harvest" and not bp.state.held_item \
            and (bp.vol.last_used_item or "").endswith("-berry") \
            and (eng.weather == "sun" or eng.rng.randint(1, 2) == 1):
        bp.state.held_item = bp.vol.last_used_item
        events.append(eng.event(E.ABILITY, bp, {
            "ability": "harvest", "pokemon": bp.name,
            "item_back": bp.state.held_item}, side=side))
    # Bad Dreams: sleeping foes lose 1/8
    if a == "bad-dreams":
        for foe in foes(eng, bp):
            if foe.status != "sleep" or magic_guard(foe):
                continue
            dmg = max(1, foe.max_hp // 8)
            foe.take_damage(dmg)
            events.append(eng.event(E.ABILITY, bp, {
                "ability": "bad-dreams", "pokemon": bp.name}, side=side))
            events.append(eng.event(E.STATUS_DAMAGE, foe, {
                "pokemon": foe.name, "status": "bad-dreams", "amount": dmg,
                "remaining_hp": foe.current_hp}))
            eng.announce_faint(foe, events)
    # Slow Start wears off after five turns
    if bp.vol.slow_start > 0:
        bp.vol.slow_start -= 1
        if bp.vol.slow_start == 0:
            events.append(eng.event(E.ABILITY, bp, {
                "ability": "slow-start", "pokemon": bp.name, "over": True},
                side=side))
    # Zen Mode: another form at half HP or less
    zen = a == "zen-mode" and bp.current_hp * 2 <= bp.max_hp
    if zen != bp.vol.zen and not bp.fainted:
        bp.vol.zen, bp.vol.stats = zen, None
        if zen:
            s = bp.state
            bp.vol.stats = calc_all_stats(ZEN_STATS, s.ivs, s.evs, s.level,
                                          bp.data.natures[s.nature.lower()])
            bp.vol.stats["hp"] = s.max_hp
        events.append(eng.event(E.ABILITY, bp, {
            "ability": "zen-mode", "pokemon": bp.name, "zen": zen}, side=side))
    # Moody: +2 one random stat, -1 another random stat each turn
    if a == "moody" and not bp.fainted:
        from ..data.models import STAGE_KEYS
        raise_stat = eng.rng.choice(STAGE_KEYS)
        lower_pool = [s for s in STAGE_KEYS if s != raise_stat]
        lower_stat = eng.rng.choice(lower_pool)
        events.append(eng.event(E.ABILITY, bp, {"ability": "moody",
                                                  "pokemon": bp.name}, side=side))
        for stat, change in ((raise_stat, 2), (lower_stat, -1)):
            applied = bp.modify_stage(stat, change)
            if applied:
                events.append(eng.event(E.STAT_CHANGE, bp,
                                        {"pokemon": bp.name, "stat": stat,
                                         "change": applied,
                                         "stage": bp.stages[stat]}, side=side))
    # Flame Orb: apply burn at end of turn if no status
    if held(bp) == "flame-orb" and not bp.status and not bp.fainted:
        from .moves import apply_status
        apply_status(eng, bp, "burn", events)
    # Toxic Orb: apply toxic at end of turn if no status
    if held(bp) == "toxic-orb" and not bp.status and not bp.fainted:
        from .moves import apply_status
        apply_status(eng, bp, "toxic", events)
    # Yawn counter
    if bp.vol.yawn_turns > 0 and not bp.fainted:
        bp.vol.yawn_turns -= 1
        if bp.vol.yawn_turns == 0:
            from .moves import apply_status
            apply_status(eng, bp, "sleep", events)
    # Magnet Rise countdown
    if bp.vol.magnet_rise_turns > 0:
        bp.vol.magnet_rise_turns -= 1
    # Perish Song countdown
    if bp.vol.perish_count > 0 and not bp.fainted:
        bp.vol.perish_count -= 1
        events.append(eng.event(E.ABILITY, bp, {"ability": "perish-song",
                                                  "pokemon": bp.name,
                                                  "count": bp.vol.perish_count}, side=side))
        if bp.vol.perish_count == 0:
            bp.take_damage(bp.current_hp)
            eng.announce_faint(bp, events)
    # Nightmare damage: sleeping + nightmare -> 1/4 HP damage
    if bp.status == "sleep" and bp.vol.nightmare and not bp.fainted:
        if not magic_guard(bp):
            dmg = max(1, bp.max_hp // 4)
            bp.take_damage(dmg)
            events.append(eng.event(E.STATUS_DAMAGE, bp,
                                    {"pokemon": bp.name, "status": "nightmare",
                                     "amount": dmg, "remaining_hp": bp.current_hp}, side=side))
            eng.announce_faint(bp, events)


def on_absorb_raise(eng, side: str, defender, move, events) -> None:
    """Handle absorb-and-raise abilities (motor-drive, lightning-rod, sap-sipper,
    storm-drain). Called from execute_move when immunity_or_absorb returns 'absorb-raise'."""
    a = abil(defender)
    events.append(eng.event(E.ABILITY, defender,
                            {"ability": a, "pokemon": defender.name}, side=side))
    stat_to_raise = None
    if a in ABSORB_RAISE:
        _, stat_to_raise, amt = ABSORB_RAISE[a]
    elif a == "storm-drain":
        stat_to_raise, amt = "special_attack", 1
    if stat_to_raise:
        applied = defender.modify_stage(stat_to_raise, amt)
        if applied:
            events.append(eng.event(E.STAT_CHANGE, defender,
                                    {"pokemon": defender.name, "stat": stat_to_raise,
                                     "change": applied,
                                     "stage": defender.stages[stat_to_raise]}, side=side))


def on_flash_fire(eng, side: str, defender, move, events) -> None:
    """Handle Flash Fire: immune to fire, activates boost."""
    defender.vol.flash_fire_active = True
    events.append(eng.event(E.ABILITY, defender,
                            {"ability": "flash-fire", "pokemon": defender.name}, side=side))
    events.append(eng.event(E.MOVE_IMMUNE, defender, {"pokemon": defender.name}, side=side))


def on_dry_skin_fire(eng, defender, total_dmg: int, events) -> None:
    """Dry Skin takes extra 25% damage on fire hit (applied after damage)."""
    if abil(defender) == "dry-skin" and not magic_guard(defender):
        side = eng.side_of(defender)
        extra = max(1, defender.max_hp // 4)
        defender.take_damage(extra)
        events.append(eng.event(E.ABILITY, defender,
                                {"ability": "dry-skin", "pokemon": defender.name}, side=side))
        events.append(eng.event(E.DAMAGE, defender,
                                {"pokemon": defender.name, "amount": extra,
                                 "remaining_hp": defender.current_hp,
                                 "max_hp": defender.max_hp,
                                 "crit": False, "effectiveness": 1.0}, side=side))
        eng.announce_faint(defender, events)


def on_defiant_competitive(eng, holder, stat: str, change: int,
                           from_foe: bool, events) -> None:
    """Defiant/Competitive: when holder's stat is lowered by foe -> +2 Atk/SpAtk."""
    if not from_foe or change >= 0:
        return
    a = abil(holder)
    if a == "defiant":
        raise_stat = "attack"
    elif a == "competitive":
        raise_stat = "special_attack"
    else:
        return
    applied = holder.modify_stage(raise_stat, 2)
    if applied:
        side = eng.side_of(holder)
        events.append(eng.event(E.ABILITY, holder,
                                {"ability": a, "pokemon": holder.name}, side=side))
        events.append(eng.event(E.STAT_CHANGE, holder,
                                {"pokemon": holder.name, "stat": raise_stat,
                                 "change": applied,
                                 "stage": holder.stages[raise_stat]}, side=side))
