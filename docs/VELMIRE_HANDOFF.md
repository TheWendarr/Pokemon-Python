# Velmire handoff: lessons learned

This document looks back at how `examples/velmire` ("Velmire: The Long
Quiet") was built. It covers what worked, what had to be redone, the UI
and technical patterns worth reusing, a better order of work for the next
game folder, and changes to the engine that would make custom games
easier to build.

Status when this was written (2026-12-06): `pkmn-lint --game
examples/velmire` reports 34 maps, 213 objects, 66 scripts, 0 errors and
0 warnings. `tools/velmire_check.py` passes every story stage. The
headless bot (`tools/velmire_playtest.py`) finishes the game with all
three heroes.

---

## 1. How it was built

Velmire took about two days of commits. Before Velmire, a polish pass on
the engine set the visual standard it was built to. While Velmire was
being made, it found gaps in the engine and pushed fixes back into it.

| Commit | What it did | Kind |
|---|---|---|
| `73be3b5` | Pixel font, letter-by-letter text, map fades, battle intro wipes, trainer "!" | Engine polish |
| `e395629` | Pixel-art UI skin (`ui.py`), pixel cursor, full-screen party grid | Engine polish |
| `b8b7aa9` | Autotiled edges, animated water, buildings (Triad) | Tooling |
| `6be8947` | Painted battle backdrops, platforms, full-size battlers, move effects | Engine polish |
| `86b465b` | Menus split into a package, `BattleScene` split into mixins | Refactor |
| `a430390` | `ANIMATIONS.md` spec, 77 codixel effect sheets | Engine polish |
| `9a516a7` | Status tag moved off the HP bar; `toxic` label fixed | Bug fix |
| `fd7f06c` | Story features: `set_player`, `visible_if`, rich `give_pokemon`, doubles from scripts, `screen` overlays | Engine features |
| `b48e45a` | **Velmire v1**: 34 maps, 60+ sheets, all scripts, playtest bot | Content |
| `08003f9` | Bag redesign; full-screen bag and party in battle | Engine UI |
| `d9994d6` | One save file per game folder (Velmire was loading Triad saves) | Bug fix |
| `fb41276` | **Velmire v2**: terraced maps, codixel tiles, 34-track score, animated title | Content + engine |
| `e4880d3` | Battle music no longer replaced by map music after dialog | Bug fix |
| `f373d57` | **Velmire v3**: organic layouts, big trees, chibi characters | Content |
| `6cce6df` | Double battles animated step by step; doubles AI targeting | Engine |

Every outdoor map was rebuilt three times: rectangles in v1, terraces in
v2, organic shapes in v3. The character art was redone twice. That
rework is the main source of the lessons below.

---

## 2. Lessons learned

### 2.1 Settle the art direction before making content in bulk

- **What happened.** v1 used `tools/art.py`-style procedural art. v2
  repainted the terrain with codixel ramps and dither. v3 replaced every
  character sheet with chibi templates and every forest with 2x2 trees.
  Each change touched all 34 TMX files or all 60+ sheets.
- **Lesson.** Before generating more than one or two maps, settle the
  palette ramps, tile style, character proportions (16x24 chibi, outline
  colour, three-tone shading), tree scale and elevation look. Build one
  "vertical slice" map at final quality, get it approved, and only then
  scale up.

### 2.2 Draw layouts with shape tools, not ASCII grids

- **What happened.** v1 layouts were hand-counted ASCII grids. That
  pushed the maps toward rectangles, and misaligned rows were easy to
  make. v3 added a small `Canvas` API (`tools/velmire_layouts.py`) with
  noisy blobs, crooked terrace edges and winding paths. The maps finally
  looked like landscapes.
- **Lesson.** Use the shape tools from the first pass. Keep ASCII for
  interiors, where right angles are correct.

### 2.3 The generator is the source of truth, and edits go into it

- `tools/make_velmire_region.py` and `tools/velmire_story.py` regenerate
  everything: tiles, TMX files, sheets, `game.json`, `scripts.json` and
  `encounters.json`. That is what made three full redraws affordable.
- The Triad commit (`b8b7aa9`) shows the risk. Its generator had to be
  taught to write the sprite tags, `engine_version` and `battle_bg`
  values that had been hand-edited into the output, or regenerating would
  have erased them.
- **Lesson.** Never hand-edit generated output. If a value only exists
  in the output, move it into the generator before the next run.

### 2.4 Automated checks made the rework safe

- `tools/velmire_check.py` flood-fills the world the way the player
  moves, stage by stage. It proves each story gate holds: what each stage
  can reach and what it must not reach yet. It also proves every object
  can be reached. Both map redraws passed it without anyone replaying the
  game.
- `tools/velmire_playtest.py` plays the whole story headless with
  `GreedyAI`, one run per hero. It found balance problems ("the bot needs
  a few tries" = medium difficulty) and wiring bugs in the scripts.
- `tools/map_preview.py` renders maps to PNG, so a layout can be checked
  without launching the game.
- **Lesson.** Write the gate check and the bot alongside the first map,
  not afterwards. They are what make large changes cheap.

### 2.5 Most bugs appeared where the engine met a second game

Velmire was the first large game to sit beside Triad, and most of its
bugs were integration bugs:

| Bug | Root cause | General lesson |
|---|---|---|
| CONTINUE in Velmire loaded a Triad save and crashed | One `save.json` shared by every game | Keep each game's state in its own namespace |
| Map music played over battle music | `on_resume` restarted map music even when another scene was on top | Lifecycle hooks must check who is on top of the stack |
| A stale song replaced the one just requested | Songs render off the main thread; an older request finished later | With async work, the latest request wins |
| Badly poisoned creatures showed no tag | The engine says `toxic`, the UI table said `bad-poison` | Share one enum between engine and UI; don't copy strings |
| An arrival event was dropped after a script warp | The event was queued while the warping script was still running | Test events that fire while another event is running |
| `screen` script command did nothing | It was documented but never drawn | Every documented command needs a test |
| `pkmn-lint` rejected documented settings | The schema had drifted from the docs | Generate lint schema and docs from one source |

### 2.6 Build for N battlers from the start

Double battles began as a separate code path that resolved a whole turn
at once and showed only its last few lines of text. Making them feel like
singles (`6cce6df`) meant rewriting the timeline around a per-battler key
(`side` in singles, `(side, slot)` in doubles). Even then, the scene has
to infer slots from the board, because engine events name the creature
but not its slot. **Lesson:** key battle presentation state by battler
position from day one, and put the slot in every event.

### 2.7 Keep commits small

`fb41276` and `f373d57` each changed every map, sheet and tile at once,
plus engine code. That made them hard to review and impossible to revert
in part. Commit layout, art, audio and engine changes separately.

---

## 3. UI principles to carry forward

These principles are why the current build looks polished. Treat them as
requirements for new screens.

### 3.1 One grid

- Everything sits on the art pixel grid: 1 art pixel = `SCALE` (4) screen
  pixels, scaled with nearest-neighbour. Tiles, sprites, frames, the
  font and the gauges all share it.
- Motion snaps to it as well: nothing moves by a fraction of an art
  pixel (`docs/ANIMATIONS.md` conventions).

### 3.2 One skin

- Every box, panel, button, move slot and type or status tag goes
  through `ui.draw_frame`: stepped corners, an outline and a bevel. A new
  screen should never draw its own rounded rectangle.
- Games restyle with 9-slice art (`ui/box.png`, `ui/panel.png`), not by
  forking code.
- One built-in pixel font (`pixelfont.py`), replaceable with
  `settings.font`.

### 3.3 Text

- Text reveals letter by letter. The first press completes the page and
  the next press advances. Holding the button speeds it up. A blinking ▼
  shows that the page is done. Speed is set with `settings.text_speed`.
- Text never overlaps. Long names are cut with "…". Values, labels and
  bars get their own columns (the summary STATS fix). The status tag sits
  on the name row, where the HP bar cannot cover it.
- Check contrast. Unselected rows on dark panels were once dark-on-dark
  (`GRID_TEXT` fixed it). Look at every list in both its selected and
  unselected states.

### 3.4 Layout

- Use full-screen screens instead of clipped lists. The in-battle bag and
  party became the full-screen versions because the small lists cut off
  entries.
- Screens share a layout family: a tab or pocket bar at the top, a detail
  card, an icon list and a footer of hints. The bag was redesigned to
  match the party screen.
- Use a 2x3 party grid in reading order, show empty slots, and make the
  selected card hop.

### 3.5 Feedback and focus

- Show what is active: the pixel ▶ cursor nudges, the battler choosing a
  command bobs and its box is outlined, and the target being picked
  blinks.
- Show consequences before they happen and as they happen: TMs show ABLE
  or NOT ABLE, HP bars slide as a potion heals, and an item that would
  have no effect is not spent. Refused actions are explained (balls in
  trainer battles).
- B always goes back, except when the choice is forced (replacing a
  fainted battler).

### 3.6 Transitions and timing

- Never cut abruptly. Warps fade out and back in. A battle intro flashes
  and then wipes: shutters for wild battles, an iris for trainers, so the
  player knows which kind it is before it starts. A trainer who spots
  you shows "!" with an alert sound.
- Animate in keyframes with deliberate holds (`ANIMATIONS.md`): wind-up,
  strike, a contact frame where the effect starts, then knockback. Crits
  shake the screen. Misses fly past with no burst.
- Keep timings in one place (`battle_timing.py`) so the game's pace can
  be tuned.

### 3.7 Audio is part of the UI

- Each place and fight type has its own music (town, route, dungeon,
  interior, wild, trainer, faction, rival, boss tiers, finale), with
  victory fanfares and a heal jingle. Music must carry over between
  scenes, and the latest request wins.

---

## 4. Technical concepts to reuse

### 4.1 Content pipeline

- **Separate places from words.** `make_<game>_region.py` holds maps,
  tiles, sprites and object placement. `<game>_story.py` holds dialogue,
  events, parties, encounters and the manifest. The story file has a
  small script DSL (`say`, `flag`, `if_flag`, `when`, `pages`) that writes
  `scripts.json`, so writers never edit raw JSON.
- **Map toolkit** (`velmire_maps.py`):
  - A `Tileset` adds tiles only when a map uses them.
  - Lowercase letters and digits in a layout mark objects.
  - `%` marks a building footprint, drawn around its door marker.
  - Doors link up automatically.
  - `Region.connect` builds the seamless edges between outdoor maps.
- **Terrain from heights.** Each tile has a height level, and the
  autotiler turns height changes into cliff faces, rims, notches, stairs
  (natural or masonry), one-way drops and foot shadows. There are several
  rock styles: granite, salt, earth, moss rock and masonry.
- **codixel painting** (`tools/codixel.py`): small palette ramps, surfaces
  shaded from scalar fields (fbm, height profiles), and quantization
  through a 4x4 Bayer matrix. `period` makes the noise tile seamlessly
  across 16x16 tiles. This gives every tile the same coherent, hand-made
  dither.
- **Big trees** (`velmire_forest.py`): 2x2 trees on a staggered lattice,
  with crowns reaching 8 px into the row behind so they overlap. Leftover
  cells get a matching one-tile tree, and a canopy tile fills the view
  past the map edge.
- **Characters from templates** (`velmire_chars.py`): one ASCII body per
  facing, recoloured from five base colours, with accessories layered on
  and shading ramps from codixel's `shade`. Legs are a separate template,
  so the walk frames only redraw what moves. Making 60+ consistent sheets
  costs a few lines each.
- **Music as data** (`velmire_music.py` and `velmire_score.py`):
  - Melodies are written in MML; harmony is written as chord symbols.
  - Bass, arpeggios, pads, comping and drums are generated from the
    chords.
  - Bar lines are checked, so a miscounted bar fails the build.
  - `--check` flags out-of-key notes and short loops, and `--wav` renders
    songs for listening.
  - The engine renders songbooks off the main thread and loops them
    seamlessly.
- **Layered title scene** declared in `game.json`: image layers, frame
  strips, scrolling, additive blending, rain, lightning, logo fade and
  bob. The art comes from `velmire_title.py`.
- **Determinism.** Generators use seeded hashes (`_hash(a, b, s)`), so
  running a generator twice gives the same output and diffs stay
  readable.

### 4.2 Engine runtime

- **Battle step timeline** (`battle_timeline.py`): battle engine events
  are compiled into timed steps (text, lunge, effect, HP drain, faint,
  EXP, level-up). `_move_outcome` looks ahead from each `MOVE_USED` to
  find out whether the move missed, hit or crit, and whom it hit, so the
  animation shows the real outcome.
- **Effect sheets with a procedural fallback.** The 77 codixel sheets
  plus `fx.json` play when present. If they are missing, the procedural
  effects draw instead.
- **Composition over god classes.** `BattleScene` is built from mixins
  (timeline, draw, doubles), and `menus/` has one module per screen
  group, re-exported for old imports.
- **Sprite fitting** (`Assets.battler_fit`): crop to the visible pixels
  and draw at the canvas pixel scale, stepping down only when the sprite
  is too large.
- **Story-facing engine features**: `set_player`, `{player}` in dialog,
  `visible_if` / `visible_unless`, rich `give_pokemon`, doubles from
  scripts, `cave_encounters`, `counter` tiles, `screen` overlays, music
  per trainer, and whiteout honouring `heal_point`.
- **One save per game folder**, and a save is only offered when it
  actually loads.

### 4.3 Verification

- **Static:** `pkmn-lint --game <dir>` checks the manifest, objects,
  scripts and sprites.
- **Reachability:** a per-stage flood fill over the real `World`, using
  the engine's own `LEDGE_FLAGS`.
- **Dynamic:** a headless bot playing every story beat with `Game(headless=True, seed=…)`.
- **Presentation tests** (`tests/test_presentation.py`,
  `test_menus_ui.py`) cover fades, the font, layouts, the skin and
  effect timing.
- **Visual:** PNG previews of maps.

---

## 5. Next game folder: a better order of work

1. **Bible first.** Write `STORY.md` (premise, cast, chapters, a gates
   table and a difficulty curve), as Velmire did. Add an art sheet
   (palette ramps, character proportions, tile and tree scale, rock
   styles) and a music sheet (key, tempo and instruments per area).
2. **Gray box.** Lay out every map with the Canvas tools and placeholder
   tiles. Wire the gates. Write `<game>_check.py` stage definitions
   **now**, and run it on every change.
3. **Vertical slice.** Bring one town and one route to final art, music
   and UI quality. Review it in the game. This is where the art
   direction gets settled.
4. **Story pass.** Write the scripts in the DSL, the trainers and the
   encounters. Get the playtest bot to the ending with every hero or
   branch.
5. **Art at scale.** Apply the approved style to the remaining maps and
   sheets. Commit per area, with `map_preview` PNGs.
6. **Score.** One song per place and battle type, checked with
   `--check`, plus fanfares and jingles.
7. **Polish.** Title scene, transitions, special battles (doubles,
   finale), epilogue and post-game.
8. **Final check.** Lint, gate check, bot for every hero, test suite, and
   a full human playthrough.

Habits:

- **Reuse instead of copying.** `velmire_maps`, `velmire_layouts.Canvas`,
  `velmire_terrain`, `velmire_forest`, `velmire_chars` and
  `velmire_music` work for any game but carry Velmire's name. Move them
  into a shared kit (see 6.1) before the next game starts, so it doesn't
  fork them into `<newgame>_*`.
- **Keep the palette and score data apart from the code** (per-game
  `palette.py` and `score.py`), so the next game only swaps data.
- **Test the new game alongside the others.** Add it to
  `test_examples_boot.py` and run the full suite, so a change made for
  one game doesn't break another.
- **Name engine terms exactly as the engine does** (status names, event
  types, flags). Import the constants instead of retyping strings.
- **Commit generated outputs and their generator together**, and never
  hand-patch outputs.

---

## 6. Suggestions for the engine

### 6.1 Ship an authoring kit

- Move the generic tools into a package such as `pkmn/kit/`:
  - `Canvas` (layout shapes)
  - `Region`, `Map` and `Tileset` (TMX writer, markers, auto-doors,
    connections)
  - the terrain autotiler and codixel port
  - the tree planter
  - the character template builder
  - the MML and chord compiler
- Add a `pkmn-new-game <name>` command that creates a game folder plus
  `make_region.py`, `story.py`, `palette.py`, `score.py`, a starter
  `STORY.md` and a gates file.
- Use one shared script DSL (`say`, `flag`, `if_flag`, `pages`, …) so
  every game doesn't redefine it.

### 6.2 Turn the checks into engine tools

- `pkmn-check --game <dir>`: a generic version of `velmire_check.py`,
  driven by a `gates.json` in the game folder that lists, for each stage,
  the flags and field moves it has and the maps it must and must not
  reach.
- `pkmn-playtest --game <dir> --route route.json`: a generic bot that
  follows a route file of story beats and choices, instead of a
  hard-coded script per game.
- `pkmn-preview --game <dir>`: `map_preview.py` as a supported command,
  with an option to render the whole region as one image.
- Extend lint to catch:
  - flags that are read but never set, or set but never read
  - songs, sprites or maps that are referenced but missing, or present
    but never used
  - doors with no partner
  - unreachable objects (from the check tool)

### 6.3 Runtime

- **Put slot and position in battle events.** Remove the doubles
  board-inference workaround, and make triples or rotation battles
  possible.
- **Share engine identifiers with the UI.** Status names, event types
  and field moves should come from one enum used by the engine, the UI
  and lint.
- **Scene lifecycle.** Separate `on_resume` (a scene above was popped)
  from "became top". Give audio an owner and priority (battle > dialog >
  map) instead of checking for each case.
- **Heights as a map layer.** Today the generator bakes terraces into
  tiles. A `height` layer the engine autotiles when the map loads would
  let maps edited in Tiled get cliffs and stairs without the Python
  pipeline.
- **Theme tokens.** Let `game.json` set UI colours (panel, text, accent,
  HP colours) and timings (text speed curve, fade length), alongside the
  9-slice art.
- **Saves.** Multiple slots, a `game_id` and save-format version in each
  save, and migrations.
- **Hot reload.** Reload maps, scripts and songs from a debug key while
  the game is running. Together with the cheat terminal, this would
  shorten every iteration.
- **Finish the animation spec.** `docs/ANIMATIONS.md` still lists items
  marked New or Rework:
  - idle breathing
  - recall and switch-out
  - multi-hit and no-effect
  - per-move overrides
  - ability and item pop-ups
  - weather
  - the level-up and evolution rework
  - running, tall grass and bumping into walls
  - menus opening
  - the low-HP warning

  These are the next visible polish wins, and every game gets them for
  free.
- **Distribute game folders.** Allow `pkmn-play --game velmire.zip`, so a
  finished game can be shared as one file.

---

## 7. Quick reference

| Need | Where |
|---|---|
| Story, cast, gates, difficulty | `examples/velmire/STORY.md` |
| Rebuild all Velmire content | `python tools/make_velmire_region.py` |
| Rebuild the soundtrack | `python tools/velmire_music.py [--check] [--wav DIR]` |
| Rebuild the title art | `python tools/velmire_title.py` |
| Gate and reachability check | `python tools/velmire_check.py` |
| Balance bot | `python tools/velmire_playtest.py HERO [SEED] [-v]` |
| Lint | `pkmn-lint --game examples/velmire` |
| Animation targets | `docs/ANIMATIONS.md` |
| Engine layout | `docs/ARCHITECTURE.md` |
| Authoring reference | `AUTHORING.md` |
