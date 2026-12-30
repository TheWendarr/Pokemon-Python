"""The region map: where every place lies, for the Town Map and Fly.

A game gets one for free: seamless maps already know how they join, so the
region is laid out from their connections and drawn in miniature, showing
only the maps the player has been to. A game that wants its own picture
puts a `region_map.json` in its folder:

    {"name": "Isle", "image": "region.png", "cell": 8, "places": [
        {"name": "Port Town", "maps": ["port", "port_house"],
         "x": 3, "y": 5, "w": 2, "h": 1, "about": "A windy harbour."}]}

`x`, `y`, `w` and `h` count cells of `cell` pixels on the image. A list of
such objects makes several regions; SELECT turns the page.

A place with a `kind` ("town", "route" or "dungeon") gets a marker that is
grey until the player has been there. Towns are squares that turn blue,
routes and dungeons circles that turn green; `"shapes": {"town": "circle"}`
in the region draws a kind the other way.
"""
from __future__ import annotations

import os
from collections import deque
from dataclasses import dataclass, field

import pygame

from . import scenery
from .contract import rebase

UNSEEN = (58, 74, 104)
SHAPES = {"town": "square", "route": "circle", "dungeon": "circle"}


@dataclass
class Spot:
    """A named place the cursor can rest on."""
    name: str
    rect: tuple                 # x, y, w, h in map units
    maps: tuple
    about: str = ""
    fly: str = ""               # the map to fly to, if any is a Fly target
    kind: str = ""              # a key of SHAPES, or "" for a plain dot

    @property
    def centre(self) -> tuple:
        x, y, w, h = self.rect
        return x + w / 2, y + h / 2

    def discovered(self, visited) -> bool:
        """Has the player been there? For a town they can fly to, only its
        own map counts, so what looks discovered can be flown to."""
        return self.fly in visited if self.fly \
            else any(m in visited for m in self.maps)


@dataclass
class RegionMap:
    size: tuple                               # width, height in map units
    spots: list = field(default_factory=list)
    areas: dict = field(default_factory=dict)  # map id -> rect in units
    name: str = ""
    picture: str = ""                         # path of the game's own image
    unit: int = 1                             # image pixels per map unit
    shapes: dict = field(default_factory=lambda: dict(SHAPES))

    def spot_of(self, map_id: str) -> Spot | None:
        return next((s for s in self.spots if map_id in s.maps), None)


def layout(world, start: str) -> dict:
    """{map id: (x, y)} in tiles for every map joined seamlessly to
    `start`, directly or through others."""
    first = world._try(start)
    if first is None or not first.connections:
        return {}
    pos, todo = {start: (0, 0)}, deque([start])
    while todo:
        tm = world.get(todo.popleft())
        ox, oy = pos[tm.id]
        for d, (nb_id, offset) in tm.connections.items():
            nb = world._try(nb_id)
            if nb is None or nb_id in pos:
                continue
            nx, ny = rebase(d, 0, 0, tm.width, tm.height,
                            nb.width, nb.height, offset)
            pos[nb_id] = (ox - nx, oy - ny)
            todo.append(nb_id)
    return pos


def through_doors(world, start: str, wanted) -> str | None:
    """The nearest map in `wanted`, going through warps and over edges: a
    house belongs to the town its door opens onto."""
    return _nearest(world, start, lambda tm, mid: mid in wanted)


def place_beyond(world, start: str) -> str:
    """The name of the nearest place that has one, for a room without."""
    mid = _nearest(world, start, lambda tm, mid: tm and _label(tm))
    return _label(world.get(mid)) if mid else ""


def _nearest(world, start: str, ok) -> str | None:
    """The first map for which `ok(tilemap or None, id)` holds."""
    seen, todo = {start}, deque([start])
    while todo:
        mid = todo.popleft()
        tm = world._try(mid)
        if ok(tm, mid):
            return mid
        if tm is None:
            continue
        for nxt in [w.to_map for w in tm.warps.values()] \
                + [c[0] for c in tm.connections.values()]:
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    return None


def _label(tm) -> str:
    return str(tm.props.get("place") or tm.props.get("fly_name") or "")


def from_maps(world, start: str) -> RegionMap | None:
    """Lay the region out from its seamless maps."""
    pos = layout(world, start)
    if not pos:
        return None
    x0, y0 = min(x for x, _ in pos.values()), min(y for _, y in pos.values())
    areas = {m: (x - x0, y - y0, world.get(m).width, world.get(m).height)
             for m, (x, y) in pos.items()}
    size = (max(x + w for x, _, w, _ in areas.values()),
            max(y + h for _, y, _, h in areas.values()))
    named: dict[str, list] = {}
    for m in areas:
        if _label(world.get(m)):
            named.setdefault(_label(world.get(m)), []).append(m)
    spots = [Spot(name, areas[ms[0]], tuple(ms),
                  fly=next((m for m in ms
                            if world.get(m).props.get("fly_name")), ""))
             for name, ms in named.items()]
    return RegionMap(size, spots, areas)


def from_file(spec: dict, world, root: str) -> RegionMap:
    """One region of the game's region_map.json."""
    unit = max(1, int(spec.get("cell", 8)))
    path = os.path.join(root, spec.get("image", ""))
    spots, areas = [], {}
    for p in spec.get("places", []):
        rect = (int(p["x"]), int(p["y"]), int(p.get("w", 1)),
                int(p.get("h", 1)))
        maps = tuple(p.get("maps", []))
        tms = [(m, world._try(m)) for m in maps]
        spots.append(Spot(
            p["name"], rect, maps, p.get("about", ""),
            next((m for m, tm in tms if tm and tm.props.get("fly_name")), ""),
            p.get("kind", "")))
        areas.update({m: rect for m in maps})
    size = (max([32] + [s.rect[0] + s.rect[2] for s in spots]),
            max([24] + [s.rect[1] + s.rect[3] for s in spots]))
    if spec.get("image") and os.path.isfile(path):
        w, h = pygame.image.load(path).get_size()
        size = (max(1, w // unit), max(1, h // unit))
    else:
        path = ""
    return RegionMap(size, spots, areas, spec.get("name", ""), path, unit,
                     {**SHAPES, **spec.get("shapes", {})})


def for_game(game, world, here: str) -> list[RegionMap]:
    """The game's region maps, the one holding `here` first; [] if there
    is nothing to show."""
    spec = game.fs.read_json("region_map.json")
    if spec:
        regions = [from_file(s, world, game.game_dir)
                   for s in (spec if isinstance(spec, list) else [spec])]
        at = through_doors(world, here, {m for r in regions for m in r.areas})
        return sorted(regions, key=lambda r: at not in r.areas)
    start = here
    tm = world._try(here)
    if tm is None or not tm.connections:
        seamless = {m for m in game.state.visited_maps
                    if world._try(m) and world.get(m).connections}
        start = through_doors(world, here, seamless) or ""
    region = from_maps(world, start) if start else None
    return [region] if region else []


# ── the picture ──────────────────────────────────────────────────────
def _mean(img) -> tuple:
    return tuple(pygame.transform.average_color(img, consider_alpha=True)[:3])


def draw_map(tm) -> pygame.Surface:
    """A map in miniature: one pixel for each tile, in its mean colour."""
    out = pygame.Surface((tm.width, tm.height))
    out.fill(UNSEEN)
    colors: dict = {}
    for li in tm.tile_layers:
        for y in range(tm.height):
            for x in range(tm.width):
                gid = tm.tmx.get_tile_gid(x, y, li)
                if not gid:
                    continue
                if gid not in colors:
                    img = tm.tmx.get_tile_image_by_gid(gid)
                    # with an alpha channel, or the mean colour comes out black
                    img = img and img.convert_alpha()
                    full = img is not None and _opaque(img)
                    colors[gid] = _mean(img) if full else None
                if colors[gid]:
                    out.set_at((x, y), colors[gid])
    scenery.miniature(tm, out)
    return out


def _opaque(img) -> bool:
    """Does the tile cover most of its cell? (Fences and flowers don't.)"""
    n = pygame.mask.from_surface(img).count()
    return n * 2 > img.get_width() * img.get_height()


def picture(region: RegionMap, world, visited) -> pygame.Surface:
    """The whole region: the game's image, or the maps in miniature."""
    if region.picture:
        return pygame.image.load(region.picture).convert_alpha()
    out = pygame.Surface(region.size, pygame.SRCALPHA)
    for mid, (x, y, w, h) in region.areas.items():
        if mid in visited and region.unit == 1 and world._try(mid):
            out.blit(draw_map(world.get(mid)), (x, y))
        else:
            out.fill(UNSEEN, (x, y, w, h))
    return out
