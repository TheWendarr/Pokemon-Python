"""Breeding by Gen 4's rules: who gets along, and what the egg inherits.

Pure functions on PokemonState; pkmn/game/raising.py runs the Day Care.
"""
from __future__ import annotations

from ..data.models import STAT_KEYS
from .pokemon import PokemonState

EGG_CHECK = 255                 # steps between two chances of an egg
CYCLE_STEPS = 255               # steps in a hatch cycle
HATCH_FRIENDSHIP = 120
WARM = {"flame-body", "magma-armor"}     # abilities that halve hatching

POWER_ITEMS = {"power-weight": "hp", "power-bracer": "attack",
               "power-belt": "defense", "power-lens": "special_attack",
               "power-band": "special_defense", "power-anklet": "speed"}
# Babies that only come if a parent holds this; else the next stage does.
INCENSE = {"wynaut": "lax-incense", "azurill": "sea-incense",
           "mantyke": "wave-incense", "munchlax": "full-incense",
           "mime-jr": "odd-incense", "bonsly": "rock-incense",
           "happiny": "luck-incense", "budew": "rose-incense",
           "chingling": "pure-incense"}
# Mothers whose eggs may hold the male species that goes with them.
SIBLINGS = {"nidoran-f": ("nidoran-f", "nidoran-m"),
            "illumise": ("illumise", "volbeat")}


def is_ditto(mon) -> bool:
    return "ditto" in mon.species.egg_groups


def compatibility(a, b) -> int:
    """Chance in percent of an egg at each check; 0: never."""
    ga, gb = set(a.species.egg_groups), set(b.species.egg_groups)
    if a.egg or b.egg or "no-eggs" in ga | gb or not ga or not gb:
        return 0
    if is_ditto(a) or is_ditto(b):
        if is_ditto(a) and is_ditto(b):
            return 0
    elif not ga & gb or {a.gender, b.gender} != {"male", "female"}:
        return 0
    same, met = a.species_id == b.species_id, a.ot != b.ot
    return (50 if same else 20) + (20 if met and same else 30 if met else 0)


def parents(a, b) -> tuple:
    """(mother, father). Ditto takes whichever part is missing; the
    species comes from the other one either way."""
    if is_ditto(a) or is_ditto(b):
        ditto, mon = (a, b) if is_ditto(a) else (b, a)
        return (ditto, mon) if mon.gender == "male" else (mon, ditto)
    return (a, b) if a.gender == "female" else (b, a)


def _before(data) -> dict:
    """{species: what it evolves from}, worked out once per dataset."""
    out = getattr(data, "_evolves_from", None)
    if out is None:
        out = {}
        for sid in data.all_species_ids():
            for way in data.species(sid).evolves_to:
                to = way if isinstance(way, str) else way.get("species")
                out.setdefault(to, sid)
        data._evolves_from = out
    return out


def egg_species(a, b, data, rng) -> str:
    mother, father = parents(a, b)
    source = father if is_ditto(mother) else mother
    if source.species_id == "manaphy":
        return "phione"
    before, sid = _before(data), source.species_id
    while sid in before:
        first = before[sid]
        need = INCENSE.get(first)
        if need and need not in (a.held_item, b.held_item):
            break
        sid = first
    return rng.choice(SIBLINGS[sid]) if sid in SIBLINGS else sid


def inherited_moves(child, mother, father, data) -> list[str]:
    """Moves of a newborn, oldest first; it keeps the last four."""
    ls = child.learnset
    moves = child.level_up_moves(1)
    knows = [{s.move_id for s in p.moves} for p in (mother, father)]

    def add(names):
        for m in names:
            if data.has_move(m):
                if m in moves:
                    moves.remove(m)
                moves.append(m)
    if not is_ditto(mother) and not is_ditto(father):
        add([e.move for e in ls.get("level_up", [])
             if e.level > 1 and e.move in knows[0] & knows[1]])
    if not is_ditto(father):
        for kind in ("machine", "egg"):
            add([s.move_id for s in father.moves
                 if s.move_id in ls.get(kind, ())])
    if child.id == "pichu" and "light-ball" in (mother.held_item,
                                                father.held_item):
        add(["volt-tackle"])
    return moves[-4:]


def inherited_ivs(a, b, rng) -> dict:
    """Three IVs come from the parents. A Power item passes its own on."""
    out = {}
    for p in rng.sample((a, b), 2):
        stat = POWER_ITEMS.get(p.held_item)
        if stat and not out:
            out[stat] = p.ivs[stat]
    rest = [s for s in STAT_KEYS if s not in out]
    for stat in rng.sample(rest, 3 - len(out)):
        out[stat] = rng.choice((a, b)).ivs[stat]
    return out


def make_egg(a, b, data, rng) -> PokemonState:
    mother, father = parents(a, b)
    sid = egg_species(a, b, data, rng)
    child = data.species(sid)
    nature = None
    keeper = father if is_ditto(father) and father.held_item == "everstone" \
        else mother                     # the mother's nature, or Ditto's
    if keeper.held_item == "everstone" and rng.random() < 0.5:
        nature = keeper.nature
    return as_egg(PokemonState.generate(
        data, sid, 1, ivs=inherited_ivs(a, b, rng), nature=nature,
        moves=inherited_moves(child, mother, father, data) or None, rng=rng))


def as_egg(mon) -> PokemonState:
    """Put a creature back into its egg."""
    mon.egg = max(1, mon.species.hatch_cycles * CYCLE_STEPS)
    mon.friendship = HATCH_FRIENDSHIP
    mon.current_hp = 0
    return mon


def hatch(mon) -> None:
    mon.egg = 0
    mon.current_hp = mon.max_hp


def warm_steps(party) -> int:
    """How far one step brings the party's eggs."""
    return 2 if any(m.ability in WARM and not m.egg for m in party) else 1
