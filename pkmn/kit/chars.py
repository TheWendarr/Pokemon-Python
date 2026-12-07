"""Overworld characters: chibi walk-cycle sheets built from
hand-drawn pixel templates.

Every character shares one body, drawn per facing as ASCII templates
(big round head, short body, three-tone shading, dark outline, 1x2
eyes with a catchlight), then recoloured from a few base colours and
dressed with accessories (caps, hoods, coats, robes, lanterns...).
Shading ramps come from codixel's `shade`, so every palette keeps the
same light/shadow balance.

    sheet = character(skin, hair, shirt, pants, shoe, **acc)

returns the engine's 4x4 sheet (rows down/up/left/right, 4 walk frames)
of 16x24 cells, the same layout as art.character_sheet.
"""
from __future__ import annotations

import pygame

from . import pixel as C

FW, FH = 16, 24
OUTLINE = (34, 28, 40)

# ── templates ────────────────────────────────────────────────────────
# Rows 0..21 hold the body above the feet; legs (rows 19..23) come from
# LEGS so the walk frames only redraw what moves.
# o outline  S/s skin/shade  E eye  w catchlight  H/h/L hair mid/dark/light
# T/t/U top mid/dark/light   P/p pants mid/dark  F/f shoe mid/dark

HEAD = {
    "down": [
        "................",
        "................",
        ".....oooooo.....",
        "...ooHHHHHHoo...",
        "..oHHHLLHHHHHo..",
        ".oHHHLLHHHHHHHo.",
        ".oHHLLHHHHHHHHo.",
        ".oHHHHHHHHHHHho.",
        ".oHHhHHHHHHhHho.",
        ".ohHSShHHhSShho.",
        ".ohSSSSSSSSSSho.",
        ".ohSSESSSSESShO.",
        ".ohSSESSSSESSho.",
        "..osSSSSSSSSso..",
        "...ossSSSSsso...",
    ],
    "up": [
        "................",
        "................",
        ".....oooooo.....",
        "...ooHHHHHHoo...",
        "..oHHHLLHHHHHo..",
        ".oHHHLLHHHHHHHo.",
        ".oHHLLHHHHHHHHo.",
        ".oHHHHHHHHHHHHo.",
        ".oHHHHHHHHHHHho.",
        ".ohHHHHHHHHHHho.",
        ".ohHHHHHHHHHhho.",
        ".ohhHHHHHHHHhho.",
        ".oshhHHHHHHhhso.",
        "..oshhhhhhhhso..",
        "...oosSSSSsoo...",
    ],
    "right": [
        "................",
        "................",
        "....oooooo......",
        "..ooHHHHHHoo....",
        ".oHHHLLHHHHHo...",
        ".oHHLLHHHHHHHo..",
        ".oHLLHHHHHHHHHo.",
        ".oHHHHHHHHHHHHo.",
        ".oHHHHHHHHhHHHo.",
        ".ohHHHHHHhSShHo.",
        ".ohHHHHsSSSSSSo.",
        ".ohhHHsSSSSESSo.",
        ".ohhHHssSSSESSo.",
        "..ohhhhsSSSSso..",
        "...oohhssSSoo...",
    ],
}

TORSO = {
    "down": [
        "..oUTTTTTTTTto..",
        ".oUTTTTTTTTTTto.",
        ".oUtTTTTTTTTtto.",
        ".oSoPPPPPPPPoSo.",
        "..ooPPPPPPPPoo..",
    ],
    "up": [
        "..oUTTTTTTTTto..",
        ".oUTTTTTTTTTTto.",
        ".oUtTTTTTTTTtto.",
        ".oSoPPPPPPPPoSo.",
        "..ooPPPPPPPPoo..",
    ],
    "right": [
        "...oUTTTTTTto...",
        "...oUTTUTTTto...",
        "...oTTUUttTto...",
        "...oPPoSSoPPo...",
        "...oPPPooPPPo...",
    ],
}

# legs per facing and frame: rows 20..23
LEGS = {
    "down": [
        ["....oPPooPPo....",
         "....oFFooFFo....",
         "....offo.offo...",
         "................"],
        ["....oPPooPPo....",
         "....oFFooffo....",
         "....offo.oo.....",
         "................"],
        ["....oPPooPPo....",
         "....oFFooFFo....",
         "....offo.offo...",
         "................"],
        ["....oPPooPPo....",
         "....offooFFo....",
         ".....oo..offo...",
         "................"],
    ],
    "up": [
        ["....oPPooPPo....",
         "....oFFooFFo....",
         "....offo.offo...",
         "................"],
        ["....oPPooPPo....",
         "....offooFFo....",
         ".....oo..offo...",
         "................"],
        ["....oPPooPPo....",
         "....oFFooFFo....",
         "....offo.offo...",
         "................"],
        ["....oPPooPPo....",
         "....oFFooffo....",
         "....offo.oo.....",
         "................"],
    ],
    "right": [
        ["....oPPPPPo.....",
         "....oFFFFFFo....",
         "....offfffffo...",
         "................"],
        ["...oPPo.oPPo....",
         "..oFFo...oFFFo..",
         "..ofo.....offfo.",
         "................"],
        ["....oPPPPPo.....",
         "....oFFFFFFo....",
         "....offfffffo...",
         "................"],
        ["....oPPooPPo....",
         "...oFFFooFFFo...",
         "...offo..offfo..",
         "................"],
    ],
}

HEAD_ROW, TORSO_ROW, LEG_ROW = 0, 15, 20
DIRS = ("down", "up", "left", "right")


def _check():
    for name, group in (("HEAD", HEAD), ("TORSO", TORSO)):
        for k, rows in group.items():
            for i, r in enumerate(rows):
                assert len(r) == FW, (name, k, i, len(r), r)
    for k, frames in LEGS.items():
        for f, rows in enumerate(frames):
            for i, r in enumerate(rows):
                assert len(r) == FW, ("LEGS", k, f, i, len(r), r)


_check()


# ── palette ──────────────────────────────────────────────────────────

def sh(c, a):
    return C.shade(c, a)


def palette(skin, hair, shirt, pants, shoe):
    return {
        "o": OUTLINE, "O": OUTLINE,
        "S": skin, "s": sh(skin, -0.2),
        "E": (40, 34, 52), "w": (250, 250, 255),
        "H": hair, "h": sh(hair, -0.3), "L": sh(hair, 0.32),
        "T": shirt, "t": sh(shirt, -0.28), "U": sh(shirt, 0.25),
        "P": pants, "p": sh(pants, -0.3),
        "F": shoe, "f": sh(shoe, -0.35),
    }


def paint(c, rows, y0, pal, flip=False):
    for j, row in enumerate(rows):
        for i, ch in enumerate(row):
            if ch == "." or ch not in pal:
                continue
            x = FW - 1 - i if flip else i
            c.set_at((x, y0 + j), pal[ch])


# ── accessories ──────────────────────────────────────────────────────

class Layer:
    """Draw helpers on one transparent cell."""

    def __init__(self):
        self.s = pygame.Surface((FW, FH), pygame.SRCALPHA)

    def px(self, x, y, col):
        if 0 <= x < FW and 0 <= y < FH:
            self.s.set_at((x, y), col)

    def rect(self, x, y, w, h, col):
        if w > 0 and h > 0:
            self.s.fill(col, (x, y, w, h))

    def rows(self, rows, y0, pal, x0=0):
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                if ch != "." and ch in pal:
                    self.px(x0 + i, y0 + j, pal[ch])

    def get(self, x, y):
        return self.s.get_at((x, y))


def three(c):
    return {"C": c, "c": sh(c, -0.3), "K": sh(c, 0.28), "o": OUTLINE,
            "x": sh(c, -0.5)}


CAP = {
    "down": ["....oooooooo....",
             "..ooKKKKKKKKoo..",
             ".oCKKCCCCCCCCCo.",
             ".oCCCCCCCCCCCCo.",
             ".oBBBBBBBBBBBBo.",
             ".occcccccccccco.",
             "..oooooooooooo.."],
    "up": ["....oooooooo....",
           "..ooKKKKKKKKoo..",
           ".oCKKCCCCCCCCCo.",
           ".oCCCCCCCCCCCCo.",
           ".oBBBBBBBBBBBBo.",
           ".ocCCCCCCCCCCco."],
    "right": ["...oooooooo.....",
              ".ooKKKKKKKKoo...",
              ".oCKKCCCCCCCCo..",
              ".oCCCCCCCCCCCCo.",
              ".oBBBBBBBBBBBBoo",
              ".occccccccccccco",
              "..ooooooooooooo."],
}

HOOD = {
    "down": ["....oooooooo....",
             "..ooKKKKKKKKoo..",
             ".oKKCCCCCCCCCco.",
             ".oKCCCCCCCCCCco.",
             "oKCCcooooooocCCo",
             "oCCco......ocCco",
             "oCCo........oCco",
             "oCco........ocCo",
             "oCco........occo",
             "oCCo........oCco",
             ".oCCo......oCco.",
             "..oCCo....oCco..",
             "...oooo..oooo..."],
    "up": ["....oooooooo....",
           "..ooKKKKKKKKoo..",
           ".oKKCCCCCCCCCco.",
           ".oKCCCCCCCCCCco.",
           "oKCCCCCCCCCCCcco",
           "oCCCCCCCCCCCCcco",
           "oCCCCCCCCCCCCcco",
           "oCCCCCCCCCCCccco",
           "oCcCCCCCCCCCccco",
           "oCcCCCCCCCCcccco",
           ".oCcCCCCCCCccco.",
           "..ocCCCCCCccco..",
           "...oooooooooo..."],
    "right": ["...oooooooo.....",
              ".ooKKKKKKKKoo...",
              ".oKKCCCCCCCCco..",
              "oKCCCCCCCCCCcco.",
              "oCCCCCCCCCooooo.",
              "oCCCCCCCCo......",
              "oCCCCCCCo.......",
              "oCCCCCCco.......",
              "oCcCCCCco.......",
              "oCcCCCCcco......",
              ".oCcCCCCcco.....",
              "..occCCcccco....",
              "...ooooooooo...."],
}


def accessorize(body, facing, frame, base, acc):
    """Accessories for one cell, as a layer to blit over the body
    (`body` is read for colours it must keep)."""
    hair = base["hair"]
    side = "right" if facing in ("left", "right") else facing
    step = frame in (1, 3)
    L = Layer()
    body = body

    # ── hair extras ──
    if acc.get("long_hair"):
        H = three(hair)
        if side == "down":
            for x in (1, 14):
                L.rect(x, 10, 1, 7, OUTLINE)
            for x in (2, 13):
                L.rect(x, 10, 1, 6, H["C"])
            L.px(2, 16, OUTLINE)
            L.px(13, 16, OUTLINE)
        elif side == "up":
            L.rows(["oKCCCCCCCCCCCCco",
                    "oCCCCCCCCCCCCcco",
                    ".oCcCCCCCCCCcco.",
                    ".ocCcCCCCCCccco.",
                    "..ocCcCCCCccco..",
                    "...oooooooooo..."], 11, H)
        else:
            L.rows(["oCCCCo",
                    "oCCcco",
                    "oCccco",
                    ".occo.",
                    "..oo.."], 11, H, x0=1)
    if acc.get("braid"):
        H = three(hair)
        if side == "up":
            L.rows(["..oCo..",
                    "..oKo..",
                    ".oCCco.",
                    "..oCo..",
                    ".oCcco.",
                    "..oRo..",
                    "...o..."], 13, dict(H, R=(120, 170, 110)), x0=5)
        elif side == "right":
            L.rows(["oCo",
                    "oKo",
                    "oCo",
                    "oco",
                    "oRo",
                    ".o."], 12, dict(H, R=(120, 170, 110)), x0=0)
        else:
            L.rows(["oCo",
                    "oKo",
                    "oCo",
                    "oco",
                    "oRo",
                    ".o."], 12, dict(H, R=(120, 170, 110)), x0=13)
    if acc.get("streak") and side != "up":
        x = 5 if side == "down" else 4
        L.rect(x, 4, 2, 3, (238, 238, 244))
        L.px(x, 7, (200, 200, 210))

    # ── coats and clothes (drawn before head gear) ──
    coat = acc.get("coat")
    if coat:
        K = three(coat)
        ln = acc.get("coat_len", "long")
        bottom = {"short": 20, "long": 22, "robe": 23}[ln]
        if side == "right":
            rows = ["...oKKCCCCCco...",
                    "...oKCCcCCCco...",
                    "...oKCCcCCCco...",
                    "...oKCCSCCCco...",
                    "...oKCCCCCCco...",
                    "...oKCCCCCCco...",
                    "...oKCCCCCCco...",
                    "...oKCCCCCCcco.."]
            n = bottom - 15
            L.rows(rows[:n], 15, dict(K, S=base["skin"]))
            L.rect(4, bottom, 8 + (ln == "robe"), 1, OUTLINE)
            L.px(3, bottom, OUTLINE)
        else:
            for y in range(15, bottom):
                x0, x1 = (2, 13) if y == 15 else (1, 14)
                L.px(x0, y, OUTLINE)
                L.px(x1, y, OUTLINE)
                L.rect(x0 + 1, y, x1 - x0 - 1, 1, K["C"])
                L.px(x0 + 1, y, K["K"])
                L.px(x1 - 1, y, K["c"])
            L.rect(2, bottom, 12, 1, OUTLINE)
            if side == "down":
                L.rect(7, 15, 2, bottom - 15, K["c"])      # front opening
                if ln != "robe":
                    L.rect(7, 15, 2, 2, body.get_at((7, 16)))
                    L.px(7, 17, K["x"])
                    L.px(8, 17, K["x"])
                L.rect(2, 15, 12, 1, K["K"])               # collar
                L.px(2, 15, OUTLINE)
                L.px(13, 15, OUTLINE)
            else:
                L.rect(7, 17, 2, bottom - 17, K["c"])      # back seam
            # sleeves end in hands
            for x, d in ((1, 1), (14, -1)):
                L.px(x, 18, OUTLINE)
                L.px(x + d, 18, base["skin"])
                L.px(x + 2 * d, 18, OUTLINE)
        if ln == "robe" and step:                          # hem sways
            L.px(3 if frame == 1 else 12, bottom, K["c"])
    if acc.get("apron") and side == "down":
        A = three(acc["apron"])
        L.rows(["..oKKKKKo..",
                "..oCCCCCo..",
                "..oCCCCCo..",
                "..oCCCCco..",
                "..occccco.."], 16, A, x0=2)
    if acc.get("scarf"):
        Sx = three(acc["scarf"])
        if side == "right":
            L.rows(["oKKKKKKo",
                    "oCCCCCCo",
                    ".oco...."], 14, Sx, x0=3)
        else:
            L.rows(["..oKKKKKKKKo..",
                    "..oCCCCCCCCo..",
                    "........oCco..",
                    "........oco..."], 14, Sx, x0=1)
            if side == "up":
                L.rect(4, 16, 8, 2, (0, 0, 0, 0))
    if acc.get("bag"):
        B = three(acc["bag"])
        if side == "up":
            L.rows([".oooooooo.",
                    "oKKKKKKKKo",
                    "oCCCCCCCCo",
                    "oCCcCCcCCo",
                    "occcccccco",
                    ".oooooooo."], 14, B, x0=3)
        elif side == "right":
            L.rows([".oo.",
                    "oKCo",
                    "oCco",
                    "occo",
                    ".oo."], 15, B, x0=1)
        else:
            for i in range(5):
                L.px(4 + i, 15 + i, sh(acc["bag"], -0.25))
    if acc.get("lantern") and side != "up":
        lx, ly = (12, 17) if side == "down" else (10, 17)
        if step and side == "down":
            ly += 1 if frame == 1 else 0
        glow = (255, 220, 120)
        L.rows([".o.",
                "ooo",
                "oGo",
                "oGo",
                "ooo"], ly, {"o": OUTLINE, "G": glow}, x0=lx)
        L.px(lx + 1, ly + 2, (255, 246, 200))

    # ── beard / glasses ──
    if acc.get("beard"):
        B = three(acc["beard"])
        if side == "down":
            L.rows(["oCCKKCCo",
                    "oCCCCCCo",
                    ".oCCCCo.",
                    "..oooo.."], 12, B, x0=4)
            # keep the eyes
            L.px(5, 11, base["skin"])
            L.px(10, 11, base["skin"])
        elif side == "right":
            L.rows(["oCCKCo",
                    "oCCCCo",
                    ".oCco.",
                    "..oo.."], 12, B, x0=8)
    if acc.get("glasses"):
        g = (44, 42, 56)
        lens = (196, 222, 244)
        if side == "down":
            for x in (4, 9):
                L.rect(x, 11, 3, 2, g)
                L.px(x + 1, 11, lens)
                L.px(x + 1, 12, (40, 34, 52))
            L.rect(7, 11, 2, 1, g)
        elif side == "right":
            L.rect(10, 11, 3, 2, g)
            L.px(11, 11, lens)
            L.px(11, 12, (40, 34, 52))
            L.rect(6, 11, 4, 1, g)

    # ── head gear ──
    if acc.get("hood"):
        K = three(acc["hood"])
        rows = HOOD[side]
        L.rows(rows, 1, K)
    cap = acc.get("cap")
    if cap:
        K = three(cap)
        K["B"] = acc.get("cap_band") or sh(cap, -0.15)
        L.rows(CAP[side], 1, K)
    if acc.get("hat"):
        K = three(acc["hat"])
        if side == "right":
            L.rows(["....oooooo......",
                    "...oKKKKKKo.....",
                    "...oCCCCCCo.....",
                    "...oCCCCCCo.....",
                    ".ooccccccccoooo.",
                    "oCCCCCCCCCCCCCCo",
                    ".oooooooooooooo."], 0, K)
        else:
            L.rows(["....oooooooo....",
                    "...oKKKKKKKKo...",
                    "...oCCCCCCCCo...",
                    "...oCCCCCCCCo...",
                    ".oocccccccccccoo",
                    "oKCCCCCCCCCCCCCo",
                    ".oooooooooooooo."], 0, K)
    if acc.get("helmet"):
        K = three((226, 186, 60))
        lamp = (255, 250, 210)
        if side == "right":
            L.rows(["....oooooooo....",
                    "..ooKKKKKKKKoo..",
                    ".oKKCCCCCCCCWWo.",
                    ".oCCCCCCCCCCWWo.",
                    ".occccccccccccoo",
                    "..ooooooooooooo."], 1, dict(K, W=lamp))
        else:
            L.rows(["....oooooooo....",
                    "..ooKKKKKKKKoo..",
                    ".oKKCCCWWCCCCCo.",
                    ".oCCCCCWWCCCCCo.",
                    "occccccccccccccco"[:15] + "o",
                    ".oooooooooooooo."], 1, dict(K, W=lamp) if side == "down"
                   else K)

    return L.s


# ── assembly ─────────────────────────────────────────────────────────

def _shadow(c):
    sh_ = pygame.Surface((FW, 4), pygame.SRCALPHA)
    pygame.draw.ellipse(sh_, (0, 0, 0, 70), (2, 0, 12, 4))
    c.blit(sh_, (0, 20))


def draw_cell(c, facing, frame, pal, base, acc):
    side = "right" if facing in ("left", "right") else facing
    flip = facing == "left"
    _shadow(c)
    body = pygame.Surface((FW, FH), pygame.SRCALPHA)
    legs = LEGS[side][frame]
    robe = acc.get("coat") and acc.get("coat_len") == "robe"
    bob = 1 if frame in (1, 3) else 0
    if not robe:
        paint(body, legs, LEG_ROW, pal)
    else:
        paint(body, ["....oFFooFFo...." if side != "right" else
                     "....oFFFFFFo....",
                     "....offo.offo..." if side != "right" else
                     "....offfffffo..."], 22, pal)
    upper = pygame.Surface((FW, FH), pygame.SRCALPHA)
    paint(upper, TORSO[side], TORSO_ROW, pal)
    # swing the hands on a step
    if frame in (1, 3) and side in ("down", "up"):
        hand = upper.get_at((2, 18))
        d = 1 if (frame == 1) == (side == "down") else -1
        if d > 0:
            upper.set_at((2, 19), hand)
            upper.set_at((2, 18), pal["T"])
        else:
            upper.set_at((13, 19), hand)
            upper.set_at((13, 18), pal["T"])
    paint(upper, HEAD[side], HEAD_ROW, pal)
    body.blit(upper, (0, -bob))
    if acc:
        # accessories are authored facing right/down/up, then bobbed
        body.blit(accessorize(body, side, frame, base, acc), (0, -bob))
    if flip:
        body = pygame.transform.flip(body, True, False)
    c.blit(body, (0, 0))


def character(skin, hair, shirt, pants, shoe=(64, 58, 60), **acc):
    """A 64x96 walk sheet (see module doc). Accessory keys are the ones
    accessorize() reads (cap, hood, coat, ...), plus long_hair=True."""
    pal = palette(skin, hair, shirt, pants, shoe)
    base = {"skin": skin, "hair": hair, "shirt": shirt}
    sheet = pygame.Surface((4 * FW, 4 * FH), pygame.SRCALPHA)
    for r, facing in enumerate(DIRS):
        for f in range(4):
            c = sheet.subsurface((f * FW, r * FH, FW, FH))
            draw_cell(c, facing, f, pal, base, acc)
    return sheet


# ── sleepers ─────────────────────────────────────────────────────────
# Someone asleep on the ground, curled under a blanket; the same in
# every facing (NPCs only use frame 0 while standing still).
SLEEPER = [
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "................",
    "....ooooo.......",
    "..ooHHLLHoo.....",
    ".oHHLLHHHHHo....",
    ".oHHHHHHHHhoooo.",
    ".oHHHHHhSSsoBBBo",
    ".ohHHhSSSSSoBBBBo"[:16],
    ".ohhSSooSSSoBBBo",
    "..ohSSSSSSsobbbo",
    "...ossssssoobbbo",
    "....ooooooooooo.",
]
SLEEPER = [r.ljust(16, ".")[:16] for r in SLEEPER] + ["." * 16] * (FH - len(SLEEPER))


def sleeper(skin, hair, shirt, pants, blanket=None):
    cover = blanket or shirt
    pal = palette(skin, hair, shirt, pants, (60, 56, 60))
    pal.update({"B": cover, "b": sh(cover, -0.3)})
    sheet = pygame.Surface((4 * FW, 4 * FH), pygame.SRCALPHA)
    for r in range(4):
        for f in range(4):
            c = sheet.subsurface((f * FW, r * FH, FW, FH))
            shd = pygame.Surface((FW, 4), pygame.SRCALPHA)
            pygame.draw.ellipse(shd, (0, 0, 0, 70), (0, 0, 16, 4))
            c.blit(shd, (0, 15))
            paint(c, SLEEPER, 2, pal)
            # blanket stripe and a drifting 'z'
            c.fill(sh(cover, 0.25), (12, 14, 3, 1))
            zc = (236, 240, 255)
            zy = 6 - (f % 2)
            for x, y in ((11, zy), (12, zy), (13, zy), (12, zy + 1),
                         (11, zy + 2), (12, zy + 2), (13, zy + 2)):
                c.set_at((x, y), zc)
    return sheet
