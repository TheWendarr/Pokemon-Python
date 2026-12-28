# The authoring kit (`pkmn/kit`)

The kit is the code that generates a game folder: tiles, maps, characters,
scripts and music. You write Python that describes the game, run it, and
it writes the files the engine plays (`maps/*.tmx`, `tiles.png`,
`scripts.json`, `game.json`, `audio/songs.json`, …). Velmire
(`tools/make_velmire_region.py`) was built with it and is the large
worked example.

```bash
pkmn-new-game games/harbour --name "Harbour Lights"
pkmn-play --game games/harbour --dev     # reloads what you rebuild
```

`pkmn-new-game` copies a template and runs its build once, so the folder
is a small playable game from the start: a house and a town, a starter,
an NPC with a script, wild grass and a song. It lints clean and boots.

## What's in a new game folder

```
games/harbour/
  README.md  STORY.md  ART.md      the bible and art sheet: fill these in first
  gates.json  route.json           inputs for the check / playtest tools
  src/
    build.py      what stands where, map properties, sprites; builds it all
    layouts.py    the shape of each map (Canvas outdoors, ASCII rooms)
    story.py      scripts, encounters and the manifest
    score.py      the music
    palette.py    people's colours, extra terrain and tree ramps
  maps/ tiles.png tiles.tsx elevation.* game.json scripts.json
  encounters.json audio/ player.png npc*.png       <- generated
```

Everything outside `src/` and the Markdown is output: change `src/` and
run `python src/build.py` again. Builds are deterministic, so a rebuild
with no changes gives byte-identical files and a diff shows exactly what
changed.

## Modules

| Module | What it does |
|---|---|
| `kit/region.py` | `Region`, `Map`, `Tileset`, `Look`, the TMX writer. Layouts in, tiles and maps out: autotiled paths and shores, buildings around door markers, linked doors, terraces with cliff faces and stairs, big trees, seamless connections, and the engine's `elevation` layer for terraced maps. Marker helpers `npc`, `sign`, `trigger`, `door`, `both`. |
| `kit/looks.py` | The tile catalogue (`TILES`, `GROUNDS`, `WATERS`) and the default legends (`OUTDOOR`, `ROOM`). `looks.basic(**overrides)` returns a `Look`. |
| `kit/canvas.py` | `Canvas` and `Heights`: draw layouts with blobs, paths, houses, sprinkles and crooked terrace edges instead of counting ASCII. |
| `kit/terrain.py` | Ground, rock, cliff, stair, water and foliage painters (codixel ramps and dither). |
| `kit/forest.py` | 2x2 trees on a staggered lattice, with styles in `RAMPS`. |
| `kit/props.py` | Props, interiors and building styles (`STYLES`). |
| `kit/chars.py` | Chibi 16x24 walk sheets from templates plus accessories. |
| `kit/sheets.py` | Tiles read from sprite sheets by pixel rect: grounds, props, animated strips, 2x2 trees (`Look.trees`), building pieces, and 47-tile blob autotiles for path edges and shores (`Look.edges`). For games that ship their own art; code-painted tiles keep working alongside. |
| `kit/scenery.py` | `Pack`: puts the pictures of trees, houses and lamps on one sheet and writes `scenery.png` and `scenery.json`; `at(art, x, y)` is the map object that places one (AUTHORING.md, "Scenery"). |
| `kit/art.py` | The older flat painters, edge blending and building pieces (used by the smaller examples). |
| `kit/pixel.py` | The Python port of codixel: ramps, Bayer dither, noise. |
| `kit/story.py` | The script DSL: `say`, `flag`, `if_flag`, `when`, `pages`, `battle`, `mon`, `give`, `give_item`, `item_once`, `warp_to`, `species_in`. |
| `kit/music.py` | MML melodies, chord symbols and generated accompaniment, compiled to `songs.json` by `music.build(compose, path, argv)`. |
| `kit/newgame.py` | `pkmn-new-game`. Its template is `kit/template/`. |

## Maps

```python
from pkmn.kit import looks
from pkmn.kit.canvas import Canvas
from pkmn.kit.region import Map, Region, door, npc, sign

c = Canvas(24, 18, fill="T")            # woods...
c.blob(12, 9, 10, 7, ".", seed=2)       # ...with a clearing
c.house(4, 3, mk="h")                   # a building and its door marker
c.path([(6, 6), (6, 9), (17, 9)])       # a 2-wide path
c.set(16, 7, "e")                       # a marker

R = Region("games/harbour", looks.basic())
R.add(Map("town", c.rows(), ground="grass", path="dirt", props={"music": "town"},
          markers={"h": door("cottage", "home"),
                   "e": npc("Elder", "npc-elder", "elder")}))
R.add(Map("home", ["#####", "#...#", "#.m.#"], room=True, ground="wood",
          markers={"m": {"tile": "mat", "to": ("town", "h")}}))
R.build()
```

- **Legends.** Uppercase letters and symbols are tiles, lowercase letters
  and digits are markers. `looks.OUTDOOR` and `looks.ROOM` list every
  character. Pass your own legend with `looks.basic(outdoor=...)`.
- **Roles** let one layout read differently per map: `.` is the map's
  `ground`, `:` its `path`, `~` its `water`, `,` its `tall` grass, `T` its
  `tree` and `*` its `deco`.
- **Markers.** A marker's spec says what stands there: `to` (a warp, with
  the landing worked out), `bldg` (a building drawn over the `%`
  footprint around the door), `tile`, and objects (`npc`, `trainer`,
  `sign`, `trigger`, `spawn`).
- **Terraces.** Pass `heights=` (one character per cell: digits for
  natural rock, `a`–`t` for masonry). Faces, rims and shadows are drawn
  from the height changes. `/` and `[` are stairs. The map gets an
  `elevation` layer, so stairs are the only way up (AUTHORING.md,
  "Elevation and stairs").
- **Seamless maps.** `R.connect("town", "north", "route1", 10, 4)` joins
  two maps and writes both sides.
- **Positions.** `R.positions()` gives every marker's tile. Feed it to
  `story.POS` so scripts can `warp_to(map, marker, facing)`.

## Story and music

```python
from pkmn.kit.story import flag, give_item, if_flag, say

S["elder"] = [if_flag("met_elder",
    [say("ELDER: Off you go.")],
    [say("ELDER: Take these."), give_item("potion", 3), flag("met_elder")])]
```

```python
def compose(M):
    mel = M.mml("o5 e4 g4 c4 e4 | d4. c8 d4 g4 |", "C", 4)
    M.song("town", 96, "C", [M.lead("pulse50", mel),
                             M.T("tri", M.bass("C G", "root", 2))], melody=mel)
```

Run `python src/score.py --check` for song lengths and out-of-key notes,
and `--wav DIR` to listen.

## Order of work

The Velmire handoff (`docs/VELMIRE_HANDOFF.md`, section 5) explains why
this order saves rework:

1. **Bible.** Fill in `STORY.md` (premise, cast, chapters, gates,
   difficulty) and `ART.md` (palette, proportions, scale checklist).
2. **Gray box.** Lay out every map in `layouts.py` with the default look.
   Wire doors and gates. Keep `gates.json` up to date.
3. **Vertical slice.** Bring one town and one route to final art, music
   and UI quality, and settle the art direction there.
4. **Story pass.** Scripts, trainers and encounters in `story.py`.
5. **Scale up** art and music to the rest of the maps.
6. **Polish and check.** Run `pkmn-lint`, the gate check and a full
   playthrough.

## Checking a game

```bash
pkmn-lint games/harbour            # schema, references, story flags, songs, warps
pkmn-check games/harbour           # gates.json: what each story stage can reach
pkmn-playtest games/harbour        # route.json, played headless by a bot
pkmn-preview games/harbour out/ --region --elev
```

- **`pkmn-lint`** errors on a flag something reads but nothing sets, an
  unknown song, status or `can_*` capability; it warns on a flag set but
  never read and a warp into a map with no warp back. `--strict` also
  lists sprite sheets and music files nothing uses.
- **`pkmn-check`** flood-fills the world with the engine's own movement
  rules for each stage in `gates.json` (its flags, the maps it must and
  must not reach), then checks that every NPC, sign, warp and trigger
  can be reached with every field move. Without `gates.json` it does
  only the last part.
- **`pkmn-playtest`** plays `route.json`: talk, fight every trainer on a
  map, beat a boss (retrying up to five times), walk into the grass for
  a wild battle, check flags, mark chapters. With `"walk": true` it
  walks between beats along paths found with `Nav`, so a beat it can't
  reach is a real problem. It prints party levels per chapter, battles,
  and tries per boss. `--chapters 1` is the quick CI run.
- **`pkmn-preview`** renders maps with object markers; `--region` stitches
  the seamless maps, `--elev` overlays heights and stair arrows.

## Velmire

`tools/velmire_*.py` now hold only Velmire's data: layouts, story,
score, title art and its `Region` (the default look with the tileset
named `velmire`). `tests/test_kit.py` rebuilds it into a temporary
folder and checks the result is byte-identical to `examples/velmire`, so
a kit change that alters its output fails the suite.
