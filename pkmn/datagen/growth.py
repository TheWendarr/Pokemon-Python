"""How species evolve and breed, as of Gen 4/5, from PokeAPI's tables.

PokeAPI lists every way a species has ever evolved, including the regional
forms of later games (an Alolan Vulpix and its Ice Stone). These helpers
keep the ways that existed up to Black 2/White 2 and turn each into one
flat record for the species file's `evolves_to`:

    {"species": "umbreon", "trigger": "level-up", "level": null,
     "item": null, "friendship": 220, "time": "night"}

The condition keys are the ones pkmn/core/evolution.py checks.
"""
from __future__ import annotations

from collections import defaultdict

LAST_VG = 14                 # version groups 1-14: up to Black 2/White 2
FRIENDSHIP = 220             # the threshold in those games (160 came later)
GENDERS = {"1": "female", "2": "male"}
# relative_physical_stats -> how Attack compares with Defense
STATS = {"1": "attack", "-1": "defense", "0": "equal"}
# Locations stand for a kind of place, not one spot on one region's map.
SITES = {"leafeon": "moss", "glaceon": "ice",
         "magnezone": "magnetic", "probopass": "magnetic"}


def evolution_record(species: str, row: dict, *, trigger: str, item_ident,
                     move_ident, species_ident) -> dict:
    """One pokemon_evolution.csv row as a species-file record."""
    out = {"species": species, "trigger": trigger,
           "level": int(row["minimum_level"]) if row.get("minimum_level") else None,
           "item": (item_ident[int(row["trigger_item_id"])]
                    if row.get("trigger_item_id") else None)}
    if row.get("minimum_happiness"):
        out["friendship"] = FRIENDSHIP
    if row.get("minimum_beauty"):
        out["beauty"] = int(row["minimum_beauty"])
    if row.get("time_of_day"):
        out["time"] = row["time_of_day"]
    if row.get("gender_id"):
        out["gender"] = GENDERS[row["gender_id"]]
    if row.get("held_item_id"):
        out["held_item"] = item_ident[int(row["held_item_id"])]
    if row.get("known_move_id"):
        out["move"] = move_ident[int(row["known_move_id"])]
    if row.get("party_species_id"):
        out["party"] = species_ident[int(row["party_species_id"])]
    if row.get("trade_species_id"):
        out["trade_for"] = species_ident[int(row["trade_species_id"])]
    if row.get("relative_physical_stats"):
        out["stats"] = STATS[row["relative_physical_stats"]]
    if row.get("location_id"):
        out["site"] = SITES[species]
    if row.get("percentage_chance"):         # Wurmple: fixed at birth
        out["personality"] = 0 if species == "silcoon" else 1
    return out


def growth_fields(species_rows, evolution_rows, egg_rows, group_rows, *,
                  triggers, item_ident, move_ident, max_dex: int) -> dict:
    """{species id: the evolution and breeding fields of its file}."""
    ident = {sid: r["identifier"] for sid, r in species_rows.items()}
    rows = defaultdict(list)
    for r in evolution_rows:
        if int(r.get("version_group_id") or 1) <= LAST_VG:
            rows[int(r["evolved_species_id"])].append(r)
    evolves: dict[int, list] = defaultdict(list)
    for sid, sp in species_rows.items():
        parent = int(sp.get("evolves_from_species_id") or 0)
        if not parent or sid > max_dex or parent > max_dex:
            continue
        for r in rows.get(sid, []):
            rec = evolution_record(
                ident[sid], r, item_ident=item_ident, move_ident=move_ident,
                species_ident=ident,
                trigger=triggers[int(r["evolution_trigger_id"])])
            if rec not in evolves[parent]:   # one record per way, not per game
                evolves[parent].append(rec)
    group = {int(r["id"]): r["identifier"] for r in group_rows}
    eggs = defaultdict(list)
    for r in egg_rows:
        eggs[int(r["species_id"])].append(group[int(r["egg_group_id"])])
    return {sid: {"evolves_to": evolves.get(sid, []),
                  "egg_groups": eggs.get(sid, []),
                  "hatch_cycles": int(sp["hatch_counter"] or 20),
                  "base_friendship": int(sp["base_happiness"] or 0),
                  "is_baby": sp["is_baby"] == "1"}
            for sid, sp in species_rows.items() if sid <= max_dex}


# Items that only evolve anything in later games or regional forms.
LATER_ITEMS = {"ice-stone", "galarica-cuff", "galarica-wreath", "linking-cord",
               "black-augurite", "peat-block", "auspicious-armor",
               "malicious-armor", "metal-alloy", "syrupy-apple"}


def rest_records(child: dict) -> list[dict]:
    """The records of one evolution-chain link from the REST API, which
    lists every game's ways without saying which game each is from."""
    name = child["species"]["name"]
    got = lambda d, k: (d.get(k) or {}).get("name")       # noqa: E731
    out = []
    for d in child.get("evolution_details") or [{}]:
        item = got(d, "item")
        if item in LATER_ITEMS or d.get("region_id") or d.get("base_form_id"):
            continue
        rec = {"species": name, "trigger": got(d, "trigger") or "level-up",
               "level": d.get("min_level"), "item": item}
        if d.get("min_happiness"):
            rec["friendship"] = FRIENDSHIP
        if d.get("min_beauty"):
            rec["beauty"] = d["min_beauty"]
        for key, src in (("held_item", got(d, "held_item")),
                         ("move", got(d, "known_move")),
                         ("party", got(d, "party_species")),
                         ("trade_for", got(d, "trade_species")),
                         ("time", d.get("time_of_day") or None),
                         ("gender", GENDERS.get(str(d.get("gender")))),
                         ("site", SITES.get(name) if d.get("location") else None),
                         ("stats", STATS.get(str(d.get(
                             "relative_physical_stats"))))):
            if src:
                rec[key] = src
        if name in ("silcoon", "cascoon"):
            rec["personality"] = 0 if name == "silcoon" else 1
        if rec["trigger"] == "use-item" and "site" not in rec and name in SITES:
            continue                          # the stones that replaced places
        if rec not in out:
            out.append(rec)
    # the plain original way first; later copies of it (a regional form's
    # own level or stone) are dropped when a stricter reading isn't possible
    ways = {}
    for rec in out:
        ways.setdefault((rec["trigger"], rec.get("beauty"), rec["item"]), rec)
    if any(r["trigger"] == "trade" for r in out):     # items used instead of
        ways = {k: r for k, r in ways.items() if k[0] != "use-item"}  # trading
    return list(ways.values())
