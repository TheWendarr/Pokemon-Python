"""Headless Velmire playtest: examples/velmire/route.json, played by the
kit's bot (pkmn/kit/playtest.py, also `pkmn-playtest`).

    python tools/velmire_playtest.py HERO [SEED] [-v]

HERO is 0 (Wren), 1 (Tamsin) or 2 (Ansel). Prints party levels at each
chapter and how many tries each boss took. Takes a few minutes per hero.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pkmn.kit import playtest  # noqa: E402

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "-v"]
    argv = ["examples/velmire", "--hero", args[0] if args else "0",
            "--seed", args[1] if len(args) > 1 else "1"]
    if "-v" in sys.argv:
        argv.append("-v")
    sys.exit(playtest.main(argv))
