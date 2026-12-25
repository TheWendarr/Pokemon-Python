"""Loading .tmx files without the whole tileset in every map.

pytmx reads a map's tilesets in full every time: it describes, numbers and
cuts out each tile, used or not. With a big shared tileset that is a tenth
of a second and tens of megabytes a map. Here a tileset file is read once,
a map takes from it only the tiles it uses, and maps share the images.
Shared images must not be drawn on.
"""
from __future__ import annotations

import os
from collections import Counter
from xml.etree import ElementTree

import pygame
import pytmx
from pytmx.util_pygame import pygame_image_loader

# (file, transparent colour, display format) -> (file stamp, cut, {tile: image})
_SHEETS: dict[tuple, tuple] = {}
# (.tsx file, its folder as seen from the map) -> (file stamp, _Tileset)
_TILESETS: dict[tuple, tuple] = {}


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


class _Tileset:
    """A <tileset> element taken apart, so that a map can have some of it."""

    def __init__(self, node, folder: str = ""):
        """`folder`: where the tileset lies, seen from the map. pytmx looks
        for the pictures of a tileset inside a map from there."""
        self.attrib = node.attrib
        self.tiles = {int(t.get("id")): t for t in node.findall("tile")}
        self.rest = [child for child in node if child.tag != "tile"]
        for image in node.iter("image"):
            if image.get("source"):
                image.set("source", os.path.join(folder, image.get("source")))
        # every tile's property names, for the linter: name -> how many tiles
        self.flags = Counter(name for tile in self.tiles.values()
                             for name in self._names(tile))

    @staticmethod
    def _names(tile) -> set:
        """The names of the properties pytmx gives a tile."""
        names = {*tile.attrib, "width", "height", "frames",
                 *(p.get("name") for p in tile.iterfind("properties/property"))}
        if tile.find("image") is not None:
            names |= {"source", "trans"}
        if tile.find("objectgroup") is not None:
            names.add("colliders")
        return names

    def part(self, firstgid: int, numbers) -> ElementTree.Element:
        """The element with only the tiles of these numbers in the .tmx,
        and the frames they are animated with."""
        used: set = set()
        todo = [n - firstgid for n in numbers]
        while todo:
            i = todo.pop()
            if i in used or i not in self.tiles:
                continue
            used.add(i)
            todo += [int(f.get("tileid")) for f in self.tiles[i].iter("frame")]
        out = ElementTree.Element("tileset", self.attrib, firstgid=str(firstgid))
        out.extend([*self.rest, *(self.tiles[i] for i in sorted(used))])
        return out


def _read_tileset(path: str, folder: str) -> _Tileset:
    """A .tsx file, read once and again only when it changes."""
    key, stamp = (path, folder), _stamp(path)
    if key not in _TILESETS or _TILESETS[key][0] != stamp:
        _TILESETS[key] = (stamp, _Tileset(ElementTree.parse(path).getroot(),
                                          folder))
    return _TILESETS[key][1]


class SlimMap(pytmx.TiledMap):
    """A map that knows only the tiles it uses: those in a layer, an object
    or the border, and the frames of the animated ones. `tile_flags` counts
    the property names of all tiles in its tilesets, used or not."""

    _tilesets_read = False

    def parse_xml(self, node) -> "SlimMap":
        tilesets = node.findall("tileset")
        for ts in tilesets:
            node.remove(ts)
        super().parse_xml(node)           # layers and objects number their tiles
        border = str(self.properties.get("border") or "")
        if border.isdigit():
            self.register_gid(int(border))
        flags: Counter = Counter()
        for ts in tilesets:
            self.add_tileset(pytmx.TiledTileset(self, self._used_part(ts, flags)))
        self.tile_flags = flags
        for obj in self.objects:          # a tile object has its tile's properties
            if obj.gid:
                for k, v in (self.get_tile_properties_by_gid(obj.gid) or {}).items():
                    obj.properties.setdefault(k, v)
        self._tilesets_read = True
        self.reload_images()
        return self

    def _used_part(self, node, flags: Counter):
        source = node.get("source")
        if source is None:                       # written into the map itself
            tileset = _Tileset(node)
        else:
            path = os.path.abspath(os.path.join(
                os.path.dirname(self.filename), source))
            if not source.lower().endswith(".tsx") or not os.path.isfile(path):
                return node                      # pytmx says what is wrong
            tileset = _read_tileset(path, os.path.dirname(source))
        flags.update(tileset.flags)
        return tileset.part(int(node.get("firstgid")), self.gidmap)

    def reload_images(self) -> None:
        """pytmx's own goes through every tile of a sheet."""
        if not self._tilesets_read:
            return
        folder = os.path.dirname(self.filename)
        self.images = [None] * self.maxgid
        for ts in self.tilesets:
            if ts.source is None:
                continue
            cut = self.image_loader(os.path.join(folder, ts.source),
                                    getattr(ts, "trans", None), tileset=ts)
            xs, ys = (range(ts.margin, size + ts.margin - tile + 1,
                            tile + ts.spacing)
                      for size, tile in ((ts.width, ts.tilewidth),
                                         (ts.height, ts.tileheight)))
            for number, gids in self.gidmap.items():
                i = number - ts.firstgid
                if 0 <= i < len(xs) * len(ys):
                    rect = (xs[i % len(xs)], ys[i // len(xs)],
                            ts.tilewidth, ts.tileheight)
                    for gid, flags in gids:
                        self.images[gid] = cut(rect, flags)
        for layer in self.layers:
            if isinstance(layer, pytmx.TiledImageLayer) and layer.source:
                layer.gid, self.maxgid = self.maxgid, self.maxgid + 1
                self.images.append(self.image_loader(
                    os.path.join(folder, layer.source), layer.trans)())
        for gid, props in self.tile_properties.items():
            if props.get("source"):              # a tile with its own picture
                self.images[gid] = self.image_loader(
                    os.path.join(folder, props["source"]), props.get("trans"))()


def load_map(path: str, images: bool = True) -> SlimMap:
    """A .tmx file, with its tile images ready to draw if `images`."""
    return SlimMap(path, image_loader=shared_image_loader) if images \
        else SlimMap(path)
