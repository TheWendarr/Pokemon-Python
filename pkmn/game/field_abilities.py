"""What abilities do outside battle: the one of the first Pokemon in the
party changes which wild Pokemon appear, how often and what they are like,
and some find things after a fight. All of it only with the setting
`field_abilities`.
"""
from __future__ import annotations

LURES = {"illuminate", "arena-trap", "no-guard"}      # twice as many
WARDS = {"stench", "white-smoke", "quick-feet"}       # half as many
WEATHER_WARDS = {"sand-veil": ("sandstorm",),
                 "snow-cloak": ("hail", "blizzard", "snow", "diamond-dust")}
ATTRACT_TYPE = {"static": "electric", "magnet-pull": "steel"}
STRONG = {"hustle", "pressure", "vital-spirit"}       # the highest levels
SCARE = {"intimidate", "keen-eye"}                    # keep the weak away
SCARE_GAP = 5
FISHERS = {"sticky-hold", "suction-cups"}

PICKUP_CHANCE = 0.1
PICKUP_ODDS = (30, 10, 10, 10, 10, 10, 10, 4, 4, 1, 1)
# Nine common finds and two rare ones: a window onto these lists that moves
# up one place every ten levels.
PICKUP = ("potion", "antidote", "super-potion", "great-ball", "repel",
          "escape-rope", "full-heal", "hyper-potion", "ultra-ball", "revive",
          "rare-candy", "sun-stone", "moon-stone", "heart-scale",
          "full-restore", "max-revive", "pp-up", "max-elixir")
PICKUP_RARE = ("hyper-potion", "nugget", "kings-rock", "full-restore",
               "ether", "white-herb", "elixir", "leftovers", "leftovers",
               "leftovers", "leftovers")


def on(game) -> bool:
    return bool(game.setting("field_abilities", False))


def lead(game) -> str:
    """The ability that counts: of the first in the party, fainted or not."""
    party = game.state.party
    return party[0].ability if on(game) and party and not party[0].egg else ""


def steps_per_encounter(game, chance: int, weather: str | None) -> int:
    """`chance` (1 in N steps) as the lead's ability changes it."""
    a = lead(game)
    if a in LURES:
        return max(1, chance // 2)
    if a in WARDS or weather in WEATHER_WARDS.get(a, ()):
        return chance * 2
    return chance


def bite_chance(game, chance: float) -> float:
    return min(1.0, chance * 2) if lead(game) in FISHERS else chance


def narrow(game, table: list) -> list:
    """Static and Magnet Pull: half the time, only their own type."""
    kind = ATTRACT_TYPE.get(lead(game))
    if kind:
        data = game.state.data
        own = [s for s in table if kind in data.species(s["species"]).types]
        if own and game.state.rng.random() < 0.5:
            return own
    return table


def level(game, slot: dict, lvl: int) -> int:
    if lead(game) in STRONG and game.state.rng.random() < 0.5:
        return int(slot["max"])
    return lvl


def scared_off(game, lvl: int) -> bool:
    return lead(game) in SCARE and lvl <= game.state.party[0].level - SCARE_GAP \
        and game.state.rng.random() < 0.5


def traits(game, species: str) -> dict:
    """Nature and gender the lead passes on to a wild Pokemon."""
    a, rng = lead(game), game.state.rng
    if a == "synchronize" and rng.random() < 0.5:
        return {"nature": game.state.party[0].nature}
    if a == "cute-charm":
        want = {"male": "female", "female": "male"}.get(
            game.state.party[0].gender)
        if want and 0 < game.state.data.species(species).gender_rate < 8 \
                and rng.random() < 2 / 3:
            return {"gender": want}
    return {}


def find_items(game) -> list:
    """After a battle, Pickup and Honey Gather put something in empty
    hands. Returns [(creature, item id)]."""
    if not on(game):
        return []
    rng, out = game.state.rng, []
    for m in game.state.party:
        if m.egg or m.held_item:
            continue
        tier, found = min(9, (m.level - 1) // 10), None
        if m.ability == "pickup" and rng.random() < PICKUP_CHANCE:
            window = PICKUP[tier:tier + 9] + PICKUP_RARE[tier:tier + 2]
            found = rng.choices(window, PICKUP_ODDS)[0]
        elif m.ability == "honey-gather" and rng.random() < 0.05 * (tier + 1):
            found = "honey"
        if found and game.state.data.item(found):
            m.held_item = found
            out.append((m, found))
    return out

