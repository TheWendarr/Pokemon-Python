"""A tiny DSL for writing scripts.json in Python.

    from pkmn.kit.story import say, flag, if_flag, battle, mon

    S["elder"] = [if_flag("met_elder",
                          [say("ELDER: Off you go, then.")],
                          [say("ELDER: You're the new one?", "Welcome."),
                           flag("met_elder")])]

Each helper returns the plain dict or list the event VM reads
(AUTHORING.md, "Scripts"), so a script can mix helpers and raw steps.

`POS` maps (map, marker) to a tile; a build fills it from its Region
(`POS.update(region.positions())`) so `warp_to` can name places instead
of hard-coding coordinates.
"""
from __future__ import annotations

import json


# ── steps ────────────────────────────────────────────────────────────
def say(*pages):
    """One dialog box per page."""
    return {"say": "|".join(pages)}


def flag(f):
    return {"set_flag": f}


def if_flag(f, then, else_=None):
    return {"if_flag": f, "then": list(then), "else": list(else_ or [])}


def when(cond, *steps):
    return {"when": cond, "do": list(steps)}


def pages(*ps):
    """An NPC whose script depends on story state: the first page whose
    `when` holds runs."""
    return {"pages": list(ps)}


def give(m):
    return {"give_pokemon": dict(m)}


def give_item(item, qty=1):
    return {"give_item": {"item": item, "qty": qty}}


def item_once(fl, item, qty, found, empty="Nothing else here."):
    """A one-time pickup: `found` and the item the first time (setting
    flag `fl`), `empty` after."""
    return [if_flag(fl, [say(empty)],
                    [say(found), give_item(item, qty), flag(fl)])]


# ── conditions ───────────────────────────────────────────────────────
def F(f):
    return {"flag": f}


def NOT(c):
    return {"not": c}


def ALL(*c):
    return {"all": list(c)}


# ── places ───────────────────────────────────────────────────────────
POS: dict = {}


def warp_to(map_id, marker, facing):
    x, y = POS[(map_id, marker)]
    return {"warp": {"map": map_id, "x": x, "y": y, "facing": facing}}


# ── battles and Pokémon ──────────────────────────────────────────────
def battle(name, party, flag_=None, prize=0, fmt="single", music=None,
           victory="victory_boss", last_music=None):
    """A scripted battle. Story battles are boss fights: they take a boss
    `music` and the boss victory fanfare (victory=None for the default).
    `last_music` takes over when they send out their last Pokemon."""
    b = {"trainer": name, "party": party, "prize": prize}
    if flag_:
        b["flag"] = flag_
    if fmt != "single":
        b["format"] = fmt
    if music:
        b["music"] = music
    if last_music:
        b["last_music"] = last_music
    if victory:
        b["victory"] = victory
    return {"battle": b}


def mon(species, level, moves, item=None, ability=None, nature=None,
        nickname=None, **kw):
    m = {"species": species, "level": level, "moves": list(moves)}
    if item:
        m["item"] = item
    if ability:
        m["ability"] = ability
    if nature:
        m["nature"] = nature
    if nickname:
        m["nickname"] = nickname
    m.update(kw)
    return m


# ── manifest helpers ─────────────────────────────────────────────────
def species_in(obj, out: set) -> set:
    """Add every "species" named anywhere inside `obj` to `out` (for the
    manifest's `dex`)."""
    if isinstance(obj, dict):
        if isinstance(obj.get("species"), str):   # not game.json "species"
            out.add(obj["species"])
        for v in obj.values():
            species_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            species_in(v, out)
    return out


def write_json(path: str, data, indent=1) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=indent)
