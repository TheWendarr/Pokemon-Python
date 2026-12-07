"""pkmn-pack: lint a game folder, then pack it into one `.pkmn.zip`.

    pkmn-pack games/harbour                 # -> harbour.pkmn.zip (or <id>-<version>)
    pkmn-pack games/harbour -o dist/        # into a folder
    pkmn-play --game dist/harbour.pkmn.zip

The zip holds the folder's content with game.json at its top. Authoring
sources (`src/`), saves, `controls.json`, dotfiles and caches stay out.
Packing refuses a game that has lint errors (`--no-lint` skips the
check). The same folder always packs to the same bytes.
"""
from __future__ import annotations

import argparse
import json
import os

from ..game import gamefs


def main(argv=None) -> int:
    import pathlib
    data_default = str(pathlib.Path(__file__).resolve().parent.parent.parent
                       / "game" / "data")
    ap = argparse.ArgumentParser(prog="pkmn-pack", description=__doc__.split("\n")[0])
    ap.add_argument("game", help="game folder")
    ap.add_argument("-o", "--out", default=None,
                    help="output .pkmn.zip, or a folder to put it in (default: here)")
    ap.add_argument("--data", default=data_default, help="species/moves data for lint")
    ap.add_argument("--no-lint", action="store_true", help="pack without linting")
    a = ap.parse_args(argv)
    game = a.game
    try:
        with open(os.path.join(game, "game.json"), encoding="utf-8") as f:
            manifest = json.load(f)
    except (OSError, ValueError) as e:
        print(f"pkmn-pack: {game}: can't read game.json ({e})")
        return 1
    if not a.no_lint:
        from ..cli.lint import Lint
        from ..data.repository import GameData
        if Lint(game, GameData(a.data)).run():
            print("pkmn-pack: lint errors, not packed (fix them or pass --no-lint)")
            return 1
    out = a.out or "."
    if os.path.isdir(out) or out.endswith(("/", os.sep)):
        os.makedirs(out, exist_ok=True)
        out = os.path.join(out, gamefs.pack_name(game, manifest))
    files = gamefs.pack(game, out)
    kb = os.path.getsize(out) / 1024
    print(f"packed {len(files)} files into {out} ({kb:.0f} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
