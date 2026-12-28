"""The ground beyond a map's open edges.

The map property `apron` names a second .tmx, a few tiles bigger than the map
on every side, which is drawn around it where no other map is connected. It
is only for show: nobody walks there. Where several reach, the nearest map's
is drawn, whichever map the player is on, so nothing changes as they cross
from one to the next.

This is the geometry, without pygame, for the game (tilemap.World), the
linter and the previews.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from xml.etree import ElementTree

from .contract import DIRECTIONS, rebase

_HEADS: dict[str, tuple] = {}       # path -> (file stamp, head)


def head(path: str) -> tuple[int, int, dict]:
    """(width, height, {property: text}) of a .tmx file, without its layers."""
    st = os.stat(path)
    stamp = st.st_mtime_ns, st.st_size
    if path not in _HEADS or _HEADS[path][0] != stamp:
        with open(path, "rb") as f:
            _HEADS[path] = stamp, _read_head(f)
    return _HEADS[path][1]


def _read_head(f) -> tuple[int, int, dict]:
    parser = ElementTree.XMLPullParser(("start", "end"))
    size, chunk = (0, 0), f.read(2048)
    while chunk:
        parser.feed(chunk)
        for event, el in parser.read_events():
            if event == "start" and el.tag == "map":
                size = int(el.get("width")), int(el.get("height"))
            elif event == "end" and el.tag == "properties":
                return *size, {p.get("name"): p.get("value", p.text or "") for p in el}
            elif event == "start" and el.tag in ("tileset", "layer", "objectgroup"):
                return *size, {}
        chunk = f.read(2048)
    return *size, {}


def margin(size: tuple, around: tuple) -> int:
    """How far an apron of the size `around` reaches past a map of `size`."""
    dw, dh = around[0] - size[0], around[1] - size[1]
    if dw != dh or dw < 2 or dw % 2:
        raise ValueError(
            f"an apron of {around[0]}x{around[1]} doesn't lie evenly round a "
            f"map of {size[0]}x{size[1]}: it must be the same whole number of "
            "tiles wider on all four sides")
    return dw // 2


@dataclass(frozen=True)
class Plot:
    """Where a map lies, in tiles from the corner of the first one."""
    id: str
    x: int
    y: int
    w: int
    h: int
    apron: str = ""                 # its file
    margin: int = 0

    def far(self, x: int, y: int) -> tuple[int, int]:
        """How many tiles a cell is outside the map, across and down."""
        return (max(self.x - x, x - self.x - self.w + 1, 0),
                max(self.y - y, y - self.y - self.h + 1, 0))


def plot(map_id: str, path: str, x: int = 0, y: int = 0) -> Plot:
    """A map with its apron. An apron that can't be used counts as none
    (pkmn-lint says what is wrong with it)."""
    w, h, props = head(path)
    if props.get("apron"):
        file = os.path.normpath(os.path.join(os.path.dirname(path), props["apron"]))
        try:
            return Plot(map_id, x, y, w, h, file, margin((w, h), head(file)[:2]))
        except (OSError, ValueError, TypeError, ElementTree.ParseError):
            pass
    return Plot(map_id, x, y, w, h)


class Layout:
    """Where all the maps lie that seamless edges join to one."""

    def __init__(self, path_of, start: str):
        """`path_of`: the file of a map by its id."""
        self.at: dict[str, Plot] = {start: plot(start, path_of(start))}
        todo = [start]
        while todo:
            a = self.at[todo.pop(0)]
            props = head(path_of(a.id))[2]
            for d in DIRECTIONS:
                b = props.get(f"connect_{d}")
                if not b or b in self.at:
                    continue
                try:
                    path = path_of(b)
                    w, h, _ = head(path)
                    nx, ny = rebase(d, 0, 0, a.w, a.h, w, h,
                                    int(props.get(f"offset_{d}") or 0))
                    self.at[b] = plot(b, path, a.x - nx, a.y - ny)
                except (OSError, ValueError, TypeError, ElementTree.ParseError):
                    continue                        # an open edge, as in the game
                todo.append(b)
        self.aprons = sorted((p for p in self.at.values() if p.margin),
                             key=lambda p: p.id)
        self.margin = max((p.margin for p in self.aprons), default=0)
        self._near: dict = {}

    def nearest(self, x: int, y: int) -> Plot | None:
        """Whose ground shows at a cell that no map is joined to: of those
        whose apron covers it the nearest map, by name if two are as near."""
        key = x, y
        if key not in self._near:
            best = None
            for p in self.aprons:
                dx, dy = p.far(x, y)
                if max(dx, dy) <= p.margin:
                    far = dx * dx + dy * dy
                    if best is None or far < best[0]:
                        best = far, p
            self._near[key] = best and best[1]
        return self._near[key]
