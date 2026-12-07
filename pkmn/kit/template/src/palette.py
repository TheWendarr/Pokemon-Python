"""{{GAME_NAME}}'s colours: people, and any terrain or tree ramps of its own.

Characters are built by pkmn.kit.chars.character(skin, hair, shirt,
pants, **accessories); accessories include cap, cap_band, hat, hood,
coat, coat_len ("long"), apron, scarf, bag, beard and long_hair=True.
"""
from __future__ import annotations

SKIN = [(248, 212, 180), (226, 176, 136), (180, 126, 90), (122, 82, 58)]

PLAYER = dict(skin=SKIN[0], hair=(74, 52, 40), shirt=(206, 74, 62),
              pants=(62, 72, 116), cap=(206, 74, 62), cap_band=(240, 240, 240))

# sprite name -> character() arguments; every NPC sheet the maps use
PEOPLE = {
    "npc-mom": dict(skin=SKIN[1], hair=(122, 72, 44), shirt=(92, 142, 112),
                    pants=(82, 72, 92), long_hair=True, apron=(240, 236, 226)),
    "npc-elder": dict(skin=SKIN[2], hair=(206, 206, 212), shirt=(112, 92, 142),
                      pants=(72, 62, 82), beard=(206, 206, 212),
                      coat=(112, 92, 142), coat_len="long"),
}


def apply() -> None:
    """Register the game's own ramps before anything is painted, e.g.

        from pkmn.kit import forest, terrain
        forest.RAMPS["autumn"] = [(60, 30, 20), ...]   # 6 colours, dark first
        terrain.RAMPS["grass"] = [...]                 # recolour a ground
    """
