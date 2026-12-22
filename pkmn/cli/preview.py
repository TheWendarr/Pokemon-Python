"""pkmn-preview: render a game's maps to PNGs, for review and diffs.

    pkmn-preview examples/velmire out/               # every map
    pkmn-preview examples/velmire out/ mossgrave     # some maps
    pkmn-preview examples/velmire out/ --region      # the seamless world as one image
    pkmn-preview examples/velmire out/ --elev        # heights and stairs on top

Draws every visible tile layer (first animation frame) at native size,
scaled by --scale (default 2). Objects are marked unless --no-objects:
NPCs and trainers red, signs yellow, warps blue, triggers magenta,
spawns green, items orange. --elev prints each cell's height from the `elevation`
layer and an arrow on every stair cell, pointing uphill.

Reads the TMX files directly, so it runs without starting the game.
"""
from __future__ import annotations

import argparse
import os
import re
import sys
import xml.etree.ElementTree as ET

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

T = 16
MARKS = {"npc": (230, 40, 40), "trainer": (230, 40, 40), "sign": (240, 220, 40),
         "warp": (40, 120, 240), "trigger": (220, 40, 220), "spawn": (40, 230, 40),
         "item": (240, 140, 40), "hidden_item": (150, 90, 30),
         "boulder": (120, 110, 100), "platform": (136, 148, 172),
         "berry_plot": (120, 200, 60), "honey_tree": (230, 170, 40)}
OPPOSITE = {"north": "south", "south": "north", "east": "west", "west": "east"}


class Sheets:
    """The tilesets a map uses, by firstgid (cached across maps)."""

    def __init__(self):
        self.cache = {}

    def load(self, map_path, ts_el):
        import pygame
        src = ts_el.get("source")
        path = os.path.normpath(os.path.join(os.path.dirname(map_path), src)) if src else None
        key = path or (map_path, ts_el.get("firstgid"))
        if key not in self.cache:
            root = ET.parse(path).getroot() if path else ts_el
            img = root.find("image")
            base = os.path.dirname(path) if path else os.path.dirname(map_path)
            sheet = pygame.image.load(os.path.join(base, img.get("source")))
            props = {}
            for tile in root.findall("tile"):
                p = {q.get("name"): q.get("value") for q in tile.iter("property")}
                if p:
                    props[int(tile.get("id"))] = p
            self.cache[key] = (sheet, int(root.get("columns")), props)
        return self.cache[key]


def _gids(layer):
    return [int(v) for v in re.split(r"[,\s]+", layer.find("data").text.strip())]


def render(game_dir, name, *, objects=True, elev=False, sheets=None, font=None):
    """One map as a Surface at native size."""
    import pygame
    sheets = sheets or Sheets()
    path = os.path.join(game_dir, "maps", f"{name}.tmx")
    root = ET.parse(path).getroot()
    w, h = int(root.get("width")), int(root.get("height"))
    tilesets = sorted(((int(ts.get("firstgid")), sheets.load(path, ts))
                       for ts in root.findall("tileset")), key=lambda t: t[0])

    def lookup(gid):
        for first, ts in reversed(tilesets):
            if gid >= first:
                return ts, gid - first
        return None, 0

    out = pygame.Surface((w * T, h * T), pygame.SRCALPHA)
    elev_layer = None
    for layer in root.findall("layer"):
        if layer.get("name") == "elevation":
            elev_layer = layer
        if layer.get("visible") == "0":
            continue
        for i, gid in enumerate(_gids(layer)):
            gid &= 0x1FFFFFFF                     # drop Tiled's flip bits
            if not gid:
                continue
            (sheet, cols, _), local = lookup(gid)
            out.blit(sheet, ((i % w) * T, (i // w) * T),
                     ((local % cols) * T, (local // cols) * T, T, T))
    if elev and elev_layer is not None:
        _draw_elev(out, w, _gids(elev_layer), lookup, font)
    if objects:
        for o in root.iter("object"):
            c = MARKS.get(o.get("name"))
            if c:
                x, y = int(float(o.get("x"))), int(float(o.get("y")))
                pygame.draw.rect(out, (0, 0, 0), (x + 4, y + 4, 8, 8))
                pygame.draw.rect(out, c, (x + 5, y + 5, 6, 6))
    return out


def _draw_elev(out, w, gids, lookup, font):
    import pygame
    shade = pygame.Surface((T, T), pygame.SRCALPHA)
    arrows = {"up": [(8, 2), (3, 9), (13, 9)], "down": [(8, 14), (3, 7), (13, 7)],
              "left": [(2, 8), (9, 3), (9, 13)], "right": [(14, 8), (7, 3), (7, 13)]}
    for i, gid in enumerate(gids):
        if not gid:
            continue
        (_, _, props), local = lookup(gid)
        p = props.get(local, {})
        x, y = (i % w) * T, (i // w) * T
        if "stairs" in p:
            pts = [(x + a, y + b) for a, b in arrows.get(p["stairs"], [])]
            if pts:
                pygame.draw.polygon(out, (0, 0, 0), pts)
                pygame.draw.polygon(out, (255, 230, 80), pts, 1)
        elif "elev" in p:
            lv = int(p["elev"])
            shade.fill((255, 255, 255, min(150, 18 * lv)) if lv else (0, 0, 0, 0))
            out.blit(shade, (x, y))
            if font:
                t = font.render(str(lv), True, (0, 0, 0))
                out.blit(t, (x + T - t.get_width() - 1, y + 1))


def map_props(game_dir, name) -> dict:
    root = ET.parse(os.path.join(game_dir, "maps", f"{name}.tmx")).getroot()
    out = {"w": int(root.get("width")), "h": int(root.get("height"))}
    props = root.find("properties")
    if props is not None:
        for p in props.findall("property"):
            out[p.get("name")] = p.get("value")
    return out


def region_layout(game_dir, names) -> dict:
    """{map: (x, y)} in tiles for every map joined to the first by
    seamless connections (the engine's geometry, contract.py)."""
    info = {n: map_props(game_dir, n) for n in names}
    seed = next((n for n in names if any(k.startswith("connect_") for k in info[n])), None)
    if seed is None:
        return {}
    pos, todo = {seed: (0, 0)}, [seed]
    while todo:
        a = todo.pop()
        ax, ay = pos[a]
        A = info[a]
        for d in OPPOSITE:
            b = A.get(f"connect_{d}")
            if not b or b in pos or b not in info:
                continue
            off = int(A.get(f"offset_{d}", 0) or 0)
            B = info[b]
            pos[b] = {"north": (ax + off, ay - B["h"]), "south": (ax + off, ay + A["h"]),
                      "west": (ax - B["w"], ay + off), "east": (ax + A["w"], ay + off)}[d]
            todo.append(b)
    return pos


def render_region(game_dir, names, **kw):
    import pygame
    pos = region_layout(game_dir, names)
    if not pos:
        return None
    imgs = {n: render(game_dir, n, **kw) for n in pos}
    x0 = min(x for x, _ in pos.values())
    y0 = min(y for _, y in pos.values())
    x1 = max(x * T + imgs[n].get_width() for n, (x, _) in pos.items()) - x0 * T
    y1 = max(y * T + imgs[n].get_height() for n, (_, y) in pos.items()) - y0 * T
    out = pygame.Surface((x1, y1), pygame.SRCALPHA)
    out.fill((16, 16, 24))
    for n, (x, y) in pos.items():
        out.blit(imgs[n], ((x - x0) * T, (y - y0) * T))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pkmn-preview", description=__doc__.split("\n")[0])
    ap.add_argument("game")
    ap.add_argument("out")
    ap.add_argument("maps", nargs="*")
    ap.add_argument("--region", action="store_true",
                    help="stitch the seamless maps into region.png")
    ap.add_argument("--elev", action="store_true", help="overlay heights and stairs")
    ap.add_argument("--no-objects", action="store_true", help="don't mark objects")
    ap.add_argument("--scale", type=int, default=2)
    a = ap.parse_args(argv)
    import pygame
    pygame.init()
    if pygame.display.get_surface() is None:
        pygame.display.set_mode((1, 1))
    font = pygame.font.Font(None, 12) if a.elev else None
    names = a.maps or sorted(f[:-4] for f in os.listdir(os.path.join(a.game, "maps"))
                             if f.endswith(".tmx"))
    os.makedirs(a.out, exist_ok=True)
    kw = {"objects": not a.no_objects, "elev": a.elev, "sheets": Sheets(), "font": font}

    def save(img, fname):
        if a.scale != 1:
            img = pygame.transform.scale(img, (img.get_width() * a.scale,
                                               img.get_height() * a.scale))
        pygame.image.save(img, os.path.join(a.out, fname))

    if a.region:
        img = render_region(a.game, names, **kw)
        if img is None:
            print("no seamless connections to stitch", file=sys.stderr)
            return 1
        save(img, "region.png")
        print("wrote", os.path.join(a.out, "region.png"))
        return 0
    for n in names:
        save(render(a.game, n, **kw), f"{n}.png")
    print("wrote", len(names), "previews to", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
