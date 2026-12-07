"""{{GAME_NAME}}'s maps, drawn with the kit's Canvas (pkmn/kit/canvas.py).

Outdoor characters (pkmn/kit/looks.py, OUTDOOR):
    .  ground       :  path        ~  water       ,  tall grass
    T  trees        *  flowers     K  boulder     V  ledge (hop down)
    |  fence        L  lamp        %  building (around a door marker)
Interior characters (looks.ROOM):
    #  wall         .  floor       K  bookshelf   Q  PC     P  plant
    T  table        H  chair       B/E bed top/bottom       R  rug
Lowercase letters and digits are markers: make_maps() in build.py says
what stands on each one.
"""
from __future__ import annotations

from pkmn.kit.canvas import Canvas


def town():
    c = Canvas(24, 18, fill="T")                  # woods all round...
    c.blob(12, 9, 10, 7, ".", seed=2, wobble=0.15)    # ...and a clearing
    c.house(4, 3, w=5, h=3, mk="h")               # home; door marker h
    c.path([(6, 6), (6, 9), (17, 9)])             # 2-wide path from the door
    c.path([(12, 9), (12, 15)])                   # and south to the grass
    c.blob(18, 14, 4, 2.5, ",", seed=5, only=".")     # tall grass
    c.blob(5, 13, 3, 2, "~", seed=7, only=".")    # a pond
    c.sprinkle(2, 2, 21, 16, "*", 0.06, seed=3)   # flowers
    c.set(9, 8, "s")                              # signpost
    c.set(16, 7, "e")                             # the elder
    return c.rows()


HOME = [
    "##########",
    "#KK..Q..P#",
    "#B.......#",
    "#E.TT....#",
    "#..TT..o.#",
    "#........#",
    "#...m....#",
]
