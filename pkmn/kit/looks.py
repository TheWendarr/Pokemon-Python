"""The kit's tile catalogue and default legends.

    from pkmn.kit import looks
    look = looks.basic()                    # or basic(outdoor={...})
    R = region.Region("games/mine", look)

TILES names every tile the kit can paint (grounds, tall grass, trees,
rocks, ledges, field-move obstacles, props, interiors); OUTDOOR and ROOM
are the default legends from layout characters to tiles and roles (see
pkmn/kit/region.py). A game can use them as they are, extend copies of
them, or pass its own. Velmire (tools/velmire_maps.py) uses them as
they are: they were written for it.

Building styles for `bldg` markers are props.STYLES (clinic, market,
house, cottage, ...) plus "lighthouse" (2x5, drawn by cell) and
"steeple" pieces (Map.pieces).
"""
from __future__ import annotations

from . import props as P
from . import terrain as VT
from .region import Look, animated, on_ground, plain

# ── tile definitions ─────────────────────────────────────────────────
# full-tile grounds and animated waters, by name
GROUNDS = {
    "grass": VT.grass, "peat": VT.peat, "moss": VT.moss, "salt": VT.salt,
    "sand": VT.sand, "cobble": VT.cobble, "dirt": VT.dirt, "cave": P.cave_floor,
    "wood": P.floor_wood, "tile": P.floor_tile, "stone": P.floor_stone,
    "flagstone": VT.stone_floor,
    "deck": lambda s: P.boardwalk(s, True),
}
WATERS = {"sea": lambda s, p: VT.water(s, p, "sea"),
          "bog": lambda s, p: VT.water(s, p, "bog"),
          "flood": lambda s, p: VT.water(s, p, "flood")}

# name -> (painter(s, ground_painter, phase), flags, animated)
TILES = {
    # walkable decoration
    "flowers": (on_ground(VT.flowers), {}, False),
    "flowers_w": (on_ground(VT.flowers, petal=(236, 236, 246)), {}, False),
    "flowers_y": (on_ground(VT.flowers, petal=(240, 200, 90), seed=35), {}, False),
    "spores": (on_ground(VT.glow_specks), {}, False),
    "small_caps": (plain(P.small_caps), {}, False),
    "board_v": (plain(P.boardwalk), {}, False),
    "board_h": (plain(lambda s: P.boardwalk(s, True)), {}, False),
    "rails": (on_ground(P.rails), {}, False),
    "nets": (on_ground(P.nets), {}, False),
    "dark": (plain(lambda s: s.fill((20, 16, 22))), {}, False),
    # tall grass (wild encounters)
    "sedge": (plain(VT.sedge), {"grass": True}, False),
    "glowgrass": (plain(VT.glowgrass), {"grass": True}, False),
    "saltgrass": (plain(VT.saltgrass), {"grass": True}, False),
    "beachgrass": (plain(VT.beachgrass), {"grass": True}, False),
    "tall": (plain(VT.tall), {"grass": True}, False),
    # water
    "lily": (animated(P.lily), {"surf": True}, True),
    "waterfall": (animated(P.waterfall), {"surf": True, "waterfall": True}, True),
    "sea_rock": (animated(P.sea_rock), {"blocked": True}, True),
    "punt": (animated(P.punt), {"blocked": True}, True),
    "chimney": (animated(P.chimney), {"blocked": True}, True),
    "sunk_l": (animated(lambda s, p: P.sunken_roof(s, "l", p)), {"blocked": True}, True),
    "sunk_m": (animated(lambda s, p: P.sunken_roof(s, "", p)), {"blocked": True}, True),
    "sunk_r": (animated(lambda s, p: P.sunken_roof(s, "r", p)), {"blocked": True}, True),
    # solid
    "conifer": (on_ground(VT.conifer), {"blocked": True}, False),
    "broadleaf": (on_ground(VT.broadleaf), {"blocked": True}, False),
    "darkpine": (on_ground(VT.conifer, ramp=[(10, 24, 30), (18, 40, 44), (28, 62, 58),
                                        (46, 90, 74), (78, 122, 96)], seed=29),
                 {"blocked": True}, False),
    "glowcap": (lambda s, g, p: P.glowcap(s, p, g), {"blocked": True}, True),
    "headbutt": (on_ground(P.headbutt_tree), {"blocked": True, "headbutt_tree": True}, False),
    "cattail": (plain(P.cattail), {"blocked": True}, False),
    "stump": (on_ground(P.stump), {"blocked": True}, False),
    "boulder": (on_ground(VT.boulder), {"blocked": True}, False),
    "boulder_salt": (on_ground(VT.boulder, "salt"), {"blocked": True}, False),
    "crag": (plain(VT.crag), {"blocked": True}, False),
    "crag_salt": (plain(lambda s: VT.crag(s, "salt")), {"blocked": True}, False),
    "crag_moss": (plain(lambda s: VT.crag(s, "mossrock")), {"blocked": True}, False),
    "crag_earth": (plain(lambda s: VT.crag(s, "earth")), {"blocked": True}, False),
    "salt_pile": (plain(P.salt_pile), {"blocked": True}, False),
    "cliff": (plain(VT.crag), {"blocked": True}, False),
    "cliff_salt": (plain(lambda s: VT.crag(s, "salt")), {"blocked": True}, False),
    "cliff_top": (on_ground(P.cliff_top), {"blocked": True}, False),
    "cave_wall": (plain(P.cave_wall), {"blocked": True}, False),
    "cave_mouth": (plain(P.cave_entrance), {}, False),
    "mine_beam": (plain(P.mine_beam), {"blocked": True}, False),
    "minecart": (plain(P.minecart), {"blocked": True}, False),
    "ladder": (plain(P.ladder), {}, False),
    "sign": (on_ground(P.sign), {"blocked": True}, False),
    "lamp": (lambda s, g, p: P.lamp_post(s, g, p), {"blocked": True}, True),
    "fence": (on_ground(P.fence), {"blocked": True}, False),
    "pen": (on_ground(P.pen_fence), {"blocked": True}, False),
    "barricade": (on_ground(P.barricade), {"blocked": True}, False),
    "crate": (on_ground(P.crate), {"blocked": True}, False),
    "barrel": (on_ground(P.barrel), {"blocked": True}, False),
    # one-way ledges
    "ledge_down": (on_ground(VT.ledge, "down"), {"ledge_down": True}, False),
    "ledge_left": (on_ground(VT.ledge, "left"), {"ledge_left": True}, False),
    "ledge_right": (on_ground(VT.ledge, "right"), {"ledge_right": True}, False),
    # field-move obstacles: drawn on an upper layer over the ground
    "bramble": (on_ground(P.bramble), {"blocked": True, "cuttable": True}, False),
    "rubble": (on_ground(P.rubble), {"blocked": True, "rock_smash": True}, False),
    # interiors
    "wall": (plain(P.int_wall), {"blocked": True}, False),
    "wall_win": (plain(P.int_wall_window), {"blocked": True}, False),
    "wall_clinic": (plain(lambda s: P.int_wall(s, (236, 228, 228), (176, 90, 90))), {"blocked": True}, False),
    "wall_stone": (plain(lambda s: P.int_wall(s, (150, 146, 150), (96, 90, 96))), {"blocked": True}, False),
    "wall_mine": (plain(P.cave_wall), {"blocked": True}, False),
    "stained": (plain(P.stained_glass), {"blocked": True}, False),
    "void": (plain(P.void), {"blocked": True}, False),
    "wall_cap": (plain(P.wall_cap), {"blocked": True}, False),
    "counter": (on_ground(P.counter), {"blocked": True, "counter": True}, False),
    "bed_t": (lambda s, g, p: P.bed(s, "top", g), {"blocked": True}, False),
    "bed_b": (lambda s, g, p: P.bed(s, "bottom", g), {"blocked": True}, False),
    "table": (on_ground(P.table), {"blocked": True}, False),
    "chair": (on_ground(P.chair), {}, False),
    "books": (plain(P.shelf), {"blocked": True}, False),
    "jars": (plain(lambda s: P.shelf(s, False)), {"blocked": True}, False),
    "plant": (on_ground(P.plant), {"blocked": True}, False),
    "rug": (on_ground(P.rug), {}, False),
    "rug_blue": (on_ground(P.rug, color=(60, 80, 140)), {}, False),
    "mat": (on_ground(P.mat), {}, False),
    "pc": (plain(P.pc_terminal), {"blocked": True}, False),
    "healer": (plain(P.heal_machine), {"blocked": True}, False),
    "fireplace": (plain(P.fireplace), {"blocked": True}, False),
    "pew": (plain(P.pew), {"blocked": True}, False),
    "altar": (plain(P.altar), {"blocked": True}, False),
    "stairs_up": (lambda s, g, p: P.stairs(s, True), {}, False),
    "stairs_down": (lambda s, g, p: P.stairs(s, False), {}, False),
    "bell_tl": (plain(lambda s: P.bell_great(s, "tl")), {"blocked": True}, False),
    "bell_tr": (plain(lambda s: P.bell_great(s, "tr")), {"blocked": True}, False),
    "bell_bl": (plain(lambda s: P.bell_great(s, "bl")), {"blocked": True}, False),
    "bell_br": (plain(lambda s: P.bell_great(s, "br")), {"blocked": True}, False),
}
UPPER = {"bramble", "rubble"}           # live on the upper layer
WATERY = {"@water", "lily", "waterfall", "sea_rock", "punt", "chimney",
          "sunk_l", "sunk_m", "sunk_r", "board_v", "board_h"}

# which big-tree style grows where a map's one-tile tree would
FOREST_OF = {"conifer": "pine", "broadleaf": "oak", "darkpine": "darkpine"}

OUTDOOR = {
    "=": "board_v", "-": "board_h", "O": "lily", "W": "waterfall",
    "Q": "sea_rock", "Y": "headbutt", "G": "glowcap", "*": "@deco",
    "B": "bramble", "R": "rubble", "K": "boulder", "^": "@cliff",
    "_": "cliff_top", "V": "ledge_down", "<": "ledge_left",
    ">": "ledge_right", "#": "cave_wall", "|": "fence", "F": "pen",
    "X": "barricade", "L": "lamp", "C": "crate", "U": "barrel",
    "J": "nets", "P": "punt", "S": "salt_pile", "I": "cattail",
    "H": "rails", "M": "minecart", "Z": "mine_beam", "E": "stump",
    "&": "chimney", "(": "sunk_l", "+": "sunk_m", ")": "sunk_r",
    "N": "sign", "A": "small_caps", "D": "cave_mouth", "!": "dark",
    "%": "@bldg", "/": "@stairs", "[": "@woodstairs", "$": "@crag",
    "?": "flowers_y", "'": "spores", "@": "darkpine",
}
ROOM = {
    "#": "@wall", "Y": "wall_win", "K": "books", "J": "jars", "C": "counter",
    "B": "bed_t", "E": "bed_b", "T": "table", "H": "chair", "P": "plant",
    "R": "rug", "Q": "pc", "+": "healer", "F": "fireplace", "=": "pew",
    "A": "altar", "S": "stained", "U": "stairs_up", "D": "stairs_down",
    " ": "void", "~": "@water", "G": "@bell", "!": "crate", "?": "barrel",
    "Z": "mine_beam", "M": "minecart", "L": "ladder", "O": "rug_blue",
    "X": "rubble", "^": "@wall",
}
ROOM["T"] = "table"          # indoors, T and R are furniture
ROOM["R"] = "rug"


def building(s, style, part):
    if style == "lighthouse":
        P.lighthouse(s, part)
    elif style == "steeple":
        P.steeple(s, part)
    else:
        P.building(s, style, part)


def bell(m, x, y):
    """The great bell is 2x2: pick the quarter from its 'G' neighbours."""
    left = m.rows[y][x - 1] == "G" if x else False
    up = m.rows[y - 1][x] == "G" if y else False
    return "bell_" + ("b" if up else "t") + ("r" if left else "l")


def basic(**overrides) -> Look:
    """The kit's look: every tile in TILES and the default legends.
    Keyword arguments replace Look fields (e.g. outdoor=my_legend)."""
    kw = dict(
        grounds=dict(GROUNDS), waters=dict(WATERS), tiles=dict(TILES),
        outdoor=dict(OUTDOOR), room=dict(ROOM), upper=set(UPPER),
        watery=set(WATERY), path_like={"board_v", "board_h", "mat"},
        forest_of=dict(FOREST_OF), building=building,
        grid_buildings={"lighthouse"}, roles={"@bell": bell},
        foam={"sea": (222, 238, 250)}, wall_cap="wall_cap",
        uncapped_walls={"wall_mine"}, tint=VT.tint)
    kw.update(overrides)
    return Look(**kw)
