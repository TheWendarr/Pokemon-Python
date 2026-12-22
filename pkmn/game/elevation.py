"""Terrain elevation and stairs.

A map may carry a tile layer named `elevation` (never drawn) painted from
an elevation tileset. Each cell says how high the ground is, or that it
is a staircase between two heights:

    plain    `elev: n`        ground at height n
    stairs   `stairs: dir`    a staircase climbed by walking `dir`
                              (up / down / left / right); optional
                              `stairs_style`: "stairs" (default), "ramp"
                              (no slowdown or step sound) or "ladder"
                              (climbed facing away from the camera)
    any      `elev_any: true` joins every height, from every side
                              (a flat landing or doorway between levels)

The walking rule (`step_ok`):
  * between two plain cells only at the same height, so cliffs block
    without `blocked` flags;
  * onto, off and along a staircase only along its axis (north-south
    stairs can't be entered from the side); a wide staircase can be
    crossed sideways between its own cells;
  * an `any` cell, a cell with no elevation, and a map without an
    elevation layer impose nothing, so existing maps are unchanged.
Heights are numbered per map: a step across a seamless edge between two
maps is not height-checked (line the edges up in the art instead).
One-way ledges are a drop, not a step, and are not checked here.

Pure rules and data only (no pygame) so the linter can import it; the
tileset writer imports pygame when it is called.

    python -m pkmn.game.elevation <game_dir>   # writes elevation.png/.tsx
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass, replace

from .contract import ELEVATION_LAYER as LAYER, ELEVATION_PROPS as PROPS  # noqa: F401

STYLES = ("stairs", "ramp", "ladder")
MAX_LEVEL = 19

DIRS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}
REVERSE = {"up": "down", "down": "up", "left": "right", "right": "left"}


def axis(direction: str) -> str:
    return "ns" if direction in ("up", "down") else "ew"


@dataclass(frozen=True)
class Cell:
    """One cell of an elevation layer."""
    kind: str                  # "plain" | "stairs" | "any"
    level: int = 0             # plain cells
    up: str | None = None      # stairs: the direction walked to climb
    style: str = "stairs"      # stairs: "stairs" | "ramp" | "ladder"

    @property
    def is_stairs(self) -> bool:
        return self.kind == "stairs"


def cell_from_props(props: dict | None) -> Cell | None:
    """The Cell an elevation tile's properties describe (None: no rule)."""
    if not props:
        return None
    if props.get("elev_any"):
        return Cell("any")
    up = props.get("stairs")
    if up:
        style = props.get("stairs_style") or "stairs"
        return Cell("stairs", up=str(up), style=str(style))
    if props.get("elev") is not None:
        return Cell("plain", level=int(props["elev"]))
    return None


def raised(c: Cell | None, by: int) -> Cell | None:
    """A plain cell `by` levels higher; other cells have no height."""
    if c is None or c.kind != "plain" or not by:
        return c
    return replace(c, level=c.level + by)


def step_ok(src: Cell | None, dst: Cell | None, direction: str) -> bool:
    """May a walker step from a cell to its neighbour in `direction`?"""
    if src is None or dst is None:
        return True
    if src.kind == "any" or dst.kind == "any":
        return True
    ax = axis(direction)
    if src.is_stairs and dst.is_stairs and src.up == dst.up:
        return True                       # along or across one staircase
    if dst.is_stairs and axis(dst.up) != ax:
        return False                      # into the side of a staircase
    if src.is_stairs and axis(src.up) != ax:
        return False                      # off the side of a staircase
    if src.is_stairs or dst.is_stairs:
        return True
    return src.level == dst.level         # plain to plain: same height


def same_level(a: Cell | None, b: Cell | None) -> bool:
    """Are two cells at one height for talking or being seen? Staircases
    and `any` cells count as part of both ends."""
    if a is None or b is None or a.kind != "plain" or b.kind != "plain":
        return True
    return a.level == b.level


# ── authoring helpers ────────────────────────────────────────────────
def infer_stairs(levels, is_stair) -> dict[tuple[int, int], str]:
    """For a generator that knows heights: which way each stair cell
    climbs. `levels[y][x]` are heights, `is_stair(x, y)` marks stair
    cells. A run of stair cells climbs toward its higher end; returns
    {(x, y): direction}. Runs whose ends are level are left out (lint
    reports them once written)."""
    h, w = len(levels), len(levels[0]) if levels else 0

    def inside(x, y):
        return 0 <= x < w and 0 <= y < h

    out = {}
    for y in range(h):
        for x in range(w):
            if not is_stair(x, y):
                continue
            best = None
            for d in ("up", "left"):            # each axis once
                ends = []
                for dd in (d, REVERSE[d]):
                    dx, dy = DIRS[dd]
                    cx, cy = x + dx, y + dy
                    while inside(cx, cy) and is_stair(cx, cy):
                        cx, cy = cx + dx, cy + dy
                    ends.append(levels[cy][cx] if inside(cx, cy) else None)
                a, b = ends                     # toward d, away from d
                if a is None or b is None or a == b:
                    continue
                rise = abs(a - b)
                if best is None or rise > best[0]:
                    best = (rise, d if a > b else REVERSE[d])
            if best:
                out[(x, y)] = best[1]
    return out


def validate(cells, w: int, h: int) -> list[tuple[int, int, str]]:
    """Problems in one map's elevation layer; `cells(x, y)` returns the
    Cell at a position (None if empty). Each staircase run must join two
    plain heights along its axis, climbing the way it says."""
    problems = []
    for y in range(h):
        for x in range(w):
            c = cells(x, y)
            if c is None or not c.is_stairs:
                continue
            if c.up not in DIRS:
                problems.append((x, y, f"stairs direction {c.up!r} is not "
                                       "up/down/left/right"))
                continue
            if c.style not in STYLES:
                problems.append((x, y, f"unknown stairs_style {c.style!r}"))
            ends = []
            for d in (c.up, REVERSE[c.up]):
                dx, dy = DIRS[d]
                cx, cy = x + dx, y + dy
                while 0 <= cx < w and 0 <= cy < h:
                    n = cells(cx, cy)
                    if not (n and n.is_stairs and axis(n.up) == axis(c.up)):
                        break
                    cx, cy = cx + dx, cy + dy
                inside = 0 <= cx < w and 0 <= cy < h
                ends.append(cells(cx, cy) if inside else None)
            top, bottom = ends
            if top is None or bottom is None:
                continue                     # off the map: a seamless edge
            if top.kind == "plain" and bottom.kind == "plain" \
                    and top.level <= bottom.level:
                problems.append((x, y, f"stairs climb {c.up} but lead from "
                                       f"height {bottom.level} to {top.level}"))
    return problems


# ── the tileset Tiled paints with ────────────────────────────────────
def tile_specs() -> list[dict]:
    """Elevation tileset tiles, in id order: heights 0-19, stairs and
    ramps in four directions, ladders up and down, and `any`."""
    specs = [{"elev": n} for n in range(MAX_LEVEL + 1)]
    for style in ("stairs", "ramp"):
        for d in ("up", "down", "left", "right"):
            s = {"stairs": d}
            if style != "stairs":
                s["stairs_style"] = style
            specs.append(s)
    for d in ("up", "down"):
        specs.append({"stairs": d, "stairs_style": "ladder"})
    specs.append({"elev_any": True})
    return specs


def tile_id(spec: dict) -> int:
    """The tileset id of a spec from tile_specs (for generators)."""
    return tile_specs().index(spec)


def write_tileset(out_dir: str, tile: int = 16) -> str:
    """Write elevation.png and elevation.tsx into `out_dir` (a game
    folder); returns the .tsx path. Heights are a colour ramp with the
    number; stairs show an arrow pointing uphill."""
    import pygame

    specs = tile_specs()
    cols = 8
    rows = -(-len(specs) // cols)
    if not pygame.font.get_init():
        pygame.font.init()
    font = pygame.font.Font(None, tile)
    sheet = pygame.Surface((cols * tile, rows * tile), pygame.SRCALPHA)
    for i, s in enumerate(specs):
        cx, cy = (i % cols) * tile, (i // cols) * tile
        r = pygame.Rect(cx, cy, tile, tile)
        if "elev" in s:
            t = s["elev"] / MAX_LEVEL
            col = (int(40 + 200 * t), int(90 + 120 * (1 - abs(t - .5) * 2)),
                   int(220 - 180 * t), 150)
            sheet.fill(col, r)
            txt = font.render(str(s["elev"]), True, (255, 255, 255))
            sheet.blit(txt, txt.get_rect(center=r.center))
        elif s.get("elev_any"):
            sheet.fill((200, 200, 200, 150), r)
            txt = font.render("*", True, (40, 40, 40))
            sheet.blit(txt, txt.get_rect(center=r.center))
        else:
            style = s.get("stairs_style", "stairs")
            sheet.fill({"stairs": (230, 170, 60, 160), "ramp": (120, 200, 120, 160),
                        "ladder": (170, 120, 220, 160)}[style], r)
            dx, dy = DIRS[s["stairs"]]
            m, q = r.center, tile // 3
            tip = (m[0] + dx * q, m[1] + dy * q)
            base = (m[0] - dx * q, m[1] - dy * q)
            px, py = -dy * q // 1.5, dx * q // 1.5
            pygame.draw.line(sheet, (40, 30, 20), base, tip, 2)
            pygame.draw.polygon(sheet, (40, 30, 20), [
                tip, (tip[0] - dx * q // 1.5 + px, tip[1] - dy * q // 1.5 + py),
                (tip[0] - dx * q // 1.5 - px, tip[1] - dy * q // 1.5 - py)])
        pygame.draw.rect(sheet, (0, 0, 0, 90), r, 1)
    os.makedirs(out_dir, exist_ok=True)
    pygame.image.save(sheet, os.path.join(out_dir, "elevation.png"))

    def prop(k, v):
        if isinstance(v, bool):
            return f'<property name="{k}" type="bool" value="{str(v).lower()}"/>'
        if isinstance(v, int):
            return f'<property name="{k}" type="int" value="{v}"/>'
        return f'<property name="{k}" value="{v}"/>'
    tiles = "\n".join(
        f'  <tile id="{i}"><properties>'
        + "".join(prop(k, v) for k, v in s.items()) + "</properties></tile>"
        for i, s in enumerate(specs))
    path = os.path.join(out_dir, "elevation.tsx")
    with open(path, "w") as f:
        f.write('<?xml version="1.0" encoding="UTF-8"?>\n'
                f'<tileset version="1.10" name="elevation" tilewidth="{tile}"'
                f' tileheight="{tile}" tilecount="{len(specs)}" columns="{cols}">\n'
                f' <image source="elevation.png" width="{cols * tile}"'
                f' height="{rows * tile}"/>\n{tiles}\n</tileset>\n')
    return path


if __name__ == "__main__":                     # pragma: no cover
    if len(sys.argv) != 2:
        sys.exit("usage: python -m pkmn.game.elevation <game_dir>")
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    print("wrote", write_tileset(sys.argv[1]))
