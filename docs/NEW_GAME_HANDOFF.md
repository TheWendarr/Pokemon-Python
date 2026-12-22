# Handoff: start a new custom game folder

You are starting a new game for the **pokemon-python** engine in this
repository. Read this whole document before writing anything. It tells
you how the engine expects a game to be made, the order of work that
avoids rework, and the rules this project follows.

**Fill in before handing over** (the person starting the work):

| | |
|---|---|
| Working title | _e.g. "Harbour Lights"_ |
| Folder | _e.g. `examples/harbour`_, see "Where the folder goes" |
| `game_id` | _short, lowercase, e.g. `harbour`_ |
| Premise | _two or three sentences_ |
| Scope for now | _e.g. "one town, one route, one gym"_ |
| Look and sound | _palette, mood, references_ |

If a row is blank, ask before inventing it.

---

## 1. What you are building

A game is a **folder of content** the engine plays: TMX maps, a tileset,
sprite sheets, `game.json`, `scripts.json`, `encounters.json` and
`audio/songs.json`. You don't write those by hand. You write Python in
the folder's `src/` with the **authoring kit** (`pkmn/kit`), run it,
and it generates them.

The battle engine, Pokémon data (`game/data/`), menus, saves and
animations are already done. Your job is content: maps, characters,
story, encounters, trainers and music. If the engine can't do something
the game needs, say so and propose an engine change. Don't work around
it inside the game.

Worked examples, smallest first:
- the template a new folder starts from (`pkmn/kit/template/`)
- `examples/isleton`, `examples/triad`
- `examples/velmire`: 34 maps, a full story. Its sources are
  `tools/make_velmire_region.py` and `tools/velmire_*.py`.

## 2. Read these first

| Doc | Why |
|---|---|
| `docs/KIT.md` | The kit: modules, maps, story, music, order of work, checks. **Start here.** |
| `AUTHORING.md` | The engine's contract: `game.json`, map properties, tile flags, objects, script commands, conditions, encounters, trainers, theme, per-move effects, audio, hot reload, validation, packing. Look things up here. |
| `docs/VELMIRE_HANDOFF.md` | What went wrong building the last game and why the order below exists. Read sections 2 and 5. |
| `docs/ANIMATIONS.md` | What the engine animates, so you don't rebuild it. |

## 3. Setup

Use the repository's virtual environment (managed with `uv`). If any
`pkmn-*` command below is missing, the install is out of date:

```bash
uv pip install --python .venv/bin/python -e ".[dev]"
```

Then start the folder. This copies the template and builds it once, so
it is a small playable game from the first minute:

```bash
pkmn-new-game examples/harbour --name "Harbour Lights" --id harbour
pkmn-play --game examples/harbour --dev
```

Run commands from the repository root. The sprite cache
(`.sprite_cache/`) is relative to where you launch, and sprites missing
from it show as coloured circles. `pkmn-sprites` fills the cache.

### Where the folder goes

- **`examples/<name>`**: the test suite then boots it, packs it and runs
  it beside the other games (`tests/test_examples_boot.py`,
  `tests/test_gamefs.py`). CI lints only the folders listed in
  `.github/workflows/ci.yml`; adding one there needs a push token with
  the `workflow` scope, so leave that to the maintainer. Use this for an
  original game meant to live in this repository.
- **A separate private repository** (`pkmn-play --game ../my-game`): for
  anything using Nintendo or Game Freak art, music or map data. That must
  never be committed here (AUTHORING.md, "Keeping private content out of
  this repository"). Note that `local/` is *not* in `.gitignore` yet,
  despite what AUTHORING.md says.

## 4. The folder

```
<game>/
  README.md  STORY.md  ART.md      the bible and art sheet: fill in first
  gates.json  route.json           inputs for pkmn-check / pkmn-playtest
  src/
    build.py      markers, map properties, sprites; builds everything
    layouts.py    map shapes (Canvas outdoors, ASCII for rooms)
    story.py      scripts, encounters, the manifest (game.json)
    score.py      the music
    palette.py    character colours, terrain and tree ramps
  maps/ tiles.png tiles.tsx elevation.* game.json scripts.json
  encounters.json audio/ player.png npc*.png       <- generated
```

**Everything outside `src/` and the Markdown is generated output.**
Change `src/`, then rebuild:

```bash
python src/build.py          # from inside the game folder
```

Builds are deterministic, so a rebuild with no changes leaves the files
byte-identical and a diff shows exactly what changed. Never hand-edit a
generated file: the next build erases the change. If a value only
exists in the output, move it into `src/` first.

## 5. Order of work

Velmire redrew every map three times because the art direction was
decided late. Follow this order, and stop for review where marked.

1. **Bible.** Fill in `STORY.md` (premise, cast, chapters, a gates table,
   difficulty curve) and `ART.md` (palette ramps, character proportions,
   tile and tree scale). Add a short music sheet (key, tempo and
   instruments per area). **Stop for review.**
2. **Gray box.** Lay out every planned map in `layouts.py` with the
   default look. Use the `Canvas` shape tools (`blob`, `path`, `house`,
   terraces) for outdoors and ASCII only for interiors. Wire the doors
   and story gates. Write the `gates.json` stages **now**, and keep
   `pkmn-check` passing on every change.
3. **Vertical slice.** Bring one town and one route to final art, music
   and UI quality (`palette.py`, a `theme` block in `game.json` if
   wanted, `score.py`). **Stop for review**: the art direction is
   settled here, before it is applied in bulk.
4. **Story pass.** Write the scripts with the DSL in `story.py`, then
   the trainers and encounters. Extend `route.json` until
   `pkmn-playtest` reaches the end of what exists.
5. **Scale up** art and music to the remaining maps, one area per commit.
6. **Polish and check** (section 7).

## 6. Rules

- **Use the kit; don't fork it.** If a kit module almost fits, improve
  it in `pkmn/kit` (and keep Velmire's byte-identical rebuild test in
  `tests/test_kit.py` passing). Don't copy it into the game.
- **Name engine terms as the engine does.** Statuses, capabilities and
  event types are enums in `pkmn/core/ids.py`. Flags should be
  `snake_case` and read like facts (`met_elder`, `beat_gym1`).
- **Original content only** in this repository: no Nintendo or Game
  Freak art, music, names of places or characters, or map layouts.
  Species and moves come from the engine's data.
- **Small commits**, each with its generated output beside the `src/`
  change that made it. Never commit saves (`save*.json`, `saves/`).
- **Check before every commit** (section 7). A broken gate or a lint
  error is fixed before moving on, not later.
- Engine changes go in their own commits with tests, separate from
  content.

## 7. Checking the game

```bash
pkmn-lint examples/harbour            # schema, references, flags, songs, warps, theme, move_fx
pkmn-check examples/harbour           # gates.json: what each story stage can and can't reach
pkmn-playtest examples/harbour        # plays route.json headless with a bot
pkmn-preview examples/harbour out/ --region --elev    # PNGs of every map
python src/score.py --check           # song lengths, out-of-key notes
pytest                                # the engine's suite, which also boots examples/*
```

- `pkmn-lint` errors on a flag that is read but never set, unknown songs,
  statuses and capabilities. It warns on flags that are set but never
  read, and on warps with no way back.
- `pkmn-check` floods the world with the engine's own movement rules
  for each stage, and checks every NPC, sign, warp and trigger is
  reachable.
- `pkmn-playtest` beats are documented at the top of
  `pkmn/kit/playtest.py`: talk, goto, warp, choose, fight_all, boss,
  battle, heal, expect_flag and chapter. It reports party levels per
  chapter and tries per boss: a boss the bot clears in one or two tries
  is "medium".
- `pkmn-play --dev` reloads maps, scripts and songs when you rebuild
  (F5 forces it). Use it while working.
- `pkmn-pack <folder>` lints and packs the game into one `.pkmn.zip`
  for sharing.

## 8. Done for the first session

- The folder exists and is filled in from the table at the top.
- `STORY.md`, `ART.md` and a music sheet are written and reviewed.
- Every planned map exists in gray box with its doors and gates wired.
- `gates.json` covers every story stage, and `pkmn-check` passes.
- `pkmn-lint` has no errors, `pkmn-playtest` finishes the route so far,
  and `pytest` passes.
- Previews of every map, and a short note on what was decided and what
  is open, are ready for review.
