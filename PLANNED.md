# Planned Features

This document tracks post-1.0 planned content. See [ROADMAP.md](ROADMAP.md) for the full vision and versioning policy.

Items marked **[1.x]** are backward-compatible additions: games authored for 1.0 will continue to work after the update.
Items marked **[2.0]** require a major-version increment because they change existing engine behavior.

---

## [1.x] Near-term

### Promoted RMXP / PBS importer
Elevate `tools/rmxp2kanto.py` to a first-class `pkmn-import` CLI tool:
- Full PBS species, move, item, and ability ingestion with ID normalization
- RMXP map + event parsing to `.tmx` / `scripts.json`
- Tileset terrain / passage mapping to tile flags
- Acceptance: a clean Essentials project imports and plays without hand-editing

### Bicycle
Speed-doubling overworld transport. Adds `can_bike` capability flag and `bike_blocked` tile flag. Toggles via a menu action or item use.

### Dive
Underwater map pairs. Adds `can_dive` capability flag and `dive` tile flag (surf tile subtype). A Dive action descends to a paired underwater map; surfacing returns to the overworld.

---

## [1.x] Medium-term

### Move relearner
An NPC that charges a Heart Scale to teach any previously known level-up move. Requires a Heart Scale item and a `remember_move` script command.

### Seasonal system
Time-of-year mapping (month → season) with per-season overworld tints and optional encounter table variants. Seasons declared in `game.json` `settings`.

---

## [1.x] Long-term

### Breeding and Day Care
- Day Care NPC accepts two Pokémon and produces an Egg after steps
- Egg move inheritance (father's moves flagged `egg_move` in learnset)
- Egg groups and hatch times are already in the species data

### Full title / new-game-or-continue shell
Richer intro: animated title logo, gender select. Currently the title screen goes straight to New Game / Continue.

### Panorama and fog layers
Scrolling background layers for caves and special interiors. Declared in map properties; cosmetic only with no collision effect.

### Audio loop-point metadata
`.ogg` files can declare loop start/end points via Vorbis comments. The audio system would honor them for seamless music looping.

---

See [docs/GEN4.md](docs/GEN4.md) for the full Gen 4 feature list and its state.
