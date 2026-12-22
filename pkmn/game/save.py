"""Saves: one JSON file per slot, wrapped in an envelope.

    {"format": 2, "game_id": "velmire", "engine_version": "1.0",
     "slot": 1, "saved_at": "2026-12-06T21:04:00", "playtime": 5321.5,
     "summary": {"place": "Saltreach", "party": [["dewott", 31], ...],
                 "player_name": "Wren", "player_sprite": "hero-wren",
                 "badges": 0},
     "state": { ...GameState.to_dict()... }}

The summary lets the title's slot picker show a save without building
the whole game state. `game_id` says which game a save belongs to, so a
save from another game folder is refused with a message instead of
crashing on a missing map.

Older files are upgraded on read by the MIGRATIONS chain (format 1 is
the bare GameState dict every save used to be). Writes are atomic
(write a temp file, then rename) and keep the previous save as `.bak`.

Slots live in `<saves_dir>/<game_id>/slot1.json` ... `slotN.json`.
"""
from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import dataclass, field

from ..data.repository import GameData
from .contract import ENGINE_VERSION
from .state import GameState

DEFAULT_PATH = "save.json"
SAVE_FORMAT = 2
SLOTS = 3


class SaveError(Exception):
    """A save file that can't be used: unreadable, from a newer engine,
    or belonging to another game. The message is shown to the player."""


# ── format upgrades ──────────────────────────────────────────────────
def _from_1(doc: dict) -> dict:
    """Format 1: the bare GameState dict. Wrap it; the game is unknown."""
    st = doc
    return {"format": 2, "game_id": None, "engine_version": None,
            "slot": None, "saved_at": None,
            "playtime": float(st.get("playtime", 0) or 0),
            "summary": summarize(st), "state": st}


# MIGRATIONS[n] upgrades a format-n document to format n + 1.
MIGRATIONS = {1: _from_1}


def format_of(doc: dict) -> int:
    return int(doc.get("format", 1)) if isinstance(doc, dict) else 0


def migrate(doc: dict) -> dict:
    """Upgrade a save document to SAVE_FORMAT, step by step."""
    fmt = format_of(doc)
    if fmt < 1:
        raise SaveError("This save file is damaged.")
    if fmt > SAVE_FORMAT:
        raise SaveError("This save was made by a newer version of the game.")
    while fmt < SAVE_FORMAT:
        doc = MIGRATIONS[fmt](doc)
        fmt = format_of(doc)
    return doc


# ── reading and writing ──────────────────────────────────────────────
def summarize(state: dict, place: str = "") -> dict:
    """What the slot picker shows, from a GameState dict."""
    party = []
    for p in state.get("party", []):
        if p.get("egg"):
            continue
        party.append([p.get("species_id") or p.get("species", "?"),
                      int(p.get("level", 1) or 1)])
    return {"place": place or _pretty(state.get("map_id", "")),
            "party": party,
            "player_name": state.get("player_name", ""),
            "player_sprite": state.get("player_sprite", ""),
            "badges": len(state.get("badges", []))}


def _pretty(map_id: str) -> str:
    return map_id.replace("_", " ").title() if map_id else ""


def read_save(path: str) -> dict | None:
    """The save at `path` as a current-format envelope (None if there is
    no file). Raises SaveError when the file can't be used."""
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError) as e:
        raise SaveError("This save file is damaged.") from e
    return migrate(doc)


def write_save(path: str, state: GameState, *, game_id: str | None = None,
               slot: int | None = None, place: str = "") -> dict:
    """Write `state` to `path` in an envelope; the old file is kept as
    `<path>.bak`. Returns the envelope written."""
    sd = state.to_dict()
    env = {"format": SAVE_FORMAT, "game_id": game_id,
           "engine_version": ENGINE_VERSION, "slot": slot,
           "saved_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "playtime": round(float(getattr(state, "playtime", 0.0)), 1),
           "summary": summarize(sd, place), "state": sd}
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    if os.path.exists(path):
        shutil.copy2(path, path + ".bak")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(env, f, indent=1)
    os.replace(tmp, path)
    return env


def state_from(data: GameData, env: dict) -> GameState:
    st = GameState.from_dict(data, env["state"])
    st.playtime = float(env.get("playtime") or st.playtime or 0.0)
    return st


def check_game(env: dict, game_id: str, has_map) -> None:
    """Raise SaveError if a save belongs to another game. Saves from
    before game ids (format 1) are judged by whether their map exists."""
    owner = env.get("game_id")
    if owner is not None and owner != game_id:
        raise SaveError(f"That save belongs to another game ({owner}).")
    if owner is None and not has_map(env["state"].get("map_id", "")):
        raise SaveError("That save belongs to another game.")


# ── the old one-file API (kept for tools and tests) ──────────────────
def save_game(state: GameState, path: str = DEFAULT_PATH, **kw) -> None:
    write_save(path, state, **kw)


def load_game(data: GameData, path: str = DEFAULT_PATH) -> GameState | None:
    env = read_save(path)
    return state_from(data, env) if env else None


# ── slots ────────────────────────────────────────────────────────────
@dataclass
class SlotInfo:
    """One save slot as the slot picker sees it."""
    n: int
    path: str
    env: dict | None = None          # None: empty (or unusable, see error)
    error: str = ""
    summary: dict = field(default_factory=dict)

    @property
    def empty(self) -> bool:
        return self.env is None

    @property
    def playtime(self) -> float:
        return float((self.env or {}).get("playtime") or 0.0)


def slot_path(saves_dir: str, game_id: str, n: int) -> str:
    return os.path.join(saves_dir, game_id, f"slot{n}.json")


def list_slots(saves_dir: str, game_id: str, has_map,
               count: int = SLOTS) -> list[SlotInfo]:
    out = []
    for n in range(1, count + 1):
        p = slot_path(saves_dir, game_id, n)
        info = SlotInfo(n, p)
        try:
            env = read_save(p)
            if env is not None:
                check_game(env, game_id, has_map)
                info.env, info.summary = env, env.get("summary") or {}
        except SaveError as e:
            info.error = str(e)
        out.append(info)
    return out


def import_legacy(saves_dir: str, game_id: str, legacy_paths, has_map) -> str | None:
    """First run with slots: copy this game's old single-file save into
    slot 1 (the old file is left as it was). Returns the path imported."""
    first = slot_path(saves_dir, game_id, 1)
    folder = os.path.dirname(first)
    if os.path.isdir(folder) and any(f.endswith(".json") for f in os.listdir(folder)):
        return None                       # slots already in use
    for p in legacy_paths:
        try:
            env = read_save(p)
            if env is None:
                continue
            check_game(env, game_id, has_map)
        except SaveError:
            continue
        env = dict(env, game_id=game_id, slot=1)
        os.makedirs(folder, exist_ok=True)
        with open(first, "w", encoding="utf-8") as f:
            json.dump(env, f, indent=1)
        return p
    return None


def format_playtime(seconds: float) -> str:
    m = int(seconds // 60)
    return f"{m // 60}:{m % 60:02d}"
