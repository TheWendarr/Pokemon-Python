"""Walkability check for Velmire: examples/velmire/gates.json, run by
`pkmn-check` (pkmn/cli/check.py).

    python tools/velmire_check.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pkmn.cli import check  # noqa: E402

if __name__ == "__main__":
    sys.exit(check.main(["examples/velmire", *sys.argv[1:]]))
