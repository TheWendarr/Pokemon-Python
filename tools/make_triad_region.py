"""Build the Triad showcase region into examples/triad/.

Three cities on a triangle of three distinct routes, demonstrating the
full authoring surface: per-map weather, per-map encounter rates, shops
with real prices, a choice-driven gift Pokemon, trainers with held
items, ground-item triggers, a road-block NPC that disappears on a
flag, and a finale gated behind both wardens.

    Verdant City (forest) --Canopy Path-- Mistral City (lake)
            \\                                  /
        Mirage Crossing (sandstorm)   Shoreline Run (rain)
                  \\                      /
                     Duston City (desert)

    python tools/make_triad_region.py
"""
from __future__ import annotations

import json
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import sys

import pygame  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pkmn.kit import art  # noqa: E402

OUT = "examples/triad"
T = 16

(GRASS, TALL, PATH, WATER, TREE, ROCK, DUNE, SAND, PLANK, FLOWER,
 SIGN, WALL, ROOF, DEAD, REED, MAT) = range(16)
BLDG = 100                      # grid marker: a building piece (see BUILDINGS)
BLOCKED = {WATER, TREE, ROCK, DUNE, SIGN, WALL, ROOF, DEAD}

GR = (116, 180, 96)             # grass base
SA = (226, 204, 150)            # sand base
PA = (210, 190, 140)            # path base
PA_SAND = (184, 150, 106)       # packed-earth path on sand maps
DRY = (168, 170, 92)            # dry scrub grass on sand maps
WA = (72, 132, 206)             # water base
WATER_FRAMES, WATER_MS = 3, 320

# Terrain groups for autotiling: a cell only grows an edge where its
# neighbour is outside its group (planks continue paths; reeds/planks
# sit in water without a shoreline).
EDGE_GROUP = {PATH: {PATH, PLANK, MAT}, WATER: {WATER, REED, PLANK}}

# Building styles: roof colour and which wall pieces to use.
STYLES = {"heal": (196, 74, 64), "shop": (70, 110, 190),
          "house": (96, 140, 84), "desert": (196, 128, 70)}
WALL_ROW = ("wall_l", "door", "window", "window_r")
ROOF_ROWS = (("roof_tl", "roof_t", "roof_t", "roof_tr"),
             ("roof_bl", "roof_b", "roof_b", "roof_br"))


class Tileset:
    """Collects the tiles the maps actually use (base tiles, autotiled
    edge variants, water frames, building pieces), assigns ids in order,
    and writes tiles.png + tiles.tsx once every map is built."""

    COLS = 16

    def __init__(self):
        self.keys: list = []
        self.index: dict = {}
        self.blocked: set = set()
        self.grass: set = set()
        self.anim: dict = {}                     # id -> [frame ids]

    def id(self, key, *, blocked=False, grass=False) -> int:
        if key not in self.index:
            self.index[key] = len(self.keys)
            self.keys.append(key)
        i = self.index[key]
        if blocked:
            self.blocked.add(i)
        if grass:
            self.grass.add(i)
        return i

    # ── painting ─────────────────────────────────────────────────────
    def _base(self, s, name, ground):
        {GRASS: lambda: art.grass(s, GR, seed=GRASS),
         TALL: lambda: art.tall_grass(s, DRY if ground == SAND else GR,
                                      seed=TALL),
         PATH: lambda: art.path(s, _path_col(ground), seed=PATH),
         WATER: lambda: art.water_frame(s, WA, 0),
         TREE: lambda: art.tree(s, GR, seed=TREE, leaf=(58, 132, 64)),
         ROCK: lambda: art.rock(s, SA, seed=ROCK),
         DUNE: lambda: art.dune(s, SA, seed=DUNE),
         SAND: lambda: art.sand(s, SA, seed=SAND),
         PLANK: lambda: art.plank(s, base=(188, 148, 100)),
         FLOWER: lambda: art.flower(s, GR, seed=FLOWER),
         SIGN: lambda: self._sign(s, ground),
         DEAD: lambda: art.dead_tree(s, SA, seed=DEAD),
         REED: lambda: art.reed(s, (96, 156, 170), seed=REED),
         MAT: lambda: art.mat(s, PA, color=(120, 96, 150))}[name]()

    @staticmethod
    def _sign(s, ground):
        """A sign standing on the map's ground (grass, sand or a pier)."""
        if ground == GRASS:
            art.sign(s, GR, seed=SIGN)
            return
        if ground == SAND:
            art.sand(s, SA, seed=SAND)
        else:
            art.plank(s, base=(188, 148, 100))
        tmp = pygame.Surface((T, T))
        art.sign(tmp, GR, seed=SIGN)
        for r in ((2, 2, 12, 7), (7, 9, 2, 6)):     # board and post
            s.blit(tmp, r[:2], r)

    def _paint(self, s, key):
        kind = key[0]
        if kind == "base":
            self._base(s, key[1], key[2])
        elif kind == "edge":
            _, terrain, ground, mask, frame = key
            inner = pygame.Surface((T, T))
            if terrain == WATER:
                art.water_frame(inner, WA, frame)
            else:
                art.path(inner, _path_col(ground), seed=PATH)
            outer = pygame.Surface((T, T))
            if ground == GRASS:
                art.grass(outer, GR, seed=GRASS)
            else:
                art.sand(outer, SA, seed=SAND)
            if terrain == WATER:
                art.blend_edges(s, inner, outer, mask, depth=(2, 4),
                                foam=(222, 238, 250))
            else:
                art.blend_edges(s, inner, outer, mask, depth=(1, 3),
                                rim=art.shade(_path_col(ground), -0.22))
        elif kind == "bldg":
            _, style, part = key
            art.building_piece(s, part, roof=STYLES[style])

    def write(self, out: str) -> None:
        n = len(self.keys)
        rows = -(-n // self.COLS)
        sheet = pygame.Surface((self.COLS * T, rows * T))
        for i, key in enumerate(self.keys):
            cell = sheet.subsurface(((i % self.COLS) * T, (i // self.COLS) * T,
                                     T, T))
            self._paint(cell, key)
        pygame.image.save(sheet, f"{out}/tiles.png")
        tiles = []
        for i in range(n):
            props = []
            if i in self.blocked:
                props.append('<property name="blocked" type="bool" value="true"/>')
            if i in self.grass:
                props.append('<property name="grass" type="bool" value="true"/>')
            anim = self.anim.get(i)
            if not props and not anim:
                continue
            body = (f"<properties>{''.join(props)}</properties>" if props else "")
            if anim:
                body += "<animation>" + "".join(
                    f'<frame tileid="{f}" duration="{WATER_MS}"/>'
                    for f in anim) + "</animation>"
            tiles.append(f'  <tile id="{i}">{body}</tile>')
        open(f"{out}/tiles.tsx", "w").write(
            f'<?xml version="1.0" encoding="UTF-8"?>\n'
            f'<tileset version="1.10" name="triad" tilewidth="{T}"'
            f' tileheight="{T}" tilecount="{n}" columns="{self.COLS}">\n'
            f' <image source="tiles.png" width="{self.COLS * T}"'
            f' height="{rows * T}"/>\n' + "\n".join(tiles) + "\n</tileset>\n")


def _path_col(ground):
    return PA_SAND if ground == SAND else PA


TILES = Tileset()


def _mask(grid, x, y, group) -> int:
    """Side bits where the neighbour leaves `group`, plus diagonal-only
    corner bits. Off-map neighbours count as inside (no edge at borders)."""
    h, w = len(grid), len(grid[0])

    def out(xx, yy):
        return 0 <= xx < w and 0 <= yy < h and grid[yy][xx] not in group

    m = 0
    for bit, dx, dy in ((art.N, 0, -1), (art.E, 1, 0),
                        (art.S_, 0, 1), (art.W, -1, 0)):
        if out(x + dx, y + dy):
            m |= bit
    for bit, dx, dy, a, b in ((art.NE, 1, -1, art.N, art.E),
                              (art.SE, 1, 1, art.S_, art.E),
                              (art.SW, -1, 1, art.S_, art.W),
                              (art.NW, -1, -1, art.N, art.W)):
        if not (m & a) and not (m & b) and out(x + dx, y + dy):
            m |= bit
    return m


def resolve(grid, x, y, ground, buildings) -> int:
    """Tile id for one cell: autotiled edges for path/water, building
    pieces for BLDG cells, the plain tile otherwise."""
    c = grid[y][x]
    if c == BLDG:
        style, part = buildings[(x, y)]
        return TILES.id(("bldg", style, part), blocked=True)
    if c in EDGE_GROUP and ground != c:
        mask = _mask(grid, x, y, EDGE_GROUP[c])
        if c == WATER:
            g_ = ground if mask else None
            frames = [TILES.id(("edge", WATER, g_, mask, f), blocked=True)
                      for f in range(WATER_FRAMES)]
            TILES.anim[frames[0]] = frames
            return frames[0]
        if mask:
            return TILES.id(("edge", c, ground, mask, 0))
    if c == WATER:                               # open water: animate it
        frames = [TILES.id(("edge", WATER, None, 0, f), blocked=True)
                  for f in range(WATER_FRAMES)]
        TILES.anim[frames[0]] = frames
        return frames[0]
    if c != SIGN:
        ground = GRASS if c in (TREE, FLOWER) else SAND \
            if c in (ROCK, DUNE, SAND, DEAD) else ground \
            if c in (TALL, PATH) else None
    return TILES.id(("base", c, ground), blocked=c in BLOCKED,
                    grass=c in (TALL, REED))


def make_sprites() -> None:
    pygame.image.save(art.character_sheet(
        skin=(240, 206, 168), hair=(40, 36, 44),
        shirt=(178, 70, 90), pants=(56, 60, 86)), f"{OUT}/player.png")
    pygame.image.save(art.character_sheet(
        skin=(226, 186, 148), hair=(110, 78, 50),
        shirt=(84, 130, 96), pants=(74, 70, 64)), f"{OUT}/npc.png")
    import make_npc_sheets
    make_npc_sheets.main(OUT)


def tmx(name, grid, objects, map_props=None, *, ground=GRASS,
        buildings=None) -> None:
    h, w = len(grid), len(grid[0])
    buildings = buildings or {}
    ids = [[resolve(grid, x, y, ground, buildings) for x in range(w)]
           for y in range(h)]
    csv = ",\n".join(",".join(str(c + 1) for c in row) for row in ids)
    mp = ""
    if map_props:
        mp = (" <properties>" + "".join(
            f'<property name="{k}"'
            + (f' type="int" value="{v}"/>' if isinstance(v, int)
               else f' value="{v}"/>') for k, v in map_props.items())
            + "</properties>\n")
    objs = []
    for i, (oname, tx, ty, props) in enumerate(objects, 1):
        ps = "".join(
            f'<property name="{k}"'
            + (f' type="int" value="{v}"' if isinstance(v, int) and not isinstance(v, bool)
               else f' type="bool" value="{str(v).lower()}"' if isinstance(v, bool)
               else f' value="{v}"') + "/>"
            for k, v in props.items())
        objs.append(f'  <object id="{i}" name="{oname}" x="{tx*T}" y="{ty*T}"'
                    f' width="{T}" height="{T}"><properties>{ps}</properties>'
                    f'</object>')
    open(f"{OUT}/maps/{name}.tmx", "w").write(
        f'<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<map version="1.10" orientation="orthogonal" renderorder="right-down"'
        f' width="{w}" height="{h}" tilewidth="{T}" tileheight="{T}"'
        f' infinite="0" nextobjectid="99">\n{mp}'
        f' <tileset firstgid="1" source="../tiles.tsx"/>\n'
        f' <layer id="1" name="ground" width="{w}" height="{h}">\n'
        f'  <data encoding="csv">\n{csv}\n</data>\n </layer>\n'
        f' <objectgroup id="2" name="objects">\n' + "\n".join(objs) +
        f'\n </objectgroup>\n</map>\n')


def base(w, h, fill, border):
    g = [[fill] * w for _ in range(h)]
    for x in range(w):
        g[0][x] = g[h - 1][x] = border
    for y in range(h):
        g[y][0] = g[y][w - 1] = border
    return g


def house(g, x, y, buildings=None, style="house"):
    """A 4x3 building: two roof rows (y-1, y) over a wall row (y+1) with a
    door at x+1 — where the city's NPC stands, just below it."""
    rows = ROOF_ROWS + (WALL_ROW,)
    for r, parts in enumerate(rows):
        for dx, part in enumerate(parts):
            g[y - 1 + r][x + dx] = BLDG
            if buildings is not None:
                buildings[(x + dx, y - 1 + r)] = (style, part)


# ── cities ───────────────────────────────────────────────────────────

def make_verdant() -> None:
    w, h = 22, 14
    g = base(w, h, GRASS, TREE)
    for x in range(3, 19):
        g[7][x] = PATH
    for y in range(2, 8):
        g[y][16] = g[y][17] = PATH
    g[0][16] = g[0][17] = PATH                       # north-east -> canopy
    for y in range(7, h - 1):
        g[y][5] = g[y][6] = PATH
    g[h - 1][5] = g[h - 1][6] = PATH                 # south -> mirage
    b: dict = {}
    house(g, 3, 3, b, "heal")
    house(g, 9, 3, b, "shop")
    for x, y in ((8, 10), (13, 10), (3, 9), (19, 4)):
        g[y][x] = FLOWER
    g[9][12] = SIGN
    objects = [
        ("spawn", 11, 8, {}),
        ("warp", 16, 0, {"to_map": "route_canopy", "to_x": 2, "to_y": 13,
                         "facing": "up"}),
        ("warp", 17, 0, {"to_map": "route_canopy", "to_x": 3, "to_y": 13,
                         "facing": "up"}),
        ("warp", 5, 13, {"to_map": "route_mirage", "to_x": 3, "to_y": 1,
                         "facing": "down"}),
        ("warp", 6, 13, {"to_map": "route_mirage", "to_x": 4, "to_y": 1,
                         "facing": "down"}),
        ("npc", 4, 5, {"sprite": "npc-nurse", "display": "Nurse Ivy", "facing": "down",
                       "script": "heal_verdant"}),
        ("npc", 10, 5, {"sprite": "npc-clerk", "display": "Clerk Pip", "facing": "down",
                        "script": "shop_verdant"}),
        ("npc", 14, 8, {"sprite": "npc-elder", "display": "Elder Rowan", "facing": "down",
                        "script": "rowan_hints"}),
        ("sign", 12, 9, {"dialog": "VERDANT CITY - Where the canopy"
                                   " sings.|NE: Canopy Path. S: Mirage"
                                   " Crossing."}),
        ("trainer", 18, 4, {"sprite": "npc-ace", "display": "Warden Fern", "facing": "left",
                            "sight": 3, "party": "sewaddle:9|petilil:9@oran-berry",
                            "prize": 400, "flag": "beat_fern",
                            "before": "Fern: The forest tests every"
                                      " traveler. En garde!",
                            "after": "Fern: The canopy bows to you."}),
    ]
    tmx("verdant", g, objects, ground=GRASS, buildings=b)


def make_mistral() -> None:
    w, h = 22, 14
    g = base(w, h, GRASS, WATER)
    for y in (1, 2):
        for x in range(1, w - 1):
            g[y][x] = WATER
    for x in range(3, 19):
        g[8][x] = PATH
    for y in range(8, h - 1):
        g[y][4] = g[y][5] = PATH
    g[h - 1][4] = g[h - 1][5] = PLANK                # south -> shoreline
    for y in range(3, 9):
        g[y][2] = g[y][3] = PATH
    g[3][2] = g[3][3] = PATH
    for y in range(3, 6):                            # west pier -> canopy
        pass
    g[5][1] = g[6][1] = PATH
    # west edge gap
    g[5][0] = g[6][0] = PATH
    b: dict = {}
    house(g, 8, 4, b, "heal")
    house(g, 14, 4, b, "shop")
    g[2][18] = REED; g[2][19] = REED                 # reeds in the lake
    g[9][16] = SIGN
    objects = [
        ("warp", 0, 5, {"to_map": "route_canopy", "to_x": 24, "to_y": 7,
                        "facing": "left"}),
        ("warp", 0, 6, {"to_map": "route_canopy", "to_x": 24, "to_y": 8,
                        "facing": "left"}),
        ("warp", 4, 13, {"to_map": "route_shoreline", "to_x": 4, "to_y": 1,
                         "facing": "down"}),
        ("warp", 5, 13, {"to_map": "route_shoreline", "to_x": 5, "to_y": 1,
                         "facing": "down"}),
        ("spawn", 11, 9, {}),
        ("npc", 9, 6, {"sprite": "npc-nurse", "display": "Nurse Brooke", "facing": "down",
                       "script": "heal_mistral"}),
        ("npc", 15, 6, {"sprite": "npc-clerk", "display": "Clerk Moa", "facing": "down",
                        "script": "shop_mistral"}),
        ("npc", 12, 8, {"sprite": "npc-elder", "display": "Old Salt", "facing": "down",
                        "script": "frillish_gift"}),
        ("sign", 16, 8, {"dialog": "MISTRAL CITY - The lake keeps our"
                                   " secrets.|W: Canopy Path. S: Shoreline"
                                   " Run."}),
        ("trainer", 18, 10, {"sprite": "npc-ace", "display": "Captain Gale", "facing": "left",
                             "sight": 3,
                             "party": "ducklett:12@sitrus-berry|frillish:12",
                             "prize": 600, "flag": "beat_gale",
                             "before": "Gale: Wind and water answer only"
                                       " to me!",
                             "after": "Gale: The gusts carry your name"
                                      " now."}),
    ]
    tmx("mistral", g, objects, ground=GRASS, buildings=b)


def make_duston() -> None:
    w, h = 22, 14
    g = base(w, h, SAND, ROCK)
    for x in range(3, 19):
        g[7][x] = PATH
    for y in range(1, 8):
        g[y][3] = g[y][4] = PATH
    g[0][3] = g[0][4] = PATH                         # north-west -> mirage
    for y in range(1, 8):
        g[y][17] = g[y][18] = PATH
    g[0][17] = g[0][18] = PATH                       # north-east -> shoreline
    b: dict = {}
    house(g, 7, 3, b, "heal")
    house(g, 13, 3, b, "shop")
    for x, y in ((6, 10), (15, 10), (10, 11)):
        g[y][x] = DEAD
    g[9][9] = SIGN
    g[10][11] = MAT                                  # the champion's mat
    objects = [
        ("warp", 3, 0, {"to_map": "route_mirage", "to_x": 22, "to_y": 14,
                        "facing": "up"}),
        ("warp", 4, 0, {"to_map": "route_mirage", "to_x": 23, "to_y": 14,
                        "facing": "up"}),
        ("warp", 17, 0, {"to_map": "route_shoreline", "to_x": 13, "to_y": 16,
                         "facing": "up"}),
        ("warp", 18, 0, {"to_map": "route_shoreline", "to_x": 14, "to_y": 16,
                         "facing": "up"}),
        ("spawn", 11, 8, {}),
        ("npc", 8, 5, {"sprite": "npc-nurse", "display": "Nurse Opal", "facing": "down",
                       "script": "heal_duston"}),
        ("npc", 14, 5, {"sprite": "npc-clerk", "display": "Clerk Rye", "facing": "down",
                        "script": "shop_duston"}),
        ("npc", 11, 9, {"sprite": "npc-ace", "display": "Sheriff Cinder", "facing": "down",
                        "script": "sheriff_cinder"}),
        ("sign", 9, 9, {"dialog": "DUSTON CITY - Last law before the"
                                  " badlands.|NW: Mirage Crossing. NE:"
                                  " Shoreline Run."}),
    ]
    tmx("duston", g, objects, ground=SAND, buildings=b)


# ── routes ───────────────────────────────────────────────────────────

def make_route_canopy() -> None:
    """Forest switchbacks: tall grass pockets, two trainers, an item."""
    w, h = 26, 15
    g = base(w, h, GRASS, TREE)
    g[h - 1][2] = g[h - 1][3] = PATH                 # south -> verdant
    g[7][w - 1] = g[8][w - 1] = PATH                 # east -> mistral
    for y in range(7, h - 1):
        g[y][2] = g[y][3] = PATH
    for x in range(2, 12):
        g[7][x] = g[8][x] = PATH
    for y in range(3, 9):
        g[y][11] = g[y][12] = PATH
    for x in range(11, 25):
        g[3][x] = g[4][x] = PATH
    for y in range(3, 9):
        g[y][23] = g[y][24] = PATH
    for x in range(23, 26):
        g[7][x] = g[8][x] = PATH
    for yy in range(5, 7):
        for xx in range(4, 10):
            g[yy][xx] = TALL
    for yy in range(9, 12):
        for xx in range(14, 21):
            g[yy][xx] = TALL
    for x, y in ((7, 3), (16, 6), (20, 12), (6, 12)):
        g[y][x] = TREE
    g[10][6] = FLOWER
    objects = [
        ("warp", 2, 14, {"to_map": "verdant", "to_x": 16, "to_y": 1,
                         "facing": "down"}),
        ("warp", 3, 14, {"to_map": "verdant", "to_x": 17, "to_y": 1,
                         "facing": "down"}),
        ("warp", 25, 7, {"to_map": "mistral", "to_x": 1, "to_y": 5,
                         "facing": "right"}),
        ("warp", 25, 8, {"to_map": "mistral", "to_x": 1, "to_y": 6,
                         "facing": "right"}),
        ("spawn", 2, 13, {}),
        ("sign", 12, 5, {"dialog": "CANOPY PATH - Watch for falling"
                                   " caterpillars."}),
        ("trigger", 6, 10, {"script": "canopy_item",
                            "unless_flag": "got_canopy_potion"}),
        ("trainer", 8, 5, {"sprite": "npc-bug", "display": "Bug Catcher Nino", "facing": "down",
                           "sight": 2, "party": "sewaddle:8|venipede:8",
                           "prize": 160, "flag": "beat_nino",
                           "before": "Nino: My bugs never bug out!",
                           "after": "Nino: Back to the long grass..."}),
        ("trainer", 18, 4, {"sprite": "npc-lass", "display": "Pokefan Lila", "facing": "down",
                            "sight": 3, "party": "lillipup:10@oran-berry",
                            "prize": 240, "flag": "beat_lila",
                            "before": "Lila: My precious pup is"
                                      " undefeated!",
                            "after": "Lila: Such good sportsmanship!"}),
    ]
    tmx("route_canopy", g, objects, ground=GRASS)


def make_route_shoreline() -> None:
    """Rain-soaked piers over the lake: fishermen and water spawns."""
    w, h = 18, 17
    g = base(w, h, WATER, WATER)
    g[1][4] = g[1][5] = PLANK                        # north -> mistral
    g[h - 1][13] = g[h - 1][14] = PLANK              # south -> duston
    for y in range(1, 8):
        g[y][4] = g[y][5] = PLANK
    for x in range(4, 14):
        g[7][x] = g[8][x] = PLANK
    for y in range(8, 16):
        g[y][13] = g[y][14] = PLANK
    for yy in range(5, 7):
        for xx in (2, 3):
            g[yy][xx] = REED
    for yy in (10, 11):
        for xx in (15, 16):
            g[yy][xx] = REED
    for yy in (12, 13):
        for xx in (11, 12):
            g[yy][xx] = REED
    g[6][7] = SIGN
    objects = [
        ("warp", 4, 0, {"to_map": "mistral", "to_x": 4, "to_y": 12,
                        "facing": "up"}),
        ("warp", 5, 0, {"to_map": "mistral", "to_x": 5, "to_y": 12,
                        "facing": "up"}),
        ("warp", 13, 16, {"to_map": "duston", "to_x": 17, "to_y": 1,
                          "facing": "down"}),
        ("warp", 14, 16, {"to_map": "duston", "to_x": 18, "to_y": 1,
                          "facing": "down"}),
        ("spawn", 4, 2, {}),
        ("sign", 7, 6, {"dialog": "SHORELINE RUN - It always rains on the"
                                  " run."}),
        ("trainer", 8, 6, {"sprite": "npc-fisher", "display": "Fisherman Wade", "facing": "down",
                           "sight": 2, "party": "basculin:11",
                           "prize": 280, "flag": "beat_wade",
                           "before": "Wade: Fresh catch, coming right up!",
                           "after": "Wade: Slippery one, you are."}),
        ("trainer", 13, 11, {"sprite": "npc-fisher", "display": "Fisherman Otto", "facing": "up",
                             "sight": 3, "party": "tympole:10|tympole:11",
                             "prize": 260, "flag": "beat_otto",
                             "before": "Otto: The rain doubles my"
                                       " tadpoles' fun!",
                             "after": "Otto: Even swift swimmers sink."}),
    ]
    tmx("route_shoreline", g, objects,
        {"weather": "rain", "battle_bg": "water"}, ground=WATER)


def make_route_mirage() -> None:
    """A sandstorm-scoured rock maze; the ranger clears out after you
    defeat Warden Fern."""
    w, h = 26, 16
    g = base(w, h, SAND, ROCK)
    g[0][3] = g[0][4] = PATH                         # north -> verdant
    g[h - 1][22] = g[h - 1][23] = PATH               # south-east -> duston
    for y in range(0, 6):
        g[y][3] = g[y][4] = PATH
    for x in range(3, 13):
        g[5][x] = g[6][x] = PATH
    for y in range(5, 11):
        g[y][11] = g[y][12] = PATH
    for x in range(11, 23):
        g[9][x] = g[10][x] = PATH
    for y in range(9, h - 1):
        g[y][22] = g[y][23] = PATH
    for yy in (3, 4):
        for xx in range(7, 11):
            g[yy][xx] = TALL
    for yy in (12, 13):
        for xx in range(15, 20):
            g[yy][xx] = TALL
    for x, y in ((8, 8), (15, 7), (18, 6), (6, 12), (20, 12), (14, 3)):
        g[y][x] = DUNE
    for x, y in ((10, 12), (17, 4)):
        g[y][x] = DEAD
    g[8][13] = SIGN
    objects = [
        ("warp", 3, 0, {"to_map": "verdant", "to_x": 5, "to_y": 12,
                        "facing": "up"}),
        ("warp", 4, 0, {"to_map": "verdant", "to_x": 6, "to_y": 12,
                        "facing": "up"}),
        ("warp", 22, 15, {"to_map": "duston", "to_x": 3, "to_y": 1,
                          "facing": "down"}),
        ("warp", 23, 15, {"to_map": "duston", "to_x": 4, "to_y": 1,
                          "facing": "down"}),
        ("spawn", 3, 2, {}),
        ("sign", 13, 7, {"dialog": "MIRAGE CROSSING - If you can read"
                                   " this, it's not a mirage."}),
        ("npc", 3, 5, {"sprite": "npc-ranger", "display": "Ranger Dune", "facing": "up",
                       "visible_unless": "beat_fern",
                       "dialog": "Ranger Dune: Storm's too fierce for"
                                 " rookies.|Prove yourself to Warden Fern"
                                 " first."}),
        ("trainer", 12, 8, {"sprite": "npc-hiker", "display": "Hiker Bram", "facing": "down",
                            "sight": 2,
                            "party": "roggenrola:11@oran-berry|drilbur:11",
                            "prize": 320, "flag": "beat_bram",
                            "before": "Bram: These rocks LOVE a"
                                      " sandstorm!",
                            "after": "Bram: Solid as a... well, you"
                                     " know."}),
        ("trainer", 20, 10, {"sprite": "npc-backpacker", "display": "Backpacker Sage", "facing": "left",
                             "sight": 3, "party": "sandile:12",
                             "prize": 300, "flag": "beat_sage",
                             "before": "Sage: I crossed three deserts"
                                       " for this!",
                             "after": "Sage: Four deserts next time."}),
    ]
    tmx("route_mirage", g, objects, {"weather": "sandstorm",
                                     "encounter_chance": 6}, ground=SAND)


def make_data() -> None:
    json.dump({
        "engine_version": "1.0",
        "name": "Triad (showcase region)",
        "start": {"map": "verdant", "facing": "down"},
        "starter": {"species": "tepig", "level": 12,
                    "moves": ["ember", "tackle", "defense-curl"]},
        "bag": {"potion": 4, "poke-ball": 8},
        "money": 2000,
        "features": {"encounters": True, "trainers": True,
                     "experience": True, "evolution": True,
                     "move_replacement": True, "running": True,
                     "menu_party": True, "menu_bag": True, "saving": True},
        "settings": {"encounter_chance": 9},
        "dex": ["tepig", "pignite", "emboar", "sewaddle", "venipede",
                "petilil", "lillipup", "pidove", "ducklett", "frillish",
                "basculin", "tympole", "sandile", "dwebble", "darumaka",
                "roggenrola", "drilbur", "trapinch", "maractus"],
    }, open(f"{OUT}/game.json", "w"), indent=2)

    heal = lambda who, line2: [  # noqa: E731
        {"say": f"{who}: Let's get that team rested."},
        {"heal": True},
        {"say": f"{who}: {line2}"}]
    json.dump({
        "heal_verdant": heal("Nurse Ivy", "Green and growing again!"),
        "heal_mistral": heal("Nurse Brooke", "Fresh as lake mist!"),
        "heal_duston": heal("Nurse Opal", "Tough as desert glass!"),
        "shop_verdant": [
            {"say": "Pip: Basics for the canopy, cheap and cheerful."},
            {"shop": {"items": ["potion", "poke-ball", "antidote"]}},
        ],
        "shop_mistral": [
            {"say": "Moa: Imports! Only the good stuff."},
            {"shop": {"items": ["super-potion", "great-ball", "awakening"],
                      "prices": {"great-ball": 500}}},
        ],
        "shop_duston": [
            {"say": "Rye: Storm gear and stronger medicine."},
            {"shop": {"items": ["super-potion", "great-ball", "revive",
                                "paralyze-heal"]}},
        ],
        "rowan_hints": [
            {"if_flag": "finished_triad",
             "then": [{"say": "Rowan: Champion of the Triad! The three"
                              " roads remember you."}],
             "else": [{"say": "Rowan: Three cities, three roads, three"
                              " wardens.|Beat Fern and Gale, then face the"
                              " Sheriff in Duston."}]},
        ],
        "canopy_item": [
            {"say": "There's a Super Potion tucked in the roots!"},
            {"give_item": {"item": "super-potion", "qty": 1}},
            {"set_flag": "got_canopy_potion"},
        ],
        "frillish_gift": [
            {"if_flag": "took_frillish",
             "then": [{"say": "Old Salt: How fares the little drifter?"}],
             "else": [
                {"say": "Old Salt: This Frillish followed my boat home."},
                {"choice": {"prompt": "Take the Frillish?",
                            "options": [
                                {"label": "Yes", "then": [
                                    {"give_pokemon": {"species": "frillish",
                                                      "level": 10}},
                                    {"set_flag": "took_frillish"},
                                    {"say": "You received a Frillish!"}]},
                                {"label": "No", "then": [
                                    {"say": "Old Salt: Suit yourself."
                                            " It'll keep drifting."}]}]}}]},
        ],
        "sheriff_cinder": [
            {"if_flag": "finished_triad",
             "then": [{"say": "Cinder: This town's in good hands,"
                              " Champion."}],
             "else": [
                {"if_flag": "beat_fern",
                 "then": [
                    {"if_flag": "beat_gale",
                     "then": [
                        {"say": "Cinder: Fern's woods. Gale's waters."
                                "|Now face Duston's fire!"},
                        {"battle": {"trainer": "Sheriff Cinder",
                                    "party": "sandile:13@focus-sash|"
                                             "dwebble:13|"
                                             "darumaka:13@oran-berry",
                                    "prize": 1500, "flag": "beat_cinder"}},
                        {"say": "Cinder: The Triad has a new"
                                " Champion!"},
                        {"give_money": 1000},
                        {"set_flag": "finished_triad"}],
                     "else": [{"say": "Cinder: Gale still rules the lake."
                                      " Come back stronger."}]}],
                 "else": [{"say": "Cinder: Start with Warden Fern in"
                                  " Verdant. Then we'll talk."}]}]},
        ],
    }, open(f"{OUT}/scripts.json", "w"), indent=1)

    json.dump({
        "route_canopy": [
            {"species": "sewaddle", "min": 7, "max": 9, "weight": 35},
            {"species": "venipede", "min": 7, "max": 9, "weight": 25},
            {"species": "petilil", "min": 8, "max": 10, "weight": 20},
            {"species": "pidove", "min": 7, "max": 10, "weight": 20},
        ],
        "route_shoreline": [
            {"species": "tympole", "min": 9, "max": 11, "weight": 45},
            {"species": "basculin", "min": 10, "max": 12, "weight": 30},
            {"species": "ducklett", "min": 9, "max": 11, "weight": 25},
        ],
        "route_mirage": [
            {"species": "sandile", "min": 10, "max": 12, "weight": 30},
            {"species": "dwebble", "min": 10, "max": 12, "weight": 30},
            {"species": "trapinch", "min": 10, "max": 12, "weight": 25},
            {"species": "maractus", "min": 11, "max": 13, "weight": 15},
        ],
    }, open(f"{OUT}/encounters.json", "w"), indent=1)


def main() -> None:
    pygame.init()
    pygame.display.set_mode((32, 32))
    os.makedirs(f"{OUT}/maps", exist_ok=True)
    make_sprites()
    make_verdant()
    make_mistral()
    make_duston()
    make_route_canopy()
    make_route_shoreline()
    make_route_mirage()
    make_data()
    TILES.write(OUT)
    print(len(TILES.keys), "tiles")
    print("showcase region written to", OUT)


if __name__ == "__main__":
    main()
