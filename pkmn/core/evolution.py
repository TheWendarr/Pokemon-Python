"""When a creature evolves, and into what.

A species' `evolves_to` lists the ways it can evolve. Each is a dict with
`species` and `trigger` ("level-up", "use-item", "trade" or "shed") plus
the conditions that must all hold:

    level        at least this level
    item         the item used on it (trigger "use-item")
    friendship   at least this friendship
    beauty       at least this Beauty condition
    time         "day" or "night"
    gender       "male" or "female"
    held_item    holding this item (used up by evolving)
    move         knowing this move
    party        a creature of this species is in the party
    site         the map's `evolution_site`: "moss", "ice" or "magnetic"
    stats        Attack against Defense: "attack", "defense" or "equal"
    personality  0 or 1, fixed when the creature is created (Wurmple)
    trade_for    traded for a creature of this species

A level-up way with no condition at all never happens, so a hole in the
data can't evolve something at its next level.
"""
from __future__ import annotations

from dataclasses import dataclass

SITES = ("moss", "ice", "magnetic")
CONDITIONS = {"level", "item", "friendship", "beauty", "time", "gender",
              "held_item", "move", "party", "site", "stats", "personality",
              "trade_for"}
KEYS = CONDITIONS | {"species", "trigger"}


@dataclass(frozen=True)
class Surroundings:
    """What evolving can depend on besides the creature itself."""
    time: str = "day"                 # "day" or "night"
    site: str = ""                    # the map's evolution_site
    party: tuple = ()                 # species ids in the party


NOWHERE = Surroundings()


def _met(way: dict, mon, around: Surroundings) -> bool:
    if way.get("level") and mon.level < int(way["level"]):
        return False
    if way.get("friendship") and mon.friendship < int(way["friendship"]):
        return False
    if way.get("beauty") and mon.contest.get("beauty", 0) < int(way["beauty"]):
        return False
    if way.get("time") and way["time"] != around.time:
        return False
    if way.get("gender") and way["gender"] != mon.gender:
        return False
    if way.get("held_item") and way["held_item"] != mon.held_item:
        return False
    if way.get("move") and mon.move_slot(way["move"]) is None:
        return False
    if way.get("party") and way["party"] not in around.party:
        return False
    if way.get("site") and way["site"] != around.site:
        return False
    if way.get("stats"):
        a, d = mon.stats["attack"], mon.stats["defense"]
        if way["stats"] != ("attack" if a > d else
                            "defense" if d > a else "equal"):
            return False
    if way.get("personality") is not None \
            and int(way["personality"]) != personality(mon):
        return False
    return True


def personality(mon) -> int:
    """0 or 1, decided by the IVs it was created with."""
    return sum(mon.ivs.values()) % 2


def _ways(mon, trigger: str) -> list[dict]:
    ways = [w for w in mon.species.evolves_to
            if isinstance(w, dict) and w.get("trigger") == trigger]
    # a special place wins over what the creature could do anywhere
    return sorted(ways, key=lambda w: not w.get("site"))


def by_level(mon, around: Surroundings | None = None) -> str | None:
    """The species it becomes on gaining a level now, if any."""
    if mon.held_item == "everstone":
        return None
    for way in _ways(mon, "level-up"):
        if any(way.get(k) is not None for k in CONDITIONS) \
                and _met(way, mon, around or NOWHERE):
            return way["species"]
    return None


def by_item(mon, item_id: str, around: Surroundings | None = None) -> str | None:
    """The species it becomes when `item_id` is used on it, if any."""
    for way in _ways(mon, "use-item"):
        if way.get("item") == item_id and _met(way, mon, around or NOWHERE):
            return way["species"]
    return None


def by_trade(mon, traded_for: str | None = None) -> str | None:
    """The species it becomes on being traded (for `traded_for`), if any."""
    if mon.held_item == "everstone":
        return None
    for way in _ways(mon, "trade"):
        if way.get("trade_for") and way["trade_for"] != traded_for:
            continue
        if _met(way, mon, NOWHERE):
            return way["species"]
    return None


def shed(mon) -> str | None:
    """The species left behind when this one evolves (Nincada's shell)."""
    return next((w["species"] for w in _ways(mon, "shed")), None)


def item_spent(mon, target: str) -> bool:
    """Does evolving into `target` use up the held item?"""
    return bool(mon.held_item) and any(
        isinstance(w, dict) and w.get("species") == target
        and w.get("held_item") == mon.held_item
        for w in mon.species.evolves_to)


def ability_after(mon, new_species) -> str:
    """The ability in the same slot of the evolved species."""
    old, new = list(mon.species.abilities), list(new_species.abilities)
    if not new or mon.ability in new:
        return mon.ability
    if mon.ability not in old:
        return new[0]
    i = old.index(mon.ability)
    if i and i == len(old) - 1:
        return new[-1]
    return new[min(i, max(0, len(new) - 2))]
