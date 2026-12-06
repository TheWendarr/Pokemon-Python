"""Walkability check for Velmire's built maps.

    python tools/velmire_check.py

Flood-fills the overworld the way the player moves (seamless edges,
warps, ledge hops, Surf/Cut/Rock Smash/Waterfall, NPCs as obstacles)
from the ferry pier, in story stages: what each stage must reach, and
what it must not reach yet. Then, with every field move and NPCs ignored,
reports any NPC, trainer, sign, warp or trigger the player can never
stand next to. Exits non-zero on any failure."""
from __future__ import annotations

import os
import sys
from collections import deque

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pygame  # noqa: E402

from pkmn.game.contract import LEDGE_FLAGS  # noqa: E402
from pkmn.game.tilemap import World  # noqa: E402

GAME = "examples/velmire"
DIRS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


def visible(o, flags):
    vi, vu = getattr(o, "visible_if", ""), getattr(o, "visible_unless", "")
    return (not vi or vi in flags) and (not vu or vu not in flags)


class Walker:
    def __init__(self, world, maps):
        self.W = world
        self.maps = maps

    def occupied(self, tm, x, y, flags, npcs):
        if not npcs:
            return False
        return any(o.tile == (x, y) and visible(o, flags)
                   for o in tm.npcs + tm.trainers)

    def open_(self, tm, x, y, d, ab, flags, npcs):
        if self.occupied(tm, x, y, flags, npcs):
            return False
        if tm.is_surf(x, y):
            if "surf" not in ab:
                return False
            if d == "up" and tm.is_waterfall(x, y) and "waterfall" not in ab:
                return False
            return True
        if tm.blocked(x, y):
            p = tm._merged(x, y)
            if p.get("cuttable") and "cut" in ab:
                return True
            if p.get("rock_smash") and "smash" in ab:
                return True
            return False
        return True

    def flood(self, start, ab=(), flags=(), npcs=True):
        ab, flags = set(ab), set(flags)
        seen = set()
        q = deque([start])
        while q:
            node = q.popleft()
            if node in seen:
                continue
            seen.add(node)
            mid, x, y = node
            tm = self.W.get(mid)
            w = tm.warps.get((x, y))
            if w and (mid, x, y) != start:
                q.append((w.to_map, *w.to_tile))
            for d, (dx, dy) in DIRS.items():
                r = self.W.resolve(mid, x + dx, y + dy)
                if not r:
                    continue
                nt, nx, ny = r
                if nt._merged(nx, ny).get(LEDGE_FLAGS[d]):
                    r2 = self.W.resolve(nt.id, nx + dx, ny + dy)
                    if r2 and not r2[0].blocked(r2[1], r2[2]) \
                            and not r2[0].is_surf(r2[1], r2[2]):
                        q.append((r2[0].id, r2[1], r2[2]))
                    continue
                if self.open_(nt, nx, ny, d, ab, flags, npcs):
                    q.append((nt.id, nx, ny))
        return seen


def targets(tm):
    out = []
    for o in tm.npcs:
        out.append(("npc", o.name, o.tile, True))
    for o in tm.trainers:
        out.append(("trainer", o.name, o.tile, True))
    for t, s in tm.signs.items():
        out.append(("sign", (s.dialog or [s.script])[0][:24], t, True))
    for t, w in tm.warps.items():
        out.append(("warp", w.to_map, t, False))
    for t in tm.triggers:
        out.append(("trigger", t.script, t.tile, False))
    return out


def near(seen, mid, tile, adjacent, W):
    if (mid, *tile) in seen:
        return True
    if not adjacent:
        return False
    tm = W.get(mid)
    for dx, dy in DIRS.values():
        x, y = tile[0] + dx, tile[1] + dy
        if (mid, x, y) in seen:
            return True
        # across a counter
        if tm.in_bounds(x, y) and tm._merged(x, y).get("counter") \
                and (mid, x + dx, y + dy) in seen:
            return True
    return False


def main():
    pygame.init()
    pygame.display.set_mode((1, 1))
    maps = sorted(f[:-4] for f in os.listdir(f"{GAME}/maps") if f.endswith(".tmx"))
    W = World(GAME)
    for m in maps:
        W.get(m)
    wk = Walker(W, maps)
    fails = []
    pier = W.get("ferrows_landing")
    trig = next(t for t in pier.triggers if t.script == "arrive_landing")
    start = ("ferrows_landing", *trig.tile)

    def reached(seen, mid):
        return any(n[0] == mid for n in seen)

    def door(mid, to):
        tm = W.get(mid)
        return next(((mid, *t) for t, w in tm.warps.items() if w.to_map == to), None)

    base = {"arrived", "checked_in"}
    stages = [
        ("A: no field moves", (), base,
         [door("mossgrave", "mossgrave_chapel"), door("mossgrave", "thorne_house"),
          door("ferrows_landing", "eel_shack")],
         ["glowcap_wood", "saltreach"]),
        ("B: Cut, Hesper beaten", ("cut",), base | {"beat_hesper"},
         [door("saltreach", "bureau_hq"), door("saltreach", "rusk_office"),
          door("saltreach", "saltreach_clinic")],
         ["salt_mine", "brinewhite_flats", "lamplight_point"]),
        ("C: Rock Smash, pens freed", ("cut", "smash"),
         base | {"beat_hesper", "beat_twins", "beat_hale"},
         [door("salt_mine_deep", "lamplight_point")],
         ["tidewrack_shore"]),
        ("D: Surf, Flats open", ("cut", "smash", "surf"),
         base | {"beat_hesper", "beat_twins", "beat_hale", "flats_open",
                 "met_bram"},
         [door("lamplight_point", "lighthouse")],
         ["drowned_chapel"]),
        ("E: Waterfall", ("cut", "smash", "surf", "waterfall"),
         base | {"beat_hesper", "beat_twins", "beat_hale", "flats_open",
                 "met_bram"},
         [door("bellwater_sound", "drowned_chapel")], []),
    ]
    for name, ab, flags, must, mustnt in stages:
        seen = wk.flood(start, ab, flags)
        # a door counts when its tile is reached
        bad = [m for m in must if m is None or m not in seen]
        for m in bad:
            fails.append(f"stage {name}: cannot reach {m}")
        for mid in mustnt:
            if reached(seen, mid):
                fails.append(f"stage {name}: reaches {mid} too early")
        print(f"{name}: {len({n[0] for n in seen})} maps reachable")
    seen = wk.flood(start, ("cut", "smash", "surf", "waterfall"), set(),
                    npcs=False)
    # the prologue ferry is its own start map; nothing warps back to it
    ferry = W.get("marguerite")
    if ferry.spawn:
        seen |= wk.flood(("marguerite", *ferry.spawn), (), set(), npcs=False)
    for m in maps:
        tm = W.get(m)
        for kind, label, tile, adj in targets(tm):
            if not near(seen, m, tile, adj, W):
                fails.append(f"{m}: {kind} {label!r} at {tile} unreachable")
    for f in fails:
        print("FAIL", f)
    print("ok" if not fails else f"{len(fails)} problems")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
