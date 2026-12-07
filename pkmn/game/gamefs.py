"""Where a game's files come from: a folder, or a packed `.pkmn.zip`.

    fs = gamefs.open_game("examples/velmire")          # a folder
    fs = gamefs.open_game("velmire.pkmn.zip")          # a packed game
    fs.read_json("scripts.json"); fs.exists("maps/town.tmx"); fs.path("tiles.png")

`Game` opens its game through here and keeps the result as `game.fs`.
`fs.root` is always a real folder, because pytmx resolves tilesets by
path and pygame opens fonts and streamed music from files. A folder game
is used in place. A zip is extracted once into a cache folder named
after the archive's contents (`~/.cache/pkmn/games/<name>-<hash>`, or
`$PKMN_CACHE`), so the same zip is never extracted twice and a changed
zip gets a fresh folder. Saves never go inside the game: they live in
the saves folder, keyed by `game_id`.

`fs.name` is the game's own name (the folder, or the zip without
`.pkmn.zip`), used for the save folder when the manifest has no
`game_id`.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import zipfile

ZIP_SUFFIX = ".pkmn.zip"


class GameFS:
    """A game folder on disk."""

    def __init__(self, root: str, name: str | None = None, source: str | None = None):
        self.root = root
        self.name = name or os.path.basename(os.path.normpath(root)) or "game"
        self.source = source or root          # what the player pointed at
        self.packed = False

    def path(self, rel: str) -> str:
        return os.path.join(self.root, *rel.split("/"))

    def exists(self, rel: str) -> bool:
        return os.path.exists(self.path(rel))

    def open(self, rel: str, mode: str = "r"):
        if "b" in mode:
            return open(self.path(rel), mode)
        return open(self.path(rel), mode, encoding="utf-8")

    def read_bytes(self, rel: str) -> bytes:
        with open(self.path(rel), "rb") as f:
            return f.read()

    def read_json(self, rel: str, default=None):
        """Parsed JSON, or `default` when the file is missing."""
        try:
            with self.open(rel) as f:
                return json.load(f)
        except FileNotFoundError:
            return {} if default is None else default

    def listdir(self, rel: str = "") -> list[str]:
        try:
            return sorted(os.listdir(self.path(rel) if rel else self.root))
        except FileNotFoundError:
            return []


class PackedGameFS(GameFS):
    """A `.pkmn.zip`, served from its extracted cache folder."""

    def __init__(self, zip_path: str, cache_dir: str | None = None):
        name = os.path.basename(zip_path)
        name = name[:-len(ZIP_SUFFIX)] if name.endswith(ZIP_SUFFIX) \
            else os.path.splitext(name)[0]
        root = extract(zip_path, cache_dir)
        super().__init__(root, name=name, source=zip_path)
        self.packed = True


def cache_root() -> str:
    env = os.environ.get("PKMN_CACHE")
    if env:
        return os.path.join(env, "games")
    base = os.environ.get("XDG_CACHE_HOME") or os.path.join(
        os.path.expanduser("~"), ".cache")
    return os.path.join(base, "pkmn", "games")


def _digest(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def _game_prefix(names: list[str]) -> str:
    """The folder inside the zip that holds game.json: '' when it sits at
    the top, or the single top-level folder that has it."""
    if "game.json" in names:
        return ""
    tops = {n.split("/", 1)[0] for n in names if "/" in n}
    for top in sorted(tops):
        if f"{top}/game.json" in names:
            return top + "/"
    raise ValueError("not a packed game: no game.json at the top of the zip")


def extract(zip_path: str, cache_dir: str | None = None) -> str:
    """Extract `zip_path` once and return the folder holding game.json."""
    stem = os.path.basename(zip_path).split(".")[0] or "game"
    dest = os.path.join(cache_dir or cache_root(), f"{stem}-{_digest(zip_path)}")
    if os.path.exists(os.path.join(dest, "game.json")):
        return dest
    with zipfile.ZipFile(zip_path) as z:
        names = [n for n in z.namelist() if not n.endswith("/")]
        prefix = _game_prefix(names)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = tempfile.mkdtemp(prefix=stem + "-", dir=os.path.dirname(dest))
        try:
            for n in names:
                if not n.startswith(prefix):
                    continue
                rel = n[len(prefix):]
                parts = rel.split("/")
                if rel.startswith("/") or ".." in parts or ":" in parts[0]:
                    raise ValueError(f"unsafe path in zip: {n!r}")
                out = os.path.join(tmp, *parts)
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with z.open(n) as src, open(out, "wb") as dst:
                    shutil.copyfileobj(src, dst)
            try:
                os.replace(tmp, dest)            # atomic: no half-extracted game
            except OSError:                      # another process won the race
                shutil.rmtree(tmp, ignore_errors=True)
        except BaseException:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    return dest


def open_game(path: str, cache_dir: str | None = None) -> GameFS:
    """A GameFS for a game folder or a `.pkmn.zip`."""
    if os.path.isfile(path) and zipfile.is_zipfile(path):
        return PackedGameFS(path, cache_dir)
    return GameFS(path)


# ── packing (pkmn-pack) ──────────────────────────────────────────────
# Authoring sources, local state and caches stay out of a packed game.
SKIP_DIRS = {"src", "saves", "__pycache__", ".git", ".venv", "node_modules"}
SKIP_FILES = {"controls.json", ".DS_Store"}


def _skipped(rel: str) -> bool:
    parts = rel.split("/")
    name = parts[-1]
    return (any(p in SKIP_DIRS or p.startswith(".") for p in parts[:-1])
            or name in SKIP_FILES or name.startswith(".")
            or name.endswith((".pyc", ZIP_SUFFIX))
            or (name.startswith("save") and name.endswith((".json", ".bak"))))


def pack_files(game_dir: str) -> list[str]:
    """Files a packed game holds, relative to `game_dir`, sorted."""
    out = []
    for root, dirs, files in os.walk(game_dir):
        dirs.sort()
        for f in sorted(files):
            rel = os.path.relpath(os.path.join(root, f), game_dir).replace(os.sep, "/")
            if not _skipped(rel):
                out.append(rel)
    return out


def pack(game_dir: str, out: str) -> list[str]:
    """Write `game_dir` to the zip `out` (game.json at its top). Entries
    have fixed timestamps, so the same folder always packs to the same
    bytes. Returns the files packed."""
    files = pack_files(game_dir)
    if "game.json" not in files:
        raise ValueError(f"{game_dir}: no game.json")
    tmp = out + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for rel in files:
            info = zipfile.ZipInfo(rel, date_time=(2020, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            with open(os.path.join(game_dir, *rel.split("/")), "rb") as f:
                z.writestr(info, f.read())
    os.replace(tmp, out)
    return files


def pack_name(game_dir: str, manifest: dict) -> str:
    """<game_id>-<version>.pkmn.zip (version left out when unset)."""
    gid = manifest.get("game_id") or os.path.basename(os.path.normpath(game_dir))
    ver = manifest.get("version")
    return f"{gid}-{ver}{ZIP_SUFFIX}" if ver else f"{gid}{ZIP_SUFFIX}"
