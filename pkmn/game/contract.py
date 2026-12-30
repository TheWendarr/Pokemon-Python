"""The content contract.

This module is the single source of truth for *what a region may
contain*: the engine version, the tile flags, map properties, object
types, script commands, and weather names the engine understands. Both
the runtime and the linter import these, so "if it lints, it runs"
holds -- the validator and the engine can never drift apart.

Pure data and tiny helpers only: no pygame, no I/O. Safe to import from
the headless linter.

Versioning
----------
`ENGINE_VERSION` is the public semver of this engine release ("major.minor").
A game declares the version it was authored for in `game.json`
("engine_version"). Compatibility is determined by major version only:

  - A game targeting major N runs on any engine whose major is >= N.
  - A game targeting major N cannot run on an engine whose major is < N.

This means all 1.x games run on every 1.x engine and on any future 2.x+
engine. A game built for 2.0 cannot run on a 1.x engine.

Bump the MAJOR component only when adding features that old engines cannot
safely ignore. Bump the MINOR component for additive, backward-compatible
additions (new optional fields, new commands, new tile flags).
"""
from __future__ import annotations

from ..core.ids import Capability

ENGINE_VERSION = "1.0"

# ── tiles ────────────────────────────────────────────────────────────
# Per-tile properties, set on tiles in the tileset (.tsx). Anything else
# on a tile is a typo the linter flags. pytmx's own bookkeeping keys are
# ignored by the linter (see TILE_META).
LEDGE_FLAGS: dict[str, str] = {            # facing the player jumps -> flag
    "down": "ledge_down", "up": "ledge_up",
    "left": "ledge_left", "right": "ledge_right",
}
# Per-direction passage (RMXP partial passability). A tile carrying
# `block_<dir>` cannot be crossed moving in that direction -- counters you
# talk over, one-way fences, cliff edges, bridge sides. `blocked` is the
# all-directions case kept as a shorthand.
DIR_BLOCK_FLAGS: dict[str, str] = {
    "down": "block_down", "up": "block_up",
    "left": "block_left", "right": "block_right",
}
REVERSE_DIR: dict[str, str] = {"up": "down", "down": "up",
                               "left": "right", "right": "left"}
# Stairs seen from the side: walking that way climbs them, one tile up for
# every tile along, and walking back comes down the same way.
SIDE_STAIRS: dict[str, str] = {"left": "stairs_left", "right": "stairs_right"}
# Tiles that keep the walker going without a key held (see Nav.carry).
SPINS: dict[str, str] = {d: f"spin_{d}" for d in ("up", "down", "left", "right")}
TILE_FLAGS: set[str] = {
    "blocked",         # solid: cannot be entered from any direction
    "grass",           # tall grass: rolls for a wild encounter on entry
    "surf",            # water: crossable only while surfing (needs can_surf)
    "cuttable",        # obstacle removed by Cut (needs can_cut); then walkable
    "rock_smash",      # boulder removed by Rock Smash (needs can_rock_smash); then walkable
    "waterfall",       # surf tile that blocks upward movement without can_waterfall
    "headbutt_tree",   # tree that rolls a headbutt encounter when bumped (A)
    "counter",         # A at it talks to the NPC standing behind it
    "rock_climb",      # wall scaled with A in one go (needs can_rock_climb)
    "whirlpool",       # surf tile crossed with A (needs can_whirlpool)
    "bike_only",       # rail or cycling road: entered only on a bicycle
    "mud_slope",       # climbed (moving up) only on a bicycle in high gear
    "z_up",            # integer: absolute Z level the player moves TO (top end of staircase)
    "z_down",          # integer: absolute Z level the player moves TO (bottom end of staircase)
    *LEDGE_FLAGS.values(),   # one-way ledges: jumped over in that direction
    "ice",             # slides the walker on until something is in the way
    *SPINS.values(),   # spin tiles: send the walker off that way, spinning
    "spin_stop",       # where someone who is spinning comes to rest
    *SIDE_STAIRS.values(),   # sideways stairs: carry the walker up and down
    *DIR_BLOCK_FLAGS.values(),   # per-direction (partial) passability
}
# Tile properties that hold a name, not a flag.
#   battle_bg: the backdrop of a battle that starts on this tile
TILE_NAMES: set[str] = {"battle_bg"}
TILE_META: set[str] = {"id", "width", "height", "frames", "type", "name"}

# Render-only tile properties (do not affect collision/behaviour).
#   over: draw this tile *above* the player sprite (RMXP "priority > 0":
#         tree canopies, roofs, bridges, second-floor overpasses).
RENDER_FLAGS: set[str] = {"over"}

# Properties of the elevation tileset, painted on a map's `elevation`
# layer (see pkmn/game/elevation.py): heights, stairs and `any` cells.
ELEVATION_LAYER: str = "elevation"
ELEVATION_PROPS: set[str] = {"elev", "stairs", "stairs_style", "elev_any"}

# Every property the linter accepts on a tileset tile.
TILE_PROPS: set[str] = (TILE_FLAGS | TILE_NAMES | RENDER_FLAGS
                        | ELEVATION_PROPS)

# Maps are multi-layer (engine_version >= 2). All tile layers are drawn
# bottom-to-top; tiles flagged `over` draw in a second pass above the
# player. Collision and terrain flags (blocked/grass/surf/...) are OR'd
# across every layer at a cell. `BASE_LAYER` must exist on every map as
# the bottom layer; additional tile layers are optional and unnamed-order
# is their draw order.
BASE_LAYER: str = "ground"

# A tile layer that is never drawn: only the flags of its tiles count. A map
# whose ground is painted without a thought for the grid keeps its rules here.
RULES_LAYER: str = "rules"

# Reserved state flags the engine reads as field-move capabilities. Content
# grants them like HMs (e.g. {"set_flag": "can_cut"} from an NPC script).
# The names live in pkmn.core.ids.Capability.
CAPABILITY_FLAGS: set[str] = {c.value for c in Capability}

# ── maps ─────────────────────────────────────────────────────────────
# Per-map custom properties, set on the map (.tmx). Connections + offsets
# describe a seamless overworld (see docs/ENGINE_PHILOSOPHY.md); a map
# with no connections is a discrete, warp-linked map.
DIRECTIONS: tuple[str, ...] = ("north", "south", "east", "west")

# Battle backdrops (pkmn/game/battle_fx.py): a map's `battle_bg`, or a
# tile's. "<backdrop>-<name>" ("field-dry") is a game's own version of
# one: its picture is battle/<backdrop>-<name>.png, and the moves that
# look at the ground (Nature Power, Camouflage) see the plain backdrop.
BATTLE_BGS: tuple[str, ...] = ("field", "forest", "cave", "water", "sand",
                               "beach", "snow", "mountain", "indoor")
# Maps with one of these have it all over: their tiles and water don't
# change it.
ENCLOSED_BGS: tuple[str, ...] = ("cave", "indoor")


def battle_bg_base(name: str) -> str:
    """The backdrop a `battle_bg` is a version of ("field-dry": "field")."""
    return str(name).partition("-")[0]


MAP_PROPS: set[str] = (
    {"weather", "border", "encounter_chance", "music", "battle_bg",
     "apron",           # path of a second .tmx, seen from this one: the ground
                        # beyond the map's open edges (pkmn/game/apron.py)
     "heal_point",      # JSON {map, tile}: whiteout respawn override for this map
     "escape_point",    # JSON {map, tile}: Escape Rope destination for this map
     "dark_cave",       # bool: cave is pitch-black without Flash
     "fly_name",        # display name shown in the Town Map / Fly list
     "cave_encounters",  # bool: every step rolls the map's `cave` table
     "evolution_site",  # "moss", "ice" or "magnetic": levelling up here
                        # evolves the species that need such a place
     "step_damage",     # int N: every N steps here wear the party down
     "step_damage_item",  # item id: whoever owns it is spared step_damage
     "bike",            # bool: cycling allowed (default: on seamless maps)
     "fast_travel",     # bool: fast travel may start here (default: on
                        # seamless maps and maps with a fly_name)
     "safari",          # bool: wild Pokemon are met the Safari Zone's way
     "follower",        # bool: whoever walks behind may (default: yes)
     "place",           # name on the sign that slides in when you arrive
     "district",        # the part of the region it lies in, over the name
     "elev_base",       # int added to this map's heights when they are
                        # compared across a seamless edge (both maps need it)
     }
    | {f"connect_{d}" for d in DIRECTIONS}
    | {f"offset_{d}" for d in DIRECTIONS}
)
WEATHERS: set[str] = {"rain", "sun", "sandstorm", "hail",
                      "fog",       # clears for a player with can_defog
                      "thunderstorm", "blizzard",   # rain and hail in battle
                      # only for show:
                      "snow", "diamond-dust", "ash", "cloudy"}

# Each edge's connection resolves an off-map tile into a neighbour. The
# rule (mirroring Gen 1): the perpendicular axis is shifted by `offset`,
# the parallel axis by the crossed map's size. Kept here so the runtime
# resolver and the linter agree on the geometry.
#   north: (nx, ny) = (x - offset, y + neighbour.height)
#   south: (nx, ny) = (x - offset, y - this.height)
#   west : (nx, ny) = (x + neighbour.width, y - offset)
#   east : (nx, ny) = (x - this.width,  y - offset)
OPPOSITE: dict[str, str] = {"north": "south", "south": "north",
                            "east": "west", "west": "east"}

# ── objects ──────────────────────────────────────────────────────────
# Object-layer types and the property keys each accepts. The linter
# flags unknown types and unknown keys.
OBJECT_TYPES: dict[str, set[str]] = {
    "warp":    {"to_map", "to_x", "to_y", "facing"},
    "npc":     {"display", "facing", "dialog", "heal", "script",
                "visible_unless", "visible_if", "sprite", "move", "range"},
    "trainer": {"display", "facing", "sight", "party", "prize", "flag",
                "before", "after", "sprite", "visible_if", "visible_unless",
                "music", "move", "range", "format", "partner",
                "items", "ai", "rematch", "phone", "trainer_class", "style",
                "last_music"},
    "item":        {"item", "qty", "flag", "sprite", "visible_if",
                    "visible_unless"},
    "hidden_item": {"item", "qty", "flag", "visible_if", "visible_unless"},
    "boulder":     {"display", "sprite", "visible_if", "visible_unless"},
    "berry_plot":  {"berry", "visible_if", "visible_unless"},
    "honey_tree":  {"sprite", "visible_if", "visible_unless"},
    # carries the player along a route (pkmn/game/platforms.py); as big as
    # it is drawn in Tiled
    "platform":    {"route", "when", "display", "speed", "wait", "sprite",
                    "visible_if", "visible_unless"},
    # a tree, house or lamp that hides who is behind it (pkmn/game/scenery.py);
    # a point: where it touches the ground
    "scenery": {"art", "flip", "z", "depth", "visible_if", "visible_unless"},
    # a part of the map with a name of its own, as big as it is drawn
    "area":    {"place", "district"},
    "trigger": {"script", "unless_flag", "when", "time"},
    "sign":    {"dialog", "script"},
    "spawn":   set(),
}
TRIGGER_WHEN: set[str] = {"step", "enter", "autorun", "parallel",
                          "boulder"}      # a boulder is pushed onto it
# When a platform goes (`when`): as soon as the player steps onto it, all
# the time, or only when a script says so.
PLATFORM_WHEN: set[str] = {"step", "loop", "script"}
# How people move about on their own (`move`): turn on the spot, walk
# anywhere within `range` tiles of home, or only along one axis.
NPC_MOVES: set[str] = {"look", "wander", "horizontal", "vertical"}

# How trainers choose (`ai` on a trainer, `trainer_ai` for the game): the
# hardest hit, or also status moves, switching and sending in good matches.
# Both use the `items` a trainer carries.
TRAINER_AI: set[str] = {"basic", "smart"}
# Habits of a smart trainer (`style`, one or several with `|` between):
# see pkmn/battle/tactics.py. game.json `trainer_classes` can give them to
# every trainer of a class (pkmn/game/trainer_class.py).
TRAINER_STYLES: set[str] = {"attacker", "setup", "tricky", "risky", "cautious"}

# ── scripts ──────────────────────────────────────────────────────────
# Command keys the event runtime (pkmn/game/script.py) implements. A leaf
# step is a dict with exactly one of these as its command key; structured
# steps (if/while/choice) carry nested command lists. Conditions used by
# if/while/event-pages: flag, var, self_switch, item, money, not, all, any.
SCRIPT_COMMANDS: set[str] = {
    # dialogue / flow
    "say", "wait", "choice", "shop", "pc", "town_map", "battle", "wild", "music",
    "cutscene",
    # state: flags / money / items / badges
    "heal", "give_item", "give_money", "take_money",
    "set_flag", "clear_flag", "give_pokemon", "give_badge",
    # state: variables / self-switches (event runtime)
    "set_var", "add_var", "set_self_switch", "clear_self_switch",
    # control flow
    "if", "if_flag", "if_money", "if_var", "if_self_switch",
    "while", "label", "goto",
    # world / npcs
    "warp", "move_npc", "move_route", "face_npc", "hide_npc", "screen",
    "move_platform",
    # player and view
    "move_player", "camera",
    "set_player", "ask_name", "partner", "phone", "poketch", "weather",
    "ribbon", "give_seals", "seals",
    # trades
    "trade", "trade_machine",
    # raising (raising.py)
    "safari",
    "daycare", "relearn_move", "teach_move", "forget_move",
}

# ── manifest features / settings ─────────────────────────────────────
# Designer toggles: manifest["features"][name] turns optional engine
# systems on or off (default ON). The linter flags unknown keys.
FEATURES: set[str] = {
    "encounters", "trainers", "experience", "evolution",
    "move_replacement", "running",
    "menu_party", "menu_bag", "saving", "pokedex", "controls",
    "badges",   # badge display in the pause menu
    "region_map",  # MAP in the pause menu (default off)
    "trainer_card",  # CARD in the pause menu (default off)
    "regional_numbers",  # Pokedex and summaries count by the region's `dex`,
                         # not by National numbers (default off)
    "follower",  # the first Pokemon walks behind the player (default off)
    "phone",    # PHONE in the pause menu, and calls (default off)
    "fly",      # Town Map / Fly scene accessible when can_fly is set
    "fast_travel",  # FAST TRAVEL in the pause menu instead of FLY: no flag
                    # needed, out of doors only (default off)
}

# Numeric / string knobs: manifest["settings"][name]. The linter flags
# unknown keys so typos can't silently disable a setting.
SETTINGS: set[str] = {
    "encounter_chance", "daynight",
    "audio_volume", "music_volume", "sfx_volume", "midi",   # pkmn/game/audio.py
    "font",          # TTF/OTF path in the game folder; default: built-in pixel font
    "text_speed",    # "slow" | "mid" | "fast" | "instant" (dialog reveal)
    "bike_music",    # song that plays while cycling
    "evolution_cues",  # [seconds, seconds]: where the last chord of the
                       # `evolution` song starts and ends (pkmn/game/evolution.py)
    "stairs_speed",  # walk speed on stairs and ladders, x normal (default 0.75)
    "ruleset",       # "gen4": see RULESETS below
    "exp_formula",   # "scaled" (default, by level difference) or "flat"
    "trainer_ai",    # "basic" (default) or "smart": see TRAINER_AI
    "exp_split",     # true: EXP is split among those who fought the foe
    "reusable_tms",  # false: a TM is used up by teaching it (default true)
    "shiny_odds",    # 1-in-N chance of a shiny creature (default 4096)
    "field_poison",  # true: poison hurts as you walk (default false)
    "whiteout_loss",  # true: whiting out costs money (default false)
    "obedience",     # true, or level caps by badges: traded Pokemon above
                     # them may not obey (default false; core/obedience.py)
    "pokerus",       # true: the virus goes round (default false)
    "field_abilities",  # true: abilities act outside battle (default false)
    "place_sign",    # the sign of a place just entered: see PLACE_SIGNS
    "pc_boxes",      # number of PC boxes, 30 creatures each (default 18)
    "dev",           # true: hot reload (F5, file watcher, console `reload`)
}

# How the sign of a new place looks (pkmn/game/placesign.py): a text box,
# or boards that hang from a wooden post.
PLACE_SIGNS: tuple[str, ...] = ("box", "wood")

# `settings.ruleset` picks a set of defaults for the settings below it; a
# setting the game gives itself always wins. Without one, a game keeps the
# behaviour every 1.x game has had.
RULESETS: dict[str, dict] = {
    "gen4": {
        "exp_formula": "flat",      # EXP doesn't depend on the winner's level
        "trainer_ai": "smart",
        "exp_split": True,          # shared by everyone who fought the foe
        "reusable_tms": False,
        "shiny_odds": 8192,
        "field_poison": True,
        "whiteout_loss": True,
        "field_abilities": True,
        "obedience": True,
        "pokerus": True,
    },
}

# ── helpers ──────────────────────────────────────────────────────────
def compatible(region_version) -> bool:
    """True if a region targeting `region_version` runs on this engine.

    Compatibility is major-version only: game.major <= engine.major.
    Accepts both the legacy integer format (1, 2, 3) and the semver
    string format ("1.0", "1.9", "2.0").
    """
    try:
        game_major = int(str(region_version).split(".")[0])
        engine_major = int(ENGINE_VERSION.split(".")[0])
        return 0 < game_major <= engine_major
    except (TypeError, ValueError, AttributeError):
        return False


def rebase(direction: str, x: int, y: int,
           this_w: int, this_h: int, nb_w: int, nb_h: int,
           offset: int) -> tuple[int, int]:
    """Map an off-edge coordinate into the neighbour's coordinate frame."""
    if direction == "north":
        return x - offset, y + nb_h
    if direction == "south":
        return x - offset, y - this_h
    if direction == "west":
        return x + nb_w, y - offset
    if direction == "east":
        return x - this_w, y - offset
    raise ValueError(f"bad direction {direction!r}")
