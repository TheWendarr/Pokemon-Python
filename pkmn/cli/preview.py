"""pkmn-preview: render a game's maps to PNGs, for review and diffs.

    pkmn-preview examples/velmire out/               # every map
    pkmn-preview examples/velmire out/ mossgrave     # some maps
    pkmn-preview examples/velmire out/ --region      # the seamless world as one image
    pkmn-preview examples/velmire out/ --apron       # with the ground beyond the edges
    pkmn-preview examples/velmire out/ --elev        # heights and stairs on top

Draws every visible tile layer (first animation frame) and the scenery at
native size, scaled by --scale (default 2). Objects are marked unless --no-objects:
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
from types import SimpleNamespace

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


def _root(game_dir, name):
    return ET.parse(os.path.join(game_dir, "maps", f"{name}.tmx")).getroot()


def _props(el) -> dict:
    """The properties of an object, as the engine reads them."""
    read = {"int": int, "float": float, "bool": lambda v: v == "true"}
    return {p.get("name"): read.get(p.get("type"), str)(p.get("value", p.text or ""))
            for p in el.iter("property")}


def draw_scenery(out, game_dir, places) -> None:
    """What stands on the maps, back to front (pkmn/game/scenery.py), all of
    it as if every flag were set. `places`: [(map, x, y)], where in the
    picture each map's corner is."""
    import pygame

    from ..game import scenery
    if not os.path.isfile(os.path.join(game_dir, scenery.FILE)):
        return
    pictures = scenery.Atlas(game_dir)
    sheet = pygame.image.load(pictures.path)
    row = []
    for name, x, y in places:
        for o in _root(game_dir, name).iter("object"):
            if o.get("name") != "scenery":
                continue
            p = scenery.place(pictures, SimpleNamespace(
                properties=_props(o), x=float(o.get("x")), y=float(o.get("y"))))
            order = p.z, not p.art.flat, y + p.foot
            row.append((order, p, x + p.rect[0], y + p.rect[1]))
    for _, p, x, y in sorted(row, key=lambda e: e[0]):
        img = sheet.subsurface(p.art.at)
        out.blit(pygame.transform.flip(img, True, False) if p.flip else img, (x, y))


def draw_marks(out, game_dir, name, x0=0, y0=0) -> None:
    """A small coloured square on every npc, door, sign and so on."""
    import pygame
    for o in _root(game_dir, name).iter("object"):
        c = MARKS.get(o.get("name"))
        if c:
            x, y = x0 + int(float(o.get("x"))), y0 + int(float(o.get("y")))
            pygame.draw.rect(out, (0, 0, 0), (x + 4, y + 4, 8, 8))
            pygame.draw.rect(out, c, (x + 5, y + 5, 6, 6))


def draw_aprons(out, game_dir, places, sheets) -> None:
    """The ground beyond the open edges (pkmn/game/apron.py). `places`:
    [(map, x, y)] as for draw_scenery."""
    from ..game import apron
    plots = [apron.plot(n, os.path.join(game_dir, "maps", f"{n}.tmx"), x // T, y // T)
             for n, x, y in places]
    taken = {(x, y) for p in plots for x in range(p.x, p.x + p.w)
             for y in range(p.y, p.y + p.h)}
    nearest = {}                                    # cell -> (how far, map)
    for p in plots:
        m = p.margin
        for y in range(p.y - m, p.y + p.h + m):
            for x in range(p.x - m, p.x + p.w + m) if m else ():
                if (x, y) not in taken:
                    dx, dy = p.far(x, y)
                    best = dx * dx + dy * dy, p.id
                    nearest[x, y] = min(best, nearest.get((x, y), best))
    imgs = {p.id: render(game_dir, p.id, objects=False, scenery=False,
                         sheets=sheets, path=p.apron) for p in plots if p.margin}
    corner = {p.id: (p.x - p.margin, p.y - p.margin) for p in plots}
    for (x, y), (_, n) in nearest.items():
        ox, oy = corner[n]
        out.blit(imgs[n], (x * T, y * T), ((x - ox) * T, (y - oy) * T, T, T))


def margin_of(game_dir, name) -> int:
    from ..game import apron
    return apron.plot(name, os.path.join(game_dir, "maps", f"{name}.tmx")).margin


def render_apron(game_dir, name, *, objects=True, sheets=None, **kw):
    """One map with the ground beyond its edges, as if it had no neighbour."""
    import pygame
    inner = render(game_dir, name, objects=False, scenery=False, sheets=sheets, **kw)
    m = margin_of(game_dir, name) * T
    out = pygame.Surface((inner.get_width() + 2 * m, inner.get_height() + 2 * m),
                         pygame.SRCALPHA)
    draw_aprons(out, game_dir, [(name, m, m)], sheets)
    out.blit(inner, (m, m))
    draw_scenery(out, game_dir, [(name, m, m)])
    if objects:
        draw_marks(out, game_dir, name, m, m)
    return out


def render(game_dir, name, *, objects=True, elev=False, sheets=None, font=None,
           scenery=True, path=""):
    """One map as a Surface at native size. `path`: another file to draw."""
    import pygame
    sheets = sheets or Sheets()
    path = path or os.path.join(game_dir, "maps", f"{name}.tmx")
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
        if layer.get("visible") == "0" or layer.get("name") == "rules":
            continue
        for i, gid in enumerate(_gids(layer)):
            gid &= 0x1FFFFFFF                     # drop Tiled's flip bits
            if not gid:
                continue
            (sheet, cols, _), local = lookup(gid)
            out.blit(sheet, ((i % w) * T, (i // w) * T),
                     ((local % cols) * T, (local // cols) * T, T, T))
    if scenery:
        draw_scenery(out, game_dir, [(name, 0, 0)])
    if elev and elev_layer is not None:
        _draw_elev(out, w, _gids(elev_layer), lookup, font)
    if objects:
        draw_marks(out, game_dir, name)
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


def render_region(game_dir, names, objects=True, **kw):
    import pygame
    pos = region_layout(game_dir, names)
    if not pos:
        return None
    imgs = {n: render(game_dir, n, objects=False, scenery=False, **kw) for n in pos}
    m = max(margin_of(game_dir, n) for n in pos)
    x0 = min(x for x, _ in pos.values()) - m
    y0 = min(y for _, y in pos.values()) - m
    x1 = max(x * T + imgs[n].get_width() for n, (x, _) in pos.items()) + (m - x0) * T
    y1 = max(y * T + imgs[n].get_height() for n, (_, y) in pos.items()) + (m - y0) * T
    out = pygame.Surface((x1, y1), pygame.SRCALPHA)
    out.fill((16, 16, 24))
    for n, (x, y) in pos.items():
        out.blit(imgs[n], ((x - x0) * T, (y - y0) * T))
    places = [(n, (x - x0) * T, (y - y0) * T) for n, (x, y) in pos.items()]
    draw_aprons(out, game_dir, places, kw.get("sheets"))
    draw_scenery(out, game_dir, places)           # a tree may stand on a border
    if objects:
        for place in places:
            draw_marks(out, game_dir, *place)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pkmn-preview", description=__doc__.split("\n")[0])
    ap.add_argument("game")
    ap.add_argument("out")
    ap.add_argument("maps", nargs="*")
    ap.add_argument("--region", action="store_true",
                    help="stitch the seamless maps into region.png")
    ap.add_argument("--elev", action="store_true", help="overlay heights and stairs")
    ap.add_argument("--apron", action="store_true",
                    help="show each map with the ground beyond its edges "
                         "(always there with --region)")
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
        save((render_apron if a.apron else render)(a.game, n, **kw), f"{n}.png")
    print("wrote", len(names), "previews to", a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
