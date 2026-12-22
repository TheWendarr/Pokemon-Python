"""Whether a Pokemon from another trainer does as it is told.

One above the level your badges command may use another move, fall asleep,
hurt itself or loaf about instead: the further above, the more often.
"""
from __future__ import annotations

# Highest level that always obeys, by the number of badges; with more
# badges than there are entries, everyone does.
CAPS = (10, 10, 30, 30, 50, 50, 70, 70)
LOAFING = ("{} won't obey!", "{} turned away!", "{} is loafing around!",
           "{} pretended not to notice!")


def cap(setting, badges: int) -> int | None:
    """The level that obeys, for the setting `obedience`: true for the
    usual caps or a list of the game's own. None: no limit."""
    if not setting:
        return None
    caps = CAPS if setting is True else tuple(setting)
    return int(caps[badges]) if badges < len(caps) else None


def decide(level: int, top: int, rng, *, can_sleep: bool) -> str:
    """"obey", "other" (another move), "nap", "hurt" or "loaf"."""
    if level <= top or rng.randrange(level + top) < top:
        return "obey"
    if rng.randrange(level + top) < top:
        return "other"
    over, roll = level - top, rng.randrange(256)
    if roll < over and can_sleep:
        return "nap"
    return "hurt" if over <= roll < 2 * over else "loaf"
