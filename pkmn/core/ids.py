"""Shared identifiers: the one place that names statuses, volatile
conditions and field-move capabilities.

The battle engine, the UI tables and the content linter import these
instead of retyping strings, so a mismatch (the engine saying `toxic`
while a label table only knows `bad-poison`) fails a test rather than
silently drawing nothing.

They are `str` enums: each member compares and hashes equal to its value,
so saves, JSON content and existing string comparisons keep working.
"""
from __future__ import annotations

from enum import Enum


class Status(str, Enum):
    """Major (non-volatile) status conditions, as the battle engine
    stores them on a creature."""
    BURN = "burn"
    POISON = "poison"
    TOXIC = "toxic"            # badly poisoned
    PARALYSIS = "paralysis"
    SLEEP = "sleep"
    FREEZE = "freeze"

    def __str__(self) -> str:
        return self.value


# Other spellings found in data or older content, read as the canonical name.
STATUS_ALIASES: dict[str, Status] = {
    "bad-poison": Status.TOXIC,
    "bad_poison": Status.TOXIC,
    "par": Status.PARALYSIS,
    "slp": Status.SLEEP,
    "frz": Status.FREEZE,
    "brn": Status.BURN,
    "psn": Status.POISON,
    "tox": Status.TOXIC,
}


def status_id(name: str | None) -> Status | None:
    """The canonical Status for any known spelling, or None."""
    if not name:
        return None
    key = str(name).lower()
    try:
        return Status(key)
    except ValueError:
        return STATUS_ALIASES.get(key)


class Volatile(str, Enum):
    """Volatile conditions the presentation layer animates."""
    CONFUSION = "confusion"
    CURSE = "curse"

    def __str__(self) -> str:
        return self.value


class Capability(str, Enum):
    """Reserved state flags the overworld reads as field-move abilities.
    Content grants them like any flag: {"set_flag": "can_cut"}."""
    SURF = "can_surf"              # ride water tiles
    CUT = "can_cut"                # clear cuttable obstacles
    STRENGTH = "can_strength"      # push boulder objects
    ROCK_SMASH = "can_rock_smash"  # break rock_smash obstacles
    FLASH = "can_flash"            # light dark caves, fewer encounters
    WATERFALL = "can_waterfall"    # climb waterfall tiles while surfing
    DIVE = "can_dive"              # dive into / out of underwater tiles
    FLY = "can_fly"                # open the Town Map to fly
    HEADBUTT = "can_headbutt"      # headbutt trees for encounters
    ROCK_CLIMB = "can_rock_climb"  # scale rock_climb walls
    WHIRLPOOL = "can_whirlpool"    # cross whirlpool tiles while surfing
    DEFOG = "can_defog"            # see through fog
    BIKE = "can_bike"              # ride without holding a Bicycle item

    def __str__(self) -> str:
        return self.value
