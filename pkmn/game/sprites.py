"""Gen 5 species sprites with a disk cache.

Real Black/White sprites are pulled from the PokeAPI sprites repository
(github.com/PokeAPI/sprites) — the same image files the REST API hands
out as its `sprites` URLs — and cached on disk by national dex number,
so each sprite is downloaded at most once. Every lookup after the first
is a pure disk read.

Downloads run on threads of their own. `sprite_path` waits a moment for
one, which a working connection needs only a fraction of, and otherwise
returns None while the download goes on: the caller shows a placeholder,
keeps asking, and gets the sprite once it is there. A download that failed
is tried again, a little later each time, for as long as somebody asks.

Network fetching is OPT-IN: `FETCH_ENABLED` is False by default so the
test suite and any embedding never touch the network unexpectedly. The
game's play entrypoint and `python -m pkmn.cli.sprites` turn it on.
Cache *hits* always work regardless of the flag, so a pre-warmed game
plays with real sprites with zero network access. On a cache miss with
fetching off (or a failed download), callers fall back to a placeholder,
so the game still runs fully offline.
"""
from __future__ import annotations

import os
import queue
import sys
import threading
import time
import urllib.error
import urllib.request

BW = ("https://raw.githubusercontent.com/PokeAPI/sprites/master/"
      "sprites/pokemon/versions/generation-v/black-white")

# Flipped on by play.py / the sprites CLI. Env var force-disables it.
FETCH_ENABLED = False

PATIENCE = 1.0                  # seconds the game waits for a new sprite
TIMEOUT = 10                    # seconds without an answer before a retry
RETRY = (1, 2, 5, 10, 30)       # seconds between tries; the last one repeats
HOLD_MAX = 300                  # longest pause a server can ask for
WORKERS = 4


class _Download:
    """One sprite on its way: where from, where to, and how it is going."""

    def __init__(self, url: str, path: str):
        self.url, self.path = url, path
        self.running = False
        self.tries = 0          # failures so far
        self.next_at = 0.0      # not before this moment (time.monotonic)
        self.gone = False       # the server has no such sprite
        self.done = threading.Event()       # the try under way has ended


_lock = threading.Lock()
_downloads: dict[str, _Download] = {}       # by path, until it is saved
_waiting: queue.LifoQueue = queue.LifoQueue()   # what is on screen now first
_workers: list[threading.Thread] = []
_hold_until = 0.0               # a server asked for a pause
_poor = False                   # the connection fails or is slow: don't wait


def _can_fetch() -> bool:
    return FETCH_ENABLED and os.environ.get("PKMN_NO_SPRITE_FETCH") != "1"


def default_cache_dir() -> str:
    return os.environ.get("PKMN_SPRITE_CACHE",
                          os.path.join(os.getcwd(), ".sprite_cache"))


def cache_path(dex: int, *, back: bool = False,
               cache_dir: str | None = None) -> str:
    base = cache_dir or default_cache_dir()
    return os.path.join(base, "gen5", "back" if back else "front",
                        f"{dex}.png")


def sprite_path(dex: int, *, back: bool = False,
                cache_dir: str | None = None,
                timeout: float | None = None) -> str | None:
    """Local PNG path for a sprite, downloading + caching on first need.

    None if it isn't here (yet): `coming` tells whether it is worth asking
    again. Waits up to `timeout` seconds for the download. By default that
    is PATIENCE, once for each sprite, and nothing while downloads fail or
    take longer, so that a bad connection doesn't hold up the game."""
    global _poor
    if not dex:
        return None
    path = cache_path(dex, back=back, cache_dir=cache_dir)
    if os.path.exists(path):
        return path
    if not _can_fetch():
        return None
    url = f"{BW}/{'back/' if back else ''}{int(dex)}.png"
    job, first = _ask(url, path)
    if timeout is None:
        timeout = PATIENCE if first and not _poor else 0
    if job.running and timeout > 0 and not job.done.wait(timeout):
        _poor = True
    return path if os.path.exists(path) else None


def coming(dex: int, *, back: bool = False,
           cache_dir: str | None = None) -> bool:
    """Whether a sprite that isn't here may still arrive: False when nothing
    is downloaded, or when there is no such sprite."""
    if not dex or not _can_fetch():
        return False
    job = _downloads.get(cache_path(dex, back=back, cache_dir=cache_dir))
    return not (job and job.gone)


def discard(dex: int, *, back: bool = False,
            cache_dir: str | None = None) -> None:
    """Throw away a saved sprite that can't be read, to download it again.
    It stays when nothing is downloaded."""
    if not _can_fetch():
        return
    path = cache_path(dex, back=back, cache_dir=cache_dir)
    url = f"{BW}/{'back/' if back else ''}{int(dex)}.png"
    with _lock:
        job = _downloads.setdefault(path, _Download(url, path))
        _failed(job, "the saved picture can't be read")
    try:
        os.remove(path)
    except OSError:
        pass


def _ask(url: str, path: str) -> tuple:
    """(the download of a sprite, whether this is the first time it is asked
    for). Starts a try unless one is under way or it is too early for one."""
    with _lock:
        job = _downloads.get(path)
        first = job is None
        if first:
            job = _downloads[path] = _Download(url, path)
        now = time.monotonic()
        if not (job.running or job.gone or now < job.next_at
                or now < _hold_until):
            job.running = True
            job.done.clear()
            _waiting.put(job)
            if len(_workers) < WORKERS:
                t = threading.Thread(target=_work, name="sprites", daemon=True)
                _workers.append(t)
                t.start()
        return job, first


def _work() -> None:
    while True:
        _try(_waiting.get())


def _try(job: _Download) -> None:
    global _poor, _hold_until
    if time.monotonic() < _hold_until:      # asked for before the pause
        with _lock:
            job.running = False
        job.done.set()
        return
    began = time.monotonic()
    try:
        _save(job.path, _fetch(job.url))
        problem = None
    except Exception as e:                  # whatever it is, the game goes on
        problem = e
    with _lock:
        if problem is None:
            _downloads.pop(job.path, None)
            _poor = time.monotonic() - began > PATIENCE
            if job.tries:
                _log(f"{_short(job)}: here now")
        elif isinstance(problem, urllib.error.HTTPError) \
                and problem.code in (404, 410):
            job.gone = True
            _log(f"{_short(job)}: there is no such sprite")
        else:
            _poor = True
            _failed(job, problem)
            pause = _asked_pause(problem)
            if pause:
                _hold_until = time.monotonic() + pause
        job.running = False
    job.done.set()


def _failed(job: _Download, why) -> None:
    pause = RETRY[min(job.tries, len(RETRY) - 1)]
    if not job.tries:                       # once is enough for each sprite
        _log(f"{_short(job)}: {why!s:.200}; trying again")
    job.tries += 1
    job.next_at = time.monotonic() + pause


def _asked_pause(problem) -> float:
    """Seconds a server that has had too many requests wants left alone."""
    headers = getattr(problem, "headers", None)
    try:
        return max(0, min(HOLD_MAX, int(headers["Retry-After"])))
    except (TypeError, ValueError, KeyError):
        return 0


def _fetch(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=TIMEOUT) as resp:
        data = resp.read()
    # a login page of the network, or a picture cut short, is no sprite
    if not data.startswith(b"\x89PNG") or data[-8:-4] != b"IEND":
        raise ValueError(f"not a whole PNG ({len(data)} bytes)")
    return data


def _save(path: str, data: bytes) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"       # two games may share the folder
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _short(job: _Download) -> str:
    folder, name = os.path.split(job.path)
    return f"{os.path.basename(folder)}/{name}"


def _log(line: str) -> None:
    try:
        print("sprites:", line, file=sys.stderr, flush=True)
    except (OSError, ValueError):           # no terminal to say it in
        pass
