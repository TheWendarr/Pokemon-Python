# {{GAME_NAME}}: art sheet

Settle all of this on one "vertical slice" map before making content in
bulk: a style change later touches every map and sheet.

## Palette

- Ground ramps (`pkmn/kit/terrain.py`, RAMPS): which grounds, and any
  recolours registered in `src/palette.py`.
- Tree styles (`pkmn/kit/forest.py`, RAMPS): pine, oak, darkpine,
  glowpine, or your own.
- Rock styles for cliffs: granite, salt, earth, mossrock, masonry.
- Water: sea, bog, flood.

## Characters

- 16x24 chibi cells, 4 directions x 4 walk frames (`pkmn/kit/chars.py`).
- Dark outline, three-tone shading from each base colour.
- One line per person in `src/palette.py` PEOPLE.

## Scale checklist

- [ ] Buildings: 5 wide, 3 tall, door in the bottom middle.
- [ ] Big trees are 2x2 on a staggered lattice; single `T` cells get the
      one-tile tree.
- [ ] Paths are 2 wide; nothing important sits on a map's outer row.
- [ ] Cliffs: a terrace's south face is 1-2 rows; stairs are the only
      way up (the `elevation` layer enforces it).
- [ ] Every map has music, and interiors have `battle_bg: indoor`.

## Music sheet

| Place | Song | Key | Tempo | Instruments |
|---|---|---|---|---|
| Town | `town` | C | 96 | pulse lead, pluck arp, triangle bass, drums |
