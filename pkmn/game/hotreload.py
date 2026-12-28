"""Hot reload for authoring: pick up edited content without restarting.

In dev mode (`pkmn-play --dev`, or `"dev": true` in game.json settings):

- F5 reloads everything (`all`).
- A watcher polls the game folder's files once a second and reloads
  the parts whose files changed.
- The cheat console's `reload [map|scripts|songs|all]` does it by hand.

Parts:

    map      maps/*.tmx, tilesets, tile art, elevation, scenery: the current map
             is rebuilt in place (position, elevation, facing, flags and
             party kept; NPCs go back to their spawn tiles)
    scripts  scripts.json, encounters.json and phone.json
    songs    audio/songs.json (and audio/music files): the current track
             restarts with the new version

Reloads run between frames. A map or scripts reload waits until the
overworld is on top (the console may be open) and the player isn't mid
step; it cancels a running script, with a message. `game.json` changes
still need a restart.
"""
from __future__ import annotations

import os
import sys

PARTS = ("map", "scripts", "songs")
POLL_FRAMES = 60            # the watcher looks at the files once a second


def part_of(rel: str) -> str | None:
    """Which part a file (relative to the game folder) belongs to."""
    rel = rel.replace(os.sep, "/")
    name = rel.rsplit("/", 1)[-1]
    if name in ("scripts.json", "encounters.json", "phone.json"):
        return "scripts"
    if rel.startswith("audio/"):
        return "songs"
    if rel.startswith("maps/") or name.endswith((".tmx", ".tsx")) \
            or name.startswith(("tiles", "elevation", "scenery.")):
        return "map"
    return None


def parse_parts(words) -> set[str]:
    """Parts named by `reload` arguments (none or 'all' means every part)."""
    words = [w.lower() for w in words] or ["all"]
    if "all" in words:
        return set(PARTS)
    bad = [w for w in words if w not in PARTS]
    if bad:
        raise ValueError(f"unknown part {bad[0]!r} (use map, scripts, songs or all)")
    return set(words)


class Watcher:
    """Polls file modification times under a game folder."""

    def __init__(self, game_dir: str):
        self.dir = game_dir
        self.seen = self._scan()

    def _scan(self) -> dict[str, float]:
        out = {}
        for root, dirs, files in os.walk(self.dir):
            dirs[:] = [d for d in dirs if not d.startswith((".", "__"))
                       and d not in ("src", "saves")]
            for f in files:
                path = os.path.join(root, f)
                rel = os.path.relpath(path, self.dir)
                if part_of(rel):
                    try:
                        out[rel] = os.stat(path).st_mtime_ns
                    except OSError:
                        pass
        return out

    def changes(self) -> set[str]:
        """Parts whose files were added, changed or removed since last time."""
        now = self._scan()
        changed = {rel for rel in set(now) | set(self.seen)
                   if now.get(rel) != self.seen.get(rel)}
        self.seen = now
        return {part_of(rel) for rel in changed} - {None}


class HotReload:
    """The game's hot-reload state: pending parts, the watcher, the log."""

    def __init__(self, game, *, watch: bool = True):
        self.game = game
        self.pending: set[str] = set()
        self.log: list[str] = []
        self.watcher = Watcher(game.game_dir) if watch else None
        self._frame = 0

    def request(self, parts) -> None:
        self.pending |= set(parts)

    def say(self, msg: str) -> None:
        self.log.append(msg)
        print(f"[reload] {msg}", file=sys.stderr)

    def tick(self) -> None:
        """Once a frame, before input: poll now and then, apply what can be."""
        self._frame += 1
        if self.watcher and self._frame % POLL_FRAMES == 0:
            changed = self.watcher.changes()
            if changed:
                self.say("files changed: " + ", ".join(sorted(changed)))
                self.request(changed)
        if self.pending:
            self.apply()

    def apply(self) -> list[str]:
        """Apply the pending parts that can be applied now; the rest wait."""
        done = []
        if "songs" in self.pending:
            audio = self.game.audio
            n = audio.reload_songs() if hasattr(audio, "reload_songs") else 0
            self.say(f"songs reloaded ({n} in songs.json)")
            self.pending.discard("songs")
            done.append("songs")
        world = {"map", "scripts"} & self.pending
        if world:
            ow = self._overworld()
            if ow is None:
                return done                   # wait for the overworld
            for msg in ow.reload_content(world):
                self.say(msg)
            self.pending -= world
            done += sorted(world)
        return done

    def _overworld(self):
        """The overworld scene, if it is on top (the console may be open
        over it) and the player is standing still."""
        from .cheat import CheatConsoleScene
        from .overworld import OverworldScene
        for sc in reversed(self.game.scenes):
            if isinstance(sc, CheatConsoleScene):
                continue
            if isinstance(sc, OverworldScene) and not sc.moving \
                    and sc.fade_out is None:
                return sc
            return None
        return None
