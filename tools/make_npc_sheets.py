"""Generate role-specific NPC character sheets for an example region.

Each sheet is a 4-row x 4-frame walk cycle (tools/art.character_sheet).
Maps opt in per object with the `sprite` property, e.g.
<property name="sprite" value="npc-nurse"/>; objects without one use npc.png.

    python tools/make_npc_sheets.py [examples/triad]
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
import art  # noqa: E402

# name -> palette (skin, hair, shirt, pants)
SHEETS = {
    "npc-nurse": dict(skin=(244, 212, 182), hair=(214, 110, 140),
                      shirt=(244, 236, 240), pants=(226, 150, 176)),
    "npc-clerk": dict(skin=(232, 196, 160), hair=(52, 44, 40),
                      shirt=(70, 110, 190), pants=(48, 54, 80)),
    "npc-elder": dict(skin=(226, 190, 156), hair=(206, 206, 212),
                      shirt=(120, 96, 140), pants=(84, 76, 70)),
    "npc-hiker": dict(skin=(206, 160, 120), hair=(92, 60, 36),
                      shirt=(196, 120, 52), pants=(96, 84, 60)),
    "npc-ace":   dict(skin=(236, 200, 166), hair=(30, 30, 38),
                      shirt=(52, 52, 66), pants=(30, 30, 40)),
}


def main(out: str = "examples/triad") -> None:
    pygame.init()
    pygame.display.set_mode((1, 1))
    for name, pal in SHEETS.items():
        path = os.path.join(out, f"{name}.png")
        pygame.image.save(art.character_sheet(**pal), path)
        print("wrote", path)


if __name__ == "__main__":
    main(*sys.argv[1:])
