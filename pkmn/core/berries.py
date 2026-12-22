"""Berry plots: how a planted berry grows, dries out and is picked.

A plot is a small dict that goes straight into the save:

    {"berry": "oran-berry", "t": planted at, "w": last watered at,
     "dry": hours spent dry before that, "mulch": "growth-mulch"}

Times are hours on the console clock. A berry passes through four stages
of `hours` each, stays ripe for four more, then drops and grows again
from a sprout; after REGROWS rounds the plot is empty. Every hour the
soil is dry costs one berry, down to two.
"""
from __future__ import annotations

from dataclasses import dataclass

STAGES = ("planted", "sprout", "growing", "bloom", "ripe")
RIPE = 4
REGROWS = 9
# mulch: (growth time, drying speed, time ripe, regrows), each a factor
MULCH = {"growth-mulch": (0.75, 1.5, 1, 1), "damp-mulch": (1.5, 0.5, 1, 1),
         "stable-mulch": (1, 1, 1.5, 1), "gooey-mulch": (1, 1, 1, 1.5)}


@dataclass(frozen=True)
class Growth:
    stage: int            # index into STAGES
    dry: bool
    yields: int


def plant(berry: str, now: float, mulch: str = "") -> dict:
    return {"berry": berry, "t": now, "w": now, "dry": 0.0, "mulch": mulch}


def grown(plot: dict, info: dict, now: float) -> Growth | None:
    """The plot's state at `now`; None when nothing is left in it."""
    if not plot or not plot.get("berry"):
        return None
    grow, drying, stay, again = MULCH.get(plot.get("mulch"), (1, 1, 1, 1))
    stage_h = max(0.01, info["hours"] * grow)
    age = max(0.0, now - plot["t"]) / stage_h          # in stages
    first, ripe_for = RIPE, RIPE * stay
    if age < first + ripe_for:
        stage = min(RIPE, int(age))
    else:                                    # dropped: rounds from a sprout
        age -= first + ripe_for
        rounds, age = divmod(age, (RIPE - 1) + ripe_for)
        if rounds >= int(REGROWS * again):
            return None
        stage = min(RIPE, 1 + int(age))
    ripe_at = plot["t"] + first * stage_h
    lasts = 100 / (info["dryness"] * drying)           # hours one watering lasts
    dry_for = max(0.0, min(now, ripe_at) - plot["w"] - lasts)
    lost = int(plot.get("dry", 0.0) + dry_for)
    return Growth(stage, stage < RIPE and now - plot["w"] > lasts,
                  max(2, info["harvest"] - lost))


def water(plot: dict, info: dict, now: float) -> None:
    drying = MULCH.get(plot.get("mulch"), (1, 1, 1, 1))[1]
    lasts = 100 / (info["dryness"] * drying)
    plot["dry"] = plot.get("dry", 0.0) + max(0.0, now - plot["w"] - lasts)
    plot["w"] = now
