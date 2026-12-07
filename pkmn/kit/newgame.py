"""pkmn-new-game: start a game folder from the kit's template.

    pkmn-new-game games/harbour --name "Harbour Lights"

creates

    games/harbour/
      README.md  STORY.md  ART.md      the bible and art sheet to fill in
      gates.json  route.json           inputs for the check / playtest tools
      src/
        build.py                       python src/build.py builds the game
        layouts.py  story.py  score.py  palette.py

then runs src/build.py once, so the folder is a small game (a house and
a town, a starter, a script and wild grass) that boots and lints clean
from the first minute. Use --no-build to only copy the files.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys

TEMPLATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "template")
GAME_ID = re.compile(r"^[a-z0-9_-]+$")


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return s or "game"


def template_files() -> list[str]:
    """Every template file, relative to the template folder."""
    out = []
    for root, dirs, files in os.walk(TEMPLATE):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for f in sorted(files):
            if not f.endswith(".pyc"):
                out.append(os.path.relpath(os.path.join(root, f), TEMPLATE))
    return out


def scaffold(path: str, name: str, game_id: str, force: bool = False) -> list[str]:
    """Copy the template into `path`, filling in the name and id. Returns
    the files written. Refuses to overwrite unless `force`."""
    if not GAME_ID.match(game_id):
        raise ValueError(f"game id {game_id!r}: use lowercase letters, digits, - and _")
    files = template_files()
    clash = [f for f in files if os.path.exists(os.path.join(path, f))]
    if clash and not force:
        raise FileExistsError(f"{path} already has {', '.join(clash[:3])}"
                              f"{' ...' if len(clash) > 3 else ''} (use --force)")
    subs = {"{{GAME_NAME}}": name, "{{GAME_NAME_UPPER}}": name.upper(),
            "{{GAME_ID}}": game_id}
    written = []
    for rel in files:
        with open(os.path.join(TEMPLATE, rel), encoding="utf-8") as f:
            text = f.read()
        for k, v in subs.items():
            # names go into Python and JSON strings: keep them literal
            text = text.replace(k, v.replace("\\", "\\\\").replace('"', '\\"'))
        dest = os.path.join(path, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, "w", encoding="utf-8") as f:
            f.write(text)
        written.append(dest)
    return written


def build(path: str) -> int:
    """Run the new game's src/build.py with this Python."""
    return subprocess.call([sys.executable, os.path.join(path, "src", "build.py")])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pkmn-new-game",
                                 description="Start a game folder from the authoring kit.")
    ap.add_argument("path", help="folder to create (e.g. games/harbour)")
    ap.add_argument("--name", help="the game's title (default: from the folder name)")
    ap.add_argument("--id", dest="game_id",
                    help="game_id for saves (default: from the folder name)")
    ap.add_argument("--no-build", action="store_true",
                    help="only copy the files; don't run src/build.py")
    ap.add_argument("--force", action="store_true",
                    help="overwrite template files that already exist")
    a = ap.parse_args(argv)
    base = os.path.basename(os.path.normpath(a.path))
    name = a.name or base.replace("_", " ").replace("-", " ").title()
    game_id = a.game_id or slug(base)
    try:
        written = scaffold(a.path, name, game_id, a.force)
    except (ValueError, FileExistsError) as e:
        print(f"pkmn-new-game: {e}", file=sys.stderr)
        return 2
    print(f"created {a.path} ({name}, game_id {game_id}): {len(written)} files")
    if a.no_build:
        print(f"next: python {os.path.join(a.path, 'src', 'build.py')}")
        return 0
    rc = build(a.path)
    if rc == 0:
        print(f"next: pkmn-play --game {a.path}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
