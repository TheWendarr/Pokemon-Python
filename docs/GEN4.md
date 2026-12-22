# Gen 4 parity

The goal: the engine *could* run a game with everything Diamond, Pearl,
Platinum, HeartGold and SoulSilver do. It ships none of their maps, text,
art or music. Newer things it already has (the Fairy type, Gen 5 species,
reusable TMs, Unova-style cliffs) stay; `settings.ruleset: "gen4"` picks
the older rules.

**Done** works and is tested. **Part** works with the gap named. **None**
is not started.

## World

| Feature | State | Notes |
|---|---|---|
| Seamless maps, warps, heights, stairs, bridges | Done | |
| Place-name signs, per-map music and battle backgrounds | Done | |
| Item balls, hidden items, Dowsing Machine | Done | |
| Berry planting, watering, mulch | Done | real-time growth |
| People who look around and walk about | Done | |
| Trainers by sight, double and partner trainers | Done | |
| Cut, Rock Smash, Surf, Waterfall, Flash, Headbutt | Done | Headbutt is HGSS |
| Strength | Done | boulders return when the map reloads |
| Fly | Done | picked on the region map |
| Rock Climb, Defog, Whirlpool | Done | |
| Dive | None | not in Gen 4 |
| Bicycle | Done | two gears, slopes, cycling-only tiles; no ramps to jump |
| Region map | Done | drawn from the maps, or from the game's own picture |
| Day and night by the clock | Done | |
| Weather on maps | Done | eleven kinds, daily draws, script command `weather` |
| Field poison | Done | setting `field_poison` |
| Money loss on whiting out | Done | setting `whiteout_loss` |
| Gym and gimmick maps | Part | ice, spin tiles, boulder triggers and moving platforms (object `platform`); no Distortion World |

## Wild Pokémon

| Feature | State | Notes |
|---|---|---|
| Grass, cave, water, three rods, Headbutt, Rock Smash | Done | |
| Time-of-day encounter tables | Done | |
| Swarms, honey trees, Poké Radar, roaming | Done | |
| Legendaries that wait for you | Done | script command `wild` |
| Radio and dual-slot encounters | None | dual-slot needs GBA games; not planned |
| Safari Zone / Great Marsh | Part | no areas to rearrange or objects to place (Johto); flee rates are up to the game |
| Bug-Catching Contest | None | |

## Raising

| Feature | State | Notes |
|---|---|---|
| Every evolution method, trades included | Done | Beauty works but nothing raises it yet |
| Friendship | Done | the gym-leader bonus needs a trainer class with `leader` |
| Exp. Share, Lucky Egg, EV items | Done | |
| PC boxes, nicknames | Done | |
| In-game trades | Done | |
| Breeding, eggs, Day Care | Done | script command `daycare`; no better shiny odds for parents from different countries |
| Move relearner, deleter, tutors | Done | who can learn what comes from the data, which has later tutors too |
| Obedience | Done | setting `obedience`; a sleeping Pokémon never ignores orders |
| Pokérus | Done | setting `pokerus` |
| Ribbons | Done | script command `ribbon`; the game decides who earns them |
| Seals and Ball Capsules | Part | the player's only; trainers' Pokémon have none |

## Battle

| Feature | State | Notes |
|---|---|---|
| Single and double battles, items, catching | Done | |
| Moves | Part | every move can be used, but about 30 only do plain damage: no switch after U-turn or Volt Switch, no item taken by Thief or Knock Off, no bonus for Facade, Payback, Brine, Rollout and others; Hidden Power has no type or power of its own. Twelve do no damage: Beat Up, Bide, Endeavor, Final Gambit, Fling, Magnitude, Metal Burst, Natural Gift, Present, Psywave, Spit Up, Trump Card |
| Abilities | Done | all 164 (Gen 1-5); outside battle with the setting `field_abilities`, except Compound Eyes (the data has no wild held items) |
| Trainer AI | Done | status moves, items, switching in single and double battles; `trainer_classes` and `style` |
| Tag battles with a partner on your side | Done | |
| Vs. Seeker, phone rematches | Done | |
| Battle Frontier | None | |

## Menus and extras

| Feature | State | Notes |
|---|---|---|
| Party, bag, Pokédex, summary, saves, badges, shops | Done | |
| Trainer card | Done | feature `trainer_card`; no signature |
| Pokétch | Part | every app but the Link Searcher; a screen of its own instead of always on show |
| Pokégear | Part | phone, map and clock exist apart; no radio |
| Following Pokémon | Part | every map and size alike; no items found, few moods; needs your own walk sheets to look right |
| Contests, Super Contests, Poffins | None | |
| Underground, Secret Bases | None | |
| Pokéathlon, Apricorns, Voltorb Flip / Game Corner | None | |
| Link play, Wi-Fi, Mystery Gift | None | not planned; trade evolutions work without it |
