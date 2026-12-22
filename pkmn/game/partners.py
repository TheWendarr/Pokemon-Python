"""Someone who fights at the player's side: the script command `partner`
has them join, and a `battle` step can bring one for that battle alone.

    {"name": "Cheryl", "party": "chansey:16", "items": "potion:2",
     "heal": true}

While they are along (`GameState.partner`) they walk behind the player
(follower.py) in the walk sheet `sprite` and say `talk` when spoken to, wild Pokemon come in pairs,
trainers on the map are fought two on two, and with `heal` the player's
party is restored after every battle. They command their own Pokemon, which
are always fresh, and the player loses when their own party is out.
"""
from __future__ import annotations

import random

KEYS = {"name", "party", "items", "heal", "ai", "style", "sprite", "talk"}


def of_step(step: dict, state) -> dict | None:
    """Who joins a scripted battle: `partner` is an entry as above, or true
    for whoever is along already."""
    who = step.get("partner")
    return (state.partner or None) if who is True else (who or None)


def team(partner: dict, data) -> list:
    """Their Pokemon: the same ones every time."""
    from .script import parse_party
    return parse_party(partner["party"], data,
                       random.Random(f"partner:{partner.get('name')}"))
