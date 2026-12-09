"""Type packs: opt-in extra types layered over the Gen 5 dataset.

The bundled data is Gen 5 (17 types, pre-Fairy typings). A game opts in
to more types in game.json:

    "types": ["fairy"]                      a pack shipped with the engine
    "types": ["fairy", "packs/sound.json"]  ...plus the game's own pack

A bare name loads pkmn/data/typepacks/<name>.json; anything with a "/"
or ending in ".json" is a path inside the game folder. Games that leave
"types" out keep the plain Gen 5 chart, byte for byte.

A pack is one JSON object; every key but "type" is optional:

    type        the new type's id ("fairy")
    attack      {defending type: multiplier} when the new type attacks;
                types not named take 1.0
    defend      {attacking type: multiplier} when the new type is hit
    self        multiplier of the type against itself (default 1.0)
    chart       {atk: {def: mult}} free-form edits applied last, for
                changes between existing types
    color       [r, g, b] badge colour in menus and battle (+ "text")
    species     {species id: [types]} retypes
    moves       {move id: type} retypes of existing moves
    new_moves   {move id: move json} moves the dataset doesn't have
                (same shape as data/moves/*.json; "id" is filled in)
    learnsets   {species id: [{"move", "level"}]} level-up additions

Packs apply in the order listed, so a later pack may name an earlier
pack's type. The result is plain data on GameData: the battle engine
never knows a type came from a pack.
"""
from __future__ import annotations

import copy
import json
import os

BUILTIN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "typepacks")

_KEYS = {"type", "name", "notes", "attack", "defend", "self", "chart",
         "color", "text", "species", "moves", "new_moves", "learnsets"}


class TypePackError(Exception):
    pass


def builtin_packs() -> list[str]:
    """Names of the packs shipped with the engine ("fairy", ...)."""
    if not os.path.isdir(BUILTIN_DIR):
        return []
    return sorted(f[:-5] for f in os.listdir(BUILTIN_DIR)
                  if f.endswith(".json"))


def resolve(ref: str, game_dir: str | None = None) -> str:
    """Path of a pack reference: a builtin name or a game-folder path."""
    ref = str(ref)
    if "/" in ref or "\\" in ref or ref.endswith(".json"):
        base = game_dir or os.getcwd()
        return os.path.normpath(os.path.join(base, ref))
    return os.path.join(BUILTIN_DIR, f"{ref.lower()}.json")


def load(ref: str, game_dir: str | None = None) -> dict:
    path = resolve(ref, game_dir)
    if not os.path.isfile(path):
        known = ", ".join(builtin_packs()) or "none"
        raise TypePackError(f"type pack {ref!r} not found ({path}); "
                            f"built-in packs: {known}")
    try:
        with open(path, encoding="utf-8") as f:
            pack = json.load(f)
    except ValueError as e:
        raise TypePackError(f"type pack {ref!r}: bad JSON ({e})") from None
    problems = check(pack)
    if problems:
        raise TypePackError(f"type pack {ref!r}: " + "; ".join(problems))
    return pack


def check(pack) -> list[str]:
    """Shape problems in a pack (empty list = fine)."""
    if not isinstance(pack, dict):
        return ["must be a JSON object"]
    out = []
    t = pack.get("type")
    if not isinstance(t, str) or not t or t != t.lower() or " " in t:
        out.append("'type' must be a lowercase id like \"fairy\"")
    for k in sorted(set(pack) - _KEYS):
        out.append(f"unknown key {k!r}")

    def mults(where, d):
        if not isinstance(d, dict):
            out.append(f"{where!r} must be an object")
            return
        for k, v in d.items():
            if not isinstance(v, (int, float)) or v < 0:
                out.append(f"{where}.{k} must be a number >= 0")

    for k in ("attack", "defend"):
        if k in pack:
            mults(k, pack[k])
    if "self" in pack and (not isinstance(pack["self"], (int, float))
                           or pack["self"] < 0):
        out.append("'self' must be a number >= 0")
    for atk, row in (pack.get("chart") or {}).items():
        mults(f"chart.{atk}", row)
    for k in ("color", "text"):
        c = pack.get(k)
        if c is not None and not (isinstance(c, list) and len(c) == 3
                                  and all(isinstance(v, int) and 0 <= v <= 255
                                          for v in c)):
            out.append(f"{k!r} must be [r, g, b]")
    for sid, types in (pack.get("species") or {}).items():
        if not (isinstance(types, list) and 1 <= len(types) <= 2
                and all(isinstance(x, str) for x in types)):
            out.append(f"species.{sid} must be a list of one or two types")
    for mid, mv in (pack.get("new_moves") or {}).items():
        if not isinstance(mv, dict):
            out.append(f"new_moves.{mid} must be an object")
            continue
        for need in ("name", "type", "category"):
            if need not in mv:
                out.append(f"new_moves.{mid} needs {need!r}")
    for sid, entries in (pack.get("learnsets") or {}).items():
        if not isinstance(entries, list) or not all(
                isinstance(e, dict) and "move" in e for e in entries):
            out.append(f"learnsets.{sid} must be a list of"
                       " {\"move\", \"level\"}")
    return out


def apply_chart(chart: dict, pack: dict) -> dict:
    """A new chart with the pack's type added (input left untouched)."""
    chart = copy.deepcopy(chart)
    t = pack["type"]
    attack, defend = pack.get("attack") or {}, pack.get("defend") or {}
    olds = [d for d in chart if d != t]
    row = chart.setdefault(t, {})
    for d in olds:
        row[d] = float(attack.get(d, row.get(d, 1.0)))
        chart[d][t] = float(defend.get(d, chart[d].get(t, 1.0)))
    row[t] = float(pack.get("self", row.get(t, 1.0)))
    for atk, edits in (pack.get("chart") or {}).items():
        for dfn, m in edits.items():
            chart.setdefault(atk, {})[dfn] = float(m)
    return chart


def merged(packs: list[dict]) -> dict:
    """Fold packs into one set of species/move/learnset patches."""
    out = {"species": {}, "moves": {}, "new_moves": {}, "learnsets": {},
           "colors": {}}
    for p in packs:
        out["species"].update({k: [t.lower() for t in v]
                               for k, v in (p.get("species") or {}).items()})
        out["moves"].update(p.get("moves") or {})
        for mid, mv in (p.get("new_moves") or {}).items():
            out["new_moves"][mid] = {"id": mid, **mv}
        for sid, entries in (p.get("learnsets") or {}).items():
            out["learnsets"].setdefault(sid, []).extend(entries)
        if p.get("color"):
            out["colors"][p["type"]] = (tuple(p["color"]),
                                        tuple(p.get("text") or (40, 40, 40)))
    return out
