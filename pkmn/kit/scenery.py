"""Packs a game's scenery pictures onto one sheet (pkmn/game/scenery.py).

    P = scenery.Pack()
    P.add("oak", surface)
    P.add("lamp", day, lit=night, lights=[(0, -40, 44, "#ffd890", 0.9)])
    P.add("flag", [a, b, c], ms=160, order=(0, 1, 2, 1))
    P.write("games/mine")                  # scenery.png and scenery.json

`at("oak", x, y)` is the object that puts one on a map: x, y in pixels,
where it touches the ground.
"""
from __future__ import annotations

import json
import os

import pygame

WIDTH = 1024


def at(art: str, x: int, y: int, **props) -> tuple:
    """A `scenery` object for a map: ("scenery", x px, y px, properties)."""
    return "scenery", round(x), round(y), {"art": art, **props}


class Pack:
    def __init__(self):
        self.art: dict = {}

    def __contains__(self, name) -> bool:
        return name in self.art

    def add(self, name: str, img, *, lit=None, base=None, **spec) -> str:
        """One picture, or a list of frames of one size. The same name twice
        must mean the same picture."""
        frames = list(img) if isinstance(img, (list, tuple)) else [img]
        night = [] if lit is None else \
            list(lit) if isinstance(lit, (list, tuple)) else [lit]
        size = frames[0].get_size()
        if any(f.get_size() != size for f in frames + night):
            raise ValueError(f"{name}: frames of different sizes")
        if night and len(night) != len(frames):
            raise ValueError(f"{name}: not as many lit frames as others")
        if name in self.art:
            raise ValueError(f"{name}: added twice")
        if base is not None:
            spec["base"] = list(base)
        if len(frames) > 1:
            spec["frames"] = len(frames)
        self.art[name] = (frames, night, spec)
        return name

    def sheet(self) -> tuple:
        """(surface, {name: spec}): tallest first, in shelves."""
        rows = []                       # (name, frames, "at" or "lit")
        for name, (frames, night, _) in self.art.items():
            rows.append((name, frames, "at"))
            if night:
                rows.append((name, night, "lit"))
        rows.sort(key=lambda r: (-r[1][0].get_height(), r[0], r[2]))
        x = y = shelf = 0
        spots, width = [], WIDTH
        for name, frames, what in rows:
            w, h = frames[0].get_size()
            width = max(width, w * len(frames))
            if x and x + w * len(frames) > width:
                x, y, shelf = 0, y + shelf, 0
            spots.append((name, frames, what, x, y))
            x, shelf = x + w * len(frames), max(shelf, h)
        out = pygame.Surface((width, max(1, y + shelf)), pygame.SRCALPHA)
        specs = {n: {"at": None, **spec} for n, (_, _, spec) in
                 sorted(self.art.items())}
        for name, frames, what, x, y in spots:
            w, h = frames[0].get_size()
            for i, f in enumerate(frames):
                out.blit(f, (x + i * w, y), special_flags=pygame.BLEND_RGBA_MAX)
            specs[name][what] = [x, y, w, h] if what == "at" else [x, y]
        return out, specs

    def write(self, out: str) -> None:
        img, specs = self.sheet()
        pygame.image.save(img, os.path.join(out, "scenery.png"))
        with open(os.path.join(out, "scenery.json"), "w", encoding="utf-8") as f:
            f.write('{"image": "scenery.png", "art": {\n')
            f.write(",\n".join(f" {json.dumps(n)}: {json.dumps(s)}"
                               for n, s in specs.items()))
            f.write("\n}}\n")
