"""Loading .tmx files without a copy of the whole tileset in every map.

pytmx cuts every tile of a tileset into its own image, and indexes them
all, for each map it loads. With a big shared tileset that is tens of
megabytes a map, most of it for tiles the map never uses. Here the tile
images are cut once and shared, and a loaded map forgets what it doesn't
use. Shared images must not be drawn on.
"""
from __future__ import annotations

import os

import pygame
import pytmx
from pytmx.util_pygame import pygame_image_loader

# (file, transparent colour, display format) -> (file stamp, cut, {tile: image})
_SHEETS: dict[tuple, tuple] = {}


def _stamp(path: str) -> tuple:
    st = os.stat(path)
    return st.st_mtime_ns, st.st_size


def _display_format():
    screen = pygame.display.get_surface()       # tiles are converted to match it
    return screen and (screen.get_bitsize(), screen.get_masks())


def shared_image_loader(filename, colorkey, **kwargs):
    """pytmx's pygame image loader, with one image for each tile however
    many maps use it. A sheet that changed on disk is read again."""
    path = os.path.realpath(filename)
    key = (path, colorkey, _display_format())
    stamp = _stamp(path)
    if key not in _SHEETS or _SHEETS[key][0] != stamp:
        _SHEETS[key] = (stamp, pygame_image_loader(path, colorkey, **kwargs), {})
    _, cut, tiles = _SHEETS[key]

    def load(rect=None, flags=None):
        tile = (rect, flags and tuple(flags))
        if tile not in tiles:
            tiles[tile] = cut(rect, flags)
        return tiles[tile]
    return load


def drop_unused(tmx: pytmx.TiledMap) -> pytmx.TiledMap:
    """Forget the numbers and properties of tiles the map doesn't use: not
    in a layer, an object or the border, nor a frame of one that is."""
    used = {gid for layer in tmx.layers
            if isinstance(layer, pytmx.TiledTileLayer)
            for row in layer.data for gid in row}
    used |= {o.gid for o in tmx.objects if o.gid}
    border = str(tmx.properties.get("border") or "")
    if border.isdigit():
        used |= {gid for gid, _ in tmx.gidmap.get(int(border), ())}
    todo = list(used)
    while todo:
        for frame in (tmx.tile_properties.get(todo.pop()) or {}).get("frames") or ():
            if frame.gid not in used:
                used.add(frame.gid)
                todo.append(frame.gid)
    tmx.tile_properties = {g: p for g, p in tmx.tile_properties.items() if g in used}
    tmx.tiledgidmap = {g: n for g, n in tmx.tiledgidmap.items() if g in used}
    tmx.imagemap = {k: v for k, v in tmx.imagemap.items()
                    if v == 0 or v[0] in used}     # (0, 0) maps to a bare 0
    for number in list(tmx.gidmap):
        kept = [pair for pair in tmx.gidmap[number] if pair[0] in used]
        if kept:
            tmx.gidmap[number] = kept
        else:
            del tmx.gidmap[number]
    return tmx


def load_map(path: str) -> pytmx.TiledMap:
    """A .tmx file with its tile images, ready to draw."""
    return drop_unused(pytmx.TiledMap(path, image_loader=shared_image_loader))
