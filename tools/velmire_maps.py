"""Velmire's tiles: the kit's tile catalogue and default legends
(pkmn/kit/looks.py, which were written for Velmire), drawn by the kit's
region builder (pkmn/kit/region.py: Tileset, Map, Region, TMX writer).

Legend, as a reminder (looks.OUTDOOR / looks.ROOM have it all):
uppercase letters and symbols are tiles, lowercase letters and digits
are markers, '%' cells are building footprints. Interiors use ROOM.
"""
from __future__ import annotations

from pkmn.kit import looks
from pkmn.kit import region as kit
from pkmn.kit.region import Map  # noqa: F401

LOOK = looks.basic()


class Region(kit.Region):
    """A region drawn with Velmire's look."""

    def __init__(self, out):
        super().__init__(out, LOOK)

    def build(self, tileset_name="velmire"):
        super().build(tileset_name)
