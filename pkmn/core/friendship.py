"""How friendship rises and falls (Gen 4's table).

Each event changes it by an amount that depends on how close the creature
already is: below 100, 100-199, and 200 up.
"""
from __future__ import annotations

EVENTS: dict[str, tuple[int, int, int]] = {
    "level_up":     (5, 3, 2),
    "walk":         (1, 1, 1),         # every STEPS steps
    "vitamin":      (5, 3, 2),
    "ev_berry":     (10, 5, 2),
    "leader":       (3, 2, 1),         # sent against a gym leader
    "tm":           (1, 1, 0),
    "faint":        (-1, -1, -1),
    "faint_outclassed": (-5, -5, -10),  # by a foe 30 or more levels up
    "energy-powder": (-5, -5, -10),
    "heal-powder":  (-5, -5, -10),
    "energy-root":  (-10, -10, -15),
    "revival-herb": (-15, -15, -20),
}
STEPS = 128


def change(mon, event: str) -> int:
    """Apply an event; returns the difference it made."""
    tier = 0 if mon.friendship < 100 else 1 if mon.friendship < 200 else 2
    by = EVENTS[event][tier]
    if by > 0:
        if mon.ball == "luxury-ball":
            by += 1
        if mon.held_item == "soothe-bell":
            by = by * 3 // 2
    before = mon.friendship
    mon.friendship = max(0, min(255, before + by))
    return mon.friendship - before
