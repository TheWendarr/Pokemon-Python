"""GameData: the single gateway to a game folder's data.

Layout of a game data directory:

    data/
      species/{dex:03d}-{identifier}.json    one file per species
      moves/{identifier}.json                one file per move
      types.json                             {atk_type: {def_type: mult}}
      natures.json                           {nature: {"up": stat|None, "down": stat|None}}
      items.json                             {item_id: {...}}

Opt-in layers (GameData.for_game reads them from game.json):
  * types: type packs (pkmn/data/typepack.py), e.g. ["fairy"]. They add
    a type to the chart and retype species/moves. Left out: Gen 5 as is.
  * species: {species id: {field: value}} per-game patches, e.g. an
    "evolves_to" that swaps a trade evolution for a level.

Design points (deliberate fixes over the previous codebase):
  * The species index is built once from *filenames* -- no opening every
    JSON per lookup (the old Species.__init__ was O(n) file reads each).
  * All keys are normalized to canonical snake_case at load time.
  * Everything is cached; the battle engine performs zero disk I/O once
    its participants are constructed.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from typing import Optional

from . import typepack
from .models import ItemData, MoveData, SpeciesData, norm_stat

_SPECIES_FN = re.compile(r"^(\d+)-(.+)\.json$")


class GameDataError(Exception):
    pass


class GameData:
    def __init__(self, data_dir: str, *, types=(), species=None,
                 game_dir: str | None = None):
        """`types`: type packs to layer on (names or game-folder paths,
        see pkmn/data/typepack.py). `species`: per-game species patches
        {id: {field: value}}, applied last. Both default to nothing, so
        GameData(dir) is the plain dataset."""
        self.data_dir = os.path.abspath(data_dir)
        if not os.path.isdir(self.data_dir):
            raise GameDataError(f"Game data directory not found: {self.data_dir}")
        self._species_dir = os.path.join(self.data_dir, "species")
        self._moves_dir = os.path.join(self.data_dir, "moves")
        self._species_cache: dict[str, SpeciesData] = {}
        self._move_cache: dict[str, MoveData] = {}
        self._index = self._build_species_index()
        try:
            self.packs = [typepack.load(t, game_dir) for t in (types or ())]
        except typepack.TypePackError as e:
            raise GameDataError(str(e)) from None
        self._layer = typepack.merged(self.packs)
        self._species_patch = {str(k).lower(): dict(v)
                               for k, v in (species or {}).items()}
        self._chart = None

    @classmethod
    def for_game(cls, data_dir: str, manifest: dict | None,
                 game_dir: str | None = None) -> "GameData":
        """The dataset as a game sees it: game.json "types" and
        "species" layered over `data_dir`."""
        m = manifest or {}
        return cls(data_dir, types=m.get("types") or (),
                   species=m.get("species") or None, game_dir=game_dir)

    @property
    def extra_types(self) -> list[str]:
        """Types added by packs, in load order."""
        return [p["type"] for p in self.packs]

    @property
    def type_colors(self) -> dict:
        """{type: ((r, g, b) badge, (r, g, b) text)} from the packs."""
        return dict(self._layer["colors"])

    # ── species ──────────────────────────────────────────────────────
    def _build_species_index(self) -> dict[str, str]:
        """Map both identifier and dex-number strings to file paths."""
        index: dict[str, str] = {}
        if not os.path.isdir(self._species_dir):
            return index
        for fn in os.listdir(self._species_dir):
            m = _SPECIES_FN.match(fn)
            if not m:
                continue
            path = os.path.join(self._species_dir, fn)
            dex, ident = int(m.group(1)), m.group(2).lower()
            index[ident] = path
            index[str(dex)] = path
        return index

    def species(self, identifier) -> SpeciesData:
        """Look up by identifier ('pikachu', 'Pikachu') or dex number (25, '025')."""
        key = str(identifier).strip().lower().lstrip("0") or "0"
        key = key.replace(" ", "-")
        if key in self._species_cache:
            return self._species_cache[key]
        path = self._index.get(key)
        if path is None:
            # form alias: 'basculin' -> 'basculin-red-striped',
            # 'frillish' -> 'frillish-male' (the default form wins)
            matches = sorted(k for k in self._index
                             if isinstance(k, str) and k.startswith(key + "-"))
            if matches:
                path = self._index[matches[0]]
        if path is None:
            raise GameDataError(f"Species not found: {identifier!r}")
        with open(path, encoding="utf-8") as f:
            sp = SpeciesData.from_dict(self._patch_species(json.load(f)))
        self._species_cache[key] = sp
        self._species_cache[sp.id] = sp
        self._species_cache[str(sp.dex)] = sp
        return sp

    def _patch_species(self, d: dict) -> dict:
        sid = d.get("id", "")
        layer = self._layer
        if sid in layer["species"]:
            d["types"] = list(layer["species"][sid])
        if sid in layer["learnsets"]:
            ls = d.setdefault("learnset", {})
            lu = list(ls.get("level_up", []))
            have = {(e["move"], int(e.get("level", 0))) for e in lu}
            for e in layer["learnsets"][sid]:
                if (e["move"], int(e.get("level", 0))) not in have:
                    lu.append({"move": e["move"],
                               "level": int(e.get("level", 0))})
            ls["level_up"] = sorted(lu, key=lambda e: int(e.get("level", 0)))
        patch = self._species_patch.get(sid)
        if patch:
            patch = dict(patch)
            add = patch.pop("learnset_add", None)
            d.update(patch)
            if add:
                ls = d.setdefault("learnset", {})
                ls["level_up"] = sorted(
                    list(ls.get("level_up", [])) + [
                        {"move": e["move"], "level": int(e.get("level", 0))}
                        for e in add],
                    key=lambda e: int(e.get("level", 0)))
        return d

    def all_species_ids(self) -> list[str]:
        return sorted({k for k in self._index if not k.isdigit()})

    def weight(self, species) -> float:
        """A species' weight in kg (weights.json, by dex number); 0 when the
        dataset doesn't say."""
        if not os.path.isfile(os.path.join(self.data_dir, "weights.json")):
            return 0.0
        return float(self._table("weights.json").get(str(species.dex), 0))

    # ── moves ────────────────────────────────────────────────────────
    def move(self, move_id: str) -> MoveData:
        key = move_id.strip().lower().replace(" ", "-").replace("'", "")
        if key in self._move_cache:
            return self._move_cache[key]
        new = self._layer["new_moves"].get(key)
        if new is not None:
            raw = json.loads(json.dumps(new))
        else:
            path = os.path.join(self._moves_dir, f"{key}.json")
            if not os.path.isfile(path):
                raise GameDataError(f"Move not found: {move_id!r}")
            with open(path, encoding="utf-8") as f:
                raw = json.load(f)
        if key in self._layer["moves"]:
            raw["type"] = self._layer["moves"][key]
        mv = MoveData.from_dict(raw)
        self._move_cache[key] = mv
        return mv

    def has_move(self, move_id: str) -> bool:
        key = move_id.strip().lower().replace(" ", "-").replace("'", "")
        return key in self._move_cache or key in self._layer["new_moves"] \
            or os.path.isfile(os.path.join(self._moves_dir, f"{key}.json"))

    # ── flat tables ──────────────────────────────────────────────────
    @lru_cache(maxsize=None)
    def _table(self, name: str) -> dict:
        path = os.path.join(self.data_dir, name)
        if not os.path.isfile(path):
            raise GameDataError(f"Missing data table: {path}")
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    @property
    def type_chart(self) -> dict:
        if self._chart is None:
            chart = self._table("types.json")
            for p in self.packs:
                chart = typepack.apply_chart(chart, p)
            self._chart = chart
        return self._chart

    def effectiveness(self, move_type: str, defender_types) -> float:
        chart = self.type_chart
        mult = 1.0
        for t in defender_types:
            mult *= chart.get(move_type, {}).get(t, 1.0)
        return mult

    @property
    def natures(self) -> dict:
        """{nature: {'up': stat|None, 'down': stat|None}} with canonical keys."""
        raw = self._table("natures.json")
        return {
            name.lower(): {
                "up": norm_stat(v["up"]) if v.get("up") else None,
                "down": norm_stat(v["down"]) if v.get("down") else None,
            }
            for name, v in raw.items()
        }

    def berry(self, item_id: str) -> Optional[dict]:
        """How a berry grows and tastes (berries.json), or None."""
        return self._berries().get(item_id)

    def berry_ids(self) -> list[str]:
        return list(self._berries())

    def _berries(self) -> dict:
        try:
            return self._table("berries.json")
        except GameDataError:                # a dataset from before 1.0.1
            return {}

    def item(self, item_id: str) -> Optional[ItemData]:
        d = self._table("items.json").get(item_id)
        if d is None:
            return None
        return ItemData.from_dict({"id": item_id, **d})

    def all_item_ids(self) -> list:
        return sorted(self._table("items.json"))

    def ability(self, ability_id: str) -> Optional[dict]:
        """{name, generation, short_effect} or None. abilities.json is
        optional so minimal fixture datasets keep working."""
        return self._abilities_table().get(ability_id)

    def all_ability_ids(self) -> list:
        return sorted(self._abilities_table())

    def _abilities_table(self) -> dict:
        try:
            return self._table("abilities.json")
        except Exception:
            return {}

    def validate(self) -> list:
        """Cross-reference the dataset; returns a list of problems."""
        problems = []
        chart = set(self.type_chart)
        abilities = self._abilities_table()
        layer = self._layer
        for sid in list(layer["species"]) + list(layer["learnsets"]) \
                + list(self._species_patch):
            if sid not in self._index:
                problems.append(f"type pack/species patch: unknown species"
                                f" {sid!r}")
        for mid, t in layer["moves"].items():
            if not self.has_move(mid):
                problems.append(f"type pack: unknown move {mid!r}")
            if t not in chart:
                problems.append(f"type pack: move {mid!r} retyped to unknown"
                                f" type {t!r}")
        for mid, mv in layer["new_moves"].items():
            if mv.get("type") not in chart:
                problems.append(f"type pack: new move {mid!r} has unknown"
                                f" type {mv.get('type')!r}")
        for sid in self.all_species_ids():
            sp = self.species(sid)
            for t in sp.types:
                if t not in chart:
                    problems.append(f"{sid}: unknown type {t!r}")
            for a in sp.abilities:
                if abilities and a not in abilities:
                    problems.append(f"{sid}: unknown ability {a!r}")
            for entry in sp.learnset.get("level_up", []):
                if not self.has_move(entry.move):
                    problems.append(f"{sid}: unknown move {entry.move!r}")
        return problems
