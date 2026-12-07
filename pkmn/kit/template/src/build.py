"""Build {{GAME_NAME}} into this folder: tiles, maps, sprites, scripts,
encounters, game.json and music. Run it after every change:

    python src/build.py
    pkmn-lint .            # then check it
    pkmn-play --game .     # and play it

Everything here is generated, so the files next to src/ (maps/,
tiles.png, game.json, ...) are output: edit src/, not them. Re-running
gives byte-identical output, so a diff shows exactly what changed.
"""
from __future__ import annotations

import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
import pygame  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

from pkmn.kit import chars, looks, music  # noqa: E402
from pkmn.kit.region import Map, Region, door, npc, sign  # noqa: E402
from pkmn.kit.story import POS, species_in, write_json  # noqa: E402

import layouts  # noqa: E402
import palette  # noqa: E402
import score  # noqa: E402
import story  # noqa: E402


def make_maps(R: Region) -> None:
    R.add(Map("town", layouts.town(), ground="grass", path="dirt",
              tree="conifer", props={"music": "town"}, markers={
        "h": door("cottage", "home"),
        "s": sign("{{GAME_NAME_UPPER}}|Home sweet home."),
        "e": npc("Elder", "npc-elder", "elder"),
    }))
    R.add(Map("home", layouts.HOME, room=True, ground="wood",
              props={"music": "town", "battle_bg": "indoor"}, markers={
        "m": {"tile": "mat", "to": ("town", "h")},
        "o": npc("Mom", "npc-mom", "mom", facing="left"),
    }))
    # past the town's edges, more forest instead of black
    R.maps["town"].props["border"] = R.gid(("canopy", "pine"), {"blocked": True})


def make_sprites() -> None:
    pygame.image.save(chars.character(**palette.PLAYER), f"{OUT}/player.png")
    for name, look in palette.PEOPLE.items():
        pygame.image.save(chars.character(**look), f"{OUT}/{name}.png")
    # npc.png: the sheet for any NPC without a sprite of its own
    first = next(iter(palette.PEOPLE.values()))
    pygame.image.save(chars.character(**first), f"{OUT}/npc.png")


def main() -> int:
    pygame.init()
    palette.apply()
    R = Region(OUT, looks.basic())
    make_maps(R)
    POS.update(R.positions())         # so story.warp_to can name markers
    R.build()
    make_sprites()
    S = story.scripts()
    write_json(f"{OUT}/scripts.json", S)
    write_json(f"{OUT}/encounters.json", story.ENCOUNTERS)
    dex = species_in([S, story.ENCOUNTERS, story.manifest([])], set())
    write_json(f"{OUT}/game.json", story.manifest(sorted(dex)), indent=2)
    music.build(score.compose, f"{OUT}/audio/songs.json", ["--quiet"])
    print(f"built {OUT}: {len(R.maps)} maps, {len(R.ts.keys)} tiles")
    return 0


if __name__ == "__main__":
    sys.exit(main())
