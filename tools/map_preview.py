"""Render a game's maps to PNGs: now `pkmn-preview` (pkmn/cli/preview.py).

    python tools/map_preview.py examples/velmire OUT_DIR [map ...] [--region] [--elev]
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from pkmn.cli import preview  # noqa: E402

if __name__ == "__main__":
    sys.exit(preview.main(sys.argv[1:]))
