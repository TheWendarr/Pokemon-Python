"""Velmire's soundtrack: the score in tools/velmire_score.py, compiled
by the kit's music module (pkmn/kit/music.py has the MML dialect).

    python tools/velmire_music.py            # writes examples/velmire/audio/songs.json
    python tools/velmire_music.py --wav DIR  # also renders every song to DIR/*.wav
    python tools/velmire_music.py --check    # lengths and out-of-key notes only
"""
from __future__ import annotations

import os
import sys

from pkmn.kit import music

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "examples", "velmire", "audio", "songs.json")


def main(argv, out=OUT):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from velmire_score import compose
    return music.build(compose, out, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
