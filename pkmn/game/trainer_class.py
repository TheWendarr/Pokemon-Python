"""Trainer classes: what every Youngster or Gym Leader has in common.

    "trainer_classes": {
        "gym-leader": {"title": "Leader", "style": "setup", "prize": 120,
                       "items": "hyper-potion:2", "music": "battle_leader",
                       "leader": true}}

in game.json. A trainer on a map, or a `battle` step in a script, names one
with `trainer_class`; whatever the trainer gives itself wins.

    title      goes in front of the name in battle
    sprite     walk sheet, for trainers on a map without their own
    portrait   battle picture (default: the one that goes with the sprite)
    ai, style  how they fight (contract.TRAINER_AI, TRAINER_STYLES); a class
               with a style is smart unless it says otherwise
    items      what they use in battle
    prize      money per level of the last Pokemon in the party
    music, victory   songs
    last_music       takes over from `music` with the last Pokemon sent out
    leader     true: Pokemon sent against them grow fonder of the player
"""
from __future__ import annotations

KEYS = {"title", "sprite", "portrait", "ai", "style", "items", "prize",
        "music", "last_music", "victory", "leader"}
PRIZE = 100                     # for a trainer whose class has no `prize`


def known(manifest: dict) -> dict:
    return manifest.get("trainer_classes") or {}


def fill(game, battle: dict) -> dict:
    """A `battle` step with the gaps filled in from its class. The result
    names no class any more, so filling twice does no harm."""
    from .script import party_entries
    out = dict(battle)
    cls = known(game.manifest).get(out.pop("trainer_class", None)) or {}
    for k in ("ai", "style", "items", "music", "last_music", "victory",
              "leader"):
        if cls.get(k) and not out.get(k):
            out[k] = cls[k]
    if not (out.get("portrait") or out.get("sprite")):
        out["portrait"] = cls.get("portrait") or cls.get("sprite") or ""
    if out.get("style") and not out.get("ai"):
        out["ai"] = "smart"
    if cls.get("title") and out.get("trainer"):
        out["trainer"] = f"{cls['title']} {out['trainer']}"
    if cls.get("prize") and out.get("prize") is None:
        last = party_entries(out["party"])[-1]
        out["prize"] = int(cls["prize"]) * int(last.get("level", 5))
    elif "prize" in out and out["prize"] is None:
        out["prize"] = PRIZE
    return out
