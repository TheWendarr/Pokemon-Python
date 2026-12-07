"""Procedural pixel art for props, interiors and buildings.

Builds on pkmn/kit/art.py: the same 16x16 tile grid, shading helpers and
walk-cycle characters, plus terrain details (peat bog, glowcaps, salt
flats, sea cliffs, sunken roofs, a mine), interiors, building styles
(STYLES; a game can add its own), character accessories (coats, caps,
hoods, braids, glasses, lanterns, miner's helmets) and sleeping figures.
These were first drawn for Velmire; pkmn/kit/looks.py names them as
tiles.

Every painter takes a 16x16 surface `s` and fills it completely.
"""
from __future__ import annotations

import math
import random

import pygame

from . import art
from .art import FH, FW, OUTLINE, T, shade

# ── palette ──────────────────────────────────────────────────────────
PEAT = (98, 80, 62)
BOG = (62, 86, 72)
SEA = (58, 110, 164)
MOSS = (70, 116, 98)
GRASS = (108, 156, 94)
SALT = (232, 229, 220)
SAND = (214, 196, 154)
ROCK = (132, 120, 112)
CAVE = (98, 90, 96)
CAVE_WALL = (66, 58, 70)
COBBLE = (150, 146, 140)
DIRT = (172, 146, 108)
WOOD = (150, 108, 70)
FLOOR = (196, 160, 116)
PLASTER = (232, 222, 204)


def rng(seed):
    return random.Random(seed)


def noise(s, base, amt=0.10, n=40, seed=1, area=(0, 0, T, T)):
    """Fill with `base` and scatter lighter/darker pixels."""
    x0, y0, w, h = area
    s.fill(base, area)
    r = rng(seed)
    for _ in range(n):
        c = shade(base, amt if r.random() < 0.5 else -amt)
        s.set_at((x0 + r.randrange(w), y0 + r.randrange(h)), c)


def blit_on(s, under, painter, *a, **k):
    """Paint `under` (a ground painter) then `painter` on a transparent
    layer over it, so decorations sit on any ground."""
    under(s)
    top = pygame.Surface((T, T), pygame.SRCALPHA)
    painter(top, *a, **k)
    s.blit(top, (0, 0))


# ── ground ───────────────────────────────────────────────────────────

def peat(s, seed=11):
    noise(s, PEAT, 0.12, 46, seed)
    r = rng(seed + 1)
    for _ in range(5):                                   # moss tufts
        x, y = r.randrange(1, T - 2), r.randrange(1, T - 2)
        s.set_at((x, y), (96, 120, 70))
        s.set_at((x + 1, y), (82, 104, 62))


def moss(s, seed=12):
    noise(s, MOSS, 0.12, 40, seed)
    r = rng(seed + 3)
    for _ in range(3):                                   # glowing spores
        s.set_at((r.randrange(T), r.randrange(T)), (150, 230, 206))


def grass(s, seed=13):
    art.grass(s, GRASS, seed=seed)


def salt(s, seed=14):
    """Salt crust with a network of hexagonal cracks."""
    s.fill(SALT)
    crack = shade(SALT, -0.12)
    for (x0, y0, x1, y1) in ((0, 5, 5, 3), (5, 3, 10, 6), (10, 6, 15, 4),
                             (5, 3, 6, 0), (10, 6, 9, 11), (9, 11, 3, 12),
                             (3, 12, 0, 10), (9, 11, 14, 13), (14, 13, 15, 15),
                             (3, 12, 4, 15)):
        pygame.draw.line(s, crack, (x0, y0), (x1, y1))
    r = rng(seed)
    for _ in range(10):
        s.set_at((r.randrange(T), r.randrange(T)), (255, 255, 255))


def sand(s, seed=15):
    art.sand(s, SAND, seed=seed)


def cobble(s, seed=16):
    """Town cobblestones."""
    s.fill(shade(COBBLE, -0.25))
    r = rng(seed)
    for row in range(4):
        off = (row % 2) * 2
        for col in range(-1, 4):
            x, y = col * 4 + off, row * 4
            c = shade(COBBLE, r.uniform(-0.08, 0.10))
            pygame.draw.rect(s, c, (x + 1, y + 1, 3, 3))
            s.set_at((x + 1, y + 1), shade(c, 0.25))


def dirt(s, seed=17):
    art.path(s, DIRT, seed=seed)


def cave_floor(s, seed=18):
    noise(s, CAVE, 0.10, 36, seed)
    r = rng(seed + 2)
    for _ in range(3):
        x, y = r.randrange(1, T - 2), r.randrange(1, T - 2)
        s.set_at((x, y), shade(CAVE, -0.3))
        s.set_at((x + 1, y), shade(CAVE, 0.18))


def floor_wood(s, seed=19, base=FLOOR):
    s.fill(base)
    for y in (3, 7, 11, 15):
        pygame.draw.line(s, shade(base, -0.18), (0, y), (T - 1, y))
    r = rng(seed)
    for y in (0, 4, 8, 12):
        x = r.randrange(2, T - 2)
        s.set_at((x, y + 1), shade(base, -0.18))
        s.set_at((x, y + 2), shade(base, -0.18))
        s.fill(shade(base, 0.10), (0, y, T, 1))


def floor_tile(s, a=(226, 226, 232), b=(196, 204, 214)):
    """Clinic checker tiles."""
    for y in range(0, T, 8):
        for x in range(0, T, 8):
            s.fill(a if (x + y) % 16 == 0 else b, (x, y, 8, 8))
    for i in (0, 8):
        pygame.draw.line(s, shade(b, -0.12), (0, i), (T - 1, i))
        pygame.draw.line(s, shade(b, -0.12), (i, 0), (i, T - 1))


def floor_stone(s, seed=20, base=(150, 148, 156)):
    """Chapel flagstones."""
    s.fill(shade(base, -0.28))
    r = rng(seed)
    for (x, y, w, h) in ((0, 0, 7, 7), (8, 0, 8, 5), (8, 6, 8, 5),
                         (0, 8, 7, 8), (8, 12, 8, 4)):
        c = shade(base, r.uniform(-0.06, 0.08))
        pygame.draw.rect(s, c, (x, y, w - 1, h - 1))
        s.fill(shade(c, 0.2), (x, y, w - 1, 1))


# ── water (animated) ─────────────────────────────────────────────────

def water(s, phase=0, base=SEA, seed=4):
    art.water_frame(s, base, phase, seed=seed)


def bog_water(s, phase=0):
    art.water_frame(s, BOG, phase, seed=9)
    r = rng(30 + phase)
    for _ in range(3):                                  # floating peat flecks
        s.set_at((r.randrange(T), r.randrange(T)), shade(PEAT, -0.1))


def lily(s, phase=0):
    bog_water(s, phase)
    pygame.draw.ellipse(s, (72, 128, 66), (3, 5, 10, 7))
    pygame.draw.ellipse(s, (96, 156, 82), (4, 5, 8, 5))
    pygame.draw.line(s, BOG, (8, 8), (11, 6))
    s.set_at((6, 6), (236, 214, 226))


def waterfall(s, phase=0, base=SEA):
    """A curtain of falling water; the streaks scroll down per phase."""
    s.fill(shade(base, 0.10))
    for x in range(T):
        for y in range(T):
            k = (y - phase * 5 + (x * 7) % 5) % 8
            if k < 2:
                s.set_at((x, y), shade(base, 0.55))
            elif k < 3:
                s.set_at((x, y), shade(base, 0.30))
    for x in (2, 7, 12):
        pygame.draw.line(s, shade(base, -0.12), (x, 0), (x, T - 1))


def sea_rock(s, phase=0):
    water(s, phase)
    pygame.draw.ellipse(s, OUTLINE, (2, 3, 12, 11))
    pygame.draw.ellipse(s, ROCK, (3, 4, 10, 9))
    pygame.draw.ellipse(s, shade(ROCK, 0.22), (4, 4, 6, 4))
    pygame.draw.line(s, (230, 240, 250), (2, 12), (13, 12))   # foam


# ── vegetation ───────────────────────────────────────────────────────

def sedge(s, seed=21):
    """Bog tall grass (wild encounters)."""
    peat(s, seed)
    r = rng(seed)
    for i in range(9):
        x = 1 + i * 2 % 15
        h = r.randrange(6, 12)
        c = (118, 140, 76) if i % 2 else (92, 118, 64)
        pygame.draw.line(s, c, (x, T - 1), (x + r.choice((-1, 0, 1)), T - h))
        s.set_at((x, T - h), shade(c, 0.3))


def glowgrass(s, seed=22):
    """Glowcap wood tall grass with luminous tips."""
    moss(s, seed)
    r = rng(seed)
    for i in range(8):
        x = 1 + (i * 5) % 15
        h = r.randrange(6, 12)
        pygame.draw.line(s, OUTLINE, (x + 1, T - 1), (x + 1, T - h + 1))
        pygame.draw.line(s, (96, 170, 140), (x, T - 1), (x, T - h))
        s.set_at((x, T - h), (190, 255, 236))
        s.set_at((x, T - h + 1), (140, 230, 206))


def salt_grass(s, seed=23):
    salt(s, seed)
    r = rng(seed)
    for i in range(9):
        x = (i * 7) % 15 + 1
        h = r.randrange(5, 11)
        c = (196, 182, 120) if i % 2 else (170, 156, 98)
        pygame.draw.line(s, c, (x, T - 1), (x + r.choice((-1, 1)), T - h))


def beach_grass(s, seed=24):
    sand(s, seed)
    r = rng(seed)
    for i in range(9):
        x = (i * 5) % 15 + 1
        h = r.randrange(5, 11)
        pygame.draw.line(s, (124, 150, 86), (x, T - 1), (x + r.choice((-1, 1)), T - h))


def tall_grass(s, seed=25):
    art.tall_grass(s, GRASS, seed=seed)


def cattail(s, seed=26):
    peat(s, seed)
    for x, h in ((4, 12), (8, 14), (12, 11)):
        pygame.draw.line(s, (90, 120, 64), (x, T - 1), (x, T - h))
        pygame.draw.rect(s, (110, 72, 48), (x - 1, T - h, 3, 5))
        s.set_at((x - 1, T - h), (140, 96, 62))


def conifer(s, ground, dark=(40, 84, 70), seed=27):
    """A dark spruce: the wall of the glowcap wood and the bog's edge."""
    ground(s)
    pygame.draw.polygon(s, OUTLINE, [(8, 0), (15, 12), (1, 12)])
    for y0, half in ((1, 3), (4, 5), (7, 7)):
        pygame.draw.polygon(s, dark, [(8, y0), (8 + half, y0 + 5), (8 - half, y0 + 5)])
        pygame.draw.line(s, shade(dark, 0.25), (8, y0 + 1), (8 - half + 1, y0 + 5))
    s.fill((92, 66, 44), (7, 12, 2, 3))
    s.fill(OUTLINE, (6, 15, 4, 1))


def broadleaf(s, ground, leaf=(62, 120, 72), seed=28):
    ground(s)
    art_tree = pygame.Surface((T, T), pygame.SRCALPHA)
    pygame.draw.circle(art_tree, OUTLINE, (8, 7), 7)
    pygame.draw.circle(art_tree, leaf, (8, 7), 6)
    pygame.draw.circle(art_tree, shade(leaf, 0.2), (6, 5), 3)
    r = rng(seed)
    for _ in range(8):
        art_tree.set_at((r.randrange(3, 13), r.randrange(2, 12)), shade(leaf, -0.25))
    art_tree.fill((110, 78, 48), (7, 12, 2, 3))
    s.blit(art_tree, (0, 0))


def glowcap(s, phase=0, ground=moss):
    """A giant glowing mushroom (blocked); its cap pulses (animated)."""
    ground(s)
    glow = ((120, 214, 200), (150, 236, 220), (188, 250, 236))[phase % 3]
    pygame.draw.rect(s, OUTLINE, (6, 8, 4, 8))
    pygame.draw.rect(s, (222, 214, 196), (7, 8, 2, 7))
    pygame.draw.ellipse(s, OUTLINE, (0, 1, 16, 10))
    pygame.draw.ellipse(s, (54, 120, 140), (1, 2, 14, 8))
    pygame.draw.ellipse(s, glow, (3, 2, 10, 4))
    for x, y in ((4, 6), (9, 7), (12, 5)):
        s.set_at((x, y), glow)


def small_caps(s, seed=29):
    """A cluster of little glowcaps on moss (walkable decoration)."""
    moss(s, seed)
    for x, y in ((3, 9), (9, 5), (11, 11)):
        pygame.draw.line(s, (220, 214, 198), (x, y + 1), (x, y + 3))
        pygame.draw.ellipse(s, (130, 226, 210), (x - 2, y - 1, 5, 3))


def bramble(s, ground):
    """A thorny bramble: blocks the way until cut (cuttable)."""
    ground(s)
    pygame.draw.circle(s, OUTLINE, (8, 9), 7)
    pygame.draw.circle(s, (70, 96, 60), (8, 9), 6)
    r = rng(31)
    for _ in range(10):
        x, y = r.randrange(3, 13), r.randrange(4, 14)
        s.set_at((x, y), (150, 60, 70) if r.random() < 0.3 else (46, 70, 44))
    for a in range(0, 360, 60):
        x = 8 + int(6 * math.cos(math.radians(a)))
        y = 9 + int(6 * math.sin(math.radians(a)))
        s.set_at((x, y), (206, 196, 160))


def headbutt_tree(s, ground):
    broadleaf(s, ground, leaf=(86, 132, 66), seed=33)
    s.fill((150, 104, 64), (6, 12, 4, 3))                  # thicker trunk
    s.set_at((8, 13), (90, 60, 40))


def stump(s, ground):
    ground(s)
    pygame.draw.ellipse(s, OUTLINE, (3, 7, 10, 8))
    pygame.draw.ellipse(s, (136, 100, 66), (4, 8, 8, 6))
    pygame.draw.ellipse(s, (196, 160, 112), (5, 8, 6, 3))
    s.set_at((8, 9), (150, 112, 76))


def flowers(s, ground, petal=(226, 136, 170)):
    ground(s)
    r = rng(petal[0])
    for _ in range(5):
        x, y = r.randrange(2, 14), r.randrange(2, 14)
        s.set_at((x, y), petal)
        s.set_at((x + 1, y), shade(petal, -0.2))
        s.set_at((x, y + 1), (236, 220, 120))


# ── rocks, cliffs, ledges ────────────────────────────────────────────

def boulder(s, ground, stone=ROCK):
    ground(s)
    pygame.draw.ellipse(s, OUTLINE, (1, 3, 14, 12))
    pygame.draw.ellipse(s, stone, (2, 4, 12, 10))
    pygame.draw.ellipse(s, shade(stone, 0.22), (3, 4, 7, 4))
    pygame.draw.line(s, shade(stone, -0.25), (6, 9), (10, 11))


def rubble(s, ground, stone=(150, 140, 132)):
    """Cracked rubble: broken by Rock Smash (rock_smash)."""
    ground(s)
    for x, y, r_ in ((5, 9, 4), (10, 8, 4), (8, 12, 4)):
        pygame.draw.circle(s, OUTLINE, (x, y), r_ + 1)
        pygame.draw.circle(s, stone, (x, y), r_)
        s.set_at((x - 1, y - 2), shade(stone, 0.3))
    pygame.draw.line(s, OUTLINE, (6, 6), (9, 11))
    pygame.draw.line(s, OUTLINE, (9, 11), (12, 9))


def salt_pile(s):
    salt(s)
    pygame.draw.polygon(s, OUTLINE, [(1, 15), (8, 2), (15, 15)])
    pygame.draw.polygon(s, (246, 244, 238), [(2, 15), (8, 3), (14, 15)])
    pygame.draw.polygon(s, (214, 210, 202), [(8, 3), (14, 15), (9, 15)])


def cliff(s, base=ROCK, seed=34):
    """A rock face (blocked), with strata."""
    noise(s, base, 0.08, 30, seed)
    for y in (3, 8, 13):
        pygame.draw.line(s, shade(base, -0.28), (0, y), (T - 1, y + 1))
        pygame.draw.line(s, shade(base, 0.18), (0, y - 1), (T - 1, y))
    r = rng(seed)
    for _ in range(4):
        x = r.randrange(T)
        pygame.draw.line(s, shade(base, -0.35), (x, r.randrange(T)), (x, r.randrange(T)))


def cliff_top(s, ground):
    """Ground at a cliff's lip: the face drops away at the bottom (blocked)."""
    ground(s)
    cliff_part = pygame.Surface((T, 7))
    cliff(cliff_part)
    s.blit(cliff_part, (0, 9))
    pygame.draw.line(s, OUTLINE, (0, 9), (T - 1, 9))


def ledge(s, ground, direction="down"):
    """A one-way drop: grass/salt with a shadowed lip on the low side."""
    ground(s)
    lip, sh = shade(s.get_at((8, 8))[:3], 0.35), shade(s.get_at((8, 8))[:3], -0.45)
    if direction == "down":
        s.fill(sh, (0, 12, T, 4))
        s.fill(lip, (0, 11, T, 1))
    elif direction == "left":
        s.fill(sh, (0, 0, 4, T))
        s.fill(lip, (4, 0, 1, T))
    else:
        s.fill(sh, (12, 0, 4, T))
        s.fill(lip, (11, 0, 1, T))


def cave_wall(s, seed=35):
    noise(s, CAVE_WALL, 0.10, 30, seed)
    for (x, y, w) in ((1, 3, 6), (8, 7, 7), (2, 11, 5), (10, 13, 5)):
        pygame.draw.line(s, shade(CAVE_WALL, 0.22), (x, y), (x + w, y))
        pygame.draw.line(s, shade(CAVE_WALL, -0.35), (x, y + 1), (x + w, y + 1))


def cave_entrance(s, base=ROCK):
    cliff(s, base)
    pygame.draw.ellipse(s, OUTLINE, (1, 2, 14, 20))
    pygame.draw.ellipse(s, (20, 16, 22), (2, 3, 12, 20))


def mine_beam(s):
    """Timber pit-prop: blocks the way."""
    cave_floor(s)
    pygame.draw.rect(s, OUTLINE, (5, 0, 6, T))
    pygame.draw.rect(s, (138, 98, 60), (6, 0, 4, T))
    s.fill((168, 124, 80), (6, 0, 1, T))
    pygame.draw.rect(s, OUTLINE, (2, 2, 12, 3))
    pygame.draw.rect(s, (138, 98, 60), (3, 3, 10, 1))


def rails(s, ground=cave_floor):
    ground(s)
    for y in (2, 7, 12):
        s.fill((110, 80, 54), (1, y, 14, 2))
    for x in (4, 11):
        s.fill((150, 150, 160), (x, 0, 1, T))
        s.fill((90, 90, 100), (x + 1, 0, 1, T))


def minecart(s):
    rails(s)
    pygame.draw.rect(s, OUTLINE, (2, 4, 12, 9))
    pygame.draw.rect(s, (120, 110, 104), (3, 5, 10, 7))
    pygame.draw.rect(s, (236, 232, 224), (4, 5, 8, 3))      # salt load
    s.fill(OUTLINE, (4, 13, 2, 2))
    s.fill(OUTLINE, (10, 13, 2, 2))


def ladder(s, ground=cave_floor):
    ground(s)
    pygame.draw.rect(s, (20, 16, 22), (2, 0, 12, T))
    for x in (4, 11):
        s.fill((150, 108, 66), (x, 0, 1, T))
    for y in range(1, T, 4):
        s.fill((176, 132, 84), (4, y, 8, 1))


# ── built things ─────────────────────────────────────────────────────

def boardwalk(s, horizontal=False):
    base = (162, 122, 82)
    s.fill(shade(base, -0.4))
    for i in range(4):
        if horizontal:
            pygame.draw.rect(s, shade(base, (-0.05, 0.05)[i % 2]), (i * 4, 0, 3, T))
            s.fill(shade(base, 0.2), (i * 4, 0, 3, 1))
        else:
            pygame.draw.rect(s, shade(base, (-0.05, 0.05)[i % 2]), (0, i * 4, T, 3))
            s.fill(shade(base, 0.2), (0, i * 4, T, 1))
    for (x, y) in ((1, 1), (14, 1), (1, 13), (14, 13)):
        s.set_at((x, y), (70, 60, 56))


def sign(s, ground):
    ground(s)
    pygame.draw.rect(s, OUTLINE, (6, 9, 4, 7))
    pygame.draw.rect(s, (120, 86, 54), (7, 9, 2, 6))
    pygame.draw.rect(s, OUTLINE, (1, 2, 14, 8))
    pygame.draw.rect(s, (182, 140, 92), (2, 3, 12, 6))
    for y in (4, 6):
        pygame.draw.line(s, (120, 86, 54), (4, y), (11, y))


def lamp_post(s, ground, phase=0):
    """An iron lamp with a flickering flame (animated)."""
    ground(s)
    flame = ((255, 214, 120), (255, 236, 170), (250, 190, 100))[phase % 3]
    pygame.draw.rect(s, OUTLINE, (7, 4, 2, 12))
    pygame.draw.rect(s, OUTLINE, (4, 0, 8, 6))
    pygame.draw.rect(s, flame, (5, 1, 6, 4))
    s.fill(shade(flame, 0.4), (7, 2, 2, 2))
    s.fill(OUTLINE, (5, 15, 6, 1))


def fence(s, ground):
    ground(s)
    wood = (156, 120, 80)
    for x in (2, 13):
        pygame.draw.rect(s, OUTLINE, (x - 1, 4, 3, 11))
        pygame.draw.rect(s, wood, (x, 5, 1, 9))
    for y in (6, 10):
        pygame.draw.rect(s, OUTLINE, (0, y - 1, T, 3))
        s.fill(wood, (0, y, T, 1))


def crate(s, ground):
    ground(s)
    pygame.draw.rect(s, OUTLINE, (2, 3, 12, 12))
    pygame.draw.rect(s, (176, 132, 82), (3, 4, 10, 10))
    pygame.draw.line(s, (126, 90, 56), (3, 4), (12, 13))
    pygame.draw.line(s, (126, 90, 56), (12, 4), (3, 13))
    s.fill((200, 160, 106), (3, 4, 10, 1))


def barrel(s, ground):
    ground(s)
    pygame.draw.ellipse(s, OUTLINE, (3, 2, 10, 13))
    pygame.draw.ellipse(s, (150, 104, 64), (4, 3, 8, 11))
    for y in (5, 11):
        s.fill((96, 92, 96), (4, y, 8, 1))
    pygame.draw.ellipse(s, (180, 134, 88), (5, 2, 6, 3))


def nets(s, ground):
    ground(s)
    for i in range(0, T, 3):
        pygame.draw.line(s, (196, 186, 150), (i, 2), (i + 4, 14))
        pygame.draw.line(s, (196, 186, 150), (i + 4, 2), (i, 14))
    s.fill((140, 92, 60), (0, 1, T, 2))


def punt(s, phase=0):
    """A moored flat-bottomed punt on the water (blocked)."""
    water(s, phase)
    pygame.draw.rect(s, OUTLINE, (1, 4, 14, 8))
    pygame.draw.rect(s, (150, 104, 64), (2, 5, 12, 6))
    pygame.draw.rect(s, (110, 74, 44), (3, 6, 10, 4))
    pygame.draw.line(s, (196, 180, 140), (14, 1), (6, 14))   # pole


def barricade(s, ground):
    """The Bureau's quarantine barricade: striped grey/yellow (blocked)."""
    ground(s)
    pygame.draw.rect(s, OUTLINE, (0, 4, T, 7))
    for x in range(0, T, 4):
        c = (226, 196, 60) if (x // 4) % 2 else (90, 94, 104)
        pygame.draw.polygon(s, c, [(x, 5), (x + 4, 5), (x + 2, 10), (x - 2, 10)])
    for x in (2, 13):
        s.fill(OUTLINE, (x, 11, 2, 5))


def pen_fence(s, ground):
    """Bureau pen fencing: wire mesh on iron posts (blocked)."""
    ground(s)
    for x in range(0, T, 2):
        pygame.draw.line(s, (150, 156, 166), (x, 3), (x + 3, 14))
    pygame.draw.rect(s, OUTLINE, (0, 2, T, 2))
    pygame.draw.rect(s, OUTLINE, (7, 2, 2, 14))


# ── buildings ────────────────────────────────────────────────────────
# Each style: (roof colour, wall colour, wall kind). Pieces as art.py
# (roof_tl..roof_br over wall_l/wall/window/door/wall_r), plus a few
# special landmarks drawn whole.

STYLES = {
    "clinic":  ((196, 76, 70), PLASTER, "siding"),
    "market":  ((70, 112, 182), PLASTER, "siding"),
    "bureau":  ((92, 98, 112), (196, 198, 204), "stone"),
    "house":   ((140, 108, 76), (218, 202, 170), "timber"),
    "thatch":  ((190, 160, 92), (206, 190, 156), "timber"),
    "salt":    ((198, 112, 76), (240, 236, 226), "plaster"),
    "cottage": ((84, 112, 132), (222, 214, 198), "siding"),
    "chapel":  ((70, 80, 96), (168, 164, 160), "stone"),
    "inn":     ((128, 84, 60), (226, 206, 168), "timber"),
}


def _thatch(s, base, rows):
    s.fill(base, (0, 0, T, rows))
    r = rng(base[0])
    for x in range(0, T, 2):
        for y in range(0, rows, 3):
            s.set_at((x + (y // 3) % 2, y + r.randrange(2)), shade(base, -0.22))
            s.set_at((x, y), shade(base, 0.18))


def building(s, style: str, part: str) -> None:
    roof, wall, kind = STYLES[style]
    art.building_piece(s, part, roof=roof, wall=wall)
    if style == "thatch" and part.startswith("roof"):
        rows = T if part.startswith("roof_t") else 12
        _thatch(s, roof, rows)
        if part.startswith("roof_t"):
            s.fill(OUTLINE, (0, 0, T, 1))
        else:
            s.fill(shade(roof, -0.45), (0, 12, T, 2))
            s.fill(OUTLINE, (0, 13, T, 1))
        side = part.rsplit("_", 1)[-1]
        if side in ("tl", "bl"):
            s.fill(OUTLINE, (0, 0, 1, T))
        if side in ("tr", "br"):
            s.fill(OUTLINE, (T - 1, 0, 1, T))
    if part.startswith("roof") or kind == "siding":
        return
    # restyle the wall: stone blocks, timber frame or smooth plaster
    keep = pygame.Surface((T, T))
    keep.blit(s, (0, 0))
    body = pygame.Rect(1 if part.endswith("_l") else 0, 0,
                       T - (1 if part.endswith("_l") else 0) - (1 if part.endswith("_r") else 0), T - 3)
    if kind == "stone":
        s.fill(wall, body)
        for y in range(0, T - 3, 4):
            pygame.draw.line(s, shade(wall, -0.22), (body.x, y + 3), (body.right - 1, y + 3))
            for x in range((y // 4 % 2) * 4, T, 8):
                pygame.draw.line(s, shade(wall, -0.22), (x, y), (x, y + 3))
    elif kind == "timber":
        s.fill(wall, body)
        beam = (110, 78, 52)
        pygame.draw.line(s, beam, (body.x, 0), (body.right - 1, 0))
        pygame.draw.line(s, beam, (body.x, 7), (body.right - 1, 7))
        if part in ("wall", "wall_l", "wall_r"):
            pygame.draw.line(s, beam, (body.x + 1, 1), (body.right - 2, 6))
    else:
        s.fill(wall, body)
        s.fill(shade(wall, -0.06), (body.x, 8, body.w, 1))
    # put the window / door back on top of the new wall
    if part.startswith(("window", "door")):
        mask = keep.copy()
        if part.startswith("window"):
            s.blit(mask, (3, 3), (3, 3, 10, 9))
        else:
            s.blit(mask, (3, 2), (3, 2, 10, 14))


def lighthouse(s, part: str) -> None:
    """A 2x5 lighthouse: lamp room (row 0), three banded tower rows,
    and a door row. part = "r{row}c{col}"."""
    row, col = int(part[1]), int(part[3])
    s.fill((0, 0, 0, 0))
    red, white = (186, 56, 56), (240, 236, 228)
    if row == 0:                                   # lamp room and cap
        grass(s)
        cx = T if col == 0 else 0
        pygame.draw.polygon(s, OUTLINE, [(cx - 9, 6), (cx, 0), (cx + 9, 6)])
        pygame.draw.polygon(s, red, [(cx - 8, 6), (cx, 1), (cx + 8, 6)])
        pygame.draw.rect(s, OUTLINE, (cx - 8, 6, 16, 10))
        pygame.draw.rect(s, (255, 232, 150), (cx - 7, 7, 14, 7))
        pygame.draw.line(s, OUTLINE, (cx - 3, 7), (cx - 3, 13))
        pygame.draw.line(s, OUTLINE, (cx + 3, 7), (cx + 3, 13))
        return
    grass(s)
    band = red if row % 2 else white
    x0 = 3 if col == 0 else 0
    w = T - 3 if col == 0 else T - 3
    pygame.draw.rect(s, band, (x0, 0, w, T))
    if col == 0:
        s.fill(OUTLINE, (x0 - 1, 0, 1, T))
        s.fill(shade(band, 0.18), (x0, 0, 2, T))
    else:
        s.fill(OUTLINE, (w, 0, 1, T))
        s.fill(shade(band, -0.2), (w - 2, 0, 2, T))
    if row == 2:
        pygame.draw.rect(s, OUTLINE, ((10, 2)[col], 5, 5, 6))
        pygame.draw.rect(s, (120, 170, 220), ((11, 3)[col], 6, 3, 4))
    if row == 4:                                   # door straddles both
        dx = 10 if col == 0 else -6
        pygame.draw.rect(s, OUTLINE, (dx, 4, 12, 12))
        pygame.draw.rect(s, (110, 76, 50), (dx + 1, 5, 10, 11))


def steeple(s, part: str) -> None:
    """The chapel's bell tower top: 1 wide x 2 tall above the roof."""
    stone = (150, 146, 144)
    s.fill((0, 0, 0, 0))
    if part == "top":
        pygame.draw.polygon(s, OUTLINE, [(1, 16), (8, 0), (15, 16)])
        pygame.draw.polygon(s, (70, 80, 96), [(2, 16), (8, 1), (14, 16)])
        pygame.draw.line(s, (220, 200, 120), (8, 0), (8, 4))
    else:
        pygame.draw.rect(s, OUTLINE, (2, 0, 12, T))
        pygame.draw.rect(s, stone, (3, 0, 10, T))
        pygame.draw.rect(s, OUTLINE, (5, 3, 6, 8))
        pygame.draw.rect(s, (40, 36, 44), (6, 4, 4, 7))
        pygame.draw.circle(s, (196, 170, 90), (8, 8), 2)       # the bell


def sunken_roof(s, part: str, phase=0):
    """A drowned house's roof standing out of the sea (blocked)."""
    water(s, phase)
    top = pygame.Surface((T, T), pygame.SRCALPHA)
    art.building_piece(top, "roof_t" + part, roof=(112, 92, 84))
    top.fill((0, 0, 0, 0), (0, 12, T, 4))
    s.blit(top, (0, 0))
    pygame.draw.line(s, (230, 240, 250), (0, 12), (T - 1, 12))


def chimney(s, phase=0):
    water(s, phase)
    pygame.draw.rect(s, OUTLINE, (4, 2, 8, 11))
    pygame.draw.rect(s, (150, 90, 74), (5, 3, 6, 9))
    for y in (5, 8):
        s.fill(shade((150, 90, 74), -0.25), (5, y, 6, 1))
    pygame.draw.line(s, (230, 240, 250), (2, 12), (13, 12))


# ── interiors ────────────────────────────────────────────────────────

def int_wall(s, base=(206, 190, 164), trim=(120, 86, 60)):
    """Back wall of a room: plaster over wainscot."""
    s.fill(base)
    s.fill(shade(base, -0.08), (0, 0, T, 2))
    s.fill(trim, (0, 9, T, 1))
    s.fill(shade(trim, 0.25), (0, 10, T, 6))
    for x in range(0, T, 4):
        s.fill(shade(trim, 0.05), (x, 10, 1, 6))
    s.fill(OUTLINE, (0, 15, T, 1))


def int_wall_window(s, base=(206, 190, 164), trim=(120, 86, 60), glass=(140, 186, 224)):
    int_wall(s, base, trim)
    pygame.draw.rect(s, OUTLINE, (3, 1, 10, 8))
    pygame.draw.rect(s, glass, (4, 2, 8, 6))
    pygame.draw.line(s, OUTLINE, (8, 2), (8, 7))
    s.fill(shade(glass, 0.5), (5, 3, 2, 1))


def stained_glass(s):
    int_wall(s, (150, 146, 150), (96, 90, 96))
    pygame.draw.rect(s, OUTLINE, (4, 0, 8, 10))
    cols = ((200, 70, 70), (70, 110, 200), (230, 200, 90), (90, 170, 110))
    for i, (x, y) in enumerate(((5, 1), (8, 1), (5, 5), (8, 5))):
        pygame.draw.rect(s, cols[i], (x, y, 3, 4))


def void(s):
    s.fill((22, 18, 26))


def wall_cap(s, base=(86, 74, 82)):
    """The top of a wall seen from above (room sides and corners)."""
    s.fill(base)
    s.fill(shade(base, 0.18), (0, 0, T, 2))
    s.fill(shade(base, -0.3), (0, T - 2, T, 2))
    for x in range(2, T, 5):
        s.set_at((x, 6), shade(base, -0.15))
        s.set_at((x + 2, 10), shade(base, -0.15))


def counter(s, floor=floor_wood):
    floor(s)
    pygame.draw.rect(s, OUTLINE, (0, 2, T, 13))
    pygame.draw.rect(s, (168, 124, 80), (0, 3, T, 4))
    pygame.draw.rect(s, (132, 94, 60), (0, 7, T, 7))
    s.fill((200, 160, 112), (0, 3, T, 1))


def bed(s, part, floor=floor_wood, sheet=(226, 226, 236), blanket=(110, 130, 180)):
    """A bed, 1 wide x 2 tall: part "top" (pillow) / "bottom"."""
    floor(s)
    if part == "top":
        pygame.draw.rect(s, OUTLINE, (1, 1, 14, 15))
        pygame.draw.rect(s, (140, 100, 66), (2, 2, 12, 3))
        pygame.draw.rect(s, sheet, (2, 5, 12, 11))
        pygame.draw.rect(s, (250, 250, 255), (4, 6, 8, 4))
    else:
        pygame.draw.rect(s, OUTLINE, (1, 0, 14, 15))
        pygame.draw.rect(s, blanket, (2, 0, 12, 14))
        s.fill(shade(blanket, 0.2), (2, 0, 12, 2))
        pygame.draw.rect(s, (140, 100, 66), (2, 13, 12, 2))


def table(s, floor=floor_wood):
    floor(s)
    pygame.draw.rect(s, OUTLINE, (1, 3, 14, 11))
    pygame.draw.rect(s, (176, 130, 84), (2, 4, 12, 7))
    s.fill((204, 160, 108), (2, 4, 12, 1))
    s.fill((120, 86, 54), (2, 11, 12, 2))
    pygame.draw.circle(s, (240, 240, 230), (6, 7), 2)        # a cup


def chair(s, floor=floor_wood):
    floor(s)
    pygame.draw.rect(s, OUTLINE, (4, 2, 8, 12))
    pygame.draw.rect(s, (156, 112, 72), (5, 3, 6, 4))
    pygame.draw.rect(s, (176, 130, 84), (5, 8, 6, 4))


def shelf(s, books=True):
    int_wall(s)
    pygame.draw.rect(s, OUTLINE, (0, 0, T, T))
    pygame.draw.rect(s, (130, 92, 58), (1, 1, 14, 14))
    for y in (1, 6, 11):
        s.fill((100, 70, 44), (1, y + 4, 14, 1))
        r = rng(y)
        for x in range(2, 14, 2):
            c = ((170, 70, 60), (70, 100, 160), (200, 180, 90), (90, 140, 90))[r.randrange(4)]
            if books:
                s.fill(c, (x, y + 1, 2, 3))
            else:
                pygame.draw.circle(s, (220, 220, 230), (x + 1, y + 3), 1)


def plant(s, floor=floor_wood):
    floor(s)
    pygame.draw.rect(s, OUTLINE, (4, 9, 8, 6))
    pygame.draw.rect(s, (176, 100, 70), (5, 10, 6, 4))
    for (x, y) in ((8, 2), (4, 5), (12, 5), (6, 7), (10, 7)):
        pygame.draw.circle(s, (70, 140, 80), (x, y), 3)
    s.set_at((7, 3), (120, 190, 120))


def rug(s, floor=floor_wood, color=(140, 70, 70)):
    floor(s)
    pygame.draw.rect(s, color, (0, 1, T, 14))
    pygame.draw.rect(s, shade(color, 0.3), (1, 2, 14, 12), 1)
    pygame.draw.rect(s, (230, 200, 120), (6, 6, 4, 4))


def mat(s, floor=floor_wood):
    """The exit mat by a door (warp tile)."""
    floor(s)
    pygame.draw.rect(s, (150, 60, 60), (1, 3, 14, 11))
    for x in range(2, 14, 2):
        s.fill((178, 84, 84), (x, 4, 1, 9))


def pc_terminal(s):
    int_wall(s)
    pygame.draw.rect(s, OUTLINE, (2, 1, 12, 14))
    pygame.draw.rect(s, (200, 204, 214), (3, 2, 10, 12))
    pygame.draw.rect(s, (60, 140, 170), (4, 3, 8, 6))
    s.fill((150, 220, 240), (5, 4, 3, 1))
    s.fill((120, 124, 136), (4, 10, 8, 2))


def heal_machine(s):
    int_wall(s, (236, 222, 222), (176, 90, 90))
    pygame.draw.rect(s, OUTLINE, (1, 2, 14, 13))
    pygame.draw.rect(s, (226, 226, 234), (2, 3, 12, 11))
    for i, x in enumerate((3, 6, 9, 12)):
        pygame.draw.circle(s, (220, 70, 70) if i % 2 else (240, 240, 250), (x + 1, 7), 1)
    s.fill((220, 70, 70), (7, 10, 2, 3))
    s.fill((220, 70, 70), (6, 11, 4, 1))


def fireplace(s):
    int_wall(s)
    pygame.draw.rect(s, OUTLINE, (1, 2, 14, 14))
    pygame.draw.rect(s, (150, 140, 136), (2, 3, 12, 13))
    pygame.draw.rect(s, (30, 24, 26), (4, 7, 8, 9))
    pygame.draw.polygon(s, (250, 160, 60), [(5, 15), (8, 9), (11, 15)])
    pygame.draw.polygon(s, (255, 230, 140), [(7, 15), (8, 12), (9, 15)])


def pew(s, floor=floor_stone):
    floor(s)
    pygame.draw.rect(s, OUTLINE, (0, 4, T, 9))
    pygame.draw.rect(s, (128, 88, 56), (0, 5, T, 3))
    pygame.draw.rect(s, (150, 106, 68), (0, 8, T, 4))


def altar(s):
    floor_stone(s)
    pygame.draw.rect(s, OUTLINE, (1, 4, 14, 11))
    pygame.draw.rect(s, (226, 220, 206), (2, 5, 12, 9))
    s.fill((170, 60, 70), (2, 5, 12, 3))
    pygame.draw.rect(s, (230, 200, 100), (7, 1, 2, 5))
    s.set_at((8, 0), (255, 240, 180))


def stairs(s, up=True, base=FLOOR):
    s.fill(shade(base, -0.4))
    for i in range(4):
        y = i * 4
        c = shade(base, 0.1 - i * 0.12) if up else shade(base, -0.3 + i * 0.12)
        s.fill(c, (1, y, 14, 3))
        s.fill(shade(c, 0.25), (1, y, 14, 1))


def bell_great(s, part):
    """The Bellkeeper's great bell, 2x2: part 'tl','tr','bl','br'."""
    floor_stone(s)
    big = pygame.Surface((32, 32), pygame.SRCALPHA)
    pygame.draw.rect(big, OUTLINE, (2, 0, 28, 3))
    pygame.draw.polygon(big, OUTLINE, [(9, 2), (23, 2), (29, 26), (3, 26)])
    pygame.draw.polygon(big, (176, 150, 84), [(10, 3), (22, 3), (28, 25), (4, 25)])
    pygame.draw.polygon(big, (212, 190, 120), [(11, 4), (15, 4), (10, 24), (6, 24)])
    pygame.draw.rect(big, OUTLINE, (2, 25, 28, 3))
    pygame.draw.circle(big, (120, 100, 60), (16, 28), 2)
    ox = 0 if part[1] == "l" else 16
    oy = 0 if part[0] == "t" else 16
    s.blit(big, (0, 0), (ox, oy, T, T))


def water_inside(s, phase=0):
    """Flood water in the drowned nave: darker, with floating debris."""
    art.water_frame(s, (46, 74, 106), phase, seed=12)
    if phase == 1:
        s.fill((120, 90, 60), (3, 5, 4, 1))


# ── characters ───────────────────────────────────────────────────────

def _cell(sheet, r, frame):
    return sheet.subsurface((frame * FW, r * FH, FW, FH))


def character(skin, hair, shirt, pants, shoe=(64, 58, 60), **acc):
    """A walk-cycle sheet from art.py, then accessories painted on top.

    acc keys: coat=(rgb), coat_len ('short'|'long'|'robe'), cap=(rgb),
    cap_band=(rgb), hood=(rgb), braid=True, glasses=True, streak=True,
    lantern=True, helmet=True, bag=(rgb), scarf=(rgb), apron=(rgb),
    beard=(rgb), hat=(rgb)."""
    sheet = art.character_sheet(skin, hair, shirt, pants, shoe)
    for r, facing in enumerate(art.DIRS):
        for frame in range(4):
            cell = _cell(sheet, r, frame)
            _accessorize(cell, facing, frame, hair, acc)
    return sheet


def _accessorize(c, facing, frame, hair, acc):
    bob = 1 if frame in (1, 3) else 0
    hy = 2 + bob
    side = "right" if facing in ("left", "right") else facing
    mirror = facing == "left"
    layer = pygame.Surface((FW, FH), pygame.SRCALPHA)

    def rect(x, y, w, h, col):
        if w > 0 and h > 0:
            pygame.draw.rect(layer, col, (x, y, w, h))

    def px(x, y, col):
        if 0 <= x < FW and 0 <= y < FH:
            layer.set_at((x, y), col)

    coat = acc.get("coat")
    if coat:
        ln = acc.get("coat_len", "long")
        bottom = {"short": 17, "long": 20, "robe": 22}[ln]
        cl, cd = shade(coat, 0.2), shade(coat, -0.25)
        rect(4, 10 + bob, 9, bottom - 9, OUTLINE)
        rect(5, 11 + bob, 7, bottom - 11, coat)
        rect(5, 11 + bob, 1, bottom - 11, cl)
        rect(11, 11 + bob, 1, bottom - 11, cd)
        if side == "down":
            rect(8, 11 + bob, 1, bottom - 11, cd)          # front opening
            if ln != "robe":
                px(7, 13 + bob, cl)
        if ln == "robe":                                    # robe hem sways
            rect(4, bottom + bob - 1, 9, 1, OUTLINE)
            if frame in (1, 3):
                px(4 if frame == 1 else 12, bottom + bob - 1, coat)
        # sleeves
        al = 1 if frame == 3 else 0
        ar = 1 if frame == 1 else 0
        rect(3, 11 + bob + al, 2, 5, OUTLINE)
        rect(4, 12 + bob + al, 1, 3, cl)
        rect(12, 11 + bob + ar, 2, 5, OUTLINE)
        rect(12, 12 + bob + ar, 1, 3, cd)
    if acc.get("apron"):
        ap = acc["apron"]
        if side == "down":
            rect(6, 12 + bob, 5, 6, ap)
            rect(6, 12 + bob, 5, 1, shade(ap, 0.2))
    if acc.get("scarf"):
        sc = acc["scarf"]
        rect(5, 10 + bob, 7, 2, sc)
        if side == "down":
            rect(9, 12 + bob, 2, 3, shade(sc, -0.15))
    if acc.get("bag"):
        bg = acc["bag"]
        if side == "up":
            rect(5, 11 + bob, 7, 6, OUTLINE)
            rect(6, 12 + bob, 5, 4, bg)
        elif side == "right":
            rect(2, 12 + bob, 3, 5, OUTLINE)
            rect(3, 13 + bob, 1, 3, bg)
        else:
            pygame.draw.line(layer, shade(bg, -0.2), (5, 10 + bob), (11, 16 + bob))
    if acc.get("beard"):
        if side == "down":
            rect(6, hy + 6, 5, 3, acc["beard"])
        elif side == "right":
            rect(8, hy + 6, 4, 3, acc["beard"])
    if acc.get("braid"):
        hl = shade(hair, 0.2)
        if side == "up":
            rect(7, hy + 7, 2, 7, OUTLINE)
            rect(7, hy + 7, 1, 6, hair)
            px(8, hy + 9, hl)
            rect(7, hy + 13, 2, 1, (90, 140, 90))           # ribbon
        elif side == "right":
            rect(3, hy + 4, 2, 7, OUTLINE)
            rect(3, hy + 4, 1, 6, hair)
            px(4, hy + 6, hl)
        else:
            rect(11, hy + 4, 2, 6, OUTLINE)
            rect(11, hy + 4, 1, 5, hair)
    if acc.get("hood"):
        hd = acc["hood"]
        pygame.draw.circle(layer, OUTLINE, (8, hy + 4), 6)
        pygame.draw.circle(layer, hd, (8, hy + 4), 5)
        pygame.draw.circle(layer, shade(hd, 0.2), (7, hy + 2), 2)
        if side == "down":
            pygame.draw.ellipse(layer, (0, 0, 0, 0), (5, hy + 2, 7, 7))
            skin_c = c.get_at((8, hy + 5))
            pygame.draw.ellipse(layer, skin_c, (5, hy + 3, 7, 6))
            pygame.draw.ellipse(layer, shade(skin_c[:3], -0.35), (5, hy + 2, 7, 3))
            px(6, hy + 5, OUTLINE)
            px(10, hy + 5, OUTLINE)
        elif side == "right":
            skin_c = c.get_at((10, hy + 5))
            rect(9, hy + 3, 3, 5, skin_c)
            px(10, hy + 5, OUTLINE)
    if acc.get("cap"):
        cp = acc["cap"]
        rect(3, hy - 1, 10, 4, OUTLINE)
        rect(4, hy - 1, 8, 3, cp)
        rect(4, hy - 1, 8, 1, shade(cp, 0.25))
        if acc.get("cap_band"):
            rect(4, hy + 1, 8, 1, acc["cap_band"])
        if side == "down":
            rect(4, hy + 2, 8, 1, shade(cp, -0.4))           # brim
        elif side == "right":
            rect(10, hy + 2, 4, 1, shade(cp, -0.4))
    if acc.get("hat"):
        ht = acc["hat"]
        rect(2, hy + 1, 12, 2, OUTLINE)
        rect(3, hy + 1, 10, 1, ht)
        rect(5, hy - 2, 6, 4, OUTLINE)
        rect(6, hy - 2, 4, 3, ht)
    if acc.get("helmet"):
        hm = (226, 186, 60)
        pygame.draw.ellipse(layer, OUTLINE, (3, hy - 2, 10, 7))
        pygame.draw.ellipse(layer, hm, (4, hy - 1, 8, 5))
        rect(3, hy + 3, 10, 1, shade(hm, -0.3))
        if side == "down":
            rect(7, hy - 1, 2, 2, (255, 250, 200))
        elif side == "right":
            rect(11, hy, 2, 2, (255, 250, 200))
    if acc.get("glasses"):
        g = (40, 40, 50)
        if side == "down":
            for x in (5, 9):
                rect(x, hy + 4, 3, 3, g)
                px(x + 1, hy + 5, (200, 220, 240))
            px(8, hy + 5, g)
        elif side == "right":
            rect(9, hy + 4, 3, 3, g)
            px(10, hy + 5, (200, 220, 240))
            rect(5, hy + 5, 4, 1, g)
    if acc.get("streak") and side in ("down", "right"):
        rect(6 if side == "down" else 5, hy, 2, 2, (236, 236, 240))
    if acc.get("lantern") and side != "up":
        ar = 1 if frame == 1 else 0
        lx, ly = (12, 15 + bob + ar) if side == "down" else (11, 15 + bob)
        rect(lx, ly, 3, 4, OUTLINE)
        rect(lx + 1, ly + 1, 1, 2, (255, 214, 110))
        px(lx + 1, ly - 1, OUTLINE)
    if mirror:
        layer = pygame.transform.flip(layer, True, False)
    c.blit(layer, (0, 0))


def sleeper_sheet(skin, hair, shirt, pants, blanket=None):
    """Someone asleep on the ground, the same in every facing (NPCs only
    use frame 0 while standing still)."""
    sheet = pygame.Surface((4 * FW, 4 * FH), pygame.SRCALPHA)
    for r in range(4):
        for f in range(4):
            c = _cell(sheet, r, f)
            pygame.draw.ellipse(c, (0, 0, 0, 70), (0, 19, 16, 4))
            pygame.draw.rect(c, OUTLINE, (4, 15, 12, 6))         # body
            pygame.draw.rect(c, shirt, (5, 16, 6, 4))
            pygame.draw.rect(c, pants, (11, 16, 4, 4))
            if blanket:
                pygame.draw.rect(c, OUTLINE, (5, 14, 11, 7))
                pygame.draw.rect(c, blanket, (6, 15, 9, 5))
                c.fill(shade(blanket, 0.2), (6, 15, 9, 1))
            pygame.draw.circle(c, OUTLINE, (3, 17), 4)           # head
            pygame.draw.circle(c, skin, (3, 17), 3)
            pygame.draw.rect(c, hair, (0, 14, 4, 4))
            c.set_at((4, 17), OUTLINE)                           # closed eye
            c.set_at((5, 17), OUTLINE)
    return sheet
