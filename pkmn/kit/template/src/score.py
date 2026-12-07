"""{{GAME_NAME}}'s music, written as data (the MML dialect and the
accompaniment helpers are in pkmn/kit/music.py; Velmire's score,
tools/velmire_score.py, has 34 worked examples).

    python src/score.py --check     # lengths and out-of-key notes
    python src/score.py --wav out/  # also render WAVs to listen to
"""
from __future__ import annotations

import os
import sys


def compose(M):
    mml, cat, arp, bass, drums = M.mml, M.cat, M.arp, M.bass, M.drums
    T, lead, song = M.T, M.lead, M.song

    # TOWN: a bright little walking tune (C major, 4/4)
    ch = "C G C F:2 C:2 F Dm C:2 G:2 C"
    mel = mml("""
        o5 e4 g4 c4 e4 | d4. c8 d4 g4 | e4 g4 >c4< b4 | a2 g2 |
        f4 a4 g4 e4 | d4 e4 f4 d4 | e4 d4 c4 <b4> | c2. r4 |
    """, "C", 4)
    song("town", 96, "C", [
        lead("pulse50", cat(mel, mel), 0.34, vib=[0.18, 5.5, 0.35]),
        T("pluck", arp(ch, (0, 1, 2, 1), 0.5, 4), 0.15, 0.6),
        T("tri", bass(ch, "root", 2), 0.42),
        T("drum", drums(*["K...X...K.K.X..."] * 8), 0.26),
    ], melody=mel)


if __name__ == "__main__":
    from pkmn.kit import music
    here = os.path.dirname(os.path.abspath(__file__))
    sys.exit(music.build(compose, os.path.join(here, "..", "audio", "songs.json"),
                         sys.argv[1:]))
