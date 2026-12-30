# Changelog

All user-visible changes are documented here.

## [1.0.1] — Unreleased

### Trainers' teams stay the same
- A trainer brings the same Pokémon every time. IVs, nature, ability and gender
  a party doesn't give used to be drawn anew for each battle; now they come from
  who the trainer is. See "Rich trainer parties" in AUTHORING.md.

### Evolutions end with their music
- An evolution was over after 5 seconds, while its song played on. Now it lasts
  as long as the song, and the new Pokémon appears on the last chord. A game
  with its own `evolution` song can say where that chord is: `evolution_cues`,
  see "Audio" in AUTHORING.md.
- The song fades out when an evolution is stopped with B.
- When two Pokémon evolve after one battle, the second has music too.

### Healed in the box
- A Pokémon caught with a full party went into its box as hurt as it was. Now
  whatever is in a box is healed: HP, status and PP. Ones already hurt there are
  healed when the save is loaded.

### Walking behind things
- Trees, houses, lamps and arches can stand on a map as `scenery` objects. They
  are sorted with the people by where they touch the ground: whoever is behind
  one is hidden by it, whoever is in front is not. Pictures come from
  `scenery.json` and can be animated. See "Scenery" in AUTHORING.md.
- Lamps and lit windows light up the evening and the night around them.
- A tile layer named `rules` is never drawn; the flags of its tiles count.
- The "!" over a trainer is drawn after everything that stands or hangs over
  them, so a tree or a roof no longer hides it.
- `pkmn-lint` checks scenery, `pkmn-preview` draws it, hot reload picks it up,
  and `pkmn.kit.scenery` packs its pictures.

### People who walk about
- When a map loads, everyone with a `move` waits a moment of their own before
  they turn or take a step. They used to set off all together on the first frame.

### Saves on a map that changed
- A save that stands where an update put a wall, with no way out on any side,
  starts on the nearest open tile. It used to be stuck there.

### Beyond the open edges
- A seamless map can have an `apron`: a second `.tmx` a few tiles bigger than
  the map, drawn beyond the edges no map is connected to. One repeated border
  tile was all there could be. See "Beyond the open edges" in AUTHORING.md.
- `pkmn-lint` checks aprons, `pkmn-preview` draws them (`--apron` for single
  maps), and hot reload picks them up.
- Tiles scaled to the screen are kept for the last 4,096 drawn, for all maps
  together. They used to pile up for as long as the game ran.

### Menus with a lot in them
- A shop with more items than fit on the screen scrolls, both to buy and to
  sell. The end of a long list used to run off the bottom, with the money.
  Prices and amounts line up in columns.
- On the CONTINUE screen a party of five or six no longer covers the place and
  the time: it is drawn in two rows, with the levels beside the icons.
- The number of badges on that card is never cut off. Where the party leaves too
  little room for "BADGES 8", a small badge stands in for the word.
- A game saved indoors shows the name of the town on its card, which used to
  be empty. A Pokémon received indoors is "met at" that town too.

### Whole names on the party screen
- A name of nine or ten letters fits beside the level (Charmander, Darmanitan);
  a third of all names used to end in "...". The cards are a little wider and
  their pictures a little narrower.

### Both sides down at once
- When the last Pokémon on both sides faint together (Explosion, Self-Destruct,
  recoil), the player whites out as after any other defeat. They used to be
  left standing with a fainted party, and the game stopped at the next battle.

### Leveling up in battle
- EXP is played a level at a time: the bar fills, the level and HP in the box
  change with the "grew to" text, that level's moves come up, and then the rest
  of the EXP goes on filling the bar. The new level used to show before the bar
  moved, and all moves were asked about once everything was over.
- With four moves known, the game asks whether to forget one. A new screen in
  the party's look shows the known moves and the new one with type, PP, power,
  accuracy and what each does, and asks before a move is forgotten or the new
  one is given up. TMs, tutors, Rare Candy and evolution use it too.
- A move chosen on the way counts for evolving after the same battle.
- Double battles have EXP bars: one in each of the player's two boxes, which
  fills and empties level by level as in a single battle. A partner's Pokémon
  earns no EXP and has no bar.
- The EXP bar shows the Pokémon that is out after a switch, and no longer
  covers the edge of its box.
- While Transform or Mimic is in effect, a Pokémon that levels up chooses among
  its own moves and keeps what it learns.
- The pixel font draws curly quotes and ×, which descriptions use.

### Healing at the counter
- The script command `heal` can name a nurse and her machine:
  `{"heal": {"by": "Nurse", "machine": [x, y, w, h]}}`. The player hands the
  party over, she walks to the machine and sets down one ball for each Pokémon,
  they glow as they are healed, and she brings them back. `{"heal": true}`
  still heals at once.

### Battle sprites on a bad connection
- A battle sprite whose download failed is downloaded again, and replaces the
  coloured blob as soon as it arrives. One failure used to leave the blob there
  until the game was restarted.
- Downloads no longer stop the game: it waits at most a second for a sprite, and
  not at all in menus or while the connection is failing.
- The reason for a failed download is printed to stderr.
- A saved sprite that can't be read is downloaded again.

### Ally Switch
- Ally Switch works; it used to fail every time. The two partners trade places
  before most other moves (priority +1, as in Black and White), so an attack
  aimed at one hits the other. It fails in a single battle, without a partner,
  and beside another trainer's Pokémon.

### Draining moves
- The HP bar of the Pokémon that used a draining move (Absorb, Giga Drain,
  Drain Punch and the others) now fills up on the battle screen. The HP came
  back before too, but the bar stayed where it was.
- The HP they restore is rounded as in Black and White: half the damage, a half
  rounded up. Big Root also raises what Leech Seed restores.

### Staging a scene
- Script command `move_player {to: [x, y], facing}` walks the player to a tile,
  round people and walls. Wild Pokémon, trainers, triggers and warps leave them
  alone on the way.
- `move_npc` takes `around: true` to find a way round instead of walking in a
  straight line, and no longer stops the script when the person is already there.
- `camera {to: [x, y], frames}` slides the view to a spot and holds it, so both
  ends of a field can be on the screen; `camera {}` slides it back to the player.

### EXP shares
- Shared EXP is worked out as in Black and White: the split between those who
  fought and the Exp. Share holders is part of the formula for each Pokémon,
  instead of dividing a rounded total. Amounts change by a point or so.

### Place signs
- The map property `district` puts the part of the region above the place's
  name on the sign that shows when the player arrives, and an `area` object
  gives part of a map a name or district of its own.
- `settings.place_sign: "wood"` makes the sign a wooden signpost with two
  boards hanging from it by ropes.
- The sign waits until the screen has faded in, moves on while a dialog is
  open, and makes way when the player is already somewhere else.

### Trainer banner
- A picture `trainers/<name>-banner.png` beside a trainer's art shows them large
  in front of a banner when the battle starts. The "wants to battle!" text waits
  for a press; then the trainer is swiped off, the banner shrinks away and the
  first Pokémon is sent out.
- On a Mac, the trainer's shadow no longer turns into a black box in the
  morning, evening or night. The game now draws on a surface without alpha on
  every computer.

### Battle backdrops and idle movement
- A battle looks like the spot it starts on: a tile can name its own
  `battle_bg`, and battles while surfing are on open water. The kit writes it
  from `Look.battle_bgs`.
- New backdrop `beach`. Games can add versions of any backdrop, such as
  `field-dry`, with a picture `battle/field-dry.png`.
- A backdrop picture may leave its sky transparent; the engine's sky shows
  there and follows the weather. Platforms take the picture's ground colour.
- Battlers breathe from the chest up instead of being squashed, also while
  text is on screen, and the opposing trainer breathes too. Creatures drawn in
  the air drift over a shadow, and a Pokémon hops when it leaves its ball.

### Text boxes to choose from
- A game can list several `text_boxes` in game.json, each with its own window art
  and colours. The pause menu then has OPTIONS, where the player picks one and
  finds the controls. The choice is kept in the save.

### Window art
- A game's `ui/panel.png` replaces only the dark panel. Battle buttons, type
  badges and the selected row used to lose their colours to it.

### Regional Pokédex numbers
- Feature `regional_numbers` counts Pokémon by their place in the game's `dex`
  list on their summary and in the Pokédex, instead of by National number.

### Names and trainer IDs
- `on_continue` in game.json names a script that runs when a saved game is
  continued, so that an update can give older saves what it added, such as a
  name for the player.
- `{trainer_id}` stands for the player's ID number in text, and choices may use
  `{player}`, `{trainer_id}` and other names like any dialog.
- A Pokémon's summary shows its original trainer and their ID number.
- The trainer card's entry in the pause menu is the player's name.
- When the player whites out, the battle text uses their name.
- The name screen doesn't take a blank name unless there is a default.

### Fast travel
- Feature `fast_travel` puts FAST TRAVEL in the pause menu in place of FLY. It
  needs no flag and goes to any place with a `fly_name` the player has been to.
  It works out of doors; the map property `fast_travel` overrides that.

### Region map
- Places in `region_map.json` can have a `kind`. Towns are squares, grey until
  discovered and then blue; routes and dungeons are circles, grey and then
  green. `shapes` swaps them. Places without a `kind` keep the plain dot.
- The script command `town_map` opens the region map to look at, for a map on a
  wall. Nobody can Fly or Fast Travel from it.

### Memory
- Maps share their tile images and keep only the tiles they use, so games with
  a large tileset and many maps take far less memory, in play and in
  `pkmn-lint` and `pkmn-check`.
- A tileset file is read once, not again for every map, so walking into a new
  map or opening the TOWN MAP no longer stops the game for a moment.

### Map edges
- Fixed: open edges showed some other tile than the one `border` names. The
  border may also be animated, or a tile the map uses nowhere else.

### Trainers and gyms
- `last_music` on a trainer, a `battle` step or a trainer class: the song that
  takes over when they send in their last Pokémon.
- Smart trainers switch in double battles, send in who does best against both
  foes, and keep Earthquake and the like from hurting their partner.
- `trainer_classes` in game.json: title, sprite, AI, items, music and prize
  money for every trainer of a class. `style` gives a trainer habits:
  `attacker`, `setup`, `tricky`, `risky`, `cautious`.
- Pokémon sent out against a trainer of a `leader` class grow friendlier.
- Map object `platform`: lifts and sliding floors that carry the player, by
  themselves, when stepped on, or by the script command `move_platform`.

### Moves
- Twelve moves that did no damage work: Beat Up, Bide, Endeavor, Final
  Gambit, Fling, Magnitude, Metal Burst, Natural Gift, Present, Psywave,
  Spit Up, Trump Card.
- After U-turn, Volt Switch and Baton Pass the trainer chooses who comes in,
  in the middle of the turn. Pursuit catches whoever leaves.
- Power by circumstance: Facade, Payback, Revenge, Avalanche, Brine, Hex,
  Venoshock, Acrobatics, Eruption, Stored Power, Assurance, Rollout, Fury
  Cutter, Triple Kick, Echoed Voice and others. Hidden Power has its type
  and power.
- Items: Thief, Covet, Knock Off, Pluck, Bug Bite, Incinerate, Pay Day. What
  a foe takes from the player comes back after the battle.
- New effects: Future Sight, Doom Desire, Sky Drop, Shadow Force, Mimic, Me
  First, Smack Down, Roost, Charge, Rage, Uproar, Stockpile, Swallow, the
  Pledges, and more. Fake Out, Sucker Punch, Dream Eater, Snore, Last Resort
  and Focus Punch fail when they should; High Jump Kick can crash.
- Double battles: Helping Hand, Follow Me, Rage Powder, Wide Guard, Quick
  Guard, After You, Quash and Round. Moves such as Rock Slide and Growl reach
  both foes, and lose power only when they hit more than one.
- Nature Power, Secret Power and Camouflage follow the map's `battle_bg`.
- Trainers judge moves by these rules, and rate Seismic Toss and its like.
- Fixed: Foresight, Scrappy and Gravity let a move connect for next to no
  damage; Psyshock used Sp. Def modifiers; the battle text said "Light
  Screen" for Tailwind, Safeguard and other conditions.

### Abilities
- All 164 abilities act, up from 143. New: Air Lock, Bad Dreams, Color
  Change, Defeatist, Flare Boost, Flower Gift, Forecast, Heatproof, Honey
  Gather, Illusion, Imposter, Multitype, Normalize, Slow Start, Stall,
  Teravolt, Toxic Boost, Turboblaze, Victory Star, Wonder Guard, Zen Mode.
- Others were listed but did nothing or the wrong thing: Cloud Nine, Solar
  Power, Rivalry, Plus, Minus, Healer, Friend Guard, Telepathy, Harvest,
  Heavy Metal, Light Metal, Poison Touch, Stench, Cursed Body and Run Away.
  Lightning Rod and Storm Drain draw moves in double battles, Intimidate
  reaches both foes and can be blocked, and Volt Absorb and its like also
  take in status moves such as Thunder Wave.
- Fixed: Transform, Power Split, Guard Split and Power Trick changed a
  creature's own moves and stats, even after the battle.
- Fixed: Low Kick, Grass Knot, Heavy Slam, Heat Crash, Flail, Reversal,
  Gyro Ball, Electro Ball, Wring Out, Crush Grip and Punishment did no
  damage.
- Fixed: a battle stopped with an error when a Pokémon dragged in by
  Whirlwind or Roar was given its predecessor's turn, or when Spite took the
  last PP of the move about to be used.
- Attract and Cute Charm need opposite genders.
- Setting `field_abilities`: abilities act on the map too.

### Weather on maps
- Hail and sun are drawn, with `thunderstorm`, `blizzard`, `diamond-dust`,
  `ash` and `cloudy` as new kinds. Weather fades from map to map.
- The property `weather` can hold weights for a daily draw, and the script
  command `weather` changes it.
- Map property `step_damage`: every so many steps cost the party HP, for
  deserts and the like. Pokémon at home in a sandstorm are spared.
  `step_damage_item` names an item that ends it, such as goggles.

### Raising
- Setting `obedience`: traded Pokémon above the level your badges command
  may not obey. Setting `pokerus`: the virus that doubles effort values.
  Both are on in the `gen4` ruleset, and so is `field_abilities`.
- Ribbons (script command `ribbon`, `ribbons` in game.json) with a page in
  the summary, and the conditions `lead` and `pokerus`.
- Seals and Ball Capsules: script commands `give_seals` and `seals`, a
  screen to decorate them, and shops that sell them.

### Pokétch
- Script command `poketch` gives the watch and its apps: 24 of them, from
  the clock and the pedometer to the Marking Map and the Dowsing Machine.
  SELECT opens it unless a key item is registered.

### Basics
- Ice (`ice`) and spin tiles (`spin_up` …, `spin_stop`) keep the player
  going. The story checker and the playtest bot know how they slide.
- Setting `field_poison`: poison costs 1 HP every four steps, and fades at
  the last HP. Setting `whiteout_loss`: whiting out costs money by badges
  and level. Both are on in the `gen4` ruleset.
- Trainer card (feature `trainer_card`), with the badges on its back.

### Sideways stairs
- Tile flags `stairs_right` and `stairs_left`: stairs seen from the side
  carry the player, and people on a `move_route`, up and down.

### Safari Zone
- Script command `safari` starts a visit with its own balls and a step
  limit. On maps with the property `safari` wild Pokémon are met with
  balls, bait and mud. RETIRE in the pause menu ends it early.

### Walking companions
- The first Pokémon of the party can walk behind the player (feature
  `follower`), and says how it feels when spoken to. Walk sheets go in
  `followers/`.
- A `partner` walks along too, with their own `sprite` and `talk`.

### Raising
- Day Care (script command `daycare`): two Pokémon grow as you walk and
  may have an egg, with Gen 4's rules for species, moves, IVs and nature.
- Eggs in the party and the PC, and a hatching scene. `give_pokemon` takes
  `egg`.
- Script commands `relearn_move`, `teach_move` and `forget_move`.
- Fixed: long options ran out of the choice box.

### Trainers
- Trainers can use `items`, and with `trainer_ai: "smart"` (the default of
  the `gen4` ruleset, or `ai` per trainer) status and stat moves,
  switching and better replacements.
- Rematches: `rematch` parties that grow with progress, called up with the
  Vs. Seeker or by phone.
- Phone (feature `phone`, `phone.json`, script command `phone`): call
  people, get calls, swap numbers with beaten trainers.
- Partners: script command `partner`, and `partner` on a `battle` step.
  Wild Pokémon then come in pairs.
- Two trainers who fight together each send in only their own Pokémon.
- Fixed: X items used by the second battler of a double battle worked on
  the first.
- Fixed: abilities that trap looked at the first battler of a double battle
  for both.

### Wild Pokémon
- Encounter slots can depend on the time of day (`time`) and on flags.
- Daily swarms (`swarm` slots, `{swarm}` and `{swarm_place}` in text),
  honey trees (`honey_tree` objects), the Poké Radar with chains and
  shiny patches, and roaming Pokémon that flee and keep their wounds.
- Script command `wild` for a Pokémon that waits for the player.
- Fixed: `rock_smash` encounter tables were accepted but never used.
- Fixed: `pkmn-sprites` failed on encounter tables split by method.

### Getting around
- Region map (feature `region_map`, or the Town Map item), drawn from the
  seamless maps or from your own picture in `region_map.json`. Fly
  destinations are picked on it.
- Bicycle with two gears, its own music (`bike_music`), a map property
  (`bike`) and the tile flags `bike_only` and `mud_slope`.
- Rock Climb (`rock_climb` tiles) and Whirlpool (`whirlpool` tiles).
- Weather `fog`, lifted by `can_defog`, and `snow` for show. In battle
  fog lowers accuracy.
- The move Defog clears hazards, screens and fog.
- Select uses a key item registered in the bag.

### Map objects
- New objects: `item` balls, `hidden_item` with a working Dowsing
  Machine, `boulder` to push with Strength, and `berry_plot` with
  planting, watering, mulch and growth in real time.
- People and trainers can look around and walk about (`move`, `range`).
- Double battles against trainers on the map: `format: "double"`, or two
  trainers who fight together (`partner`).
- Triggers can fire when a boulder is pushed onto them.
- Kit helpers `item`, `boulder` and `berry_plot`.

### Growing up
- Every evolution works: friendship, time of day, held items, known
  moves, gender, party members, special places (map property
  `evolution_site`), Attack against Defense, Beauty and trades. Before,
  only plain levels and stones did.
- Fixed: Sandshrew, Vulpix, Slowpoke, Meowth, Voltorb, Cyndaquil and
  Darumaka evolved the way a later game's regional form does.
- Species data gains egg groups, hatch time and starting friendship.
- Friendship changes with levels, steps, items and fainting.
- Exp. Share, Lucky Egg, Macho Brace and the Power items work.
- Setting `ruleset: "gen4"`: flat EXP shared among those who fought,
  single-use TMs and 1/8192 shinies. Each can also be set alone.
- Evolving keeps the ability slot, uses up a needed held item, and
  teaches moves learned at that level. Nincada leaves Shedinja behind.
- Rare Candy works. TMs fill a free move slot before asking what to
  forget, on a new move-learning screen.
- Script commands `trade` and `trade_machine`.

### Storage and names
- PC storage has 18 boxes of 30 (setting `pc_boxes`) on a new screen:
  move and swap creatures, give and take items, release, rename boxes
  and change their wallpaper. Storing a creature restores it. Older
  saves open with their creatures in the first boxes.
- Name-entry keyboard and the `ask_name` script command: the player, a
  creature's nickname, or a stored name such as `{rival}`.

### Seamless edges
- Walking over a seamless edge now changes the music and battle
  background and adds the map to the Fly list, as a warp always did.
- People on a neighbouring map are drawn, block the way, can be talked to
  and (trainers) can spot you before you cross. Someone a script moved or
  hid stays that way when you cross.
- New map property `place`: a sign with its name slides in on arrival.
- New map property `elev_base`: lines two maps' heights up, so cliffs
  block across a seamless edge too.
- People standing in front of the player are drawn in front.

### Sheet art fits more of the kit
- `Look.elev_art`: a painter tried before the kit's cliffs, so terrace
  rims, inner corners and faces can come from a sheet.
- `Look.sized_buildings`: styles whose parts carry the footprint's size
  and door column (`r{row}c{col}w{w}h{h}d{door}`), so one sheet building
  can be fitted to every footprint.
- Sheet trees (`sheets.TreeArt`) may be wider than their 2x2 box and
  reach more than one row behind it; forests draw them over every cell
  they cover and fall back to one-tile trees where they would be cut.

### Cutscenes
- New `cutscene` script command: full-screen shots built from
  title-scene layers, with fades, letterbox bars, screen shake, lines
  spoken over the moving picture, START to skip, and `hold` to keep a
  shot behind the choices and battles that follow it.
- Title-scene layers gain `from` / `until` / `fade_out` / `move`, and
  one-shot flashes (`at`).
- The codixel port (`pkmn/kit/pixel.py`) gains `selout`, `rim_light`
  and `hue_ramp`.

### Animations
- Battles: a reworked intro (two flashes, shutters that slam shut or an
  iris that closes on the player, platforms that glide in), wild
  creatures that appear from a silhouette and hop with their cry (shiny
  ones sparkle), idle breathing, hit stop, knockback, super-effective
  tints, a screen shake and flash on critical hits, recall beams,
  level-up arrows and a popping level number, and a low-HP warning.
- Trainer art: a trainer battle shows the opponent's art on the foe's
  platform for "wants to battle!", slides it off before the first
  send-out and back on when they lose. Art is looked up from the
  trainer's `sprite` (`npc-john` -> `trainers/john.png`) or named with
  the `battle` command's `portrait`; trainers with none battle as before.
- Moves: status moves show what they do (stat arrows, clouds, a heal
  spiral, Protect's bubble, the sky fading to a new weather);
  multi-hit moves land each hit; misses burst past a dodging target;
  moves with no effect fizzle. Moves can use other effect sheets
  (`move_fx` in `game.json`, checked by `pkmn-lint`).
- Ability and held-item banners slide out by the info box; berries are
  eaten.
- Weather particles over battles (rain, hail, sandstorm, sun shafts),
  with gusts, and rain and sandstorm over the overworld.
- Overworld: dust when running and landing from a ledge, a nudge when
- Trainer art: a trainer battle shows the opponent's art on the foe's
  platform for "wants to battle!", slides it off before the first
  send-out and back on when they lose. Art is looked up from the
  trainer's `sprite` (`npc-john` -> `trainers/john.png`) or named with
  the `battle` command's `portrait`; trainers with none battle as before.
  you walk into a wall, a squash on landing, grass that rustles and
  hides your feet.
- The evolution scene follows one timeline: motes, a flicker that speeds
  up and morphs between shapes, a white flood, a ring burst and
  sparkles.
- The pause menu and choice boxes unfold when they open.

### Packed games
- **`pkmn-pack DIR`** lints a game and packs it into
  `<game_id>[-<version>].pkmn.zip` (no `src/`, saves or local files;
  the same folder always gives the same bytes).
- `pkmn-play --game x.pkmn.zip` and `pkmn-lint x.pkmn.zip` run packed
  games. A zip is extracted once into a cache named after its contents;
  saves stay outside it. Every example boots from its folder and from a
  packed zip in the tests.

### Hot reload
- `pkmn-play --dev` (or `settings.dev`): F5, a file watcher and the
  console's `reload [map|scripts|songs|all]` reload edited maps,
  tilesets, scripts, encounters and songs while you play, keeping your
  position, flags and party. See AUTHORING.md, "Hot reload".

### Theme tokens
- An optional `theme` block in `game.json` sets UI colours (panels, text
  boxes, text, the cursor, HP bars), frame corners and bevel, the warp
  fade length, the default text speed and the cursor nudge. Built-in
  values stay the defaults. See AUTHORING.md, "Theme".
- `pkmn-lint` checks theme tokens and warns when text and its
  background contrast is under 4.5:1.

### Slot-aware battle events
- Battle events about a battler carry its `slot` (also in `to_dict`), so
  double battles show hits, faints and status on the right Pokemon even
  when both foes are the same species.
- Fixed: in doubles, Roar, Whirlwind, Dragon Tail, Red Card and Eject
  Button replaced the Pokemon in slot 0 instead of the one hit, and a
  switch during a move from slot 1 (Baton Pass, Red Card) could be lost.

### Verification commands
- **`pkmn-check DIR`** floods the world with the engine's movement rules
  for each story stage in `gates.json` and checks every NPC, sign, warp
  and trigger can be reached (`--json` for CI).
- **`pkmn-playtest DIR`** plays `route.json` headless (talk, trainers,
  bosses, wild grass, flags, chapters), walking between beats or
  teleporting, and reports levels, battles and tries per boss.
- **`pkmn-preview DIR OUT`** renders maps; `--region` stitches the
  seamless world, `--elev` shows heights and stairs.
- **`pkmn-lint`** now follows story flags (read but never set: error;
  set but never read: warning), checks song names, statuses and `can_*`
  capability names, warns about warps with no way back, and with
  `--strict` lists unused sprite sheets and music. `pkmn-lint DIR` works
  without `--game`.
- Velmire ships `gates.json` and `route.json`; its check and playtest
  scripts are now wrappers. CI runs lint, check and a one-chapter
  playtest on every example that has them, and on a new scaffold.

### Authoring kit
- **`pkmn-new-game DIR --name NAME`** starts a game folder: a story
  bible, an art sheet and `src/` scripts that build a small playable game
  (a house and a town, a starter, an NPC script, wild grass, a song). It
  lints clean and boots straight away. See `docs/KIT.md`.
- **`pkmn.kit`** is the machinery that built Velmire, moved out of
  `tools/` and made general:
  - `region` (layouts → tilesets and TMX maps, doors, terraces, stairs
    and the `elevation` layer), with each game passing its own `Look`;
  - `looks` (the tile catalogue and default legends) and `canvas`
    (layout drawing);
  - the painters: `terrain`, `forest`, `props`, `chars`, `art` and
    `pixel`;
  - `story` (the script DSL) and `music` (MML → `songs.json`).
- Velmire's generator now runs on the kit, and its output is unchanged
  byte for byte. A test rebuilds it and compares.

### Save slots
- **Three save slots per game** in `saves/<game_id>/` (`--saves-dir` to
  move them). NEW GAME picks a slot (and asks before overwriting one);
  CONTINUE shows each slot's hero, party, place, time played and badges.
  `--save FILE` still plays from a single file.
- **Saves know their game.** Each file carries `game_id` (new optional
  `game.json` key, default: the folder name), the engine version and a
  `format`; another game's save, a damaged file or one from a newer
  engine is refused with a message on the title screen instead of being
  loaded.
- **Old saves carry over.** Files are upgraded when read, and the first
  run with slots copies the old `save.json` / `save-<folder>.json` into
  slot 1, leaving the original in place.
- Saving keeps the previous file as `.bak`; a failed write says so.
- **Play time** is counted (not on the title screen) and saved.

### Elevation and stairs
- **Maps can carry an `elevation` layer** (heights 0–19, stairs, ramps,
  ladders and `any` landings, painted from a tileset that
  `python -m pkmn.game.elevation <game>` writes). Cliffs block without
  `blocked` flags; stairs can only be walked along their direction.
  Maps without the layer behave exactly as before.
- **Stairs feel like stairs**: steps on them are slower
  (`settings.stairs_speed`, default 0.75), each tread bobs one art pixel
  with a soft `stairs` sound, and ladders are climbed facing away.
  Scripted NPC walks slow down on stairs too. Moving sprites snap to the
  art-pixel grid.
- People up or down a cliff can't be talked to, trainers can't see over
  cliffs, and stairs have no wild encounters.
- `pkmn-lint` checks every staircase climbs the way it says.
- **Velmire's terraced maps now have elevation layers**, generated from
  the heights it already used for its art (waterfalls are ramps). Its
  cliffs were already solid, so the one change in play is that its
  staircases can't be stepped onto or off sideways; every story gate
  still holds.
- Fix: grass under a bridge no longer rolls encounters while you're on
  the bridge's layer.

### Engine foundations (from docs/ENGINE_PLAN.md, phase 1)
- **One home for the movement rules** (`pkmn/game/nav.py`). The overworld
  and `tools/velmire_check.py` now ask `Nav` whether a step is legal, so
  the story-gate check can't disagree with the game. The gate check now
  also respects one-way `block_<dir>` edges and NPCs on ledge landings,
  as the game always did. A parity test checks every tile of every example
  map against the old rules.
- **Music set by a script survives menus and battles.** A looping
  `music` step becomes the field's track; before, closing the next dialog
  or menu switched back to the map's song.
- **Scenes get `on_focus()`**, called once a frame's pushes and pops have
  settled, for music and other presentation; `on_resume()` stays for logic.
- **Shared identifiers** (`pkmn/core/ids.py`): status conditions and
  field-move capabilities are named once. A test fails if a status the
  battle engine can set has no tag, colour or animation.

### Fixes
- **numpy is now a declared dependency.** The audio synthesizer imports it, so a fresh `pip install` crashed on launch without it.
- **NPCs and trainers can have their own sprite sheets.** New optional `sprite` object property (e.g. `"npc-nurse"` → `npc-nurse.png`); objects without it keep using `npc.png`. `pkmn-lint` reports missing sheets. Previously every NPC drew from `npc.png`, despite the docs.
- `examples/triad` uses five new role sheets (nurse, clerk, elder, hiker, ace), generated by `tools/make_npc_sheets.py`.

### Double battles play out like single battles
- **Each turn is animated step by step** instead of being resolved at
  once with only its last few lines of text: trainers throw out both
  battlers, attackers lunge and their move effects fly at the battler
  they hit (every one, for spread moves), HP bars drain in turn, and
  status, stat, faint and level-up animations play on the right battler.
- **Commands per battler**: FIGHT / BAG / PKMN / RUN for each of your
  POKEMON (the one choosing bobs and its box is outlined; B goes back to
  the first), and single-target moves ask which foe to aim at, with the
  target blinking.
- **A fainted battler is replaced through the party screen**, as in
  singles, rather than automatically.
- Each doubles info box shows status, level and an HP bar, with HP
  numbers on your side. All your battlers still standing share the EXP
  for a knocked-out foe.
- **Trainers aim their attacks in doubles** instead of always hitting
  your first battler. Each foe scores its moves against both of yours
  from its own stats (before, both used the first foe's), and doesn't
  pile onto a battler its partner is already knocking out. Wild doubles
  aim at random.

### Bag, party and summary screens
- **New bag screen**, styled like the party screen: pocket bar (Items,
  Medicine, Balls, Berries, Battle, TMs, Key) with < > arrows, a detail
  card with a large item icon and description, an icon list and the same
  footer. Every item gets a procedural pixel-art icon (balls, sprays,
  revives, berries, X items, TM discs in the move's type colour, stones,
  rods, keys...). TMs read "TM26 Earthquake".
- **Items are used through the full party screen**: HP bars slide as a
  potion heals, TMs show ABLE / NOT ABLE, held items can be given from
  the bag, and nothing is spent when it would have no effect.
- **In battle, BAG and PKMN open the full-screen bag and party** instead
  of a cramped list that cut off entries. Medicine can target any party
  member; the battler is marked with a Poke Ball; balls are refused in
  trainer battles; a forced switch after a faint can't be cancelled.
- **Summary STATS page**: label, value and bar get their own columns so
  HP and long values no longer overlap the bars; HP uses the HP colours
  and the nature's raised/lowered stats are marked + / -.
- Fix: a TM whose move name isn't in the move data no longer crashes.

### Velmire: The Long Quiet (new example game)
- **`examples/velmire`** — a standalone ~3-hour adventure for a team in the
  Lv 40s–50s. No badges: a marsh region has stopped dreaming, and the player
  (one of three investigators, each with their own team and sprite) follows
  the silence from a marsh landing through a mushroom wood, a salt town and
  mine, a lighthouse point and a drowned chapel to the bell under the sound.
  Two double battles, rival spars, an epilogue and post-game rematches.
  Generated by `tools/make_velmire_region.py` (maps, tileset, sprites) and
  `tools/velmire_story.py` (scripts, encounters, manifest); story in
  `examples/velmire/STORY.md`.

### Velmire: terraced world, soundtrack and title
- **Every town and route redesigned on terraces.** Maps now have per-tile
  heights: cliff faces, rims and stone or wooden **stairs** between levels,
  one-way drops, and towns stepping up the hillside (Ferrow's Landing climbs
  from the quay; Saltreach sits in a basin under the Bureau terrace; the
  Flats step down in salt shelves). The world rises as you head north.
- **New tiles painted with codixel** (`tools/codixel.py`, a Python port of
  mankidev/codixel): dithered grass, moss, peat, salt and sand, lit rock
  faces and masonry, stairs, crags, conifers, glowing spores, yellow
  flowers and three-frame animated sea, bog and flood water.
- **An original 34-track soundtrack** (`tools/velmire_score.py`): a theme
  for every town, route, dungeon and interior, wild / trainer / Choir /
  Bureau / rival battles, minor, medium and major boss themes, the
  Dreaming Bell's final battle, three victory fanfares, a heal jingle and
  the dawn ending. Every loop runs 30 s or more.
- **Animated title screen**: rain over the terraced cliffs, a drowned bell
  tower, lantern boats and the lighthouse sweeping its beam through the
  clouds.
- `tools/velmire_check.py` flood-fills the overworld per story stage to
  prove the gates hold; `tools/map_preview.py` renders maps to PNG.

### Velmire: organic maps, big trees and chibi characters
- **Outdoor maps redrawn as landscapes, not rectangles.** Woods bulge and
  thin, terraces step back along crooked two-row cliffs, paths bend, and
  water has ragged shores: Ferrow's Landing climbs from its pier on
  jogging terraces; Peatwater Causeway is a bog of peat islands tied by
  wandering boardwalks; Glowcap Wood is solid forest carved into glades
  with a climbing trail; Lamplight's lighthouse stands on a rocky crown
  over a sea-cliff stair down to Bram's jetty; the Flats' kerbs are broken
  ledge lines. Layouts live in `tools/velmire_layouts.py`, drawn with a
  small canvas API (noisy blobs, crooked terrace edges, paths) instead of
  hand-counted ASCII. Every story gate still holds (`velmire_check.py`).
- **Big trees** (`tools/velmire_forest.py`): forests plant 2x2-tile
  pines, oaks, dark pines and glowing pines on a staggered lattice whose
  crowns overlap the row behind; leftover cells get a matching one-tile
  tree, and a seamless canopy tile fills the view past a wooded map's
  edge.
- **Natural cliff faces**: rounded rock slabs in warm granite instead of
  brick-like courses.
- **New character sprites** (`tools/velmire_chars.py`): every hero, NPC
  and sleeper redrawn from hand-made pixel templates in a chibi style:
  big heads, hair highlights, three-tone shading, 1x2 eyes, real walk
  cycles, plus hats, caps, hoods, coats, robes, lanterns, braids and
  long hair. The generic role sheets (nurse, hiker, ranger...) match.

### Engine additions (made for Velmire, usable by any game)
- **Songbooks**: `<game>/audio/songs.json` holds a game's own synthesized
  songs (richer synth: envelopes, vibrato, echo, chords, bell / pluck /
  organ / glass voices, ten drum hits; seamless loops; rendered off the
  main thread).
- **Battle music per trainer**: trainer objects and `battle` steps take
  `music` and `victory`; `victory_wild` / `victory_trainer` are used when a
  game has them. New `music` script command.
- **Animated title scenes** (`title.scene` in game.json): layered images,
  frame strips, scrolling, additive light, rain, lightning, logo fade and bob.
- `set_player {name, sprite}` script command and `{player}` in dialog text; both saved.
- `visible_if` / `visible_unless` flags on NPCs and trainers.
- `give_pokemon` accepts nature, ability, IVs/EVs, gender, shiny and nickname.
- `battle {format: "double"}` from scripts; trainer objects accept a JSON party list.
- `cave_encounters` map property; `counter` tile flag (talk across shop and clinic counters).
- `screen {kind: flash|fade|tint, color, frames, alpha}` is now drawn (it was a no-op).
- Whiteout respects the current map's `heal_point`.
- Fix: an arrival event started by a script's `warp` was dropped when the warping script finished.

### Presentation
- **Built-in pixel font.** All UI text now uses an original proportional pixel font drawn on the art's 4px grid (`pkmn/game/pixelfont.py`) instead of the system sans-serif. Games can supply their own with `settings.font`.
- **Letter-by-letter text** in dialog boxes and battle messages, with a blinking ▼ when a page is complete. New `settings.text_speed` (`slow` / `mid` / `fast` / `instant`); hold A/B to speed up, first press completes the page.
- **Map fades.** Stepping on a warp fades to black, loads the destination, then fades back in; script and item warps fade in.
- **Battle intro.** The overworld flashes, then a wipe closes and opens on the battlefield — shutters for wild battles, an iris for trainers.
- **Trainer alert.** A "!" speech bubble pops above a trainer who spots you, with an alert sound.
- New synthesized SFX: `warp`, `alert`, `battle_start`.

### UI skin
- **Pixel-art frames everywhere.** Text boxes, menus, panels, battle buttons, move slots, type and status tags are drawn as stepped-corner pixel frames on the art grid (`pkmn/game/ui.py`), replacing smooth rounded rectangles. HP, EXP and stat gauges are square pixel bars.
- **Pixel ▶ cursor** with a gentle nudge in the pause menu, choice boxes, shop, PC, title, battle menu and move list (replacing the text `>`).
- **Custom window art:** a game may supply `ui/box.png` and `ui/panel.png` 9-slice images.
- **Full-screen party screen:** a 2×3 grid of cards in reading order (lead top-left) with a creature icon, HP gauge, status / FNT tag and held-item marker; the selected creature hops. LEFT/RIGHT move one slot, UP/DOWN one row. Empty slots are shown.
- Long names and item names are trimmed with "…" instead of overlapping other text.
- Fix: the move menu's PP line overflowed its panel.
- Fix: a map's fade-in stalled while an entry or autorun dialog covered it, leaving the dialog over a black screen.

### Triad tileset and maps
- **Soft terrain edges.** Paths and water now blend into the surrounding grass or sand with wavy edges, rounded corners and inside-corner notches (autotiled by `tools/make_triad_region.py`), instead of hard square tiles. Water has a light foam line at the shore; paths have a darker kerb.
- **Animated water.** Lake and shoreline tiles cycle through three ripple frames using Tiled tile animations.
- **Real buildings.** Each city's Pokémon centre (red roof) and shop (blue roof) is a 4×3 building with a ridged roof, eaves, windows and a door, replacing the one-row roof-and-wall strip. The nurse and clerk stand in front of the door.
- Desert maps use a darker packed-earth path and dry scrub grass so both stand out from the sand; signs sit on sand or pier planks to match the map.
- Mistral's reeds now grow in the lake rather than on dry land.
- Five more NPC sheets (ranger, fisher, bug catcher, lass, backpacker), so every person in triad has a role-specific look.
- The generator now writes the region's sprite tags, `engine_version` and the shoreline's `battle_bg`, so rerunning it no longer drops hand edits.

### Battle presentation
- **Painted battle backdrops.** Each biome (`field`, `forest`, `cave`, `water`, `sand`, `snow`, `mountain`, `indoor`) now has a pixel-art scene with a stepped sky, clouds, a horizon layer and banded ground, instead of two flat colour bands. Weather still recolours the sky. Games can supply `battle/<biome>.png`.
- **Battler platforms.** Both creatures stand on oval platforms (foam rings on water).
- **Battlers at full pixel size.** Sprites are cropped to their visible pixels and shown at the canvas's 4× pixel scale, matching the DS. Before, they filled about a sixth of their frame and looked tiny, and the player's creature sat half-hidden behind the panel.
- **Move effects.** After the lunge, a short animation in the move type's colour plays: slashes and an impact burst for physical moves, a projectile with a trail for special moves, and rising sparkles for status moves. `MOVE_USED` events now carry `move_id`, `type`, `category` and `self`.
- The summary screen, Pokédex and evolution scene use the same cropped, pixel-scaled sprites, so creatures there are larger and crisp.

### Battle animations
- **Animation spec.** New `docs/ANIMATIONS.md` describes, beat by beat, how every battle, overworld and interface animation should look, and marks which ones exist, need rework or are still to do.
- **Generated effect sheets.** `tools/make_battle_fx.js` (built on a vendored copy of [codixel](https://github.com/mankidev/codixel), MIT) renders 77 pixel-art animations into `pkmn/game/fx/`. Each of the 18 types gets its own impact burst, projectile and charge-up. Water, ice, dragon and electric special moves fire beams, and there are sheets for status conditions, stat changes, heals, the send-out burst and the faint dust puff.
- **Special moves** now charge on the user, fly a type-shaped projectile along an arc (or fire a beam), and burst on the target. **Physical moves** burst on the target at the moment the attacker makes contact.
- **Three-beat lunge:** a wind-up, a fast strike, a short hold at contact, then an eased return. Special and status moves use a smaller push.
- **Hit reactions:** the target is knocked back and shakes when the effect lands. A critical hit shakes the battlefield (the HUD stays still). A missed projectile flies on past its target with no burst.
- **Status, stat and heal animations:** burn flames, poison bubbles, paralysis sparks, sleep Z's, ice glints, confusion stars, rising and falling stat arrows, and a healing spiral play on the battler when the event happens.
- **Send-out and faint:** a white burst plays where the ball opens, and a dust puff where a fainting creature sinks.
- If the sheets are missing, battles fall back to the procedural effects.

### Code structure
- **`menus.py` split into a `pkmn/game/menus/` package** with one module per screen group (`pause`, `party`, `summary`, `dex`, `bag`, `shop`, `choice`). The package re-exports every scene, so existing imports keep working.
- **`battle_scene.py` split into mixins:** `battle_timeline.py` (event → step timeline), `battle_draw.py` (rendering), `battle_doubles.py` (double battles) and `battle_timing.py` (constants). `BattleScene` and every constant still import from `battle_scene`.
- **Double battles get the new look:** platforms, cropped full-size battlers, readable info boxes stacked clear of the creatures, and "What will X do?" / "Which target?" prompts.
- Fix: unselected entries in the in-battle bag, party and doubles lists were drawn in dark text on the dark panel and were nearly invisible; they are now light with a ▶ cursor on the selection.
- Removed a few unused local variables found while splitting.

### Packaging and docs
- `pkmn-lint` no longer rejects the documented `audio_volume`, `music_volume`, `sfx_volume` and `midi` settings.
- New `pkmn-audio` command (list, export MIDI, render WAV) — previously documented only as `python -m pkmn.cli.audio`.
- Package version corrected to 1.0.1 (`pyproject.toml` still said 0.9.0 after the 1.0 release).
- README lists the `--controls` and `--no-sprite-fetch` launch flags.
- Removed references to `tools/rmxp2kanto.py`, which is not in the repository; the importer remains planned.

### Opt-in types
- `game.json` `"types"`: type packs layered over the Gen 5 data. The
  built-in `fairy` pack adds Gen 6 Fairy (chart, retypes, Fairy moves
  and learnsets); a game can ship its own pack to add a custom type.
  Games without `"types"` keep the Gen 5 chart unchanged.
- `game.json` `"species"`: per-game species patches, e.g. a level or
  item evolution in place of a trade.
- Long `choice` lists scroll instead of running off the screen.

## [1.0.0] — 2026-06-28

### Engine
- **Wonder Room** implemented: swaps Defense and Sp. Defense for all Pokémon for 5 turns; toggles off early on second use. Eliminates the last `EFFECT_SKIPPED` entry (skip rate now 0.00%).
- **Multi-Z overworld**: tile layers carry an integer `z` property; `_merged` only reads flags from the player's elevation. `z_up` / `z_down` tile flags let maps model bridges, stairs, and underpasses.

### Battle items (held items — all batches now complete)
- **Batch A**: Muscle Band (×1.1 physical), Wise Glasses (×1.1 special), Shell Bell (heal 1/8 damage dealt), Big Root (×1.3 draining), Binding Band (×2 trap damage).
- **Batch B–H**: Full held-item suite — weather rocks, speed/accuracy modifiers, all pinch and status berries, all resist berries, EV-drop berries (Pomeg/Kelpsy/Qualot/Hondew/Grepa/Tamato), type-boosting incenses, lax incense.
- **Bug fix**: Cheri Berry (paralysis cure) was missing from `STATUS_BERRIES` — now correctly heals paralysis.
- **Bug fix**: Five type-boosting incenses (sea, wave, odd, rock, rose) were missing from `TYPE_BOOST_ITEMS` — now grant the correct ×1.2 type boost.
- **EV-drop berries**: Pomeg/Kelpsy/Qualot/Hondew/Grepa/Tamato now usable from the bag; each reduces the corresponding stat's EVs by 10.

### Overworld / UI
- All muted-gray text on dark panels replaced with bright-white / near-white values — text legible on all screens.
- Battle dialog message box (`_draw_msg`) now renders white text on the dark panel background.

### Packaging
- `pyproject.toml` added: `pip install -e ".[dev]"` now works; all seven CLI entry points registered (`pkmn-play`, `pkmn-demo`, `pkmn-lint`, `pkmn-audit`, `pkmn-coverage`, `pkmn-sprites`, `pkmn-fetch-data`).
- `pkmn-play` launched without `--game` defaults to the bundled `examples/triad` region.
- All CLI tools (`pkmn-lint`, `pkmn-audit`, `pkmn-coverage`, `pkmn-sprites`) discover `game/data` relative to the installed package — no longer require running from the repo root.
- Added `__init__.py` to every `pkmn` sub-package for reliable wheel packaging.
- Added `Pillow` to dev test dependencies (required by `tests/test_layers.py`).

### Examples
- `examples/kanto` added to the bundled set (lints 0/0, uses procedurally generated placeholder art).
- `examples/kanto_frlg` excluded from the repo: its tileset is derived from FireRed assets and cannot be redistributed. Added to `.gitignore`.

### Tests
- All 343 tests pass; 1 skipped (full-dataset test only runs when `game/data` is present).
- `tests/__init__.py` added so relative imports work under `pytest` in package mode.

## [0.9] — 2026-01-01 (approximate)

Initial pre-release. See [RELEASE.md](RELEASE.md) for the full feature list.
