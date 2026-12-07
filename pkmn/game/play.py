"""Game entry point:  python -m pkmn.game.play  [--seed N]"""
from __future__ import annotations

import argparse

from .scene import Game
from .title import TitleScene


def default_save_path(game_dir: str, default_dir: str) -> str:
    """The single save file versions before slots used: the bundled game
    wrote save.json, every other game save-<folder>.json. Read once to
    import into slot 1."""
    import os
    if os.path.realpath(game_dir) == os.path.realpath(default_dir):
        return "save.json"
    name = os.path.basename(os.path.normpath(game_dir)) or "game"
    return f"save-{name}.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--headless", action="store_true", help="dummy video (CI)")
    ap.add_argument("--save", default=None,
                    help="play from one save file instead of slots (loaded "
                         "on start if it exists)")
    ap.add_argument("--saves-dir", default="saves",
                    help="folder for save slots: <dir>/<game_id>/slotN.json "
                         "(default: saves)")
    from .config import DEFAULT_GAME_DIR
    ap.add_argument("--game", default=DEFAULT_GAME_DIR,
                    help="game folder (manifest, maps, scripts, sprites)")
    ap.add_argument("--no-sprite-fetch", action="store_true",
                    help="never download sprites; use cache + blobs only")
    ap.add_argument("--mute", action="store_true", help="disable all audio")
    ap.add_argument("--controls", default="controls.json",
                    help="path to the key-bindings file (created on rebind)")
    ap.add_argument("--time", default=None,
                    help="day/night: auto|off|morning|day|evening|night|<hour>")
    ap.add_argument("--fullscreen", action="store_true",
                    help="run fullscreen at the display's native resolution")
    ap.add_argument("--fill", action="store_true",
                    help="fill the screen (sharp-bilinear) instead of the "
                         "default pixel-perfect integer scaling")
    ap.add_argument("--dev", action="store_true",
                    help="hot reload: F5, a file watcher and the console's "
                         "`reload` (also settings.dev in game.json)")
    ap.add_argument("--cheat", default="F",
                    help="enable cheat console (T to enable; opens with ~)")
    args = ap.parse_args()
    # slots by default; the single-file save older versions wrote is
    # imported into slot 1 the first time
    saves_dir = None if args.save else args.saves_dir
    legacy = (default_save_path(args.game, DEFAULT_GAME_DIR),)
    from . import sprites
    sprites.FETCH_ENABLED = not args.no_sprite_fetch
    cheat = args.cheat.strip().upper() in ("T", "TRUE", "1", "YES", "ON")
    game = Game(headless=args.headless, seed=args.seed,
                save_path=args.save, saves_dir=saves_dir,
                legacy_saves=legacy, game_dir=args.game,
                fullscreen=args.fullscreen, fill=args.fill, mute=args.mute,
                controls_path=args.controls, daynight=args.time,
                cheat=cheat, dev=True if args.dev else None)
    game.push(TitleScene(game))
    game.run()


if __name__ == "__main__":
    main()
