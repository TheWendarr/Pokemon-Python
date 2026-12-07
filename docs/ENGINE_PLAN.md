# Engine implementation plan

This plan turns the engine suggestions in
[`VELMIRE_HANDOFF.md`](VELMIRE_HANDOFF.md) (section 6) into work that can
be scheduled. It adds one new item: a proper elevation and stairs system
(workstream B).

Each workstream lists the problem, the design, the files it touches, the
steps, the tests and what "done" means. Sizes are rough: **S** is under a
day, **M** is one to three days, **L** is a week or more.

Baseline when this was written (2026-12-06): 414 tests pass and 1 is
skipped. `pkmn-lint --game examples/velmire` is clean, and
`tools/velmire_check.py` passes.

---

## 0. Ground rules for every workstream

1. **Existing games keep working without edits.** Every new map
   property, layer or manifest key is optional, and its default matches
   today's behaviour. `test_examples_boot.py` must pass after every
   merge, for every folder in `examples/`.
2. **One source for each rule.** Movement, identifiers and schema each
   live in one module. The overworld, lint, the check tool and the bot
   all import that module instead of re-implementing it. Several bugs in
   the handoff came from copies that drifted apart.
3. **Docs, lint and tests ship with the feature.** A change is not done
   until `AUTHORING.md`, `contract.py` and a test all describe it.
4. **Small commits.** Engine changes, content migration and generated
   output go in separate commits.

---

## 1. Order of work

```
Phase 1  Foundations        A  shared identifiers      (S)
                            A2 scene and audio lifecycle (S)
                            B1 movement module         (M)   <- before B and F
Phase 2  World              B  elevation and stairs    (L)
                            D  saves                   (M)
Phase 3  Authoring          E  authoring kit + new-game (L)
                            F  check / playtest / preview / lint (L)
Phase 4  Battle and polish  C  slot-aware events       (M)
                            G  theme tokens            (S)
                            I  animation backlog       (L, can be split)
Phase 5  Workflow           H  hot reload              (M)
                            J  zipped game folders     (M)
```

Dependencies:
- **B1** (one movement function) comes first. Stairs (B) change the
  movement rules, and the check tool (F1) and lint (F4) must use the
  same rules.
- **A** comes before **C** and **F4**: slot events and lint both use the
  shared enums.
- **E** comes before **F2**: the playtest route format lives in the kit.
- **J** comes after **E** and **H**: both change how files are loaded,
  and J abstracts file access.
- **C**, **G** and **I** don't depend on anything else and can run in
  parallel once phase 1 is done.

---

## A. Shared engine identifiers (S)

**Problem.** The engine calls a status `toxic`, but the UI tables also
carry `bad-poison` (`dialog.py:48-57`). Event types, field moves and
statuses are written as plain strings in several places, so a typo
fails silently.

**Design.** Add `pkmn/core/ids.py` with `str` enums:
- `Status`: burn, poison, toxic, paralysis, sleep, freeze
- `Volatile`: confusion, curse, …
- `FieldMove`: cut, surf, rock_smash, waterfall, flash, headbutt, …
- `Capability`: the `can_*` flags

Being `str` enums, they still compare equal to the existing strings, so
saves and JSON don't change.

**Steps.**
1. Create the enums, using the engine's current values as the canonical
   ones.
2. Change the UI tables (`dialog.py` colours and labels,
   `battle_timeline.STATUS_FX`) to be keyed by `Status`. Keep
   `bad-poison` only as an alias for reading.
3. Build `contract.CAPABILITY_FLAGS` from `Capability`.
4. Add a test asserting every `Status` value has a label, a colour and an
   FX entry. This catches the next `toxic`-style gap automatically.

**Done when** no presentation module defines a status or capability
string of its own, and the completeness test passes.

---

## A2. Scene lifecycle and audio ownership (S)

**Problem.** `Game.pop()` calls `on_resume()` on the new top scene even
when that scene immediately pushes another one (`scene.py:198`). The
music bug was fixed with a special case in `overworld.on_resume`. Every
future scene that starts music would need the same check.

**Design.**
- Split the hook in two:
  - `on_resume()`: a scene above this one was popped. It runs logic,
    such as continuing a script.
  - `on_focus()`: this scene is on top after the stack settles. It runs
    presentation, such as music.

  `Game.tick` calls `on_focus` once at the end of the frame for the top
  scene, if the top changed during that frame.
- Each scene declares the music it wants with a `music` property (or
  `None` to inherit). On focus, the audio system plays the top scene's
  music, skipping scenes that inherit. Dialog scenes inherit, so a
  battle opened from a dialog keeps its track without a special case.

**Steps.**
1. Add `on_focus` and the focus check in `Game.tick`.
2. Move the music logic out of `overworld.on_resume` into `on_focus`.
3. Do the same for battle and title.
4. Keep the existing tests in `test_songbook_title.py` and add one: push
   dialog → battle → pop → pop, and assert the music sequence.

**Done when** no scene checks `self.game.scenes[-1] is self` to decide
about music.

---

## B1. One movement module (M)

**Problem.** The movement rules are spread across `overworld.py`
(`_blocked`, `_walkable_dir`, `_can_cross`, `_has_ledge`, `_is_surf`,
each with separate branches for seamless and non-seamless maps).
`tools/velmire_check.py` copies them, and so do the lint `_blocked`
helper and NPC pathing. Elevation will make the rules more complex, so
they need one home first.

**Design.** Add `pkmn/game/nav.py`:

```python
@dataclass(frozen=True)
class Pos:          # where a walker is
    map_id: str
    x: int
    y: int
    elev: int = 0

@dataclass(frozen=True)
class Step:         # the result of trying to move
    ok: bool
    dest: Pos | None
    kind: str       # "walk" | "stairs" | "ledge" | "surf" | "blocked" | "bump"
    tiles: int = 1  # 2 for a ledge hop
    rise: int = 0   # change in elevation, used by the presentation

class Nav:
    def __init__(self, world, caps: set[str], occupied=lambda pos: False): ...
    def step(self, at: Pos, facing: str, surfing: bool) -> Step: ...
    def neighbours(self, at: Pos, surfing: bool) -> Iterable[Pos]: ...
```

`Nav` resolves seamless edges itself, so callers never branch on
`is_seamless`.

**Steps.**
1. Write `Nav.step` so it reproduces today's behaviour exactly: ledges,
   directional blocks, surf, Cut, Rock Smash, waterfall, z layers and
   seamless edges.
2. Make the overworld use it: `handle()` calls `nav.step` and plays the
   result.
3. Make `velmire_check.py` use it (`neighbours` replaces its own flood
   rules).
4. Move NPC pathing (`move_npc`) and the lint `_blocked` helper onto it.

**Tests.**
- A parity test walks every example map with the old and new code paths
  before the old ones are deleted.
- Existing seamless, ledge and field-move tests keep passing.

**Done when** `grep -n "is_seamless" overworld.py` only finds camera and
drawing code.

---

## B. Elevation and stairs (L)

### B.1 What is wrong today

There are two unrelated half-systems:

1. **Velmire's terraces only exist in the art.**
   - `velmire_maps.py` stores a height for every cell and autotiles
     cliff faces, rims and stairs from it.
   - The engine never sees those heights. Faces and rims are exported as
     plain `blocked` tiles, and stairs as ordinary walkable tiles.
   - As a result, nothing happens when you climb. The player walks
     onto a stair at normal speed with no rise, and side stairs look
     like flat ground.
   - Any map drawn in Tiled has to set every cliff tile to `blocked` by
     hand.
2. **The engine's Z system (`z` layer property, `z_up` / `z_down` tile
   flags) is unused by every example and fragile:**
   - **Absolute targets on a single tile** (`tilemap.z_transition`). A
     stair tile tagged `z_up: 1` puts the player at level 1 whichever way
     they walk across it, so each staircase needs a matching `z_down`
     tile placed exactly right at the other end.
   - **Elevation resets to 0 on every map load** (`overworld.py:118`).
     A warp can never land on a bridge or upper floor.
   - **NPCs have no elevation.** `_occupied`, trainer line of sight
     (`map.blocked(x, y)` with z defaulting to 0) and interaction ignore
     levels. A trainer on a bridge can spot you under it.
   - **Encounters ignore elevation.** `_on_arrive` calls
     `self.map.is_grass(*st.tile)` without z, so grass under a bridge
     triggers encounters while you are on the bridge.
   - **No validation.** Lint doesn't know about z, so a broken staircase
     is only found by playing.

### B.2 Design: one elevation per cell, with transition cells

This uses the well-tested approach of many 2D tile RPGs. Every cell has an
**elevation**. A walker has a current elevation. Moving between
different elevations is only possible through **transition** cells
(stairs, ramps, ladders).

**Data: an `elevation` tile layer** (optional; if it is missing, every
cell is 0 and nothing changes).
- It is a tile layer named `elevation`, painted with a small engine-made
  tileset `elevation.tsx` shipped in `pkmn/game/data/`.
- The layer is never drawn. In Tiled it can be shown as coloured numbers
  while editing.
- Tile properties in that tileset:

| Tile | Properties | Meaning |
|---|---|---|
| `0` … `15` | `elev: n` | Plain ground at elevation n |
| `stairs` | `transition: true`, `axis: ns` or `ew`, `low`, `high`, `up: north/south/east/west` | Staircase between two levels. `up` is the direction you face to climb. |
| `ramp` | same as `stairs` | A gentle slope; looks like stairs but has no step sound or slowdown |
| `ladder` | same, with `axis: ns` only | Climbed facing away from the camera with a climbing animation |
| `any` | `transition: true` with no axis | Walkable from any elevation (doorways, flat landings) |
| `bridge` | `elev: n`, `under: m`, `axis` | Walkable at n along the axis and at m underneath, across it |

**Movement rules** (all in `Nav.step`):
1. Moving from a plain cell to a plain cell is allowed only when both
   have the walker's elevation. Cliffs therefore block **automatically**:
   the `blocked` flags on cliff faces become optional.
2. Entering a `stairs` / `ramp` / `ladder` cell is allowed only along its
   axis, and only from a cell at `low` (from the downhill side) or `high`
   (from the uphill side). Leaving it works the same way. While on the
   cell, the walker's elevation is "between" (`low + 0.5` internally).
   Walking against the side of a staircase gives a bump.
3. When a step finishes on a plain cell, the walker takes that cell's
   elevation. Elevation is a result of where you are standing, so it can
   never drift out of step with the map (this replaces absolute
   `z_up` / `z_down`).
4. A `bridge` cell is walked at `elev` along its axis, and at `under`
   when crossing beneath it. The walker's elevation decides which.
5. **Ledges** become a drop: a `ledge_*` tile at elevation n hops the
   walker to the landing cell and takes on the landing cell's elevation.
   Ledges keep working on maps without an elevation layer.
6. **Surfing**: water cells carry an elevation like any other cell, so
   different water levels connect only through waterfall transitions.
   The existing `waterfall` flag becomes a transition of
   `kind: waterfall` that needs `can_waterfall`.

**Rendering.** The existing per-layer `z` property is kept for drawing
and becomes an **elevation band**: a layer with `z: k` draws above a
walker whose elevation is below k. This is today's `_is_over` logic,
driven by elevation. A bridge's deck layer has `z: n`, so it covers
walkers underneath and lies under walkers on top. NPCs are drawn in the
same two passes as the player, using their own elevation.

**Everything that must respect elevation:**
- `_occupied`, which becomes `occupied(pos)`: two walkers only collide at
  the same elevation, or when either is on a transition cell.
- Trainer line of sight: the ray stops at any cell the trainer couldn't
  walk to at their elevation, so a trainer on a bridge doesn't see under
  it.
- Interaction: you can only talk to an NPC at your elevation, or across
  a `counter`.
- Encounters, grass rustle and surf checks use the walker's elevation.
- Warps:
  - A warp target can give `elev`. Without it, the walker takes the
    landing cell's elevation. This removes the reset to 0.
  - Saves already store `z`, which is renamed to `elev` (and still read
    as `z`).
- Seamless crossing: the walker takes the destination cell's elevation.
  Lint warns when the cells on either side of an edge disagree.
- Map objects get an optional `elev` property. By default an object
  takes its cell's elevation, so existing maps need nothing.

### B.3 How stairs should feel

All of this is presentation only; `Nav.step` returns `kind="stairs"` and
`rise=±1`:

| Effect | Spec |
|---|---|
| Speed | Steps on stairs take `STAIRS_SPEED_MUL = 0.75` of the walk speed (running: 0.85), settable with `settings.stairs_speed`. Ramps use normal speed. |
| North-south stairs | The camera follows as usual. A 1 px "step" bob plays on frames 4 and 12 of the walk cycle, so each stair tread reads. |
| East-west (side) stairs | The sprite rises or falls by `rise * TILE/2` over the step, eased in and out, and the shadow stays on the ground line. Without this, side stairs look like flat ground, as they do today. |
| Ladders | The sprite faces away and plays a two-frame climb cycle. Optional sheet row `climb`, falling back to the "up" walk frames. |
| Sound | `stairs` footstep SFX on each step (stone or wood, from the tile's `material` property). |
| Encounters | No wild encounters on transition cells. |
| Running into a stair's side | The usual bump sound and a 2 px nudge (this is also an `ANIMATIONS.md` 4.4 Rework item). |
| NPCs | NPCs use the same speed and offsets on stairs, so scripted walks up a stair look right. |

### B.4 Authoring and tooling

- **Tiled:** ship `pkmn/game/data/elevation.tsx` with a palette of
  numbered tiles, and document a workflow: paint elevations, then drop
  stairs between levels.
- **Generators:** `velmire_maps.Map` already has the heights. Its TMX
  writer (`write_tmx`) adds the `elevation` layer:
  - each cell's level, from `Map.level`;
  - `@stairs` / `@woodstairs` cells as `stairs`, with axis, low, high
    and `up` taken from the face or rim it cuts through (the `kind`
    worked out in `resolve`).

  The kit version (E) does this for every game.
- **Lint (F4):**
  - every transition connects a `low` cell and a `high` cell along its
    axis;
  - no plain cell sits next to a cell one level higher without either a
    blocked tile or a transition in between (warning: "invisible cliff");
  - objects stand on cells at their elevation;
  - warp landings and seamless edges agree on elevation.
- **`pkmn-preview --elev`** overlays elevation numbers and stair arrows
  on the rendered map.

### B.5 Migration and compatibility

- **No `elevation` layer:** every cell is 0, and movement is the same as
  today. The parity test from B1 proves this.
- **`z_up` / `z_down` tiles:** read as transitions with
  `low = min(current, target)` and `high = max(...)`, with the axis
  inferred from neighbours. Lint suggests converting them. They are
  removed in the next major `engine_version`.
- **`GameState.z`:** renamed to `elev`. The save loader reads either
  name.
- **Velmire:** regenerate with the elevation layer, run `velmire_check`
  (which now uses `Nav`) and the bot for every hero, then remove the
  `blocked` flags from rims (but not faces) in a follow-up commit, to
  prove the elevation rules are doing the blocking.

### B.6 Steps

1. `elevation.tsx`, layer parsing in `TileMap` (`elev_at(x, y)` and
   `transition_at(x, y)`), and contract constants. (S)
2. Elevation rules in `Nav.step`, plus unit tests on small hand-built
   TMX fixtures:
   - straight stairs, side stairs, ladder;
   - a bridge over a path, and a bridge over water;
   - a ledge between levels, a seamless edge, and a warp to an upper
     floor. (M)
3. Make NPCs, trainer line of sight, interaction, encounters and warps
   elevation-aware, and rename `z` to `elev` in the save. (M)
4. Presentation from B.3: speed, side-stair rise, bob, SFX, ladder
   frames. Add timing constants to a new `overworld_timing.py`. (M)
5. Lint and preview support. (S)
6. Velmire migration (generator change, regeneration, checks), as its
   own commit. (S)
7. Docs: `AUTHORING.md` "Elevation and stairs" section,
   `ARCHITECTURE.md`, and `ANIMATIONS.md` 4.x entries. (S)

**Done when**:
- a fixture map with a bridge over a path, side stairs and a ladder
  plays correctly in tests;
- Velmire's gates still hold and the bot still finishes;
- climbing a Velmire stair visibly slows the walk and side stairs rise.

---

### B.7 What was built (2026-12-06)

Done: B.6 steps 1, 2, 4 (most), 5 (lint only), 6 and 7. The build
changed the design in a few places:

- **The walker has no elevation of its own.** The height comes from the
  cell being stood on, so there is no state to save, migrate or reset on
  warps. `GameState.z` keeps its old meaning, the bridge layer.
- **Stairs need no `low` / `high` properties.** A staircase is just a
  direction. The rule only asks that steps onto, along and off it follow
  that direction, and lint checks the run's ends climb the right way.
  `elevation.infer_stairs` points generated stairs uphill.
- **Heights are per map.** Velmire numbers each map's terraces on its own
  scale, so steps across a seamless edge aren't height-checked. Matching
  heights across maps would mean renumbering every map, for no gain in
  play.
- **Wide staircases can be crossed sideways** between their own cells.
  Velmire's 2-wide stairs needed it, and players expect it.
- **Side stairs bob instead of lifting.** In Velmire's top-down
  projection, both ends of a side staircase are drawn on the same row, so
  a half-tile lift would snap back at the top. Every staircase gets a
  one-art-pixel tread bob, a slowdown and a step sound instead.
- **Waterfalls are `ramp` stairs** in generated maps: the height rule
  lets them climb, and the `waterfall` flag still needs `can_waterfall`.

Still open, carried into later workstreams:

- **Bridges** still use the layer `z` system with `z_up` / `z_down`
  tiles. Folding them into elevation (the `bridge` cell in B.2) waits
  for a game that needs one. No example uses bridges today.
- **Ladder sheet row:** ladders reuse the "up" walk frames.
- **NPC elevation:** NPCs stand on cells, so talking and sight already
  respect heights. An explicit `elev` property on objects isn't needed
  yet.
- **`pkmn-preview --elev`** overlay moves to F3, and the "invisible
  cliff" lint warning moves to F4.

## C. Slot-aware battle events (M)

**Problem.** `Event` has a `side` but no slot (`battle/events.py:88`).
`battle_doubles.py:73-110` rebuilds a board from `SEND_IN` events and
guesses which battler each later event means by matching names, which
breaks when both slots hold the same species.

**Design.** Add `slot: int | None = None` to `Event`. The engine fills it
wherever it knows the `BattlePokemon` (it already calls `side_of(bp)`),
and `to_dict` includes it.

**Steps.**
1. Add a helper `Event.of(type, bp, data)` that fills side and slot from
   the battler.
2. Move every call site in `engine.py`, `moves.py` and `passives.py`
   that has a battler over to the helper.
3. Make `battle_timeline` key events by `(side, slot)` when a slot is
   present.
4. Keep the board inference only as a fallback for events without a
   slot, and add a test that fails if any event emitted during a doubles
   battle lacks one.
5. Add a mirror-match test: two of the same species on one side.

**Done when** the fallback never triggers in the doubles test suite.
This also unblocks triple battles later.

**Built (2026-12-07).** `Event.slot`, set through
`BattleEngine.event(type, bp, data, side=None)` (on the engine rather
than `Event.of`, because the slot comes from the engine's field). About
380 call sites in `engine.py`, `moves.py` and `passives.py` moved over
by a script that kept their layout: an event about a battler gets its
slot, including move-failed and missed events about the move's user.
Events about a whole side (screens, hazards, running, catching) keep
`slot=None`. `battle_doubles._event_keys` reads the slot; name matching
is left as `_guess_key` and counts `slot_fallbacks`. Tests: every event
naming a battler in 12 seeded random doubles battles (mirror teams included)
has the slot that holds it, a mirror match, and Roar.

Writing the tests found two doubles bugs, now fixed:
- Roar, Whirlwind, Dragon Tail, Red Card and Eject Button always
  replaced the Pokemon in slot 0, whichever one was hit.
- While a doubles move runs, slot 0 is pointed at the actor so the
  singles move code works. A switch during a slot-1 move (Baton Pass,
  Red Card) wrote into that stand-in, so the move's cleanup undid it
  (found by reading the code; the test data has no Baton Pass or held
  items to test it with). The
  engine now keeps the real field in `field(side)` during the move,
  `_set_active` writes to it, and the move ends by restoring it.

---

## D. Saves (M)

**Problem.** There is a single slot, no `game_id` and no format version
(`save.py`). A Triad save loaded in Velmire was only caught by checking
whether its map existed.

**Design.**
- The save file holds:
  `{"format": 2, "game_id": manifest.id, "engine_version", "slot", "saved_at", "playtime", "state": {...}}`.
- Each game declares a `game_id` in `game.json`, defaulting to the folder
  name.
- **Slots:** `saves/<game_id>/slot1.json` … `slot3.json`. The legacy
  `save.json` and `save-<folder>.json` files are imported into slot 1
  the first time they are found.
- **Migrations:** a `MIGRATIONS = {1: fn, 2: fn}` table upgrades old
  formats step by step. `z` → `elev` (from B) is the first real
  migration.
- **Title screen:** CONTINUE opens a slot picker showing location,
  playtime, party icons and the hero's sprite. NEW GAME asks which slot
  to use.
- **Safety:** keep the atomic write that exists today, plus a
  `.bak` copy of the previous save.

**Done when**:
- loading another game's save is refused with a message, not a crash;
- old saves load through the migration chain (tested with fixture files
  from formats 1 and 2).

---

**Built (2026-12-06).** Slots, envelope, migrations, `.bak`, legacy
import, the picker and play time are in, as designed, with three
differences:
- One-file mode stays (`--save`), for tools and tests.
- The `z` → `elev` migration wasn't needed: B gave the walker no
  elevation state.
- The picker shows the hero's standing sprite, not an animated one.

## E. Authoring kit and `pkmn-new-game` (L)

**Problem.** The best tools are named after Velmire and live in
`tools/`: the Canvas, `Region`, `Tileset`, the terrain autotiler, the
tree planter, the character builder and the MML compiler. The next game
would end up copying them.

**Design.** Create a `pkmn/kit/` package, installed with the engine:

| Module | Moved from | Notes |
|---|---|---|
| `kit/pixel.py` | `tools/codixel.py` | Unchanged API; keep the attribution |
| `kit/canvas.py` | `velmire_layouts.Canvas` | Blobs, crooked edges, paths, seeded `_hash` |
| `kit/region.py` | `velmire_maps` (`Tileset`, `Map`, `Region`, `write_tmx`) | Legends passed in by the game instead of hard-coded. Writes the `elevation` layer (B). |
| `kit/terrain.py` | `velmire_terrain` | Painters take a `Palette` object |
| `kit/forest.py` | `velmire_forest` | Styles registered by the game |
| `kit/chars.py` | `velmire_chars` | Templates plus accessory registry; base body as data |
| `kit/music.py` | `velmire_music` | MML, chords, accompaniment, `--check`, `--wav` |
| `kit/story.py` | `velmire_story` DSL | `say`, `flag`, `if_flag`, `when`, `pages`, `battle`, `give`, … |
| `kit/title.py` | `velmire_title` helpers | Layer writer for `title.scene` |
| `kit/palette.py` | new | Named ramps, loaded from a game's `palette.py` or JSON |

**`pkmn-new-game <name>`** creates:

```
games/<name>/                       # or any target path
  game.json                         # game_id, engine_version, minimal manifest
  STORY.md                          # premise / cast / chapters / gates / difficulty template
  ART.md                            # palette ramps, proportions, tile & tree scale checklist
  gates.json                        # empty stage list for pkmn-check (F1)
  route.json                        # empty playtest route (F2)
  src/
    palette.py  score.py  layouts.py  story.py  build.py   # build.py = make_region equivalent
```

Running `python src/build.py` on the new folder produces a one-room game
that boots, so the scaffold is tested from the first day.

**Steps.**
1. Move the modules one at a time. After each move, Velmire's generator
   imports from `pkmn.kit` and running it gives **byte-identical**
   output (a diff check in CI).
2. Turn hard-coded legends, palettes and output paths into parameters.
3. Write the scaffold command and its templates.
4. Add a test: scaffold into a temp directory, build it, then boot it
   headless.
5. Docs: a new `docs/KIT.md` showing the gray box → vertical slice →
   scale-up workflow from the handoff.

**Done when**:
- `tools/velmire_*.py` contain only Velmire's data (palettes, layouts,
  story, score);
- Triad's generator can use the kit too (optional stretch goal).

**Built (2026-12-06).** `pkmn/kit` and `pkmn-new-game` are in;
`docs/KIT.md` describes them. Velmire's generator runs on the kit, and
`tests/test_kit.py` rebuilds it into a temp folder and checks it is
byte-identical to `examples/velmire`. Differences from the design:
- **One `Look` instead of per-module parameters.** The region builder
  takes a `Look`: grounds, waters, the tile catalogue, legends,
  building painter and custom roles. `kit/looks.py` holds the catalogue
  and the default legends. They were Velmire's, so `velmire_maps.py` is
  now a few lines.
- **`velmire_art.py` moved too**, as `kit/props.py`. The tile catalogue
  needs its props and interiors, and a new game should have them.
  `tools/art.py` moved to `kit/art.py`, because the other generators
  share it.
- **Painters keep their ramps as module registries** (`terrain.RAMPS`,
  `forest.RAMPS`, `props.STYLES`), which a game's `palette.apply()` can
  extend. There is no `Palette` object and no `kit/palette.py`.
- **Not moved:** `velmire_title.py` (its layers are Velmire's art; a
  generic `kit/title.py` waits for a second animated title) and
  Triad's generator (the stretch goal).
- The marker helpers (`npc`, `sign`, `trigger`, `door`, `both`) moved
  into `kit/region.py`, and the story DSL gained `give_item`.
- `gates.json` / `route.json` are scaffolded with the shapes F1 and F2
  describe, but nothing reads them until F lands.

---

## F. Verification commands (L)

### F1. `pkmn-check` (M)

Turn `velmire_check.py` into an engine command driven by
`<game>/gates.json`:

```json
{"start": {"map": "marguerite", "tile": [5, 8]},
 "stages": [
   {"name": "A", "flags": [], "reach": ["ferrows_landing"], "not_reach": ["peatwater_causeway"]},
   {"name": "B", "flags": ["checked_in", "can_cut", "beat_hesper"], "reach": ["glowcap_wood"]}
 ],
 "ignore_unreachable": ["marguerite:npc:ferryman"]}
```

It uses `Nav.neighbours` (B1), so elevation, stairs and field moves
follow the real rules. It also reports objects that can never be reached
and maps no stage can reach. With `--json` it gives output for CI.

### F2. `pkmn-playtest` (M)

Generalise `velmire_playtest.py`. The bot (GreedyAI, a potion budget,
healing at clinics) moves into `pkmn/kit/playtest.py`. A game supplies
`route.json`: an ordered list of beats, such as
`{"goto": "map:x,y"}`, `{"talk": "npc"}`, `{"choose": 1}`,
`{"expect_flag": "beat_hesper"}` and `{"battle": "any"}`. Pathfinding
between beats uses `Nav`.

It reports levels, tries per boss and time per chapter. Options:
`--hero N --seed S --until <beat>`.

### F3. `pkmn-preview` (S)

Promote `tools/map_preview.py`. `--region` stitches the seamless maps
into one image, and `--elev` and `--objects` add overlays.

### F4. Lint extensions (M)

| Check | Severity |
|---|---|
| A flag read in a condition but never set by any script, manifest or trainer | error |
| A flag set but never read | warning |
| A song, sprite or map referenced but missing | error |
| A file in the folder that nothing references | warning (`--strict`) |
| A door or warp whose target has no matching return | warning |
| Elevation checks from B.4 | error / warning |
| Unknown status, capability or field-move strings (using A's enums) | error |
| Settings and manifest keys missing from the schema, with the schema generated from the same table as the `AUTHORING.md` settings section | error |

Also give `--game` a positional alias, so `pkmn-lint examples/velmire`
works the way people naturally type it.

**Done when** CI runs lint, check and a short playtest (`--until`
chapter 1) for every example folder that ships `gates.json` and
`route.json`.

**Built (2026-12-07).** All four commands, plus CI steps for them and
for a freshly scaffolded game. Velmire ships `gates.json` (the old five
stages give the same 14/21/29/31/33 maps) and `route.json`; the
route-driven bot reproduces the old bot's run exactly (seed 1, hero 0:
same levels, battles and frame count). Differences from the design:
- `pkmn-playtest` lives in `pkmn/kit/playtest.py`; check and preview in
  `pkmn/cli`. The `tools/velmire_*` and `map_preview` scripts are now
  wrappers.
- Routes can walk (pathfinding with `Nav`, through warps and seamless
  edges) or teleport (`"walk": false`). Velmire teleports, like its old
  bot, because walking needs field-move prompts the bot doesn't answer
  yet. The scaffold walks.
- `--chapters N` was added for CI; `--until` names a chapter.
- Lint: flags, songs, statuses, capability names, warp returns and
  `--strict` unused files are in, plus the positional game argument.
  Not done: moving lint's map rule onto `Nav` (lint stays pygame-free),
  and generating the settings schema from the AUTHORING table.
- The new checks found pre-existing content problems, left for a
  content pass: Triad's two north warps on `route_shoreline` sit on
  blocked tiles, Seamless's `rock.tmx` is an orphan map, and Velmire,
  Isleton and Triad set a few flags nothing reads.

---

## G. Theme tokens (S)

**Design.** Add an optional `theme` block to `game.json`, read by `ui.py`
and `battle_timing.py`:

```json
"theme": {
  "colors": {"panel": [24,28,44], "panel_text": [196,202,216], "box": [248,244,232],
             "box_text": [40,40,48], "accent": [255,196,108],
             "hp_high": [88,200,96], "hp_mid": [232,200,64], "hp_low": [216,72,64]},
  "frame": {"corner_step": 2, "bevel": true},
  "timing": {"fade_frames": 18, "text_speed": "mid", "cursor_nudge": true}
}
```

Today's constants become the defaults. 9-slice art still overrides frame
drawing. Add a test that each token changes the rendered pixels, plus a
contrast check that warns when text and panel colours are below 4.5:1
(the dark-on-dark bug from the handoff).

**Built (2026-12-07).** `pkmn/game/theme.py`. Each token names the
module constants it stands for; `theme.apply` (called on game load)
rebinds them in every loaded `pkmn.game` module, so the ~40 drawing
sites that import `PANEL_DARK`, `TEXT`, `GREEN` and the rest by name
needed no change. It restores the defaults first, so a second game in
the same process starts clean. Added tokens: `panel_mid`, `panel_sel`
and `box_border` (they were constants too). `fade_frames` sets both
halves of the warp fade, and `text_speed` is the default under
`settings.text_speed`. New constants in `ui.py`: `CORNER_STEP`, `BEVEL`,
`ACCENT` (the cursor on dark panels, white before) and `CURSOR_NUDGE`.
Tests render the pause menu, party, dialog and battle screens and check
that each token alone changes the pixels and that the defaults come
back; lint validates tokens and checks contrast.

---

## H. Hot reload (M)

- In debug mode (`--dev` flag or `settings.dev`), F5 reloads the current
  map, `scripts.json`, `encounters.json` and the songbook, keeping the
  player's position, elevation, flags and party.
- A file watcher (polling `mtime` once a second, no new dependency) can
  trigger the reload automatically.
- Reloads happen between frames. Running scripts are cancelled with a
  console message.
- Add a cheat terminal command `reload [map|scripts|songs|all]`.
- Pairs with the kit (E): edit layout → rebuild → the game picks it up.

**Built (2026-12-07).** `pkmn/game/hotreload.py` (`HotReload`,
`Watcher`), `OverworldScene.reload_content`, `AudioManager.reload_songs`,
`--dev` / `settings.dev`, F5 and the console's `reload`. Differences from
the design:
- The watcher ignores `src/` and `saves/` and maps each file to a part,
  so a rebuild reloads only what changed.
- Map and script reloads wait for the overworld to be on top (the
  console may be open) and the player to stand still, rather than
  applying under a battle or menu. Songs reload at once.
- NPCs return to their spawn tiles; a file that fails to load keeps the
  old version.
- `game.json` (theme, settings) still needs a restart.

---

## I. Animation backlog (L, split per item)

These are the `docs/ANIMATIONS.md` entries still marked New or Rework,
grouped so each group is one commit. Each item ends with its spec entry
flipped to **Exists** and a test of its timing.

| Group | Items | Notes |
|---|---|---|
| Battle feel | 1.4 idle breathing, 1.6 hit stop and tint, 3.3 ability and item pop-ups, 5.6 low-HP warning | Most visible win |
| Battle flow | 1.1 intro, 1.3 wild appearance, 1.9 recall, 1.12 level up, 1.13 evolution | |
| Moves | 2.3 status as sheets, 2.4 multi-hit and no-effect, 2.5 per-move overrides | Per-move overrides need an `fx` map in move data |
| Weather | 3.4 battle weather, 4.11 overworld weather | Share particle code with the title scene's rain |
| Overworld | 4.2 running, 4.4 bump, 4.5 ledge landing, 4.7 tall grass | 4.4 and 4.5 overlap with B.3 |
| Interface | 5.3 menus opening | |

**Built (2026-12-07).** Every item in the table, in one commit rather
than one per group. Timing curves are pure functions in
`pkmn/game/anim.py` (one per spec entry), pinned to their frames by
`tests/test_anim.py`; the battle-side state and drawing are a new mixin,
`pkmn/game/battle_effects.py`; weather particles are
`pkmn/game/weather_fx.py`, shared by battles and the overworld.
Deviations:
- New sheets come from the Node tool, so the recall beam, evolution
  motes and sun shafts are drawn in code, and status clouds reuse the
  existing `cloud_*` sheets.
- Per-move overrides can also be set per game (`game.json` `move_fx`),
  since moves live in the shared dataset. `pkmn-lint` checks them.
  Recolouring a sheet is not supported.
- Running has dust and the doubled speed, but no run frames: player
  sheets have none yet.
- Menus unfold when they open but close at once, because scripted
  playtests expect a dismissed menu to be gone on that frame.
- The title screen keeps its own rain.
What the spec still lists as New is in its closing note.

---

## J. Zipped game folders (M)

**Problem.** `pkmn/game` reads files with `os.path.join(game_dir, …)` and
`open()` in about 19 places, so a game has to be a loose folder.

**Design.**
- Add `pkmn/game/gamefs.py` with a `GameFS` class:
  `open`, `exists`, `read_bytes`, `listdir`, `path_for_pygame` (pygame
  and pytmx need a real file or file-like object).
- Two implementations: a folder, and a zip (`zipfile`). The zip version
  extracts TMX and TSX files to a temp cache, because pytmx resolves
  tilesets relative to a path.
- Change every file read in `assets`, `tilemap`, `audio`, `title`,
  `scene` and `ui` to go through `game.fs`.
- Add `pkmn-pack <dir>`, which runs lint and then writes
  `<game_id>-<version>.pkmn.zip`. `pkmn-play --game x.pkmn.zip` plays it.
- Saves (D) never go inside the zip.

**Done when** every example boots both from its folder and from a packed
zip in `test_examples_boot.py`.

**Built (2026-12-07).** `pkmn/game/gamefs.py` (`GameFS`,
`PackedGameFS`, `open_game`, `pack`) and `pkmn/cli/pack.py`
(`pkmn-pack`). The design changed in one place: rather than routing
every read through a zip, a packed game is extracted once into a cache
folder named after the archive's hash and served from there. pytmx,
pygame fonts and streamed music all need real files anyway (the plan
already extracted TMX and TSX), so this keeps every loader as it was
and a changed zip still gets a fresh folder. `Game` opens its game
through `open_game` and keeps `game.fs`; the manifest, scripts,
encounters and map checks read through it, and `game_id` falls back to
the game's own name (not the cache folder's). Extraction is atomic and
rejects paths that leave the folder. `pkmn-lint` takes a zip. The boot
test for zips is `tests/test_gamefs.py` (every example, packed).

---

## Tracking

| ID | Workstream | Size | Phase | Depends on |
|---|---|---|---|---|
| A | Shared identifiers | S | 1 | – |
| A2 | Scene and audio lifecycle | S | 1 | – |
| B1 | Movement module | M | 1 | – |
| B | Elevation and stairs | L | 2 | B1 |
| D | Saves | M | 2 | (B for the `elev` migration) |
| E | Authoring kit and scaffold | L | 3 | B (elevation layer in `region.py`) |
| F1–F4 | Check, playtest, preview, lint | L | 3 | A, B1, E |
| C | Slot-aware events | M | 4 | A |
| G | Theme tokens | S | 4 | – |
| I | Animation backlog | L | 4 | B (overworld items) |
| H | Hot reload | M | 5 | E |
| J | Zipped game folders | M | 5 | E, H |

**Progress (2026-12-07):** A, A2, B1, B (elevation and stairs, see
B.7), D (saves), E (authoring kit), F (verification commands) and C
(slot-aware events), G (theme tokens), H (hot reload), J (packed
games) and I (animation backlog) are done, see their "Built" notes; see
the CHANGELOG's "Engine foundations" entry. Every workstream is done.
Two pieces deliberately stayed out:
- The battle engine still assigns status strings itself. A test checks
  every one is a `Status`, which gives the safety without touching ~40
  call sites.
- `pkmn-lint` still reads maps with raw `pytmx` so it runs without
  pygame. Its only map rule is "objects stand on unblocked tiles";
  movement and reachability are `pkmn-check`'s job (F).

Suggested first sprint: **A, A2 and B1**. They are small, carry little
risk and change nothing visible, and they unblock the stairs work and
every verification tool after it.
