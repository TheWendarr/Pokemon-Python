# Animation specification

This is the target for every animation in the engine: what it should look
like, the key poses or phases, and how the phases hand off to each other.
It is written as keyframes, not individual frames.

**Conventions**

- Times are in frames at 60 fps (`f`). 6 f ≈ 0.1 s.
- Distances are in art pixels (`px`). One art pixel is 4 screen pixels
  (`SCALE`), so all motion snaps to the art grid: nothing ever moves by a
  fraction of an art pixel on screen.
- "Ease out" means fast start, slow finish. "Ease in" means the opposite.
  "Snap" means it happens on one frame with no tween.
- *Holds* (a few frames where nothing moves) are deliberate. They give the
  eye time to read a pose before the next movement.
- **Status** marks each entry:
  - **Exists** — implemented and matches this spec.
  - **Rework** — implemented, but should be changed to match this spec.
  - **New** — not implemented yet.
- **Source** says how each animation is made:
  - **code** — drawn procedurally each frame.
  - **sheet** — a pre-rendered sprite sheet played back. Sheets are built
    by `tools/make_battle_fx` from codixel effect generators.

Contents:
1. [Battle: flow](#1-battle-flow)
2. [Battle: moves](#2-battle-moves)
3. [Battle: status, stats and weather](#3-battle-status-stats-and-weather)
4. [Overworld](#4-overworld)
5. [Interface](#5-interface)
6. [Shared building blocks](#6-shared-building-blocks)

---

## 1. Battle: flow

### 1.1 Battle intro (Exists, code)

Total ≈ 70 f before the first message, then the sides enter.

| Phase | Frames | What happens |
|---|---|---|
| Flash | 0–14 | The overworld freezes. It flashes white twice (4 f on, 3 f off, 4 f on, 3 f off). The battle sting starts on frame 0. |
| Close | 14–38 | **Wild:** eight horizontal shutters slide in from alternate sides. Each is a solid black band with a 1 px lighter leading edge so the motion reads. They ease in, so they start slow and slam shut. **Trainer:** a black iris closes on the player's position (not the screen centre), with a thin ring of the trainer-class colour on its edge. |
| Black hold | 38–42 | Full black. The battle scene is built behind it. |
| Open | 42–60 | The wipe reverses with ease-out. Underneath, the backdrop is already drawn, but the platforms are off screen: the foe's platform starts 60 px to the left and the player's 60 px to the right. |
| Platforms slide | 42–70 | Both platforms glide to their resting spots with ease-out, crossing as they pass, so the field "assembles" as the wipe opens. |

Then: **Trainer entry (1.2)** or **Wild appearance (1.3)**.

### 1.2 Trainer entry and send-out (New for the trainer figure, Exists for the throw and burst)

1. **Trainer slides in** (0–20 f): the opposing trainer's front sprite
   (from its NPC sheet, drawn at 2× the overworld size) slides from off
   the right edge onto the foe platform, easing out. Hold 30 f while
   "X wants to battle!" types out.
2. **Trainer exits** (20 f): slides off to the right with ease-in. As it
   leaves, its arm pose switches to the throwing frame.
3. **Ball arc** (Exists, 14 f): the ball leaves the trainer's exit point
   in a parabola peaking 24 px above the straight line. It spins one full
   turn every 4 f.
4. **Burst** (Exists, sheet `burst_white`, 10 f): at the platform centre the
   ball splits into halves that fly apart 6 px. A white starburst of 8
   rays grows from 4 to 20 px, then the rays thin and fade.
5. **Materialise** (Rework, 14 f): the creature appears as a pure-white
   silhouette at 40 % scale, anchored at its feet. It scales to 100 % with
   ease-out and slightly overshoots to 105 % on frame 10, settling on
   frame 14. The white fades to full colour over frames 6–14. Its cry
   plays on the first frame of the scale-up. Once it is out it does one
   **hop** (6.3).
6. **Info box slides in** (New, 12 f): the foe's HP box slides in from
   the left edge with ease-out. The player's slides in from the right.

The player's side mirrors this: the player's back sprite slides in from
the left, throws, and leaves to the left.

### 1.3 Wild appearance (Exists, code)

The wild creature is on its platform from the start, but darkened to a
flat silhouette (multiplied to 30 % brightness).

| Frames | What happens |
|---|---|
| 0–20 | It slides with its platform (part of 1.1). |
| 20–32 | The colour fades back in from the top down, as a horizontal reveal line sweeping from the head to the feet. |
| 32 | The cry plays and the creature does one **hop** (6.3). |
| 32+ | "A wild X appeared!" types out. |

Shiny variant: after the hop, 6 sparkle stars (6.4) pop around it in a
ring, staggered 3 f apart.

### 1.4 Idle breathing (Exists, code)

Whenever nothing else is happening, message text included, everyone on
the field moves a little (`pkmn/game/idle.py`). The sprites are still
pictures, so the movement is made from their rows: a pixel row is repeated
at the waist and at the neck, never rescaled, and the feet stay planted.

| Frames | What happens |
|---|---|
| 0–22 | As drawn. |
| 22 | The chest rises 1 px. |
| 29 | The head follows, 1 px more. |
| 54 | The chest sinks. |
| 61–84 | The head sinks after it, then the next breath. |

Foe and player are half a breath (42 f) apart so they never move together,
and a sleeping battler breathes at half speed. The breathing stops during
any other animation. The opposing trainer breathes the same way while
their art is on show.

Creatures drawn in the air (`idle.FLOATERS`) drift instead: 0–4 px up and
down in a 128 f sine, over a small shadow that shrinks as they rise. This
one carries on during attacks and messages.

### 1.5 Attack lunge (Exists, code)

The lunge has three beats, not a single sine bump:

| Phase | Frames | Motion |
|---|---|---|
| Wind-up | 0–5 | Lean **away** from the target by 3 px, easing out, and squash 1 px. |
| Strike | 5–9 | Dash **toward** the target by 12 px, easing in. The fastest movement in the battle. |
| Contact hold | 9–11 | Hold at full extension. This is where the move effect's impact frame lands (2.1). |
| Return | 11–20 | Ease back to rest. |

Special and status moves use a smaller version (35 % of the travel)
because the effect, not the body, carries the move.

The player's battler moves toward the upper right and the foe's toward
the lower left, along the line between the platforms.

### 1.6 Taking a hit (Exists, code)

Triggered on the same frame as the HP step starts, after the effect's
impact frame.

| Frames | What happens |
|---|---|
| 0–2 | **Hit stop:** both battlers freeze for 2 f. The game feels the blow. |
| 2–16 | **Knockback shake:** the target is offset ±3 px horizontally, alternating every 2 f, decaying to ±1 px. |
| 2–16 | **Blink:** the target is hidden on frames 3–5, 8–10 and 13–15. |
| 2–6 | **Tint:** on super-effective hits, the target flashes pure white for 2 f before the blinking. |
| 0+ | The HP bar starts draining (1.7). |

Critical hits add a **screen shake** (the whole battle layer, not the UI,
offset ±2 px vertically for 10 f) and a one-frame white flash over the
battle area at 50 % opacity.

### 1.7 HP drain (Exists, code)

The bar eases toward the new value at 20 % of the remaining distance per
frame (exponential ease-out), snapping when within 0.6 HP. The number
counts down in step with the bar. The bar colour changes at 50 % and 20 %
with no tween, the moment the fill crosses the threshold. When it first
drops into red, the low-HP warning loop starts (5.6).

### 1.8 Faint (Exists for the sink, fade and dust puff; Rework the platform clipping)

| Frames | What happens |
|---|---|
| 0 | The faint cry plays, pitched down. |
| 0–8 | The creature drops 2 px and squashes slightly, like the legs giving out. |
| 8–30 | It sinks straight down into its platform with ease-in. The platform's top edge clips the sprite, so it disappears **into** the ground instead of sliding over it. It fades from 100 % to 0 % opacity over the last 10 f. |
| 30–36 | A small dust puff (sheet `dust_puff`, 6 frames) plays at the feet. |
| 36 | The info box slides out (reverse of 1.2.6). |

### 1.9 Recall / switch out (Exists, code)

The beam is drawn in code (a red line with a light core), not a
`recall_beam` sheet.

| Frames | What happens |
|---|---|
| 0–10 | A red beam (sheet `recall_beam`) shoots from the off-screen trainer to the creature. |
| 6–18 | The creature turns into a red silhouette and shrinks toward its feet, keeping the aspect ratio. |
| 18–24 | The beam retracts. The platform is empty. |

Then the new creature arrives with the send-out (1.2, steps 3–6).

### 1.10 Catch sequence (Exists, with one Rework)

1. **Throw** (14 f): the ball arcs from bottom-left to the foe, peaking
   34 px above the line, spinning.
2. **Open and absorb** (10 f): the ball halves split apart. The foe turns
   red-white, shrinks to 5 % into the ball centre, and fades. A spiral of
   4 light streaks is pulled in with it (Rework: currently only a flash).
3. **Drop** (8 f): the closed ball falls to the platform with ease-in and
   bounces once, 3 px high for 4 f.
4. **Wobble** (26 f each, 0–3 times): tilt 16° to one side, back, 16° to
   the other side, back, as one sine cycle, then hold. The ball's button
   blinks red at the peak of each tilt.
5. **Click** (18 f): three white sparkle stars (6.4) pop above the ball.
   The ball darkens slightly to show it is locked.
6. **Break-out** (18 f): the halves fly open with a white burst, and the
   foe pops back out at full size with a hop (6.3).

### 1.11 EXP gain (Exists, code)

The blue EXP bar fills at a constant rate (60 f for a full bar, scaled
by the distance to fill). When it reaches the end, the level-up (1.12)
plays and the bar is empty. The "grew to" text and the moves of that level
come next, and only then does the bar go on with the remainder. In a double
battle each of the player's two boxes has its own bar, under the HP bar; a
partner's Pokémon earns nothing and has none.

### 1.12 Level up (Exists, code + sheet)

| Frames | What happens |
|---|---|
| 0 | The level-up jingle plays. |
| 0–24 | Three blue rings expand from the battler's centre and fade (Exists). |
| 0–30 | 8 small up-arrows (sheet `stat_up`) rise past the battler from the feet to above the head, staggered 3 f apart. |
| 6 | The level number in the info box pops: it scales to 150 % and back over 8 f. |
| 30 | The stat-change panel opens (Exists as a list). |

### 1.13 Evolution (Exists, code)

The light motes are drawn in code, not an `evo_motes` sheet. A skips
the motes; B cancels during the flicker, and the music fades out over 30 f.

The cutscene is as long as the `evolution` song: the new shape comes out of the
white on the song's last chord, and A goes on when that chord has ended. Where
the chord starts and ends is the game's `evolution_cues` setting, or the last
82 f of the song. The table shows the shortest evolution. What a longer song adds
goes in at frame 60: the motes come in wave after wave and the flicker starts
slower, with up to 30 f between two changes. The last 180 f of the flicker
are always the same. With a player there, the clock follows the music, not the
frames drawn, so a slow computer ends on the chord too.

| Phase | Frames | What happens |
|---|---|---|
| Intro | 0–160 | "What? X is evolving!" The sprite stands still on a dark backdrop. |
| Glow build | 0–60 | Light motes (sheet `evo_motes`) drift inward from the screen edges toward the sprite. |
| Flicker | 60–240 | The sprite alternates between its normal colours and a white silhouette. The interval shrinks from 12 f to 2 f, so the flicker speeds up. In its last third, the white silhouette also alternates between the **old** and **new** shapes, so the morph is visible. B cancels here. |
| Whiteout | 240–270 | The whole screen floods white with ease-in. |
| Emerge | 270–310 | The new sprite fades in from a white silhouette with ease-out. A ring burst (6.5) expands from its centre on frame 270. |
| Celebrate | 310+ | Sparkle stars (6.4) pop around it, in waves 30 f apart until the song is over. The new cry plays. "Congratulations!" types out. |

### 1.14 Trading places: Ally Switch (Exists, code)

The two partners slide to each other's spot in 26 f, slow off the mark, fast
past each other and slow to a stop. Their info boxes, with what the bars show,
change places when they arrive, and then the text comes.

---

## 2. Battle: moves

Every damaging move plays: **lunge (1.5) → effect → hit (1.6) → HP
drain (1.7)**. The effect's *impact frame* is when the hit reaction
starts, and should land on the contact-hold frames of a physical lunge.
Status moves play the lunge, then an effect on the user or target, with
no hit.

Effects are chosen by **move type × category**, with optional per-move
overrides (2.5). Each effect is a sprite-sheet animation (Source: sheet)
plus a small amount of code motion (where it is placed, how it travels).

### 2.1 Physical effects (Exists, sheets `impact_<type>`)

A physical effect plays **on the target** and has three parts:

1. **Contact** (frames 0–4): a type-coloured impact shape appears at the
   point of contact (the target's centre, nudged 6 px toward the
   attacker). It is drawn at full size immediately, with no tween.
2. **Burst** (frames 4–14): the shape breaks into the type's particles,
   which fly outward and slow down (ease-out). A white core flash shows
   for frames 4–6.
3. **Linger** (frames 14–24): the particles fade and fall or rise,
   depending on the type (embers rise, rocks fall, water drips).

Impact frame = 4.

| Type | Contact shape | Particles and linger |
|---|---|---|
| Normal | A white four-point star with a yellow rim | Short white streaks fly out radially, then vanish |
| Fighting | A fist-sized orange starburst, with three short speed lines behind it pointing back toward the attacker | Orange chips spray forward, away from the attacker |
| Flying | Two crossed white feather-slashes | Small feathers flutter down, swaying ±2 px |
| Poison | A violet splat | Purple droplets arc out and fall. Two bubbles rise and pop |
| Ground | A brown dust cloud rises from the target's feet | Clods of earth arc up and fall back. Dust settles |
| Rock | Grey shards cluster at the contact point | The shards fly out and drop with gravity, bouncing once off the platform |
| Bug | Three thin green slash marks | Small green flecks drift |
| Ghost | A dark violet hand-shape smudge that fades in instead of snapping | Wisps curl upward and fade |
| Steel | A sharp silver X-slash with a 1 px white glint travelling along it | Metal sparks fly out and fall fast |
| Fire | A flame burst wraps the target (sheet `fire_burst`) | Embers rise and flicker out |
| Water | A splash crown erupts | Droplets arc and fall. A ripple ring appears at the feet |
| Grass | Vine whips lash across the target twice, in an X | Leaves spin out and drift down |
| Electric | A jagged yellow zap hits the target from above | Sparks crackle around the outline for 10 f |
| Psychic | A pink pulse ring tightens onto the target | The target wobbles horizontally ±2 px with a sine shape |
| Ice | Blue ice crystals form at the contact point | Shards shatter outward and glitter |
| Dragon | A purple-and-teal claw rake of three diagonal slashes | Scales of light drift |
| Dark | A black bite shape: an upper and lower jaw that snap together | Dark shards scatter |
| Fairy | A pink heart-star burst | Sparkle stars (6.4) |

### 2.2 Special effects (Exists, sheets `charge_<type>`, `proj_<type>`, `beam_<type>_<up|down>`)

A special effect **travels** from the attacker to the target, then hits.

| Phase | Frames | What happens |
|---|---|---|
| Charge | 0–8 | Particles of the type converge on the attacker's front (the side facing the foe) and a glow grows there from 2 to 8 px. |
| Travel | 8–26 | The projectile moves along the path. Its trail and shape depend on the type (below). The path arcs 16 px for slow projectiles and is straight for beams. |
| Impact | 26 | The projectile hits. This is the impact frame. |
| Burst | 26–40 | The physical burst for that type (2.1, parts 2–3) plays at the target, at 75 % size. |

| Type | Projectile and trail |
|---|---|
| Normal | A white orb with a fading dotted trail |
| Fighting | A palm-shaped orange wave travelling straight, flattening as it flies |
| Flying | A crescent of wind (two pale arcs) that spins as it travels |
| Poison | A wobbling purple sludge ball that drips droplets along the path |
| Ground | A ripple travels **along the ground** to the target, raising dust, and erupts under it |
| Rock | Three boulders lobbed on high arcs, landing staggered 4 f apart |
| Bug | A buzzing swarm of 6 green specks along a wavy path |
| Ghost | A dark orb that fades in and out (blinking 50 %) along an S-curve |
| Steel | A spinning silver star that leaves a bright 1 px streak |
| Fire | A fireball (sheet `fireball`) with a flame tail and rising embers |
| Water | A water jet: a continuous beam of bubbles and foam (sheet `water_jet`) |
| Grass | A spiral of leaves along the path |
| Electric | A lightning bolt that redraws a new jagged path every 2 f (sheet `bolt`) |
| Psychic | Concentric pink rings that expand along the path, like a sound wave |
| Ice | A cold beam with frost crystals that form behind it and shatter |
| Dragon | A purple-teal flame breath (sheet `dragon_breath`) |
| Dark | A black pulse ring with a purple rim |
| Fairy | A pink orb trailing sparkle stars |

Beams (water jet, cold beam, dragon breath, bolt) don't fly as a single
projectile. They **extend** from the attacker to the target over the
travel frames, hold for 6 f at full length, then **retract** from the
attacker's end.

### 2.3 Status effects (Exists, sheets + code)

Status moves play on the user (when they target the user) or on the
target.

| Kind | Frames | What happens |
|---|---|---|
| Stat boost (self) | 0–30 | The user glows with a soft type-coloured outline pulse (two pulses). `stat_up` arrows rise past it. |
| Stat drop (target) | 0–30 | `stat_down` arrows fall past the target. It darkens slightly and droops 1 px. |
| Inflict status | 0–24 | A type-coloured cloud or spores (sheet `spores` or `smoke`) settles over the target, then the status animation (3.1) plays once. |
| Heal | 0–30 | Green-white sparkles spiral up around the user. Its outline glows green. The HP bar fills (the reverse of 1.7). |
| Protect | 0–20 | A hex-pattern bubble expands around the user, holds, and dissolves into sparkles. |
| Weather move | 0–40 | The weather starts (3.4) and the sky crossfades to its colour over 40 f. |

### 2.4 Multi-hit, miss and no-effect (Exists)

- **Multi-hit:** the effect and hit (1.6) repeat for each hit, 10 f
  apart, without repeating the lunge. The last hit shows "Hit N times!".
- **Miss:** the lunge plays. The effect plays but its burst appears 16 px
  past the target, to the side. The target does a quick 4 px dodge-step
  sideways and back (10 f).
- **No effect:** the effect plays at 50 % opacity and fizzles: the burst
  particles drop straight down instead of flying out.

### 2.5 Per-move overrides (Exists)

A move's data file can carry `"fx"`, and a game can override any move
in `game.json` under `"move_fx"` (see AUTHORING.md). The value is a
sheet name (the impact) or an object of parts: `impact`, `charge`,
`projectile`, `beam` (a prefix: `_up` / `_down` is added) and `status`
(the cloud of a status move). Recolouring a sheet is not supported:
name a sheet that already has the colours you want.

A move can name its own effect sheet in data (for example Thunderbolt →
`bolt`, Flamethrower → `dragon_breath` recoloured to fire). Overrides
reuse the same phase timing, so they fit the hit and HP flow.

---

## 3. Battle: status, stats and weather

### 3.1 Status conditions (Exists, sheets; New for the sprite tints and jitter)

Each status plays once when inflicted, and again at the start of each
turn in which it does something (burn damage, sleep check, and so on).

| Status | Animation |
|---|---|
| Burn | Small flames (sheet `burn`, 8 frames) lick up from the creature's feet for 30 f. The sprite tints orange on alternating 4 f. |
| Poison | Three violet bubbles rise from the body and pop. The sprite tints violet for 20 f. Badly poisoned has twice as many, faster. |
| Paralysis | Yellow sparks crackle at two random points on the outline, redrawn every 3 f for 24 f. The sprite jitters 1 px. |
| Sleep | Three "Z" glyphs drift up and to the side, growing from 1× to 2× and fading, staggered 10 f apart. The sprite breathes slowly (1.4 at half speed). |
| Freeze | An ice block forms over the sprite from the bottom up over 12 f (sheet `ice_block`) and glints. Thawing cracks and shatters it. |
| Confusion | Three small birds or stars circle above the head in an ellipse for 40 f. |

### 3.2 Stat changes (Exists, sheets; New for the outline pulse)

- **Rise:** arrows (sheet `stat_up`) stream upward through the sprite in
  3 columns, staggered, over 30 f. The sprite gets a blue-white outline
  pulse. Sharp rises (+2) run twice as many arrows, faster.
- **Fall:** the same with `stat_down` arrows moving down, and a red-grey
  pulse.

### 3.3 Ability and item pop-ups (Exists, code)

A banner slides out from the side of the affected creature's info box
over 8 f, showing "Intimidate" or the item name. It holds 60 f, then
slides back in over 8 f. Berries also play a small bite: the berry icon
shrinks into the creature with two crumb particles.

### 3.4 Weather (Exists, code)

Particles are `pkmn/game/weather_fx.py`, shared with the overworld
(4.11). The sun's shafts are drawn in code, not a `sunbeams` sheet. The
title screen keeps its own rain layer.

Weather recolours the sky (Exists). It should also draw particles over
the battle scene, under the UI, for the whole battle:

| Weather | Particles |
|---|---|
| Rain | Diagonal 1×4 px streaks falling fast down and to the left (about 40 on screen). Small splash ticks appear where they hit the ground band. |
| Harsh sun | Light shafts (2–3 soft beams, sheet `sunbeams`) sweep slowly from the top-left. The backdrop brightens 10 %. |
| Sandstorm | Horizontal tan streaks and grains blowing right to left in 3 speed layers. A tan haze overlay at 25 %. |
| Hail | White pellets falling straight down and bouncing once off the ground band. |

Each weather plays a 40 f "gust" intensification when it starts or deals
damage at the end of the turn.

---

## 4. Overworld

### 4.1 Walking (Exists, code + sheet)

4 frames per direction: stand, step left, stand, step right. A step
takes 16 f (one tile), with the frame changing at 4 f and 12 f, so feet
land mid-tile. The body bobs 1 px down on each contact frame.

### 4.2 Running (Exists for the speed and dust; New for the run frames)

Running uses the walking frames until player sheets gain a run row.

The same cycle at 8 f per tile, using a leaning run frame set. Dust puffs
(sheet `dust_puff`, half size) appear behind the feet every second step.

### 4.3 Turning in place (Exists)

Tapping a direction turns the character on the spot with a 1-frame
step-pose blip, without moving.

### 4.4 Bumping into a wall (Exists)

The character plays the step frame without moving, and the bump sound
plays. Add a 1 px nudge toward the wall and back over 6 f, so the bump
reads visually.

### 4.5 Ledge hop (Exists)

A parabola over 2 tiles, peaking 8 px above the ground, while a shadow
ellipse stays on the ground. Add a landing squash (1 px down for 4 f)
and a small dust puff at the landing tile.

### 4.6 Surfing (Exists for movement)

The player rides the surf mount. The mount bobs 1 px up and down on a
40 f cycle, and a wake (2 white ripple marks) spreads behind it while
moving.

### 4.7 Tall grass (Exists)

When the player steps into tall grass, its tile rustles: the blades lean
1 px toward the direction of travel for 8 f and spring back. While the
player stands in grass, the lower 4 px of their sprite is hidden behind
the blades.

### 4.8 Doors and warps (Exists)

Stepping onto a warp fades to black (12 f, ease-in) and loads the map
with the "warp" sound, then fades back in (14 f, ease-out). For building
doors: the door tile swaps to an "open" frame for the fade-out, and the
player steps into it.

### 4.9 Trainer spots you (Exists)

A "!" bubble pops above the trainer: it scales from 0 to 120 % in 4 f,
settles to 100 % in 3 f, and holds for 30 f. Then the trainer walks to
the player.

### 4.10 Water and flowers (Exists for water)

Water tiles cycle 3 frames, 320 ms each. Flowers should sway with a
2-frame cycle, 500 ms each, offset by tile position so a flower bed
ripples instead of moving in lockstep.

### 4.11 Overworld weather (Exists)

The battle's particle systems (3.4) at 60 % density and a colour tint, drawn
in screen space over the map and under the UI. Walking to a map with other
weather fades one out and the next in, 45 f each; a door changes it at once.
Thunderstorms flash softly every 3 to 7 seconds.

### 4.12 Place sign (Exists)

Arriving at a new place shows its name (`pkmn/game/placesign.py`), from the
frame the map has faded in. The text box drops in from the top over 16 f,
stays 120 f and lifts away over 16 f. The wooden signpost slides in from the
left over 22 f. Its boards trail behind it, the upper by up to 3 px and the
lower by up to 6 px, then swing to rest (46 f a swing, dying down with a time
constant of 26 f). It stays 134 f and slides out over 18 f, the boards pulled
along. Going somewhere else meanwhile sends the sign off at once, and the next
one follows it.

---

## 5. Interface

### 5.1 Text reveal (Exists)

The text types letter by letter at the `text_speed` setting. Holding A/B
triples the rate, and the first press completes the page. When the page
is complete, a ▼ marker blinks (20 f on, 20 f off).

### 5.2 Menu cursor (Exists)

The ▶ cursor nudges 1 px toward its item every 30 f.

### 5.3 Menus opening (Exists for opening; closing is instant)

The pause menu and choice boxes unfold (`ui.Unfold`). Closing stays
instant: a menu leaves the scene stack on the frame it is dismissed,
which scripted playtests and recorded input rely on.

Panels open with a 6 f vertical unfold: the frame's height grows from 8
px to full with ease-out, and the contents appear on the last frame.
They close in 4 f in reverse.

### 5.4 Party card hop (Exists)

The selected creature's icon hops 1 px every 15 f.

### 5.5 Screen transitions (Exists)

Fades for warps, wipes for battles (1.1).

### 5.6 Low-HP warning (Exists)

When a player creature's HP is in the red, its HP bar pulses (red to a
lighter red, 20 f cycle), and the low-HP beep plays every 40 f until it
is healed or switched out.

---

## 6. Shared building blocks

These are reused across the animations above.

### 6.1 Squash and stretch

Scale a sprite by (1 + s, 1 − s) around its feet. The sprite's area
should look roughly constant. Use whole art pixels only (s × height ≥ 1
px, or skip it).

### 6.2 Silhouette

Replace every opaque pixel with one colour (white for send-out, red for
recall, black for wild intro), keeping alpha.

### 6.3 Hop

Up 4 px with ease-out over 5 f, then down with ease-in over 5 f, then a
1 px squash for 2 f.

### 6.4 Sparkle star

A plus-shaped star: a 3 px core with 2–4 px arms. It pops in at full
size, holds 4 f, shrinks its arms by 1 px every 2 f, then disappears.

### 6.5 Ring burst

A 1 px ring expanding from radius 4 to 32 px over 12 f, with ease-out.
The ring thins and fades over the last 4 f.

### 6.6 Sheet playback

A sprite sheet is a horizontal strip of equal frames. A sheet plays at a
fixed rate (default 2 game frames per sheet frame) and can be anchored
at a point (centre or bottom-centre), mirrored for the player's side,
and recoloured with a palette swap for type variants.

---

## Implementation notes

The battle effect sheets live in `pkmn/game/fx/` and are generated by
`tools/make_battle_fx.js`, which uses a vendored copy of
[codixel](https://github.com/mankidev/codixel) (`tools/vendor/codixel/`,
MIT): `Flame` for fire and burn, `Breath` for the water, ice and dragon
beams, `hueRamp` for the per-type palettes, ordered dither for every
fade, and plain pixel drawing for the rest. Each effect is a strip at
art resolution (1 px = 1 art pixel), upscaled ×4 in game. To regenerate
the sheets (Node 18 or newer):

    node tools/make_battle_fx.js                     # writes pkmn/game/fx/
    node tools/make_battle_fx.js --preview out/      # ...plus a GIF per effect

`fx.json` describes every animation: the PNG it lives in, where its strip
starts, frame size and count, the anchor pixel placed on the target
point, the playback rate (game frames per sheet frame), the impact frame,
and whether it loops. `battle_fx.Sheets` loads it lazily; if the sheets
are missing, the battle falls back to the older procedural effects.

Timing curves for the entries above live in `pkmn/game/anim.py`, one
pure function per entry, and `tests/test_anim.py` pins them to the frames
given here. Everything that needed a new sheet (the recall beam, evolution
motes, sun shafts) is drawn in code instead, since the sheets come from
the Node tool.

What is still to do from this spec: the trainer figure (1.2), the
platform clipping on faint (1.8), the catch streaks (1.10), the status
tints and jitter (3.1), the stat-change outline pulse (3.2), the run
frames (4.2), the surf wake (4.6), swaying flowers (4.10) and closing
menus (5.3).
