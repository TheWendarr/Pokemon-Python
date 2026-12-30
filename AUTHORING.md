# Authoring Guide

A game is a **folder of content** — a simple region needs no engine code.
Point the engine at it and it runs; validate it any time with the linter.

```bash
python -m pkmn.game.play --game path/to/yourgame
python -m pkmn.cli.lint path/to/yourgame   # exits nonzero on errors
```

The fastest start is the authoring kit:

```bash
pkmn-new-game games/mine --name "My Game"   # a small game that already runs
```

It writes `src/` scripts that generate the whole folder (maps, tiles,
sprites, scripts, music) with `pkmn.kit`; see [docs/KIT.md](docs/KIT.md).
You can also copy `examples/isleton/` and edit it by hand; Tiled works
just as well for maps.

---

## Folder layout

```
yourgame/
  game.json          manifest (required)
  maps/*.tmx         Tiled maps (each needs a "ground" tile layer)
  tiles.tsx/.png     your tileset(s) — any art, 16px tile grid
  player.png         4-row × N-frame walk sheet (down, up, left, right; 16×24 cells)
  npc.png            same format; default sheet for NPCs and trainers
  npc-*.png          optional extra sheets, picked per object with `sprite`
  trainers/*.png     optional trainer battle art (see "Trainer art" below)
  scripts.json       event scripts (optional)
  encounters.json    wild tables per map (optional)
  phone.json         people the player can call (optional; see "Phone")
  audio/music/       .ogg/.mp3/.wav files override the procedural synth tracks
  audio/songs.json   optional songbook: your own synthesized songs (see "Audio")
  title/*.png        optional animated title-scene layers (see "title" below)
  ui/box.png         optional 9-slice art for text boxes (see "UI skin")
  ui/panel.png       optional 9-slice art for dark menu / battle panels
  ui/boxes/<id>/     optional sets of both for the player to choose from
  battle/<biome>.png optional battle backdrop art (see "Battle presentation")
  scenery.json/.png  optional trees, houses and lamps that people walk behind (see "Scenery")
```

---

## game.json — manifest

```json
{
  "engine_version": "1.0",
  "name": "Isleton (example region)",
  "start":    {"map": "isle_town", "tile": [8, 8], "facing": "down"},
  "whiteout": {"map": "isle_town", "facing": "down"},
  "starter":  {"species": "totodile", "level": 14, "moves": ["water-gun", "scratch"]},
  "bag":      {"potion": 3, "poke-ball": 5},
  "money":    800,
  "flags":    [],
  "dex":      ["totodile", "krabby", "wingull"]
}
```

| Key | Notes |
|-----|-------|
| `engine_version` | The engine major version your game targets (e.g. `"1.0"`). See [versioning](#versioning-and-compatibility). |
| `game_id` | Names the game's saves (`saves/<game_id>/slot1.json` …) and marks every save, so another game's save is never loaded. Lowercase letters, digits, `-` and `_`. Defaults to the folder name; set it before release so renaming the folder doesn't orphan players' saves. |
| `start.tile` | Omit to use the map's `spawn` object. |
| `whiteout` | Respawn after loss. Omit to reuse `start`. |
| `starter` | Omit `moves` for last-four level-up moves. `null` → empty party (walking-sim mode). |
| `dex` | Restricts which species your content may reference. Omit to allow the full 649-species catalog. |
| `types` | Opt-in extra types, e.g. `["fairy"]`. Omit for the Gen 5 chart. See [types and species patches](#types-and-species-patches). |
| `species` | Per-game species patches, e.g. a new `evolves_to`. See [types and species patches](#types-and-species-patches). |
| `on_continue` | A script that runs when a saved game is continued, before the player can move. For what an update adds to older saves (one that is walled in by a changed map is put on the nearest open tile by itself): guard it with a flag, since it runs every time. |
| `text_boxes` | Text boxes the player can choose from in the menu. See [text boxes to choose from](#text-boxes-to-choose-from). |
| `title` | Optional title screen: `text`, `music` (default `title`), `art` (one still image), `hide_text`, and an animated `scene` (below). |

The title `scene` is drawn at its own pixel `size` (default 256×192) and
scaled up to the screen. Its `layers` stack in order:

```json
"title": {"text": "My Game", "music": "title", "hide_text": true,
  "scene": {"size": [256, 192], "layers": [
    {"image": "title/sky.png"},
    {"image": "title/clouds.png", "scroll": [0.15, 0]},
    {"image": "title/beam.png", "frames": 16, "fps": 8, "blend": "add"},
    {"image": "title/sea.png", "frames": 4, "fps": 4, "y": 140},
    {"rain": {"count": 80, "speed": 3.5, "slant": 1, "color": [150, 170, 210]}},
    {"flash": {"every": 420, "frames": 8, "alpha": 110}},
    {"image": "title/logo.png", "y": 12, "fade_in": 45, "bob": [1, 150]}]}}
```

An image layer with `frames` is a horizontal strip of equal frames played at
`fps`; `scroll` (pixels per frame) wraps the image; `blend: "add"` lightens
(for light beams and glows); `fade_in` (frames) and `bob` (amplitude,
period) animate a logo. `rain` and `flash` (lightning) are procedural.
For cutscene shots, `from` / `until` show a layer only between those
frames (`fade_out` fades it before `until`), `move` [vx, vy] slides it
without wrapping, and a `flash` with `at` fires once.

---

## features and settings

All optional. Most features default `true`; most settings have sensible defaults.

```json
"features": {
  "encounters":       true,
  "trainers":         true,
  "experience":       true,
  "evolution":        true,
  "move_replacement": true,
  "running":          true,
  "menu_party":       true,
  "menu_bag":         true,
  "saving":           true,
  "pokedex":          true,
  "controls":         true,
  "badges":           false,
  "region_map":       false,
  "phone":            false,
  "follower":         false,
  "trainer_card":     false,
  "regional_numbers": false,
  "fly":              false,
  "fast_travel":      false
},
"settings": {
  "encounter_chance": 8,
  "audio_volume":     0.7,
  "music_volume":     0.6,
  "sfx_volume":       0.8,
  "midi":             false,
  "daynight":         "auto",
  "text_speed":       "mid",
  "font":             null
}
```

`badges: true` adds a Badge screen to the pause menu.
`fly: true` adds FLY (requires the `can_fly` flag and `fly_name` on maps).
`fast_travel: true` adds FAST TRAVEL in place of FLY: the same screen in other
words, with no flag, Pokémon or badge needed. Only maps with a `fly_name` that the
player has been to can be picked. It works out of doors; a map's `fast_travel`
property allows or forbids it there. `fly` has no effect while it is on.
`region_map: true` adds MAP; see *Region map*.
`trainer_card: true` adds CARD, written as the player's name once there is
one: name, ID number, money, Pokédex, time and, on the back, the badges.
List your badges in order as `"badges": ["coal", ...]` at the top level of `game.json`, and give each a picture in
`badges/<id>.png` (without one it is a coloured gem). Raise the variable
`card_stars` (`add_var`) for great deeds, up to 5: each adds a star and
changes the card's colour.
`regional_numbers: true` numbers Pokémon by their place in the `dex` list of
`game.json`, on their summary and in the Pokédex, which is then in that order.
One that isn't on the list shows `#---`. Without it both show National numbers.
`phone: true` adds PHONE and lets people call; see *Phone*.
`bike_music`: song that plays while cycling (default: the map's own).
`evolution_cues`: `[start, end]` of the last chord of your `evolution` song, in
seconds; see *Audio*.
`place_sign`: the sign that names a place as the player arrives (map property
`place`). `"box"` (default) is a text box; `"wood"` is a signpost with a board
for the `district` and one for the `place` hanging from it by ropes.
`daynight`: `"auto"` follows the system clock, `"off"` disables tinting, a phase name pins one phase.
Override `daynight` at launch: `--time auto|off|morning|day|evening|night|<hour 0-23>`.
`text_speed`: how fast dialog and battle text appear letter by letter —
`"slow"`, `"mid"` (default), `"fast"`, or `"instant"`. Holding A or B speeds it up;
the first press shows the whole page, the next advances.
`ruleset`: `"gen4"` makes the Diamond/Pearl/Platinum and
HeartGold/SoulSilver rules the defaults for `exp_formula`, `exp_split`,
`trainer_ai`, `reusable_tms`, `shiny_odds`, `field_poison`,
`whiteout_loss`, `obedience`, `pokerus` and `field_abilities`; any of them
you set yourself wins. Without a ruleset each keeps the default given here.
`exp_formula`: `"scaled"` (default) rewards beating stronger foes;
`"flat"` doesn't look at the winner's level.
`exp_split`: `true` shares EXP among everyone who faced the foe and hasn't
fainted, switched out or not; `false` (default) gives it all to the battler
still standing. With the `"scaled"` formula, `true` is the Black/White rule.
A party member holding an Exp. Share takes half either way; several split that
half, and one that fought too also gets its share of the other half.
`trainer_ai`: how trainers fight. `"basic"` (default) picks the hardest hit;
`"smart"` also uses status and stat moves when they pay off and, in single
battles, switches out of a bad match. A trainer's own `ai` wins.
`reusable_tms`: `false` uses a TM up when it is taught (default `true`).
`shiny_odds`: 1-in-N chance that a generated creature is shiny (default 4096).
`obedience`: `true` makes Pokémon from another trainer (those got in a trade)
refuse orders now and then if their level is above what your badges command:
10, then 30 with two badges, 50 with four, 70 with six, and no limit with
eight. A list such as `[15, 30, 45]` gives your own levels by number of
badges; with more badges than entries everyone obeys.
`pokerus`: `true` lets the virus appear after a battle (3 in 65,536), spread
to neighbours in the party and double the effort values of whoever had it.
`field_abilities`: `true` lets the first Pokémon's ability act on the map
(Illuminate, Static, Synchronize, Suction Cups and so on), and Pickup and
Honey Gather find things after a battle.
`field_poison`: `true` makes poison cost 1 HP every four steps. At its last
HP a Pokémon shakes it off, so nobody faints on the way (default `false`).
`whiteout_loss`: `true` makes whiting out cost money: the highest level in
the party times 8 to 120, by badges (default `false`).
`pc_boxes`: how many PC boxes there are, 30 creatures each (default 18).
If every slot is taken a box is added, so nothing caught is lost.
Storing a creature restores it fully.
`font`: path (inside the game folder) to a `.ttf`/`.otf` to use instead of the
built-in pixel font. A missing or unreadable file falls back to the pixel font.

---

## Types and species patches

The dataset is Gen 5: 17 types and pre-Fairy typings. A game opts in to
more types with **type packs**, and changes single species with
**species patches**. Games that use neither play the Gen 5 data exactly.

```json
"types": ["fairy"],
"species": {
  "kadabra": {"evolves_to": [{"species": "alakazam", "trigger": "level-up", "level": 36}]},
  "togepi":  {"learnset_add": [{"move": "fairy-wind", "level": 1}]}
}
```

**`types`** lists packs, applied in order. A bare name is a pack shipped
with the engine (`pkmn/data/typepacks/<name>.json`); a path with a `/`
or ending in `.json` is a file in your game folder, so a custom type is
one JSON file:

```json
{
  "type": "sound",
  "attack":  {"normal": 2, "steel": 0.5},
  "defend":  {"ghost": 0},
  "self": 1,
  "color": [10, 200, 180], "text": [40, 40, 40],
  "species": {"exploud": ["sound"]},
  "moves":   {"hyper-voice": "sound"},
  "new_moves": {"echo-wave": {"name": "Echo Wave", "type": "sound",
                "category": "special", "power": 60, "accuracy": 100, "pp": 20,
                "target": "selected-pokemon", "flags": ["sound", "protect"],
                "effect": {"kind": "damage"}}},
  "learnsets": {"whismur": [{"move": "echo-wave", "level": 11}]}
}
```

`attack` is the new type's row (types not named take 1x), `defend` its
column, `self` the type against itself; `chart` ({atk: {def: x}}) edits
cells between other types. `species` retypes, `moves` retypes existing
moves, `new_moves` adds moves in the `data/moves/*.json` shape, and
`learnsets` adds level-up moves. `color` paints the type's badge. A move's
`short_effect` is the sentence the player reads when choosing which move to
forget.

The built-in **`fairy`** pack is Gen 6 Fairy: its chart row and column,
the Gen 6 retypes within dex 1-649 (Clefairy, Jigglypuff, Togepi line,
Marill line, Snubbull line, Ralts line, Mr. Mime, Mawile, Cottonee
line and their babies), Charm, Sweet Kiss and Moonlight as Fairy, and
Fairy Wind, Disarming Voice, Draining Kiss, Dazzling Gleam, Moonblast,
Play Rough and Baby-Doll Eyes, learned by those lines. Steel keeps its
Gen 5 resistance to Ghost and Dark.

**`species`** patches replace fields of a species as the game sees it
(`types`, `evolves_to`, `abilities`, `base_stats`, ...);
`learnset_add` adds level-up moves. Use it to swap trade or friendship
evolutions, which a single-player game can't trigger, for a level
(`"trigger": "level-up", "level": 36`) or an item used from the bag
(`"trigger": "use-item", "item": "reaper-cloth"`).

`pkmn-lint` loads both, so trainer parties, encounters and moves are
checked against the game's own types; an unknown pack, species, move or
evolution item is an error.

---

## Map properties (set in Tiled)

| Property | Meaning |
|----------|---------|
| `weather` | `"rain"`, `"sun"`, `"sandstorm"`, `"hail"` or `"fog"` — shows on the overworld and opens battles under that weather. `"thunderstorm"` is rain in battle, `"blizzard"` is hail. Fog lowers accuracy and is gone for a player with `can_defog`. `"snow"`, `"diamond-dust"`, `"ash"` and `"cloudy"` are only for show. Weights draw a new one each day: `"rain:30, fog:10, none:60"`. The script command `weather` overrules it |
| `safari` | `true` — during a visit, wild Pokémon here are met the Safari Zone's way |
| `follower` | `false` — nobody walks behind the player here |
| `bike` | `true` or `false` — whether the player may cycle here (default: yes on seamless maps, no elsewhere) |
| `step_damage` | whole number N, for deserts and blizzards: every N steps each Pokémon in the party loses 1/16 of its HP (at least 1), but never its last. Rock, Ground and Steel types, Sand Veil, Sand Rush, Sand Force, Overcoat and Magic Guard are spared; where it hails, those that hail doesn't hurt. Works in any weather. `0` or absent: off |
| `step_damage_item` | item id, such as `"go-goggles"`: no `step_damage` for a player who has it in the bag. Battles don't change |
| `encounter_chance` | 1-in-N per grass/surf step (overrides manifest setting) |
| `music` | track name for this map |
| `battle_bg` | battle backdrop: `"field"` (default), `"forest"`, `"cave"`, `"water"`, `"sand"` (desert), `"beach"`, `"snow"`, `"mountain"`, `"indoor"`, or a version of one with your own picture (`"field-dry"`, see [Battle presentation](#battle-presentation)); Nature Power, Secret Power and Camouflage follow it. A tile's own `battle_bg` and surfing overrule it |
| `border` | GID of the tile filling unconnected edges on a seamless map |
| `apron` | Path of a second `.tmx`, seen from this one: ground drawn beyond the unconnected edges, before `border` fills the rest (see *Beyond the open edges*) |
| `heal_point` | JSON `{"map": "id", "tile": [x, y]}` — whiteout respawn for this map (beats the manifest's `whiteout`) |
| `cave_encounters` | `true` — every step (not just grass) rolls the map's `cave` table |
| `escape_point` | JSON `{"map": "id", "tile": [x, y]}` — Escape Rope destination |
| `dark_cave` | `true` — pitch-black overlay with lit radius; `can_flash` lifts it and halves encounter rate |
| `evolution_site` | `"moss"`, `"ice"` or `"magnetic"`: gaining a level on this map evolves the species that need such a place (Eevee, Magneton, Nosepass) |
| `place` | Name of the place this map belongs to. A sign with it slides in when the player arrives from somewhere else; maps without one (houses, side rooms) count as part of the last place. `settings.place_sign` picks its look |
| `district` | The part of the region the map lies in, shown on the sign above `place`. The sign shows again when only the district changes |
| `elev_base` | Whole number added to this map's heights when they are compared with a neighbour's across a seamless edge (see *Elevation and stairs*) |
| `fly_name` | Display name on the Fly / Fast Travel screen. Only maps with this appear as destinations. |
| `fast_travel` | `true` or `false` — whether the player may fast travel from here (default: yes on seamless maps and maps with a `fly_name`, no elsewhere) |

---

## Tile flags (set in Tiled per-tile)

A tile with no flags is plain walkable ground.

| Flag | Effect |
|------|--------|
| `blocked` | Solid — cannot be entered |
| `grass` | Tall grass — rolls a wild encounter on entry |
| `surf` | Water — enterable only while surfing |
| `cuttable` | Cleared by Cut (`can_cut`), then walkable for the session |
| `rock_smash` | Cleared by Rock Smash (`can_rock_smash`), then walkable |
| `waterfall` | Surf tile that blocks upward movement without `can_waterfall` |
| `rock_climb` | Rock wall — A with `can_rock_climb` climbs over the whole run of these tiles, up, down or across |
| `whirlpool` | Goes with `surf` — A with `can_whirlpool` crosses it while surfing |
| `bike_only` | Rail or cycling road — entered only on the bicycle, and the player can't get off on it |
| `mud_slope` | Moving up it needs the bicycle in high gear; every other direction is open |
| `counter` | Solid; pressing A at it talks to the NPC standing on the far side (nurses, clerks) |
| `battle_bg` | Not a flag but a name: the backdrop of a battle that starts with the player on this tile, whatever the map says (a beach along a meadow). Caves and rooms (`"cave"`, `"indoor"`) keep the map's |
| `headbutt_tree` | Rolls the map's `headbutt` encounter table when A is pressed with `can_headbutt` |
| `ledge_down / _up / _left / _right` | One-way ledge: hop two tiles in that direction; blocked from any other side |
| `ice` | Slides the player on until something is in the way or the ice ends |
| `spin_up / _down / _left / _right` | Spin tile: sends the player off that way, spinning over open floor until another spin tile turns them, a `spin_stop` tile or a wall |
| `spin_stop` | Where someone who is spinning comes to rest |
| `stairs_right / _left` | Stairs seen from the side, climbed by walking that way: each tile carries the walker one row up, and back down when they walk the other way |
| `block_down / _up / _left / _right` | Directional partial passability: blocks only the edge on that side |

---

## Saves

`pkmn-play` keeps three save slots per game in `saves/<game_id>/`
(`--saves-dir` moves them). NEW GAME asks which slot to save in (a used
slot asks before overwriting); CONTINUE shows each slot's hero, party,
place and time played. The pause menu's SAVE writes to the slot being
played, and keeps the previous save beside it as `slotN.json.bak`.

Each file is an envelope: `format`, `game_id`, `engine_version`,
`slot`, `saved_at`, `playtime`, a `summary` for the picker, and the
`state`. Older files are upgraded when read (the bare state that 1.0
wrote is format 1). A save from another game, a damaged file or one
from a newer engine is refused with a message, never loaded. The first
time a game runs with slots, its old `save.json` / `save-<folder>.json`
is copied into slot 1 and left in place.

`--save FILE` plays from one file instead of slots (tools and tests use
this too).

---

## Elevation and stairs

Terraced maps can say how high the ground is, so cliffs block on their own
and stairs are the only way between levels. Add a tile layer named
`elevation` painted with the engine's elevation tileset. Write the tileset
into your game folder once:

```bash
python -m pkmn.game.elevation my-game
```

This writes `elevation.tsx` and `elevation.png`. Add the tileset to a map
in Tiled, create a layer named `elevation` (hide it while you paint the
art; the game never draws it), and paint:

| Tile | Properties | Meaning |
|---|---|---|
| `0` … `19` | `elev: n` | Ground at height n |
| arrows | `stairs: up/down/left/right` | A staircase climbed by walking that way |
| green arrows | `stairs`, `stairs_style: ramp` | A slope or waterfall: same rules, no slowdown or step sound |
| purple arrows | `stairs`, `stairs_style: ladder` | A ladder: climbed facing away from the camera |
| `*` | `elev_any: true` | Joins every height from every side (a landing, a doorway) |

Rules:
- You can step between two ground cells only at the same height: a
  cliff needs no `blocked` flags (you may still add them).
- You can step onto, along and off a staircase only along its direction.
  A north–south staircase can't be entered from the side, but a wide one
  can be crossed sideways between its own cells.
- One-way ledges still hop down across heights.
- Heights are numbered per map. Steps across a seamless edge between two
  maps are height-checked only when both maps have the `elev_base`
  property: it is added to a map's own heights, so a map whose ground is
  0 can sit next to one whose ground is 2 by saying `elev_base: 2`.
- People on another level can't be talked to, and trainers can't see over
  a cliff (sight follows stairs). There are no wild encounters on stairs.
- Unpainted cells, and maps without the layer, have no height rules.

**Stairs seen from the side** go up on the screen as they go along, like
Gen 4's. Flag their tiles `stairs_right` (or `stairs_left`, for the
direction that climbs). Walking right onto a tile with `stairs_right`
lands one row higher, and walking left off it one row lower. Stairs two
tiles long with room for two to walk side by side look like this:

```
# # # R .      R = stairs_right, # = blocked
# # R R .      F = stairs_right with block_down, block_right and block_up:
. . R F #          the front of the lowest step
. . F # #
```

From the lower left the player walks right three times and ends two rows
higher. For `stairs_left` mirror all of it. If the map has an `elevation`
layer, leave the stair cells and those beside them unpainted.

Walking a staircase or ladder is slower (`settings.stairs_speed`, default
`0.75` of normal), each tread bobs one art pixel and plays the `stairs`
sound. `pkmn-lint` checks that every staircase climbs the way it says
between two heights. Generators that know their heights can call
`pkmn.game.elevation.infer_stairs` to point each stair cell uphill
(`pkmn/kit/region.py` does).

---

## Field move capabilities

Grant via script (`{"set_flag": "can_surf"}`) or in the manifest's `flags` array.

| Capability | Effect |
|------------|--------|
| `can_surf` | Lets the player step onto `surf` tiles; a surf mount renders underneath |
| `can_cut` | A while facing a `cuttable` tile clears it for the session |
| `can_rock_smash` | A while facing a `rock_smash` tile clears it for the session |
| `can_waterfall` | Allows upward movement onto `waterfall` tiles while surfing |
| `can_headbutt` | A while facing a `headbutt_tree` rolls the map's `headbutt` encounter table |
| `can_flash` | Halves encounter rate; illuminates `dark_cave` maps |
| `can_fly` | Opens the Fly / Town Map scene from the pause menu (`"fly": true` in features required) |
| `can_strength` | A at a `boulder` offers to use Strength; boulders on the map can then be pushed until the player leaves it |
| `can_rock_climb` | A at a `rock_climb` wall climbs it in one go |
| `can_whirlpool` | A at a `whirlpool` while surfing crosses it |
| `can_defog` | Fog is lifted on every map with `weather: "fog"` |
| `can_bike` | Only for `gates.json`: the checker may use `bike_only` tiles and `mud_slope`. In play the player needs the `bicycle` item |
| `can_dive` | Reserved — underwater dive tiles (forthcoming) |

Ledges need no capability — they are pure tile behavior.

### Bicycle

Give the player the `bicycle` item. Using it from the bag gets on or off;
Select on it in the bag registers it, and Select in the field then uses it.
On the bicycle B changes between low gear (running speed) and high gear
(twice that). Surfing, climbing and maps where `bike` is off end the ride.
Draw the rider in `player-bike.png` (or `<sheet>-bike.png` next to a sheet
chosen with `set_player`), laid out like `player.png`; without one a plain
bicycle is drawn under the walking sprite.

### Region map

The Town Map item and the pause menu's MAP open it, and FLY or FAST TRAVEL uses it when
every place that can be flown to is on it (a list otherwise). It is drawn
from the seamless maps: visited ones in miniature, the rest as blank
shapes, with a dot for each map that has a `place` or `fly_name`. Houses
count as part of the town their door leads to.

To use your own picture, add `region_map.json` to the game folder:

```json
{"name": "Isle", "image": "region.png", "cell": 8, "places": [
  {"name": "Port Town", "maps": ["port", "port_house"],
   "x": 3, "y": 5, "w": 2, "h": 1, "about": "A windy harbour."}]}
```

`x`, `y`, `w`, `h` count cells of `cell` pixels. `about` shows once the
player has been there. A list of such objects makes several regions, and
Select turns the page.

Give a place a `kind` to mark it by what it is, on the Town Map and on the
map FLY or FAST TRAVEL opens:

| `kind` | Marker | Not discovered | Discovered |
|--------|--------|----------------|------------|
| `town` | square, a little larger | grey | blue |
| `route`, `dungeon` | circle | grey | green |

A place is discovered once the player has been on one of its `maps`; one that
can be flown to, once they have been on the map with the `fly_name`. To draw a
kind the other way, add `"shapes": {"town": "circle", "route": "square"}` to the
region. A place without a `kind` keeps the plain dot.

The script command `town_map` opens it too, for a map on a wall: put it in a
script and give the sign that script. It is only to look at, with no Fly or
Fast Travel, whatever the player may do from the pause menu.

---

## Map objects (object layer)

| Object | Required properties |
|--------|---------------------|
| `spawn` | — (default player start position) |
| `warp` | `to_map`, `to_x`, `to_y`, `facing` |
| `npc` | `display`, `facing`; one of `dialog` (`"line\|next page"`) or `script`; optional: `heal`, `visible_if`, `visible_unless`, `sprite`, `move`, `range` |
| `sign` | `dialog` or `script` |
| `trigger` | `script`, optional: `unless_flag`, `when` (`"step"`, `"enter"`, `"autorun"`, `"parallel"` or `"boulder"`), `time` (phase list e.g. `"night,evening"`) |
| `trainer` | `display`, `facing`, `sight`, `party` (`"krabby:7\|wingull:7@oran-berry"`), `prize`, `flag`, optional: `before`, `after`, `sprite`, `visible_if`, `visible_unless`, `music` (battle song), `move`, `range`, `format`, `partner`, `items`, `ai`, `style`, `trainer_class`, `rematch`, `phone` |
| `item` | `item`, optional: `qty`, `flag`, `sprite`, `visible_if`, `visible_unless` |
| `hidden_item` | `item`, optional: `qty`, `flag`, `visible_if`, `visible_unless` |
| `boulder` | — optional: `display`, `sprite`, `visible_if`, `visible_unless` |
| `berry_plot` | — optional: `berry`, `visible_if`, `visible_unless` |
| `platform` | `route`, optional: `when`, `display`, `speed`, `wait`, `sprite`, `visible_if`, `visible_unless`; see *Moving platforms* |
| `area` | `place`, `district` or both: the name of the part of the map it covers |
| `honey_tree` | — optional: `sprite`, `visible_if`, `visible_unless`; see *Wild encounters* |
| `scenery` | `art`, optional: `flip`, `z`, `depth`, `visible_if`, `visible_unless`; see *Scenery* |

Trainers spot the player along their facing within `sight` tiles, walk over, and battle.
`flag` is set on defeat to gate rematches. A trainer's `party` may also be
a JSON list (see *Rich trainer parties*).

`format: "double"` makes it a two-on-two battle. `partner` names another
trainer on the map (their `display`): seeing or talking to either starts one
double battle against both, with the prizes added and both flags set. Each
sends in only their own creatures. Neither starts while the player has only
one creature able to fight, unless someone is along (see *Partners*).

`items` is what a trainer uses in battle (`"hyper-potion:2|full-heal"`):
healing when HP is low, cures for status, X items early on. `ai` is
`"basic"` or `"smart"` (default: the setting `trainer_ai`). A smart trainer
switches out of a bad match, in double battles too, and keeps moves such as
Earthquake from hurting its own side.

`style` gives a smart trainer habits, one or several with `|` between:
`attacker` (only attacks, never switches), `setup` (opens with weather,
hazards, screens or a stat boost), `tricky` (fond of ailments and of lowering
stats), `risky` (doesn't mind a move that may miss, or Explosion) and
`cautious` (heals at half HP, leaves a bad match at once).

`trainer_class` names an entry of `trainer_classes` in `game.json`, which
holds what trainers of a kind have in common:

```json
"trainer_classes": {
  "gym-leader": {"title": "Leader", "style": "setup", "prize": 120,
                 "items": "hyper-potion:2", "music": "battle_leader",
                 "last_music": "battle_leader_last", "leader": true},
  "youngster":  {"title": "Youngster", "sprite": "npc-youngster",
                 "ai": "basic", "prize": 16}}
```

A class may set `title` (goes before the name in battle), `sprite`,
`portrait`, `ai`, `style`, `items`, `music`, `last_music`, `victory`, `leader`
(Pokémon sent out against a gym leader grow friendlier) and `prize`: money per
level of the last Pokémon in the party. Whatever a trainer sets itself wins. A `battle`
step in a script takes `trainer_class` and `style` too, and a partner `style`.

`rematch` lets a beaten trainer fight again, with a list of later parties
separated by `;`. They bring the next one each time they lose and then stay
with the last. A party can wait for a flag, and `same` is the first party:
`"same; badge_5? krabby:30|kingler:32; badge_8? kingler:52"`. A JSON list of
parties works too. They want a rematch after the player uses the Vs. Seeker
(item `vs-seeker`, 100 steps to recharge) with them on screen, or asks by
phone. `phone` names an entry of `phone.json`: after losing they offer to
swap numbers.

`move` lets an npc or trainer move about: `"look"` turns on the spot,
`"wander"` walks anywhere within `range` tiles (default 2) of where it was
placed, `"horizontal"` and `"vertical"` keep to one axis. They stop for
scripts, never walk onto doorways or off their map, and a trainer who turns
towards the player starts the battle.

`item` is an item ball. `hidden_item` can't be seen and doesn't block: press
A facing the tile, or use a Dowsing Machine to find out which way it lies.
Both are gone for good once taken; `flag` names the flag that records it
(one is made up from the map and tile if you leave it out, so set it if the
object may move while people have saves). `item.png` or `boulder.png` in the
game folder replaces the built-in picture, `sprite` that of one object.

`boulder` rolls one tile when pushed, if Strength is in use, and is back in
place when the map loads again. A trigger with `when: "boulder"` runs its
script when one is pushed onto it; `hide_npc` with the boulder's `display`
name makes it drop out of sight, and `visible_unless` keeps it away.

`area` gives part of a map a `district` or a `place` of its own, for a border
that runs through the middle of a map or a harbour at the edge of a town. Draw
it in Tiled as big as it should be; what it doesn't name stays the map's.

### Moving platforms

Draw a `platform` object in Tiled as big as it should be, where it starts, over
`blocked` tiles or water. At rest it is floor; `route` says where it goes:

| `route` | |
|---|---|
| `"right:6"` | there and back |
| `"right:6 down:3"` | round a corner to its other stop |
| `"up:4 \| right:5"` | three stops, and back through them |
| `"right:4\|down:4\|left:4\|up:4"` | ends where it began: round and round |

`when` is `"step"` (the default: it leaves when the player steps on, and
walking into its empty place at another stop calls it over), `"loop"` (all the
time, resting `wait` frames at each stop, default 60) or `"script"` (only by
the command `move_platform`, for levers and switches). `speed` is times
walking speed. `sprite` is a picture for it; without one it is a steel plate.

`{"move_platform": "bridge"}` sends the platform with that `display` to its
next stop, `{"move_platform": {"name": "bridge", "to": 2}}` to a certain one
(the start is 0). The script goes on once it is there, or at once with
`"wait": false`. Platforms moved by scripts stay where they are, also in a
save; the others start over when the map loads.

`pkmn-check` counts every stop as within reach, also of platforms that need a
script, so check the way to a lever yourself.

`berry_plot` is soft soil. The player can plant a berry, water it with a
watering can, spread mulch and pick what grows; it grows in real hours, also
while the game is closed. `berry` gives a plot ripe berries to begin with.

`visible_if` / `visible_unless` name a flag: the object only appears while
that flag is set / unset. Visibility is decided when the map loads, so a
script that changes it should `hide_npc` (or warp) to update the current view.

`sprite` (npc and trainer) names a character sheet in the game folder —
`"npc-nurse"` loads `npc-nurse.png` (sub-folders allowed, `.png` assumed).
Without it the object uses `npc.png`. `pkmn-lint` errors on a missing sheet.

### Scenery

A tile flagged `over` is always above everyone, and any other tile below. A
`scenery` object is sorted with the people instead, by where it touches the
ground: whoever stands higher up the screen than the foot of a tree is hidden
by it, and whoever stands lower is in front of it. Use it for trees, houses,
lamps, arches, statues, market stalls.

The object is a point in Tiled: where the thing touches the ground, on or off
the tile grid. `art` names a picture of `scenery.json`, which cuts them from
one sheet, 16 pixels to a tile like all other art:

```json
{"image": "scenery.png", "art": {
  "oak":  {"at": [0, 0, 48, 64]},
  "lamp": {"at": [48, 0, 16, 48], "lit": [64, 0],
           "lights": [[0, -40, 44, "#ffd890", 0.7]]},
  "flag": {"at": [80, 0, 16, 32], "frames": 3, "ms": 160, "order": [0, 1, 2, 1]},
  "rug":  {"at": [128, 0, 48, 32], "flat": true}}}
```

| Key | Meaning |
|---|---|
| `at` | x, y, width and height on the sheet. Frames of an animation lie side by side |
| `base` | The point of the picture that touches the ground (default: the middle of its bottom edge) |
| `flat` | Lies on the ground, below everyone: a shadow, a rug, the deck of a bridge |
| `frames`, `ms`, `order` | An animation: how many frames, how long each shows, which one after which |
| `drift` | Pieces with this picture are out of step with each other, like flags in the wind |
| `lit` | x, y of the same picture after dark. What differs from the day picture (windows, a flame) shines at full strength in the evening and at night |
| `lights` | `[dx, dy, radius, colour, strength]` from the ground point, in pixels: how far it lights up the dark around it. `strength` goes from 0 to 1 |

On the object, `flip` mirrors the picture. `depth` moves the line that decides
who is in front by that many pixels, down if positive, without moving the
picture. `z` is the level it stands on, as for layers: a deck is `flat` art
with `z: 1`, over whoever walks below it and under whoever is on it.

- **It never blocks.** Collision stays with the tiles: make the trunk of a tree
  or the lower rows of a house `blocked`, and leave the tiles behind it open
  for people to walk there.
- Don't leave people, signs and items where a piece hides them.
- Flags are looked up each time it is drawn, so a script that sets one shows
  or hides the piece at once.
- A piece may hang over the edge of its map by up to six tiles, and shows whole
  from the neighbouring map. With an `apron` it may also stand past the edge.
- Light takes the dark away and never makes anything brighter than by day.

A tile layer named `rules` is never drawn. Only the flags of its tiles count,
together with those of the other layers. A map whose ground is one large
painting can keep all its collision there.

`pkmn-lint` checks the pictures and names. `pkmn-preview` draws scenery too.
Generators can pack the sheet with `pkmn.kit.scenery` (docs/KIT.md).

---

## Evolution and friendship

Every species evolves the way it does in Gen 4/5. The dataset's
`evolves_to` lists the ways; a game can replace them in `game.json`
(`species`, see *Types and species patches*). A way has `species`,
`trigger` and any of these conditions, all of which must hold:

| Condition | Meaning |
|---|---|
| `level` | at least this level |
| `item` | the item used on it (`trigger: "use-item"`) |
| `friendship`, `beauty` | at least this much |
| `time` | `"day"` or `"night"` (evening counts as day) |
| `gender` | `"male"` or `"female"` |
| `held_item` | holding this item, which is used up |
| `move` | knowing this move |
| `party` | a creature of this species is in the party |
| `site` | the map's `evolution_site` |
| `stats` | Attack against Defense: `"attack"`, `"defense"` or `"equal"` |
| `personality` | `0` or `1`, fixed when the creature is created |
| `trade_for` | traded for this species (`trigger: "trade"`) |

`trigger` is `"level-up"`, `"use-item"`, `"trade"` or `"shed"` (Nincada's
shell). An Everstone stops level-up and trade evolutions.

Friendship starts at the species' own value and rises with levels, steps,
vitamins, EV berries and TMs, more with a Soothe Bell or a Luxury Ball. It
falls when a creature faints or is given bitter medicine.

---

## Seamless overworld (map connections)

Maps can be stitched into a continuous scrolling overworld using Tiled map properties:

| Property | Meaning |
|----------|---------|
| `connect_north / south / east / west` | Neighbour map id on that edge |
| `offset_north / south / east / west` | Tile shift aligning the maps (may be negative) |
| `border` | Tile GID filling any unconnected edge |

Crossing an edge doesn't fade, reload anything or fire `enter` triggers.
The new map's `music` starts if it differs from the last map's, its
`battle_bg` and `place` take over, and it joins the Fly list. People on
the neighbouring map are on screen, in the way and can be talked to
before you cross, and trainers can see over the edge.

Connections should be reciprocal — the linter warns if they are not.
Maps with no connections stay discrete and warp-linked. Both topologies coexist freely.
See `examples/seamless` for a worked example.

### Beyond the open edges

Where no map is connected, one `border` tile repeats. For more than that, draw
the surroundings in a second map file and name it in the map's `apron`
property, as a path from the map's own file (`"../land/harbour-apron.tmx"`).
Keep it outside `maps/`, where every file is a map of its own.

- It is the same number of tiles wider on all four sides: an apron with 8 tiles
  to spare round a map of 40x30 is 56x46. The middle, below the map itself, is
  never seen and can stay empty.
- It needs a layer `ground` and can have more. Animated tiles move and `over`
  tiles are drawn over everyone. Its flags and objects don't count: nobody ever
  walks there.
- Where the aprons of several maps reach, the nearest map's is drawn, whichever
  map the player is on, so nothing changes as they cross an edge. Beyond all of
  them, and where an apron has no tile, comes `border`.
- A map with an apron is also drawn where it lies next to another without an
  edge between them, instead of that map's border.
- `scenery` of the map may stand on its apron.

`pkmn-lint` checks the file and its size. `pkmn-preview --region` draws aprons,
and `--apron` shows single maps with theirs.

---

## Script commands (scripts.json)

Scripts are command lists run by a compiled VM. All state persists in saves.

**Dialogue / UI**
`say`, `choice {prompt, options: [{label, then}]}`, `shop {items, prices?}`, `pc`, `town_map`, `wait`, `trade {want, give, ot?, flag?}`, `trade_machine`,
`ask_name {for, prompt?, default?, max?, slot?}`

`ask_name` opens the name-entry keyboard. `for` is `"player"` (sets
`{player}`), `"pokemon"` (nicknames the creature the script just gave, or
the party member at `slot`), or any other word, such as `"rival"`: the
answer is saved and `{rival}` stands for it in all dialog. `default` is
used when the player leaves it blank; without one, a name must be given.
Every new game also draws a trainer ID, `{trainer_id}` in text. It stands
on the trainer card and, with the name, on each Pokémon's summary (OT, ID).

To name the player the Diamond and Pearl way, ask in the opening script and
ask again until the name is right:

```json
{"label": "name"},
{"ask_name": {"for": "player", "max": 7}},
{"choice": {"prompt": "So you're {player}?", "options": [
  {"label": "YES", "then": []},
  {"label": "NO", "then": [{"goto": "name"}]}]}}
```

`trade` offers an in-game trade: the player picks a party member of the
species `want` and gets `give` (`{"species": "gengar", "nickname": "Boo"}`,
the fields of a rich trainer party; without a `level` it matches the one
given). `ot` names its first trainer: a traded creature earns half as much
EXP again. `flag` is set if the player goes through with it, and the script
carries on either way. `trade_machine` sends one creature away and straight
back, so species that evolve by trading can evolve in a game with one player.

**Pokétch**
`poketch` with an app or a list of them: `{"poketch": ["calculator",
"memo-pad", "pedometer"]}`. The first time it gives the watch as well, with
its `digital-watch`. POKETCH then appears in the pause menu, and SELECT opens
it when no key item is registered. Say what was given in a `say` of your own.

Apps: `digital-watch`, `calculator`, `memo-pad`, `pedometer`, `party`,
`friendship`, `dowsing` (hidden items nearby), `berries` (plots the player
has tended), `daycare`, `history` (the last twelve species obtained),
`counter`, `analog-watch`, `marking-map` (needs a region map), `coin-toss`,
`move-tester`, `calendar`, `dot-artist`, `roulette`, `chain` (the Poké Radar's),
`kitchen-timer`, `color-changer`, `matchup`, `stopwatch`, `alarm-clock`.
The timer and the alarm also ring while the watch is put away.

**Weather**
`{"weather": "thunderstorm"}` changes the weather on this map and keeps it
that way; `{"weather": {"kind": "rain", "map": "route_2"}}` does it
elsewhere. `"none"` clears the sky and `"default"` goes back to what the
map's property says.

**Ribbons**
`{"ribbon": "effort"}` gives one to the first Pokémon in the party,
`{"ribbon": {"id": "champion", "who": "party"}}` to all of them. The summary
shows them on a page of their own. Ribbons: `champion`, `effort`,
`footprint`, `legend`, `record`, `gorgeous`, `royal`, `gorgeous-royal`, one
for each day of the week (`alert`, `shock`, `downcast`, `careless`, `relax`,
`snooze`, `smile`) and `cool-normal` to `tough-master` for contests. Add your
own in `game.json`: `"ribbons": {"harbor": {"name": "Harbor Ribbon", "text":
"...", "color": "#4080c0"}}`. The condition `lead` checks who earned one.

**Seals**
`{"give_seals": {"star-yellow": 3, "letter-a": 1}}` gives seals, and the case
with twelve Ball Capsules the first time. SEALS then appears in the pause
menu, and `{"seals": true}` opens the same screen from a script. Up to eight
go on a capsule, and they burst out when the Pokémon wearing it is sent out.
A `shop` can list seal ids among its items. Seals are a shape and a colour:

| Shape | Colours |
|---|---|
| `heart`, `note` | `heart`: `red`, `pink`, `blue`, `black`; `note`: `red`, `blue`, `green`, `black` |
| `star`, `line` | `star`: `yellow`, `blue`, `red`, `white`; `line`: `yellow`, `blue`, `red`, `green` |
| `smoke`, `bubble` | `smoke`: `white`, `black`, `blue`, `pink`; `bubble`: `blue`, `pink`, `white` |
| `spark`, `flame` | `spark`: `yellow`, `blue`, `purple`; `flame`: `red`, `blue`, `purple` |
| `confetti`, `petal` | `confetti`: `red`, `blue`, `yellow`, `green`; `petal`: `pink`, `yellow`, `white`, `red` |
| `letter` | `letter-a` to `letter-z`, `letter-exclamation`, `letter-question` |

**Safari Zone**
`safari {balls?, steps?}` starts a visit (30 balls and 500 steps; `steps: 0`
is no limit) and `safari: null` ends one. Give every map of the zone,
houses included, the property `safari`. The attendant takes the fee:

```json
[{"choice": {"prompt": "$500 for a Safari Game?", "options": [
  {"label": "YES", "then": [
    {"if_money": {"amount": 500, "then": [
      {"take_money": 500}, {"safari": {"balls": 30, "steps": 500}},
      {"warp": {"map": "marsh", "x": 10, "y": 20, "facing": "up"}}],
     "else": [{"say": "You don't have enough money."}]}}]},
  {"label": "NO", "then": []}]}}]
```

In battle bait makes a Pokémon less likely to flee but usually harder to
catch, and mud the other way round. An encounter slot can set `flee`, the
chance out of 255 that it flees each turn (default 90). When the steps or
the balls run out, or on RETIRE in the pause menu, the player is brought
back to where the visit was started. Leaving the maps of the zone ends it
too. Roaming Pokémon stay away, and partners don't join in.

**Raising**
`daycare`, `relearn_move {item?, qty?, money?}`,
`teach_move {move | moves, item?, qty?, money?, species?, flag?}`, `forget_move`

`daycare` is the whole conversation with the Day Care: leave up to two
Pokémon, take one back ($100 and $100 more for each level it grew), and
collect the egg. The flag `daycare_egg` is set while an egg waits, so a
second person outside can stand differently (`visible_if`) or say so. All
`daycare` people look after the same two.

They gain 1 EXP a step. Every 255 steps there may be an egg, more often
for two of one species and for Pokémon from different trainers. It hatches
after `hatch_cycles` x 255 steps in the party, twice as fast beside Flame
Body or Magma Armor. An `egg.png` in the game's folder replaces the plain egg.

`relearn_move` brings back a level-up move and `teach_move` teaches one of
`moves`, for a fee paid only once the move is learned. A tutor teaches
whoever has the move in its `tutor` or `machine` list, or just the
`species` you name; `flag` is set after a lesson. `forget_move` deletes a
move for free.

**State mutation**
`heal`, `give_item {item, qty}`, `give_money`, `take_money`,
`give_pokemon {species, level, moves?, item?, nature?, ability?, ivs?, evs?, gender?, shiny?, nickname?, ribbons?, egg?}`,
`set_flag`, `clear_flag`, `give_badge`, `set_var`, `add_var`, `set_self_switch`, `clear_self_switch`

`{"heal": true}` makes the party well at once. To have a nurse do it, say who
and where her machine stands:

```json
[{"say": "NURSE: Let me see to your Pokemon."},
 {"heal": {"by": "Nurse", "machine": [3, 3, 3, 2]}},
 {"say": "NURSE: All better!"}]
```

The player hands over a ball for each Pokémon, in the colours of the ball it
was caught in. `by` (the `display` name of an `npc` on the map) walks to the
machine and sets them on it one at a time; they glow, the party is well, and
the balls come back. `machine` is the ground it takes up: x, y, width and
height in tiles. She takes the shortest open way to a tile beside it, never
through the player. `balls` puts the balls where your picture has room for
them: six `[x, y]`, in pixels (16 to a tile) from the machine's top left
corner. If there is no way to the machine, or nobody by that name, the party
is healed at once.

**Control flow**
`if / then / else`, `if_flag`, `if_money`, `if_var`, `if_self_switch`,
`while / do`, `label`, `goto`

**World / NPC**
`warp {map, x, y, facing}`, `move_npc {name, to, around?}`, `face_npc {name, facing}`, `hide_npc`,
`move_route`, `move_player {to, facing?}`, `camera {to, frames?}`, `screen {kind, color, frames, alpha}`,
`battle {trainer, party, prize, flag, format?, music?, last_music?, victory?, portrait?}` —
`music` and `victory` name the battle song and win fanfare (defaults:
`battle_trainer` and `victory_trainer`, falling back to `victory`);
`last_music` takes over when the trainer sends in the last of their Pokémon;
`portrait` names the trainer art (see "Trainer art")

`move_npc` walks in a straight line, across first and then up or down; with
`around: true` it finds its way round people and walls. `move_player` always
does, and nothing happens to the player on the way: no wild Pokémon, trainer,
trigger or warp. With no way there they are simply put there. `camera` slides
the view to a tile (halves are fine, `[11.5, 8]`) over `frames` frames and holds
it while people move and speak; `camera {}` slides it back to the player. A gym
battle that starts with both sides on the field:

```json
[{"say": "ANN: To your end, then."},
 {"camera": {"to": [11.5, 11]}},
 {"move_npc": {"name": "Ann", "to": [17, 11], "around": true}},
 {"face_npc": {"name": "Ann", "facing": "left"}},
 {"move_player": {"to": [6, 11], "facing": "right"}},
 {"battle": {"trainer": "Ann", "party": "snorlax:20", "prize": 900, "flag": "beat_ann"}},
 {"camera": {}}]
```

**Trainer art**
A trainer battle shows the opponent's art standing on the foe's
platform while "<trainer> wants to battle!" is up, slides it off before
the first Pokémon is sent out, and brings it back when the trainer
loses. Art is a PNG drawn at the DS's 1x scale (80×80 fits the foe's
platform), feet at the bottom edge, in `trainers/`. A `trainer` object
finds its art from its `sprite`: `npc-john` looks for
`trainers/npc-john.png`, then `trainers/john.png`. A scripted `battle`
can name it with `portrait` (`"john"` or `"trainers/john.png"`), or
pass `sprite`. No art, no portrait: the battle runs as before.

A second picture named like the art plus `-banner`
(`trainers/john-banner.png`, 256 wide and 48 tall: a quarter of the
screen) gives that trainer a larger intro. The banner runs across the top
of the screen, 8 px down, and the art stands in the middle of the field in
front of it; it can be up to 138 px tall. "<trainer> wants to battle!"
then waits for A or B. The trainer is swiped off, the banner shrinks
until it is gone, and the first Pokémon is sent out.

**Audio**
`music "name"` (or `{name, loop}`) — switch the music now, e.g. for a
cutscene; `""` stops it. A looping song (or silence) stays the field's
track after menus, dialogs and battles; a `{name, loop: false}` jingle
doesn't. The next map change plays that map's music again.

**Player**
`set_player {name?, sprite?}` — renames the player and swaps the walking
sheet (`"hero-wren"` loads `hero-wren.png`; a missing sheet falls back to
`player.png`). Both are saved. Any dialog text, choice or prompt may use
`{player}` and `{trainer_id}`.

Steps after a `battle` command run only on victory. `format: "double"`
starts a double battle (the player needs two able Pokémon).

**Partners**
`partner {name, party, items?, heal?, ai?, sprite?, talk?}` has someone join the player, and
`partner: null` ends it. While they are along, wild Pokémon come in pairs
and trainers on the map are fought two on two, your partner commanding
their own creatures. `heal: true` restores the player's party after each
battle. A `battle` step takes `partner` too: an entry like this for that
battle alone, or `true` for whoever is along. The player loses once their
own party is out. They walk behind the player in the walk sheet `sprite`
(default `npc.png`) and say `talk` (`|` separates pages).

**A Pokémon behind you**
With the feature `follower` the first Pokémon that can fight walks behind
the player, unless a partner does. Put walk sheets in `followers/`, named by
species id (`followers/pikachu.png`, and `pikachu-shiny.png` if you like)
and laid out like `player.png`; a species without one hops along as a small
copy of its battle picture. Press A facing it to see how it feels. It is
never in the way, and stays out of sight in the water, on a bicycle, up
rock walls and on maps with the property `follower` set to `false`.

**Phone**
`phone {add?, remove?, call?, say?}` adds or removes a number of
`phone.json`; `call` has that person ring now and say `say`.

**Cutscenes**
`cutscene {layers, frames, say?, fade_in?, fade_out?, shake?, bars?, hold?, skip?}`
plays a full-screen shot built from title-scene layers (below), then
shows `say` over the still-moving picture. `bars` adds letterbox bars,
`shake` is `{at, frames, amp}`, START skips to the end of the shot. With
`hold` the shot stays behind the next `say` / `choice` / `battle` steps
until another shot, a warp or the script's end. A run of shots plays as
one film.

`screen` kinds: `flash` starts at full colour and fades out (lightning, a
bell), `fade` dims to the colour and back (time passing), `tint` holds it
for the duration. The script waits `frames` frames (default 12).

---

## Conditions (used by `if`, `while`, and multi-page events)

```json
{"flag": "name"}
{"var": "x", "op": ">=", "value": 3}
{"self_switch": "A"}
{"item": "potion", "qty": 1}
{"money": 500}
{"badge": "boulder"}
{"badge_count": 1, "op": ">=", "value": 4}
{"visited": "map_id"}
{"lead": {"evs": 510}}
{"pokerus": true}
{"not": {"flag": "x"}}
{"all": [...]}
{"any": [...]}
```

`lead` looks at the first Pokémon in the party. It may ask for a `level`,
`friendship` or `evs` (all effort values together) of at least that much, and
for a `species` or a `ribbon`. `pokerus` holds while someone in the party has
the virus, so a nurse can remark on it.

---

## Event triggers (map trigger object `when`)

| When | Behavior |
|------|----------|
| `step` | Fires each time the player steps on the tile |
| `enter` | Fires once on map entry |
| `autorun` | Locks the player; fires once when the scene is active |
| `parallel` | Non-blocking; ticked each frame in the background |

Gate one-shot autoruns with the trigger's `unless_flag`, or set a self-switch inside.

---

## Multi-page events

A script id may resolve to a page list. The runtime runs the **last** page whose `when` holds:

```json
{"pages": [
  {"when": {"not": {"self_switch": "A"}},
   "do": [{"say": "Take this!"},
          {"give_pokemon": {"species": "charmander", "level": 5}},
          {"set_self_switch": "A"}]},
  {"when": {"self_switch": "A"}, "do": [{"say": "How is it doing?"}]}
]}
```

---

## Python authoring API

```python
from pkmn.game.events import Event, var, self_switch, page

prof = Event.pages([
    page(~self_switch("A"),
         Event().say("Take this!")
                .give_pokemon("charmander", level=5)
                .set_self_switch("A")),
    page(self_switch("A"), Event().say("How is it doing?")),
])

puzzle = (Event()
    .set_var("x", 0)
    .while_(var("x") < 3, Event().add_var("x", 1))
    .if_(var("x") >= 3, Event().say("Solved!"))
    .build())
```

Register custom commands without forking:

```python
from pkmn.game.script import register_command
register_command("quake", lambda runner, payload: runner.ow.shake(payload))
```

See `examples/eventlab` for autorun, multi-page NPCs, parallel move-routes, and puzzles.

---

## Wild encounters (encounters.json)

```json
{"route_1": {
  "land":      [{"species": "pidgey",    "min": 2,  "max": 5,  "weight": 45}],
  "surf":      [{"species": "tentacool", "min": 5,  "max": 40, "weight": 100}],
  "old_rod":   [{"species": "magikarp",  "min": 5,  "max": 10, "weight": 70}],
  "good_rod":  [{"species": "krabby",    "min": 10, "max": 20, "weight": 60}],
  "super_rod": [{"species": "staryu",    "min": 15, "max": 25, "weight": 40}]
}}
```

Methods: `land` (walking on grass), `surf` (each step while surfing),
`old_rod` / `good_rod` / `super_rod` (press A facing water with the rod item),
plus `rock_smash` (one smashed rock in three), `headbutt`, `cave` and
`honey` (see below). A flat list (no method keys) is treated as `land`.

A slot can also say when it is open:

| Key | Effect |
|-----|--------|
| `time` | Only in these phases: `"morning"`, `"day"`, `"evening"`, `"night"`, comma-separated |
| `if_flag` / `unless_flag` | Only while the flag is set / not set |
| `swarm` | `true` — only on the day this map has the swarm |
| `radar` | `true` — only in grass shaken by the Poké Radar |

**Swarms.** Every day one of the `swarm` slots in the game is chosen. In
any text `{swarm}` is its species and `{swarm_place}` the map's `place`,
so someone can announce it. Give the slots an `if_flag` to start swarms
later in the story; before that the two words are "nothing" and "nowhere".

**Honey trees.** Put a `honey_tree` object on the map and give the player
`honey`. Six hours after a tree is slathered something from the `honey`
table is there (one time in ten nothing comes), and it leaves after a day.
A `"*"` entry holds the table for trees on maps without their own.

**Poké Radar.** Using the `poke-radar` item in tall grass shakes up to
four patches. Catching or defeating what is inside shakes new ones, and
meeting the same species again builds a chain that makes shiny patches
likelier. Running, another wild battle, cycling or walking off ends it.
It recharges over 50 steps.

**Roaming Pokémon** are listed under `"*"`:

```json
{"*": {
  "honey":   [{"species": "burmy", "min": 5, "max": 15, "weight": 20}],
  "roaming": [{"species": "mesprit", "level": 50, "if_flag": "lake_done",
               "maps": ["route_1", "route_2", "route_3"]}]
}}
```

One is on a single map at a time. Whenever the player changes maps it
moves to the map before or after in the list (now and then to any of
them), so list them in the order they lie. On its map it can turn up in
place of a normal encounter. It flees on its turn unless held, keeps its
wounds, and shows on the region map once met. `"flees": false` makes it
stand and fight; `id` tells two of the same species apart.

**One that waits for you** is started by a script:

```json
{"wild": {"species": "giratina", "level": 47, "flag": "giratina_done",
          "caught_flag": "caught_giratina", "music": "battle_legend"}}
```

It takes everything a rich party entry does (below), plus `victory` and
`flees`. `flag` is set once it is beaten or caught, `caught_flag` only if
caught. If the player runs or loses, the rest of the script is skipped.

---

## Phone (phone.json)

```json
{"joe": {"name": "Camper Joe", "map": "route_3", "trainer": "beat_joe",
         "chat": ["Hot today!|My tent is an oven."],
         "calls": ["I just saw a {swarm} at {swarm_place}!"],
         "rematch": "I've trained! Come back to Route 3.",
         "rematch_time": "morning,day"},
 "prof": {"name": "Prof. Ash", "script": "call_prof"}}
```

Needs the feature `phone`. Only `name` is required. `chat` holds what they
may say when called, `calls` what they say when they ring, every few hundred
steps. `script` runs a script instead of the chat. `trainer` is the `flag` of
a trainer object on `map` that has a `rematch`: once a day they ask for one,
when called during `rematch_time` (or now and then, without it) or when they
ring. Numbers are given by the script command `phone` or by the trainer.

---

## Rich trainer parties

The `party` field accepts a compact string or a full per-Pokémon list:

```json
{"battle": {"trainer": "Champion", "party": [
  {"species": "gengar", "level": 58, "nature": "timid", "ability": "levitate",
   "item": "black-sludge",
   "moves": ["shadow-ball", "sludge-bomb", "thunderbolt", "destiny-bond"],
   "ivs": {"speed": 31}}
]}}
```

Compact: `"krabby:7|wingull:7@oran-berry"` — `species:level@held-item`, `|` separates slots.

A `trainer` map object's `party` property may hold the same list as a JSON
string; `nickname` is honoured in both places.

A trainer brings the same Pokémon to every fight. What a party leaves out (IVs,
nature, ability, gender) is worked out from the trainer's name and `flag`, the
species and its place in the team, so it differs between trainers but never
between fights or saves; renaming a trainer or changing their `flag` changes it.
EVs are 0, moves are the last four learned by that level, and nothing is shiny
unless the party says so. For a team whose every number is yours, give all six
`ivs` and `evs` (`hp`, `attack`, `defense`, `special_attack`, `special_defense`,
`speed`), `nature`, `ability`, `gender`, `moves` and `item`.

---

## Sprites and art

Battle sprites are real Gen 5 Black/White front/back sprites, fetched on first sight
and cached locally. Pre-warm a folder's sprites before distributing:

```bash
python -m pkmn.cli.sprites --game path/to/yourgame
```

Offline or with `--no-sprite-fetch`, the engine falls back to procedural placeholder blobs.

Overworld sprites (`player.png`, `npc-*.png`) are your own art. Format: a grid of
4 rows (down, up, left, right) × N walk-frames, cells 16 wide × 24 tall. The legacy
single-row 64×16 strip still works. `pkmn.kit.chars.character(...)` (chibi templates with
accessories) and `pkmn.kit.art.character_sheet(...)` generate sheets from palette
parameters — a `pkmn-new-game` folder's `src/palette.py` shows the first, or run
`tools/make_npc_sheets.py` for a set of role sheets (nurse, clerk, elder, hiker, ace,
ranger, fisher, bug, lass, backpacker).

---

## UI skin

Every window, panel and button is drawn as a pixel-art frame on the same
4px grid as the tiles, with a pixel ▶ cursor and square HP/EXP gauges
(`pkmn/game/ui.py`). To use your own window art, add 9-slice PNGs:

| File | Used for |
|------|----------|
| `ui/box.png` | Light text boxes: dialog, signs, choices, shop, PC |
| `ui/panel.png` | Dark panels: pause menu, party cards, bag, battle boxes |

A 9-slice image is a 3×3 grid of equal cells (e.g. 24×24 with 8px cells),
drawn at art scale. Corners are used as-is; edges and the centre tile to
fill any size. Frames you don't supply keep the built-in style. Panels with
a colour of their own (battle buttons, type badges, the selected row) keep
it: `ui/panel.png` only replaces the dark panel.

### Theme

Colours, frame shape and a few timings come from an optional `theme`
block in `game.json`. Leave out any token to keep the built-in value.

```json
"theme": {
  "colors": {"panel": [24, 28, 44], "panel_text": [196, 202, 216],
             "box": [248, 244, 232], "box_text": [40, 40, 48],
             "accent": [255, 196, 108], "hp_high": [88, 200, 96]},
  "frame":  {"corner_step": 1, "bevel": false},
  "timing": {"fade_frames": 18, "text_speed": "fast", "cursor_nudge": false}
}
```

| Token | Default | What it colours or sets |
|---|---|---|
| `colors.panel` | `[22, 27, 40]` | Dark panels: menus, battle boxes |
| `colors.panel_mid` | `[34, 42, 60]` | Lighter rows on dark panels |
| `colors.panel_sel` | `[48, 70, 110]` | The selected row's highlight |
| `colors.panel_text` | `[196, 202, 216]` | Text on dark panels |
| `colors.box` | `[248, 248, 240]` | Light text boxes (dialog, signs, shop) |
| `colors.box_border` | `[60, 70, 90]` | Their outline |
| `colors.box_text` | `[40, 44, 52]` | Text in light boxes |
| `colors.accent` | `[255, 255, 255]` | The ▶ cursor on dark panels |
| `colors.hp_high` / `hp_mid` / `hp_low` | green / yellow / red | HP bars over 50%, over 20%, below |
| `frame.corner_step` | `2` | Frame corners: `0` square, `1` or `2` pixel steps |
| `frame.bevel` | `true` | Light and dark edge inside dark panels |
| `timing.fade_frames` | 12 out, 14 in | Frames for the fade on each side of a warp |
| `timing.text_speed` | `"mid"` | Default text speed; `settings.text_speed` still wins |
| `timing.cursor_nudge` | `true` | The cursor nudges every half second |

9-slice art (`ui/box.png`, `ui/panel.png`) still replaces the frame
drawing. `pkmn-lint` rejects unknown tokens and bad values, and warns
when text and background contrast is under 4.5:1 (`panel_text` on
`panel`, `panel_mid` and `panel_sel`; `box_text` on `box`).

### Text boxes to choose from

With two or more `text_boxes` in `game.json`, the pause menu has OPTIONS in
place of CONTROLS. There the player picks how every window looks, and gets to
the controls. A new game starts with the first one, and the choice is saved
with the game.

```json
"text_boxes": [
  {"id": "wood", "name": "Old wood",
   "colors": {"box": [244, 234, 208], "box_text": [64, 48, 44],
              "panel": [74, 48, 40]}},
  {"id": "plain", "name": "Plain"}
]
```

- `colors` takes the colour tokens of the theme above, laid over the game's own.
- The art is `ui/boxes/<id>/box.png` and `ui/boxes/<id>/panel.png`, 9-slice as
  above. A missing file falls back to the game's `ui/` art, then to the built-in
  frame, so an entry with neither art nor colours is the game's usual look.
- `pkmn-lint` checks the ids, the colours and their contrast, and warns about a
  folder that isn't in the list.

## Battle presentation

Battles are drawn on a painted backdrop (`pkmn/game/battle_fx.py`): a
sky, a horizon layer (hills, tree line, open water, a shore, dunes, peaks,
cave rock or an indoor wall) and banded ground, with a platform under each
battler. Weather recolours the sky and the day/night tint washes over it.

The backdrop is that of the spot the player stands on: open water while
surfing, else the tile's `battle_bg`, else the map's. In the kit,
`Look.battle_bgs` (ground name to backdrop, `{"sand": "beach"}`) writes it
on every tile that shows that ground.

To use your own art for a backdrop, add `battle/<backdrop>.png` (256×192
at art scale, or 1024×768). The land starts at row 70, and the platforms
are drawn on top in the picture's own ground colour. Leave the sky
transparent and the engine paints it, so it still turns with the weather.
For a place that needs a look of its own, name a version of a backdrop:
`"field-dry"` shows `battle/field-dry.png` and counts as `field` for
Nature Power. `pkmn-lint` warns about unknown backdrops and missing
pictures.

While nothing else happens, battlers and the opposing trainer breathe, and
creatures drawn in the air drift over their shadow (`pkmn/game/idle.py`).

Battlers are cropped to their visible pixels and drawn at the canvas's
pixel scale (one sprite pixel = 4 screen pixels, as on the DS), stepping
down only for creatures too large for their slot. When a move is used, the
attacker lunges and a short effect in the move type's colour plays:
physical moves slash and burst on the target, special moves fly across as
a projectile, and status moves show what they do (arrows for stat changes,
a cloud for a status, a sparkle spiral for healing, a hex bubble for
Protect). Weather draws rain, hail, sand or sun shafts over the field,
and over the overworld on maps with a `weather` property. Every timing
is in `docs/ANIMATIONS.md`.

### Per-move effects

A move can use other effect sheets than its type's. Set them for your
game in `game.json` (or in a move's own data file as `"fx"`):

```json
"move_fx": {
  "thunderbolt": {"projectile": "proj_electric", "impact": "impact_fire"},
  "tackle": "impact_rock",
  "outrage": {"beam": "beam_dragon"}
}
```

A string names the impact sheet. Parts are `impact`, `charge`,
`projectile`, `beam` (a prefix: `beam_dragon` plays `beam_dragon_up` or
`beam_dragon_down`) and `status` (the cloud a status move settles on its
target). The sheets are the ones in `pkmn/game/fx/fx.json`. `pkmn-lint`
reports unknown moves, parts and sheets.

## Audio

All audio is synthesized procedurally at runtime (numpy → pygame.mixer), so no audio
files are required. Drop files in `<game>/audio/music/<name>.<ext>` to override any
built-in track for that game. `.ogg`, `.mp3`, and `.wav` play out of the box. `.mid`
plays only with `"midi": true` in settings (requires a system soft-synth).

Built-in songs: `title`, `town`, `route`, `battle_wild`, `battle_trainer`, `victory`, `heal`.

Battles also look for `victory_wild` / `victory_trainer` and fall back to
`victory`. A trainer object or `battle` step can name any song as its
`music` (a boss theme, say), and another as `last_music`: it starts when they
have no other Pokémon left to send in. A trainer with a single Pokémon keeps
`music`, and so does one in a double battle until a fallen Pokémon's place is
taken by the last on the bench.

An evolution lasts as long as the song named `evolution`: the new shape appears
on its last chord, and the player can go on when that chord has ended. If you
bring your own, say where the chord is with `"evolution_cues": [11.25, 13.5]` in
`settings` (seconds from the start of the song; leave out the echo after it). The
chime after an evolution then stays away. Without cues the last chord is taken to
be the last 1.4 seconds of the song. No evolution is shorter than 5 seconds.

**Songbook.** A game can ship its own synthesized music as data in
`<game>/audio/songs.json`; its songs override built-ins of the same name
and are rendered in the background the first time they play (the current
music keeps going until the new song is ready).

```json
{"songs": {"harbour": {"bpm": 104, "loop": true, "tracks": [
  {"inst": "pulse50", "vol": 0.35, "pan": 0.4, "vib": [0.2, 5.5, 0.3],
   "echo": [0.75, 0.35, 0.28], "notes": "c5:1 f5:1 a5:1.5 g5:0.5"},
  {"inst": "tri", "vol": 0.45, "notes": "f2:2 c3:2"},
  {"inst": "drum", "vol": 0.3, "notes": "K:1 H:0.5 H:0.5 S:1 H:1"}]}}}
```

`notes` is `token:beats` pairs; a token is a note (`c#4`), a MIDI number,
`r` (rest), a chord (`c4+e4+g4`), or for `drum` a hit: `K` kick, `S`
snare, `H` closed hat, `O` open hat, `C` crash, `T`/`t` low/high tom, `X`
clap, `P` shaker, `B` boom. Instruments: `pulse12`, `pulse25`, `pulse50`,
`tri`, `saw`, `sine`, `organ`, `wave`, `bell`, `pluck`, `glass`. Optional
per track: `env` [attack, decay, sustain, release] (seconds / level),
`vib` [depth in semitones, rate Hz, delay s], `echo` [delay beats,
feedback, mix], `gate` (fraction of each note that sounds), `detune`
(cents). Looped songs wrap their echo and release tails round to the
start, so the loop point is seamless. `pkmn.kit.music` writes a
songbook from MML melodies and chord symbols; Velmire's score
(`tools/velmire_score.py`) is the worked example.

```bash
pkmn-audio --export-midi          # export MIDI versions to edit
pkmn-audio --list                 # list all song and SFX names
pkmn-audio --render-wav out/wav   # audition as .wav
```

---

## Controls

Input is expressed as logical actions — fully rebindable in-game from the CONTROLS
screen in the pause menu (under OPTIONS if the game has one), or by editing `controls.json`.

Defaults: arrows / WASD move; Z / Space confirm; X / Backspace / Escape cancel;
Enter = Start; Right Shift = Select. F11 toggles fullscreen (reserved).

```json
{"a": ["z", "space"], "b": ["x", "escape"], "up": ["up", "w"],
 "down": ["down", "s"], "left": ["left", "a"], "right": ["right", "d"],
 "start": ["return"], "select": ["right shift"]}
```

Override the bindings file path: `--controls PATH`.

---

## Hot reload

Run with `pkmn-play --game DIR --dev` (or set `"dev": true` in
`settings`) and edits show up in the running game:

- **F5** reloads everything.
- A **watcher** checks the folder once a second and reloads what changed.
- The cheat console (`--cheat T`, open with `~`) has
  `reload [map|scripts|songs|all]`. It works without `--dev` too.

| Part | Files | What happens |
|---|---|---|
| `map` | `maps/*.tmx`, tilesets, `tiles*.png`, `elevation.*`, `scenery.*` | The current map is rebuilt in place. Position, elevation, facing, flags and party stay; NPCs return to their spawn tiles. |
| `scripts` | `scripts.json`, `encounters.json`, `phone.json` | New scripts, encounter tables and phone numbers. |
| `songs` | `audio/` | The songbook is re-read and the current track restarts. |

A map or script reload waits until you are back on the overworld and
standing still, and cancels a running script. If a file doesn't load (a
half-saved map, say), the old version stays and the console says why.
`game.json` changes need a restart. With the kit, rebuild
(`python src/build.py`) and the watcher picks the new files up.

---

## Validation

`pkmn/game/contract.py` is the single source of truth for what a region may contain.
The linter and runtime both read it — they can never disagree.

```bash
pkmn-lint path/to/yourgame            # add --strict to list unused files
```

The linter checks referential integrity (warps, connections, scripts, species, items,
moves), flags unknown tile/map/object properties and commands, and verifies
`engine_version`. **If it lints, it runs.** It also checks:

| Rule | Level |
|---|---|
| A story flag is read (`if_flag`, `visible_if`, a condition, a trigger's `unless_flag`) but nothing sets it | error |
| A `can_*` flag that isn't an engine capability | error |
| An unknown song name (title, map, trainer, script `music`) or status | error |
| An `apron` that is missing, or doesn't lie evenly round its map | error |
| A picture in `scenery.json` that isn't on its sheet, or a `scenery` object whose `art` isn't in it | error |
| A flag is set but nothing reads it (capability flags excepted) | warning |
| Map A warps to B, but B has no warp back to A | warning |
| `--strict`: sprite sheets and music files nothing references | warning |

Three more commands check that the game plays, not just that it loads:

```bash
pkmn-check path/to/yourgame       # reachability per story stage, from gates.json
pkmn-playtest path/to/yourgame    # a bot plays route.json headless
pkmn-preview path/to/yourgame out/ --region --elev
```

`gates.json` lists story stages, each with the flags set by then and the
maps it must (`reach`) and must not (`not_reach`) reach; `start` is
`{"map", "tile"|"trigger"}` or the manifest's start. Every NPC, sign, warp
and trigger must also be reachable with all field moves, unless listed in
`ignore_unreachable` (`"map"`, `"map:kind"` or `"map:kind:label"`).
`route.json` is a list of `beats` (`talk`, `goto`, `warp`, `choose`,
`fight_all`, `boss`, `battle`, `heal`, `chapter`, `expect_flag`,
`expect_map`); see `examples/velmire/route.json` and the scaffold's
template. Both are described in `docs/KIT.md`.

---

## Packing a game

```bash
pkmn-pack path/to/yourgame -o dist/      # lint, then write dist/<game_id>[-<version>].pkmn.zip
pkmn-play --game dist/yourgame.pkmn.zip
```

A packed game is one file with `game.json` at the top of the zip. It
leaves out `src/`, saves, `controls.json`, dotfiles and caches, and
refuses to pack a game with lint errors (`--no-lint` skips that). The
same folder always packs to the same bytes. Add `"version": "1.2"` to
`game.json` to put it in the file name.

The engine extracts a zip once into a cache folder named after its
contents (`~/.cache/pkmn/games/`, or `$PKMN_CACHE`), so a new version of
the zip gets a fresh folder. Saves are never written inside the game;
they go to the saves folder under `game_id` (or the zip's name without
`.pkmn.zip`), so a folder and its packed zip share saves when they set
the same `game_id`. `pkmn-lint` takes a zip too.

---

## Versioning and compatibility

Declare the engine version your game targets in `game.json`:

```json
"engine_version": "1.0"
```

**Compatibility rule:** A game targeting major version N runs on any engine whose major version is ≥ N.

- A game for `"1.0"` runs on engine 1.0, 1.1, 1.9, 2.0, and any later version.
- A game for `"2.0"` **cannot** run on a 1.x engine — it may use features that 1.x cannot handle.

This means all 1.x games are permanently forward-compatible. You do not need to update `engine_version` when upgrading the engine within the same major version. Update it only when you intentionally depend on features from a newer major.

Review [CHANGELOG.md](CHANGELOG.md) when updating the engine to see if any breaking changes affect your game folder.

---

## Keeping private content out of this repository

The engine is open-source; your game content (especially anything derived from
Game Freak / Nintendo IP) must be kept in a separate private repository.

**Recommended structure:**

```
~/code/
  pokemon-python/        ← this repo (public, MIT-licensed)
  my-game/               ← your content (private git repo)
    game.json
    maps/
    sprites/
    tiles/
    audio/
    scripts.json
    encounters.json
```

Run from source: `python -m pkmn.game.play --game ../my-game`
Run from installed package: `pkmn-play --game /path/to/my-game`

**Add a launcher to your content repo** so you don't type the path every time:

```python
# my-game/play.py
import subprocess, sys, pathlib
here = pathlib.Path(__file__).parent
subprocess.run([sys.executable, "-m", "pkmn.game.play",
                "--game", str(here), "--save", str(here / "save.json"),
                *sys.argv[1:]])
```

**Pin the engine version** in `game.json` (`"engine_version": "1.0"`) and review
`CHANGELOG.md` when you update the engine.

**`local/` safety net.** The engine's `.gitignore` excludes `local/`. You may place
a content folder at `pokemon-python/local/my-game/` for quick experiments — it will
never be staged or committed. A separate repo is recommended for long-term work.

**Never:**
- Add your private content folder as a git submodule of this repo
- Symlink content into `examples/` (CI runs the linter over that directory)
- Commit sprite downloads (`game/data/sprites/`) — they are in `.gitignore`

**IP reminder.** The MIT license governs the engine source only. Game Freak /
Nintendo artwork, music, map data, and other assets are their respective owners'
IP and must not be redistributed. Fan-game distribution operates in a legal grey
area; no commercial use, and remove promptly if requested.
