"""PokeAPI -> game data pipeline.

Generates the game data folder consumed by pkmn.data.repository.GameData:
species 001-649 (Gen 1-5), all Gen 1-5 moves with *Gen 5* values, the
Gen 5 type chart, natures, and a curated starter item set.

Two sources:

  --source rest    pokeapi.co REST API (default; run this at home).
                   Applies each move's `past_values` changelog so you get
                   Gen 5 numbers (e.g. Thunderbolt 95 power, not 90).
                   Responses are cached on disk, so re-runs are cheap.
  --source csv     PokeAPI's raw CSV dumps on GitHub. Same output; used
                   where pokeapi.co isn't reachable. Applies
                   move_changelog.csv for Gen 5 values when available.

Sprites (--sprites, REST-independent) download from the PokeAPI sprites
repo for personal use. Note: sprite artwork is Nintendo/Game Freak IP --
fine to use locally, but don't redistribute it inside shared game folders.

Usage:
    pkmn-fetch-data --out game/data
    pkmn-fetch-data --out game/data --source csv
    pkmn-fetch-data --out game/data --sprites
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import sys
import time
import urllib.error
import urllib.request

from .growth import growth_fields, rest_records  # noqa: E402
from .mechanics import (ability_record_from_rest,  # noqa: E402
                        item_record_from_rest, mechanics_for)

REST_BASE = "https://pokeapi.co/api/v2"
CSV_BASE = "https://raw.githubusercontent.com/PokeAPI/pokeapi/master/data/v2/csv"
SPRITE_BASE = ("https://raw.githubusercontent.com/PokeAPI/sprites/master/"
               "sprites/pokemon/versions/generation-v/black-white")

MAX_DEX = 649          # Genesect
GEN5_VGS = (14, 11)    # black-2-white-2, then black-white fallback
LAST_GEN5_VG = 14
GEN = 5

# Ordered version-group identifiers for REST past_values reconstruction.
VG_ORDER = ["red-blue", "yellow", "gold-silver", "crystal", "ruby-sapphire",
            "emerald", "firered-leafgreen", "diamond-pearl", "platinum",
            "heartgold-soulsilver", "black-white", "colosseum", "xd",
            "black-2-white-2", "x-y", "omega-ruby-alpha-sapphire",
            "sun-moon", "ultra-sun-ultra-moon", "lets-go-pikachu-lets-go-eevee",
            "sword-shield", "the-isle-of-armor", "the-crown-tundra",
            "brilliant-diamond-and-shining-pearl", "legends-arceus",
            "scarlet-violet", "the-teal-mask", "the-indigo-disk"]

STAT_ID_TO_KEY = {1: "hp", 2: "attack", 3: "defense", 4: "special_attack",
                  5: "special_defense", 6: "speed", 7: "accuracy", 8: "evasion"}
DAMAGE_CLASS = {1: "status", 2: "physical", 3: "special"}
# Gen 5 priorities the source only has the later value of
GEN5_PRIORITY = {"ally-switch": 1}



# ── plumbing ─────────────────────────────────────────────────────────

def _fetch(url: str, cache_dir: str, *, binary: bool = False, retries: int = 3):
    os.makedirs(cache_dir, exist_ok=True)
    key = url.replace("https://", "").replace("/", "_").replace("?", "_")
    path = os.path.join(cache_dir, key)
    if os.path.exists(path):
        mode = "rb" if binary else "r"
        with open(path, mode) as f:
            return f.read()
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "pkmn-fetch/0.1"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            if not binary:
                data = data.decode("utf-8")
            with open(path, "wb" if binary else "w") as f:
                f.write(data)
            return data
        except urllib.error.HTTPError as e:
            if e.code == 404:
                raise
            last = e
        except Exception as e:  # noqa: BLE001
            last = e
        time.sleep(1.5 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}: {last}")


def _rest(path: str, cache_dir: str) -> dict:
    return json.loads(_fetch(f"{REST_BASE}/{path}", cache_dir))


def _csv_rows(name: str, cache_dir: str) -> list[dict]:
    text = _fetch(f"{CSV_BASE}/{name}", cache_dir)
    return list(csv.DictReader(io.StringIO(text)))


def _write(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=1)


def _patch_gen5_type_chart(chart: dict) -> dict:
    """Drop Fairy and restore Gen 2-5 Steel resistances to Ghost/Dark."""
    chart = {a: {d: m for d, m in row.items() if d != "fairy"}
             for a, row in chart.items() if a != "fairy"}
    chart.setdefault("ghost", {})["steel"] = 0.5
    chart.setdefault("dark", {})["steel"] = 0.5
    return chart


# ── CSV source ───────────────────────────────────────────────────────

def build_from_csv(out: str, cache: str, *, log=print) -> None:
    log("Downloading PokeAPI CSV tables from GitHub...")
    types_rows = _csv_rows("types.csv", cache)
    type_by_id = {int(r["id"]): r["identifier"] for r in types_rows
                  if int(r["id"]) < 10000}
    gen5_types = {tid: ident for tid, ident in type_by_id.items()
                  if ident != "fairy"}

    # type chart
    chart: dict = {type_by_id[i]: {} for i in gen5_types}
    for r in _csv_rows("type_efficacy.csv", cache):
        a, d = int(r["damage_type_id"]), int(r["target_type_id"])
        if a in gen5_types and d in gen5_types:
            chart[type_by_id[a]][type_by_id[d]] = int(r["damage_factor"]) / 100
    _write(os.path.join(out, "types.json"), _patch_gen5_type_chart(chart))
    log("  types.json written")

    # natures
    natures = {}
    for r in _csv_rows("natures.csv", cache):
        up = STAT_ID_TO_KEY.get(int(r["increased_stat_id"]))
        down = STAT_ID_TO_KEY.get(int(r["decreased_stat_id"]))
        natures[r["identifier"]] = {"up": up if up != down else None,
                                    "down": down if up != down else None}
    _write(os.path.join(out, "natures.json"), natures)
    log(f"  natures.json written ({len(natures)} natures)")

    _build_abilities_csv(out, cache, log)
    _build_items_csv(out, cache, log)
    _build_berries(out, cache, log=log)

    # moves
    targets = {int(r["id"]): r["identifier"] for r in _csv_rows("move_targets.csv", cache)}
    ailments = {int(r["id"]): r["identifier"]
                for r in _csv_rows("move_meta_ailments.csv", cache)}
    categories = {int(r["id"]): r["identifier"]
                  for r in _csv_rows("move_meta_categories.csv", cache)}
    flags = {int(r["id"]): r["identifier"] for r in _csv_rows("move_flags.csv", cache)}
    flag_map: dict[int, list] = {}
    for r in _csv_rows("move_flag_map.csv", cache):
        flag_map.setdefault(int(r["move_id"]), []).append(flags[int(r["move_flag_id"])])
    meta = {int(r["move_id"]): r for r in _csv_rows("move_meta.csv", cache)}
    effect_prose = {int(r["move_effect_id"]): r["short_effect"]
                    for r in _csv_rows("move_effect_prose.csv", cache)
                    if r["local_language_id"] == "9"}
    stat_changes: dict[int, list] = {}
    for r in _csv_rows("move_meta_stat_changes.csv", cache):
        stat_changes.setdefault(int(r["move_id"]), []).append(
            {"stat": STAT_ID_TO_KEY[int(r["stat_id"])], "change": int(r["change"])})

    changelog: dict[int, list] = {}
    try:
        for r in _csv_rows("move_changelog.csv", cache):
            changelog.setdefault(int(r["move_id"]), []).append(r)
        log(f"  move_changelog.csv applied for Gen {GEN} values")
    except Exception:
        log("  WARNING: move_changelog.csv unavailable; a few moves will "
            "carry post-Gen-5 values. REST mode reconstructs them exactly.")

    def _i(v):
        return int(v) if v not in ("", None) else None

    n_moves = 0
    for r in _csv_rows("moves.csv", cache):
        mid = int(r["id"])
        if int(r["generation_id"]) > GEN or mid >= 10000:
            continue
        type_id = int(r["type_id"])
        # 18 == fairy: Gen <=5 moves retyped to fairy in Gen 6 (Sweet Kiss,
        # Charm, Moonlight) get their original type restored by the
        # changelog walk below; true fairy moves die at the post-walk check.
        if type_id not in gen5_types and type_id not in (18, 10001):
            continue
        vals = {"power": _i(r["power"]), "pp": _i(r["pp"]),
                "accuracy": _i(r["accuracy"]), "priority": int(r["priority"]),
                "type_id": type_id}
        # Walk changes that happened *after* Gen 5 back to front; the final
        # state is the move as of B2W2.
        for ch in sorted(changelog.get(mid, []),
                         key=lambda c: int(c["changed_in_version_group_id"]),
                         reverse=True):
            if int(ch["changed_in_version_group_id"]) <= LAST_GEN5_VG:
                continue
            for k in ("power", "pp", "accuracy", "priority", "type_id"):
                if ch.get(k):
                    vals[k] = int(ch[k])
        if vals["type_id"] not in gen5_types:
            continue
        vals["priority"] = GEN5_PRIORITY.get(r["identifier"], vals["priority"])
        m = meta.get(mid, {})
        ailment_id = int(m.get("meta_ailment_id") or 0)
        short = effect_prose.get(int(r.get("effect_id") or 0), "")
        short = short.replace("$effect_chance", str(r.get("effect_chance") or ""))
        move = {
            "id": r["identifier"],
            "name": r["identifier"].replace("-", " ").title(),
            "type": type_by_id[vals["type_id"]],
            "category": DAMAGE_CLASS[int(r["damage_class_id"])],
            "power": vals["power"],
            "accuracy": vals["accuracy"],
            "pp": vals["pp"] or 5,
            "priority": vals["priority"],
            "target": targets.get(int(r["target_id"]), "selected-pokemon"),
            "crit_stage": int(m.get("crit_rate") or 0),
            "short_effect": short,
            "flags": sorted(flag_map.get(mid, [])),
            "effect": {
                "kind": categories.get(int(m.get("meta_category_id") or 0), "damage"),
                "ailment": (ailments.get(ailment_id) if ailment_id > 0 else None),
                "ailment_chance": int(m.get("ailment_chance") or 0),
                "stat_changes": stat_changes.get(mid, []),
                "stat_chance": int(m.get("stat_chance") or 0),
                "flinch_chance": int(m.get("flinch_chance") or 0),
                "drain": int(m.get("drain") or 0),
                "healing": int(m.get("healing") or 0),
                "min_hits": _i(m.get("min_hits")),
                "max_hits": _i(m.get("max_hits")),
            },
        }
        _write(os.path.join(out, "moves", f"{r['identifier']}.json"), move)
        n_moves += 1
    log(f"  {n_moves} moves written")

    # species
    log("  downloading pokemon_moves.csv (large, one-time)...")
    learn: dict[int, dict[str, list]] = {}
    move_ident = {int(r["id"]): r["identifier"] for r in _csv_rows("moves.csv", cache)}
    best_vg: dict[int, int] = {}
    rows_by_pkmn: dict[int, list] = {}
    for r in _csv_rows("pokemon_moves.csv", cache):
        pid = int(r["pokemon_id"])
        if pid > MAX_DEX:
            continue
        vg = int(r["version_group_id"])
        if vg not in GEN5_VGS:
            continue
        cur = best_vg.get(pid)
        if cur is None or (vg == GEN5_VGS[0] and cur != GEN5_VGS[0]):
            if cur != vg:
                rows_by_pkmn[pid] = []
            best_vg[pid] = vg
        if vg == best_vg[pid]:
            rows_by_pkmn[pid].append(r)
    METHODS = {1: "level_up", 2: "egg", 3: "tutor", 4: "machine"}
    for pid, rows in rows_by_pkmn.items():
        sets: dict[str, list] = {"level_up": [], "egg": [], "tutor": [], "machine": []}
        for r in sorted(rows, key=lambda x: (int(x["pokemon_move_method_id"]),
                                             int(x["level"] or 0),
                                             int(x["order"] or 0)
                                             if x.get("order") else 0)):
            method = METHODS.get(int(r["pokemon_move_method_id"]))
            if method is None:
                continue
            ident = move_ident[int(r["move_id"])]
            if method == "level_up":
                sets[method].append({"move": ident, "level": int(r["level"])})
            elif ident not in sets[method]:
                sets[method].append(ident)
        learn[pid] = sets

    species_rows = {int(r["id"]): r for r in _csv_rows("pokemon_species.csv", cache)}
    triggers = {int(r["id"]): r["identifier"]
                for r in _csv_rows("evolution_triggers.csv", cache)}
    item_ident = {int(r["id"]): r["identifier"]
                  for r in _csv_rows("items.csv", cache)}
    species_growth = growth_fields(
        species_rows, _csv_rows("pokemon_evolution.csv", cache),
        _csv_rows("pokemon_egg_groups.csv", cache),
        _csv_rows("egg_groups.csv", cache), triggers=triggers,
        item_ident=item_ident, move_ident=move_ident, max_dex=MAX_DEX)
    growth = {int(r["id"]): r["identifier"] for r in _csv_rows("growth_rates.csv", cache)}
    stats_by_pkmn: dict[int, dict] = {}
    ev_yield_by_pkmn: dict[int, dict] = {}
    for r in _csv_rows("pokemon_stats.csv", cache):
        pid = int(r["pokemon_id"])
        if pid <= MAX_DEX:
            stats_by_pkmn.setdefault(pid, {})[STAT_ID_TO_KEY[int(r["stat_id"])]] = \
                int(r["base_stat"])
            effort = int(r["effort"])
            if effort > 0:
                ev_yield_by_pkmn.setdefault(pid, {})[
                    STAT_ID_TO_KEY[int(r["stat_id"])]] = effort
    types_by_pkmn: dict[int, list] = {}
    for r in _csv_rows("pokemon_types.csv", cache):
        pid = int(r["pokemon_id"])
        if pid <= MAX_DEX:
            types_by_pkmn.setdefault(pid, []).append(
                (int(r["slot"]), type_by_id[int(r["type_id"])]))
    # pokemon_types_past: generation_id is the LAST gen that typing was
    # used. Pick the smallest entry >= our gen -> the typing as of Gen 5
    # (restores pre-Fairy Normal types for Jigglypuff, Marill, etc.).
    past_types: dict[int, dict[int, list]] = {}
    try:
        for r in _csv_rows("pokemon_types_past.csv", cache):
            pid, g = int(r["pokemon_id"]), int(r["generation_id"])
            if pid <= MAX_DEX and g >= GEN:
                past_types.setdefault(pid, {}).setdefault(g, []).append(
                    (int(r["slot"]), type_by_id[int(r["type_id"])]))
        for pid, by_gen in past_types.items():
            types_by_pkmn[pid] = by_gen[min(by_gen)]
        log(f"  pokemon_types_past applied ({len(past_types)} retypes)")
    except Exception:
        log("  WARNING: pokemon_types_past.csv unavailable; post-Gen-5 "
            "retypes (Fairy) will leak into the dataset.")
    abil_ident = {}
    abil_gen = {}
    for r in _csv_rows("abilities.csv", cache):
        abil_ident[int(r["id"])] = r["identifier"]
        abil_gen[int(r["id"])] = int(r["generation_id"])
    abil_by_pkmn: dict[int, list] = {}
    for r in _csv_rows("pokemon_abilities.csv", cache):
        pid, aid = int(r["pokemon_id"]), int(r["ability_id"])
        if pid <= MAX_DEX and abil_gen.get(aid, 99) <= GEN:
            abil_by_pkmn.setdefault(pid, []).append(
                (int(r["is_hidden"]), int(r["slot"]), abil_ident[aid]))

    n_species = 0
    for r in _csv_rows("pokemon.csv", cache):
        pid = int(r["id"])
        if pid > MAX_DEX:
            continue
        sp = species_rows[int(r["species_id"])]
        species = {
            "id": r["identifier"],
            "name": r["identifier"].replace("-", " ").title(),
            "dex": pid,
            "types": [t for _, t in sorted(types_by_pkmn[pid])],
            "base_stats": stats_by_pkmn[pid],
            "abilities": [a for _, _, a in sorted(abil_by_pkmn.get(pid, []))],
            "base_experience": int(r["base_experience"] or 0),
            "growth_rate": growth.get(int(sp["growth_rate_id"]), "medium"),
            "catch_rate": int(sp["capture_rate"]),
            "gender_rate": int(sp["gender_rate"]),
            "learnset": learn.get(pid, {}),
            "ev_yield": ev_yield_by_pkmn.get(pid, {}),
            **species_growth[int(r["species_id"])],
        }
        _write(os.path.join(out, "species", f"{pid:03d}-{r['identifier']}.json"), species)
        n_species += 1
    log(f"  {n_species} species written")


# ── REST source ──────────────────────────────────────────────────────

def _evolutions_from_chain(chain_json: dict) -> dict:
    """evolution-chain payload -> {species: [evolves_to records]}."""
    out: dict = {}

    def walk(node):
        edges = []
        for child in node.get("evolves_to", []):
            edges += rest_records(child)
            walk(child)
        out[node["species"]["name"]] = edges
    walk(chain_json["chain"])
    return out


def _gen5_types_rest(pk: dict) -> list:
    """Typing as of Gen 5: smallest past_types entry whose generation
    is >= 5, else current types."""
    from .mechanics import GEN_NAMES
    best = None
    for entry in pk.get("past_types", []):
        g = GEN_NAMES.get(entry.get("generation", {}).get("name", ""), 0)
        if g >= GEN and (best is None or g < best[0]):
            best = (g, entry["types"])
    rows = best[1] if best else pk["types"]
    return [t["type"]["name"] for t in sorted(rows, key=lambda t: t["slot"])]


def _gen5_move_values(mv: dict) -> dict:
    """Apply past_values back to B2W2: latest-first, each change strictly
    after Gen 5 overrides, ending at the Gen 5 state."""
    vals = {"power": mv.get("power"), "accuracy": mv.get("accuracy"),
            "pp": mv.get("pp"), "type": mv["type"]["name"]}
    def order(vg_name): return VG_ORDER.index(vg_name) if vg_name in VG_ORDER else 999
    cutoff = order("black-2-white-2")
    past = sorted(mv.get("past_values", []),
                  key=lambda p: order(p["version_group"]["name"]), reverse=True)
    for p in past:
        if order(p["version_group"]["name"]) <= cutoff:
            continue
        for k in ("power", "accuracy", "pp"):
            if p.get(k) is not None:
                vals[k] = p[k]
        if p.get("type"):
            vals["type"] = p["type"]["name"]
    return vals


def build_from_rest(out: str, cache: str, *, delay: float = 0.0, log=print) -> None:
    log("Building from pokeapi.co REST API (cached; first run takes a while)...")
    # type chart
    chart: dict = {}
    type_list = _rest("type?limit=100", cache)["results"]
    gen5_names = []
    for t in type_list:
        td = _rest(f"type/{t['name']}", cache)
        gen_url = td["generation"]["url"].rstrip("/").rsplit("/", 1)[-1]
        if int(gen_url) > GEN or t["name"] in ("unknown", "shadow", "stellar"):
            continue
        gen5_names.append(t["name"])
    for name in gen5_names:
        td = _rest(f"type/{name}", cache)
        row = {d: 1.0 for d in gen5_names}
        dr = td["damage_relations"]
        for rel, mult in (("no_damage_to", 0.0), ("half_damage_to", 0.5),
                          ("double_damage_to", 2.0)):
            for tgt in dr[rel]:
                if tgt["name"] in row:
                    row[tgt["name"]] = mult
        chart[name] = row
        if delay:
            time.sleep(delay)
    _write(os.path.join(out, "types.json"), _patch_gen5_type_chart(chart))
    log("  types.json written")

    natures = {}
    for n in _rest("nature?limit=100", cache)["results"]:
        nd = _rest(f"nature/{n['name']}", cache)
        natures[nd["name"]] = {
            "up": (nd["increased_stat"]["name"].replace("-", "_")
                   if nd["increased_stat"] else None),
            "down": (nd["decreased_stat"]["name"].replace("-", "_")
                     if nd["decreased_stat"] else None)}
    _write(os.path.join(out, "natures.json"), natures)
    log(f"  natures.json written ({len(natures)} natures)")
    _build_abilities_rest(out, cache, delay=delay, log=log)
    _build_items_rest(out, cache, delay=delay, log=log)
    _build_berries(out, cache, log=log)

    # moves
    n_moves = 0
    move_list = _rest("move?limit=2000", cache)["results"]
    for entry in move_list:
        mv = _rest(f"move/{entry['name']}", cache)
        gen_name = mv["generation"]["name"]
        gen_num = {"generation-i": 1, "generation-ii": 2, "generation-iii": 3,
                   "generation-iv": 4, "generation-v": 5}.get(gen_name, 99)
        if gen_num > GEN:
            continue
        vals = _gen5_move_values(mv)
        if vals["type"] not in gen5_names:
            continue
        meta = mv.get("meta") or {}
        move = {
            "id": mv["name"],
            "name": next((n["name"] for n in mv["names"]
                          if n["language"]["name"] == "en"),
                         mv["name"].replace("-", " ").title()),
            "type": vals["type"],
            "category": mv["damage_class"]["name"],
            "power": vals["power"],
            "accuracy": vals["accuracy"],
            "pp": vals["pp"] or 5,
            "priority": GEN5_PRIORITY.get(mv["name"], mv["priority"]),
            "target": mv["target"]["name"],
            "crit_stage": meta.get("crit_rate") or 0,
            "short_effect": next(
                (e.get("short_effect", "").replace(
                    "$effect_chance", str(mv.get("effect_chance") or ""))
                 for e in mv.get("effect_entries", [])
                 if e.get("language", {}).get("name") == "en"), ""),
            "flags": [],
            "effect": {
                "kind": (meta.get("category") or {}).get("name", "damage"),
                "ailment": ((meta.get("ailment") or {}).get("name")
                            if (meta.get("ailment") or {}).get("name") != "none" else None),
                "ailment_chance": meta.get("ailment_chance") or 0,
                "stat_changes": [{"stat": sc["stat"]["name"].replace("-", "_"),
                                  "change": sc["change"]}
                                 for sc in mv.get("stat_changes", [])],
                "stat_chance": meta.get("stat_chance") or 0,
                "flinch_chance": meta.get("flinch_chance") or 0,
                "drain": meta.get("drain") or 0,
                "healing": meta.get("healing") or 0,
                "min_hits": meta.get("min_hits"),
                "max_hits": meta.get("max_hits"),
            },
        }
        _write(os.path.join(out, "moves", f"{mv['name']}.json"), move)
        n_moves += 1
        if delay:
            time.sleep(delay)
    log(f"  {n_moves} moves written")

    # species
    _chain_cache: dict = {}
    gen5_abilities = set(json.load(
        open(os.path.join(out, "abilities.json"), encoding="utf-8")))
    n_species = 0
    for dex in range(1, MAX_DEX + 1):
        pk = _rest(f"pokemon/{dex}", cache)
        sp = _rest(f"pokemon-species/{dex}", cache)
        learn: dict[str, list] = {"level_up": [], "egg": [], "tutor": [], "machine": []}
        rows = []
        for mv in pk["moves"]:
            for vgd in mv["version_group_details"]:
                vg = vgd["version_group"]["name"]
                if vg in ("black-2-white-2", "black-white"):
                    rows.append((vg, vgd["move_learn_method"]["name"],
                                 vgd["level_learned_at"], mv["move"]["name"]))
        use_vg = ("black-2-white-2"
                  if any(r[0] == "black-2-white-2" for r in rows) else "black-white")
        for vg, method, level, name in sorted(rows, key=lambda r: (r[2], r[3])):
            if vg != use_vg:
                continue
            key = {"level-up": "level_up", "egg": "egg",
                   "tutor": "tutor", "machine": "machine"}.get(method)
            if key is None:
                continue
            if key == "level_up":
                learn[key].append({"move": name, "level": level})
            elif name not in learn[key]:
                learn[key].append(name)
        species = {
            "id": pk["name"],
            "name": next((n["name"] for n in sp["names"]
                          if n["language"]["name"] == "en"), pk["name"].title()),
            "dex": dex,
            "types": _gen5_types_rest(pk),
            "base_stats": {s["stat"]["name"].replace("-", "_"): s["base_stat"]
                           for s in pk["stats"]},
            "ev_yield": {s["stat"]["name"].replace("-", "_"): s["effort"]
                         for s in pk["stats"] if s["effort"] > 0},
            "abilities": [a["ability"]["name"] for a in sorted(
                pk["abilities"], key=lambda a: (a["is_hidden"], a["slot"]))
                if a["ability"]["name"] in gen5_abilities],
            "base_experience": pk.get("base_experience") or 0,
            "growth_rate": sp["growth_rate"]["name"],
            "catch_rate": sp["capture_rate"],
            "gender_rate": sp["gender_rate"],
            "learnset": learn,
            "evolves_to": _chain_cache.setdefault(
                sp["evolution_chain"]["url"],
                _evolutions_from_chain(_rest(
                    "evolution-chain/" + sp["evolution_chain"]["url"]
                    .rstrip("/").rsplit("/", 1)[-1], cache))
            ).get(sp["name"], []),
            "egg_groups": [g["name"] for g in sp["egg_groups"]],
            "hatch_cycles": sp["hatch_counter"] or 20,
            "base_friendship": sp["base_happiness"] or 0,
            "is_baby": bool(sp["is_baby"]),
        }
        _write(os.path.join(out, "species", f"{dex:03d}-{pk['name']}.json"), species)
        n_species += 1
        if dex % 50 == 0:
            log(f"  ...{dex}/{MAX_DEX} species")
        if delay:
            time.sleep(delay)
    log(f"  {n_species} species written")


# ── full-catalog builders (CSV source) ───────────────────────────────

def _build_abilities_csv(out: str, cache: str, log) -> None:
    prose = {int(r["ability_id"]): r["short_effect"]
             for r in _csv_rows("ability_prose.csv", cache)
             if r["local_language_id"] == "9"}
    abilities = {}
    for r in _csv_rows("abilities.csv", cache):
        aid = int(r["id"])
        if aid >= 10000 or int(r["generation_id"]) > GEN \
                or r.get("is_main_series") == "0":
            continue
        abilities[r["identifier"]] = {
            "name": r["identifier"].replace("-", " ").title(),
            "generation": int(r["generation_id"]),
            "short_effect": prose.get(aid, ""),
        }
    _write(os.path.join(out, "abilities.json"), abilities)
    log(f"  abilities.json written ({len(abilities)} abilities)")


def _build_items_csv(out: str, cache: str, log) -> None:
    pockets = {int(r["id"]): r["identifier"]
               for r in _csv_rows("item_pockets.csv", cache)}
    cats = {int(r["id"]): (r["identifier"], pockets.get(int(r["pocket_id"]), "misc"))
            for r in _csv_rows("item_categories.csv", cache)}
    prose = {int(r["item_id"]): r["short_effect"]
             for r in _csv_rows("item_prose.csv", cache)
             if r["local_language_id"] == "9"}
    flags = {int(r["id"]): r["identifier"]
             for r in _csv_rows("item_flags.csv", cache)}
    flag_map: dict[int, set] = {}
    for r in _csv_rows("item_flag_map.csv", cache):
        flag_map.setdefault(int(r["item_id"]), set()).add(
            flags[int(r["item_flag_id"])])
    gen_of: dict[int, int] = {}
    for r in _csv_rows("item_game_indices.csv", cache):
        iid = int(r["item_id"])
        g = int(r["generation_id"])
        gen_of[iid] = min(gen_of.get(iid, 99), g)

    items = {}
    for r in _csv_rows("items.csv", cache):
        iid = int(r["id"])
        if gen_of.get(iid, 99) > GEN:
            continue  # doesn't exist in any Gen 1-5 game
        ident = r["identifier"]
        category, pocket = cats.get(int(r["category_id"]), ("unknown", "misc"))
        fl = flag_map.get(iid, set())
        rec = {
            "name": ident.replace("-", " ").title(),
            "category": category,
            "pocket": pocket,
            "cost": int(r["cost"] or 0),
            "fling_power": int(r["fling_power"] or 0),
            "holdable": bool(fl & {"holdable", "holdable-passive",
                                   "holdable-active"}),
            "battle_usable": "usable-in-battle" in fl,
            "short_effect": prose.get(iid, ""),
        }
        rec.update(mechanics_for(ident))
        items[ident] = rec
    _write(os.path.join(out, "items.json"), items)
    log(f"  items.json written ({len(items)} items, full Gen 1-5 catalog)")


# ── full-catalog builders (REST source) ──────────────────────────────

def _build_abilities_rest(out: str, cache: str, *, delay: float, log) -> None:
    abilities = {}
    listing = _rest("ability?limit=400", cache)["results"]
    for entry in listing:
        rec = ability_record_from_rest(_rest(f"ability/{entry['name']}", cache))
        if rec:
            abilities[rec[0]] = rec[1]
        if delay:
            time.sleep(delay)
    _write(os.path.join(out, "abilities.json"), abilities)
    log(f"  abilities.json written ({len(abilities)} abilities)")


def _build_berries(out: str, cache: str, *, log) -> None:
    """berries.json: hours per growth stage, harvest, and flavours. The
    CSV tables are small, so the REST build reads them too."""
    ident = {r["id"]: r["identifier"] for r in _csv_rows("items.csv", cache)}
    kinds = {r["id"]: r["identifier"]
             for r in _csv_rows("contest_types.csv", cache)}
    flavors: dict[str, dict] = {}
    for r in _csv_rows("berry_flavors.csv", cache):
        if int(r["flavor"]):
            flavors.setdefault(r["berry_id"], {})[
                kinds[r["contest_type_id"]]] = int(r["flavor"])
    berries = {ident[r["item_id"]]: {
        "hours": int(r["growth_time"]), "harvest": int(r["max_harvest"]),
        "dryness": int(r["soil_dryness"]), "smoothness": int(r["smoothness"]),
        "flavors": flavors.get(r["id"], {})}
        for r in _csv_rows("berries.csv", cache)
        if r["soil_dryness"]}               # a later game's can't be planted
    _write(os.path.join(out, "berries.json"), berries)
    log(f"  berries.json written ({len(berries)} berries)")


def _build_items_rest(out: str, cache: str, *, delay: float, log) -> None:
    pocket_of: dict[str, str] = {}
    for cat in _rest("item-category?limit=100", cache)["results"]:
        cd = _rest(f"item-category/{cat['name']}", cache)
        pocket_of[cat["name"]] = cd.get("pocket", {}).get("name", "misc")
    items = {}
    listing = _rest("item?limit=2200", cache)["results"]
    for i, entry in enumerate(listing):
        d = _rest(f"item/{entry['name']}", cache)
        pocket = pocket_of.get(d.get("category", {}).get("name", ""), "misc")
        rec = item_record_from_rest(d, pocket)
        if rec:
            items[rec[0]] = rec[1]
        if delay:
            time.sleep(delay)
        if (i + 1) % 250 == 0:
            log(f"  ...{i + 1}/{len(listing)} items")
    _write(os.path.join(out, "items.json"), items)
    log(f"  items.json written ({len(items)} items, full Gen 1-5 catalog)")


def fetch_sprites(out: str, cache: str, *, log=print) -> None:
    sprite_dir = os.path.join(out, "..", "sprites")
    log("Downloading Gen 5 (B/W) sprites for personal use...")
    ok = 0
    for dex in range(1, MAX_DEX + 1):
        for sub, name in (("", f"{dex}.png"), ("/back", f"{dex}.png")):
            url = f"{SPRITE_BASE}{sub}/{name}"
            dst = os.path.join(sprite_dir, "back" if sub else "front", f"{dex}.png")
            try:
                data = _fetch(url, cache, binary=True)
            except Exception:
                continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, "wb") as f:
                f.write(data)
            ok += 1
    log(f"  {ok} sprites saved to {os.path.abspath(sprite_dir)}")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default="game/data")
    ap.add_argument("--source", choices=("rest", "csv"), default="rest")
    ap.add_argument("--cache", default=".pokeapi_cache")
    ap.add_argument("--delay", type=float, default=0.0,
                    help="seconds between REST requests (be polite)")
    ap.add_argument("--sprites", action="store_true",
                    help="also download B/W sprites (personal use only)")
    args = ap.parse_args(argv)
    try:
        if args.source == "csv":
            build_from_csv(args.out, args.cache)
        else:
            build_from_rest(args.out, args.cache, delay=args.delay)
        if args.sprites:
            fetch_sprites(args.out, args.cache)
    except KeyboardInterrupt:
        print("\nInterrupted; cached progress is kept. Re-run to resume.",
              file=sys.stderr)
        return 130
    print(f"Done. Game data in {os.path.abspath(args.out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
