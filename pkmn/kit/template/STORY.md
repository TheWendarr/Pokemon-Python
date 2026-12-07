# {{GAME_NAME}}: story bible

Write this before building more than one map. It's the reference every
map, script and battle is checked against. Velmire's
(`examples/velmire/STORY.md`) is a full example.

## Premise

One paragraph: where this is, what's wrong, and why the player is the
one who goes.

## Cast

| Name | Role | Sprite | First met |
|---|---|---|---|
| Mom | heals your party at home | `npc-mom` | home |
| Elder | gives you your first supplies | `npc-elder` | town |

## Chapters

| # | Where | What happens | Ends when (flag) |
|---|---|---|---|
| 1 | Home, town | Talk to the elder, step into the grass | `met_elder` |

## Gates

What each chapter's flags must open, and what must stay shut until then.
`gates.json` is the machine-readable copy (`pkmn-check`, engine plan F1).

| Stage | Flags | Must reach | Must not reach |
|---|---|---|---|
| start | – | home, town | – |

## Difficulty

| Chapter | Wild levels | Trainer levels | Boss | Expected party level |
|---|---|---|---|---|
| 1 | 2–4 | – | – | 5–7 |

## Story flags

List every flag here as you add it, with the script that sets it.

- `met_elder`: `elder` (src/story.py)
