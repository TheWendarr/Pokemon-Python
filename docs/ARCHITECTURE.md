# Architecture

## High-level model

```
GameData (pkmn/data)          PokemonState (pkmn/core)
  reads the game folder         the ONE persistent Pokémon:
  once, caches, normalizes      species/level/IVs/EVs/nature,
  keys at the boundary          move slots with PP, HP, status
        |                                 |
        v                                 v
BattleEngine (pkmn/battle) -- wraps each PokemonState in a
  BattlePokemon (stages + volatiles), consumes Actions, emits Events.
  Pure: injected RNG, no I/O. HP/PP/status mutations go straight to
  PokemonState, so post-battle persistence is automatic.
        |
        v
Renderers (pkmn/cli, pkmn/game)
  translate the Event stream to text/animation.
```

The engine never calls back into the renderer. The renderer drives the engine by submitting `Action` objects and reading the returned `Event` list. Each `Event` has a `side` and, when it is about one battler, a `slot` (its field position in doubles). The engine builds those with `BattleEngine.event(type, bp, data)`, which fills both from the battler, so a renderer never has to tell two same-named battlers apart by name.

---

## Battle engine (`pkmn/battle/`)

### Engine state machine

`WAITING_ACTIONS → submit_turn(a1, a2) → [WAITING_REPLACEMENT → submit_replacement(side, idx)]* → ... → OVER`

The engine never blocks on input — it is equally driveable by a CLI loop, a pygame event loop, or an AI-vs-AI test harness. `legal_actions()` always reflects the current lock (charging, recharging, rampaging, choice items, Encore, Torment, Taunt, Imprison, trapping).

### Move execution

`MoveEffect` mirrors PokeAPI's move meta (ailment, chances, stat changes, drain/recoil, hit counts, healing). A single interpreter in `battle/moves.py` handles the common cases from metadata alone; special-case moves register named handlers (`@handler("rest")`). Unknown effects emit `EFFECT_SKIPPED` rather than failing silently — `pkmn-coverage` measures the gap. What single moves add to that (power by circumstance, conditions to fail, effects after the hit) is in tables and small functions in `battle/special.py`; the interpreter calls them at fixed points: `fails`, `begin`, `power`, `after`.

A turn is a queue of actions, `_queue`. Moves can reorder it (After You, Quash) and Pursuit takes its action out early. U-turn, Volt Switch and Baton Pass call `eng.pivot`: the turn stops in `WAITING_REPLACEMENT`, and `submit_replacement` plays the rest of it, so its events can include faints.

### Abilities and held items (`pkmn/battle/passives.py`)

Every ability and held-item hook lives in one place: stat/power/speed modifiers, immunities and absorbs, contact punishment, switch-in effects, end-of-turn residuals, lethal-survive. `IMPLEMENTED_ABILITIES` and `IMPLEMENTED_HELD` are explicit registries — any item or ability not in these sets is inert and cannot crash the engine.

### Side and field state (`pkmn/battle/field.py`)

`SideState` holds hazards (Spikes layers, Toxic Spikes layers, Stealth Rock) and timed side conditions (Reflect, Light Screen, Safeguard, Mist, Lucky Chant, Tailwind). Whole-field conditions (Trick Room, Gravity, Magic Room, Wonder Room) live on the engine itself with countdown timers.

### Gen 5 fidelity

Implemented to Gen 5 values: 2.0× crits at 1/16 base, 85–100% damage roll, integer-floor pipeline, exact stage fractions, paralysis speed÷4 + 25% block, sleep 1–3 turns (re-rolled on re-entry), 20% thaw + defrost on fire moves, 1/8 burn and poison, ramping n/16 toxic with counter reset on switch, Gen 5 flee and capture formulas, Struggle with 1/4 max-HP recoil, Gen 5 2–5 multi-hit distribution.

Known simplifications (documented as decisions, not surprises):
- Modifier rounding uses plain floors rather than round-half-down; damage can differ by 1 in rare rolls.
- Sleep counter semantics: counter = failed turns; Rest = exactly 2.
- Capture uses 4 shake checks; no critical-capture mechanic.
- Ally Switch always fails.

---

## Data pipeline (`pkmn/datagen/`, `pkmn/data/`)

`pkmn/datagen/fetch.py` builds `game/data/` from PokeAPI with two interchangeable sources:
- **REST API** (`pokeapi.co/api/v2`): each response cached in `.pokeapi_cache/`
- **CSV mirror** (`--source csv`): PokeAPI's own CSV database on GitHub — much faster for full builds

Both emit identical normalized JSON. The dataset is the complete Gen 1–5 catalog: `abilities.json` (164), `items.json` (678), per-move JSON files, and species back-dated to Gen 5 (`pokemon_types_past` restores pre-Fairy typings for 22 species; post-Gen-5 abilities are filtered out).

`pkmn/datagen/mechanics.py` merges structured bag mechanics (medicine heal/cure/revive amounts, X-item stages, ball multipliers) into `items.json` at build time — PokeAPI stores these as prose.

`GameData` (`pkmn/data/`) reads `game/data/` once, caches, and normalizes all keys at the repository boundary. `GameData.species()` resolves base names to the default form (e.g. `basculin → basculin-red-striped`), so content authors never need PokeAPI form suffixes. Anything without a registered battle effect is inert: visible, holdable, listable, but safe to ignore.

---

## Overworld and rendering (`pkmn/game/`)

### Scene stack (`pkmn/game/scene.py`)

`Game` is a shell holding a scene stack. Scenes push/pop: `OverworldScene` → `DialogScene` → `BattleScene`, etc. Input is expressed as logical actions (`a`, `b`, `up`, ...) — the pygame event pump only feeds `Input`; scenes drive themselves on `update()` and render on `draw()`. CI runs the real scene loop headless via SDL's dummy driver.

Two lifecycle hooks: `on_resume()` runs logic when a scene above is popped (the overworld continues its script, which may push another scene straight away); `on_focus()` runs once the frame's pushes and pops have settled (`Game.settle_focus`, called by `tick`), for presentation such as music. A scene that is only passed through on the way to another, such as the field between a dialog and the battle it opens, never gets focus, so it can't restart its music over the battle's.

### Tilemap and world (`pkmn/game/tilemap.py`)

`TileMap` is a pytmx wrapper. All tile layers are composited in order; layers flagged `over` draw above sprites. A layer named `rules` is never drawn, but the flags of its tiles count. Per-tile properties (set in the Tiled tileset) drive gameplay: `blocked`, `grass`, `surf`, `ledge_<dir>`, `block_<dir>`, `headbutt_tree`, etc. Tile size is read from the `.tmx` (`tilewidth`) rather than hard-coded.

`World` stitches seamlessly connected maps via a single recursive primitive: `World.resolve(x, y)` returns the tile at any absolute coordinate by recursing through map edges. Rendering, collision, and boundary crossing all call through `resolve` — the stitch is defined in exactly one place. Maps without connections use a simple single-map path; both topologies coexist freely.

Beyond an unconnected edge `resolve` returns nothing, and `World.beyond` says what to draw there: a cell of an `apron`, the second `.tmx` a map can have around it (`pkmn/game/apron.py`). `apron.Layout` places all maps that edges join into one region, reading only the head of their files, and picks the nearest map whose apron reaches a cell. As that doesn't depend on the map the player is on, the picture stays the same across a seam. `World.in_view` is `regions` plus maps with an apron that lie in view without a direct way there. None of this touches the rules: collision, encounters and movement only know `resolve`. Tiles scaled to the screen are kept in one cache of `MAX_SCALED` for all maps.

Elevation (`pkmn/game/elevation.py`): an optional `elevation` tile layer, never drawn, gives each cell a height, a staircase direction or an `any` landing. `TileMap.elevation(x, y)` returns its `Cell`; `elevation.step_ok` is the rule (same height, or along a staircase) and `Nav.level_ok` applies it within one map (heights are per map, so seamless steps aren't checked). The module is pygame-free so the linter validates staircases with it.

Multi-Z layers: tile layers carry an integer `z` property. `_merged(x, y, player_z)` filters collision flags by elevation, enabling bridges and underpasses where the player's Z determines which layer they interact with.

### Movement rules (`pkmn/game/nav.py`)

`Nav` is the single home of the walking rules: blocked tiles, surf and waterfall, one-way ledges, directional `block_<dir>` edges, occupied tiles and seamless edges (it reads tiles through `World.resolve`). `Nav.step(pos, facing, surfing)` returns a `Step` (`walk`, `surf`, `ledge`, `bump` or `stop`); `Nav.neighbours` yields every legal step, rebased onto the map that owns it. The overworld's input handling, `pkmn-check`, the playtest bot's pathfinding and the tests all use it, so a reachability check can't disagree with the game. `tests/test_nav.py` holds the pre-`Nav` rules as a reference and checks every tile of every example map against them.

### Overworld scene (`pkmn/game/overworld.py`)

Grid movement with pixel interpolation (so motion looks smooth at any frame rate). NPC collision + interaction, warp handling, encounter rolls, trainer line-of-sight. The surf mount, Cut clearing, Rock Smash clearing, Waterfall blocking, dark-cave overlay, day/night tinting, and seamless edge crossing all live here.

What stands on the ground is drawn in one pass, back to front: `_draw_standing` sorts scenery, people, the follower and the player by the lower edge of where they stand (on the same line: scenery, people, player). The order of a frame is ground tiles, flat scenery, platforms, grass and dust effects, everything that stands, `over` tiles and higher levels, scenery on higher levels, "!" bubbles, weather, then the colour of the hour.

Scenery (`pkmn/game/scenery.py`): `Atlas` holds the pictures of `scenery.json`, scaled when first drawn; `Stand` keeps a map's pieces by area, so a frame only looks at those near the screen; `View` is what one frame shows, from this map and the neighbours in view. `darken` lays the colour of the hour over the screen and thins it around lamps. A lamp also lays a little of its own red on what it shines on (`EMBER`), because taking the blue out of dark green only gives lime. The screen-sized pictures it works on are kept between frames: making them costs more than all that is drawn on them. A lit window is cut out of the dark, and `View.cover` closes the hole again where something is drawn in front of it, so anything drawn among the standing things after a window has to call it. Tiles alone decide what is solid.

Moving platforms are in `platforms.py`. `trainer_class.py` merges a trainer's class from `game.json` with what the trainer sets itself.

### Battle scene (`pkmn/game/battle_scene.py` and friends)

`BattleScene` is assembled from mixins, one concern per module:

| Module | Holds |
|--------|-------|
| `battle_scene.py` | the class, `__init__`, input handling and the FIGHT / BAG / PKMN menus |
| `battle_timeline.py` | `TimelineMixin`: engine events → timed steps, `update`, EXP / EV awards |
| `battle_draw.py` | `DrawMixin`: backdrop, intro wipe, battlers, balls, move effects, info boxes, panels |
| `battle_doubles.py` | `DoublesMixin`: double-battle input, turn flow and layout |
| `battle_timing.py` | palettes, colours, animation timings and layout boxes |
| `battle_fx.py` | painted backdrops, platforms, and the effect-sheet player (`fx/` sheets, with procedural fallbacks, per-move overrides) |
| `battle_effects.py` | `EffectsMixin`: banners, weather and sky, low-HP warning, wild appearance, recall, level-up arrows |
| `anim.py` | pure timing curves for every entry in `docs/ANIMATIONS.md` |
| `weather_fx.py` | rain, hail, sandstorm, sun and other particles (battles and the overworld) |
| `weather.py` | what the weather on a map is today, and fading between two |

It is a state machine (msg / menu / moves / bag / party) over the pure engine. The engine resolves a whole turn and returns an ordered Event list; `_enqueue` translates events into timed steps:
- `text` — message page, auto-advances; A/B skips
- `hp` — eases `disp_hp[side]` toward the event's `remaining_hp`, with hit-flash on damage
- `faint` — sinks and fades the sprite
- `send` — snaps a freshly sent-in Pokémon's bar

`disp_hp` tracks display targets independently of the engine's already-final HP values, so HP bars settle at correct intermediate values between sequential faints. Battle text comes from the same `format_event` as the CLI demo.

### Shared identifiers (`pkmn/core/ids.py`)

`Status`, `Volatile` and `Capability` are `str` enums naming status conditions and field-move capability flags. The UI's status labels, colours and battle animations, `GameState`'s `can_*` properties and the contract's `CAPABILITY_FLAGS` are all keyed by them; `status_id()` maps other spellings (`bad-poison`) to the canonical one. `tests/test_ids.py` fails if a status the battle engine can set has no label, colour or animation.

### Menus and game systems (`pkmn/game/menus/`, `pkmn/game/save.py`)

The `menus` package has one module per screen group — `pause` (pause menu, controls, badges, fly), `party` (party grid, held-item picker), `summary`, `dex`, `bag` (bag and the TM / PP move picker), `shop` (mart and PC), `choice` — and re-exports every scene, so `from pkmn.game.menus import PartyScene` works as before.

Pause menu (party summary, order swap, held items, bag, Pokédex, Badges, Controls) runs as stacked scenes on top of the overworld. PC refuses to deposit your last able Pokémon. Saves (`pkmn/game/save.py`) are envelopes (`format`, `game_id`, `engine_version`, `slot`, `saved_at`, `playtime`, `summary`, `state`) written atomically via `os.replace`, keeping the previous file as `.bak`. `MIGRATIONS` upgrades older formats on read; `SaveError` carries a message for the player when a file is damaged, newer, or another game's. `Game` runs in slot mode (`saves_dir`: `<dir>/<game_id>/slotN.json`, picked in `menus/slots.py`) or one-file mode (`save_path`). `GameState.to_dict()` / `from_dict()` round-trips party, PC box, bag, money, flags, vars, self-switches, badges, visited maps, and location.

### Event VM (`pkmn/game/script.py`, `pkmn/game/events.py`)

Scripts compile to an instruction list. The runner holds an instruction pointer that yields to scenes and resumes when they pop. Variables, self-switches, and flags are first-class state types; all three persist in saves. Multi-page events activate the last page whose `when` condition holds. Autorun locks the player and fires once; parallel ticks each frame without blocking input. `register_command` lets a content folder add custom commands without forking the engine.

---

## Rendering resolution and scaling

`config.py` defines `SCALE = 4` over a 256×192 design grid: `BASE_TILE = 16` is the art grid, `TILE = 64` is the on-screen tile, `LOGICAL_W/H = 1024×768` is the canvas. All geometry and font sizes derive from these constants so changing `SCALE` rescales the whole UI uniformly.

Art is authored at 16 px on disk (no regeneration when `SCALE` changes). `TileMap` upscales each tile to `TILE` at load with nearest-neighbour (cached). Gen 5 battlers (96 px) are cached at `SPRITE_PX` (192) via a crisp integer scale; `Assets.battler_fit` then crops them to their visible pixels and draws one sprite pixel as `SCALE` screen pixels, stepping down in half-steps only for creatures too large for their slot.

`Game._present` scales the 1024×768 canvas to the window. Default: largest integer 4:3 factor, centred. `--fill`: integer pre-scale then one gentle `smoothscale` to the exact window size. Headless mode renders 1:1.

---

## Content contract (`pkmn/game/contract.py`)

`contract.py` is the single authority for what a region may contain: `ENGINE_VERSION`, tile flags, per-map properties, object types, script commands, weather names, capability flags, and the `FEATURES` / `SETTINGS` key sets. Both the runtime and the linter import these constants — they can never drift. `compatible(version)` implements the major-version compatibility rule. `Game` checks `engine_version` on load; `pkmn-lint` rejects unknown flags, objects, and commands in addition to referential checks. "If it lints, it runs" is a real guarantee because the validator and the engine share the same spec.

---

## Authoring kit (`pkmn/kit`) and tooling (`tools/`)

`pkmn/kit` generates game folders: `region.py` (layouts → tilesets and TMX maps, with doors, terraces, stairs and the `elevation` layer), `looks.py` (the tile catalogue and default legends), `canvas.py` (layout drawing), `terrain.py` / `forest.py` / `props.py` / `chars.py` / `pixel.py` (codixel-style painters), `scenery.py` (the sheet of things people walk behind), `story.py` (the script DSL), `music.py` (MML → songs.json) and `newgame.py` (`pkmn-new-game` and its template). It depends on the engine (for `elevation`); the engine never imports it. See [KIT.md](KIT.md).

`pkmn/kit/art.py` is the older shared art library the smaller bundled regions draw from. It provides shaded tile painters (grass, path, water, sand, tree, rock, flower, sign, fence, roof, floor, cave wall, and more) parameterized by palette, and `character_sheet(...)` which renders a 4-direction × 4-frame walk cycle (outline, 3-tone shading, swinging arms, striding legs, head-bob, ground shadow). Character sheets are 4 rows (down, up, left, right) × N columns, cells 16×24; the engine auto-detects this format against the legacy 64×16 single-frame strip.

`tools/make_assets.py`, `tools/make_example_region.py` — procedurally generate tilesets and maps; the repo ships no third-party art.

`tools/make_npc_sheets.py` — renders role-specific NPC sheets (nurse, clerk, elder, hiker, ace) that map objects select with the `sprite` property.

`tools/make_battle_fx.js` — renders the battle effect sheets and `fx.json` in `pkmn/game/fx/` with the vendored codixel library (`tools/vendor/codixel/`, MIT). Needs Node 18+; see `docs/ANIMATIONS.md`.

An RMXP / Essentials importer is not in the repository yet; it is planned for 1.x as `pkmn-import` (see [PLANNED.md](../PLANNED.md)).

---

## Sprite cache (`pkmn/game/sprites.py`)

`pkmn/game/sprites.py` resolves a species' national dex number to a Gen 5 Black/White sprite from `github.com/PokeAPI/sprites`, caching under `.sprite_cache/gen5/{front,back}/{dex}.png`. `Assets.battler(species_id, name, dex=, back=)` loads the cached sprite, scales to `SPRITE_PX` (192), memoizes per `(species, back)`, and falls back to a procedural blob when unavailable.

Downloads run on up to four threads. `sprite_path` waits up to a second for a new sprite, not at all while downloads are failing, and otherwise returns None while the download goes on. `Assets.battler` keeps asking each time it is drawn, so the blob gives way to the sprite when it arrives; ask with `wait=False` where many are shown at once, and don't hold on to the returned surface. A failed download is tried again after 1, 2, 5, 10 and then every 30 seconds for as long as it is asked for, a 404 not at all, and a server's `Retry-After` is kept to. The first failure of each sprite is written to stderr with its reason.

Fetching is opt-in (`sprites.FETCH_ENABLED`, on by `play.py` and the sprites CLI, force-off via `PKMN_NO_SPRITE_FETCH`). The test suite never touches the network. `.sprite_cache/` is in `.gitignore` — the repo ships no third-party sprites.
</content>
</invoke>