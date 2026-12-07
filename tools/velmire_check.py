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

from pkmn.game.nav import Nav, Pos  # noqa: E402
from pkmn.game.tilemap import World  # noqa: E402

GAME = "examples/velmire"
DIRS = {"up": (0, -1), "down": (0, 1), "left": (-1, 0), "right": (1, 0)}


def visible(o, flags):
    vi, vu = getattr(o, "visible_if", ""), getattr(o, "visible_unless", "")
    return (not vi or vi in flags) and (not vu or vu not in flags)


# stage abilities -> the capability flags the engine reads
CAPS = {"cut": "can_cut", "smash": "can_rock_smash", "surf": "can_surf",
        "waterfall": "can_waterfall"}


class Walker:
    """Flood fill over the engine's own movement rules (pkmn.game.nav),
    so this check can never disagree with the game about a step."""

    def __init__(self, world, maps):
        self.W = world
        self.maps = maps

    def nav(self, ab, flags, npcs):
        state = set(flags) | {CAPS[a] for a in ab}

        def occupied(mid, x, y):
            if not npcs:
                return False
            r = self.W.resolve(mid, x, y)
            if not r:
                return False
            tm, lx, ly = r
            return any(o.tile == (lx, ly) and visible(o, state)
                       for o in tm.npcs + tm.trainers)
        # Cut / Rock Smash obstacles count as open once you have the move
        return Nav(self.W, state, occupied, clear_obstacles=True)

    def flood(self, start, ab=(), flags=(), npcs=True):
        nav = self.nav(ab, flags, npcs)
        seen = set()
        q = deque([start])
        while q:
            node = q.popleft()
            if node in seen:
                continue
            seen.add(node)
            mid, x, y = node
            w = self.W.get(mid).warps.get((x, y))
            if w and node != start:
                q.append((w.to_map, *w.to_tile))
            for _d, _step, dest in nav.neighbours(Pos(mid, x, y)):
                q.append((dest.map_id, dest.x, dest.y))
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


def near(seen, mid, tile, adjacent, W, talk=False):
    """Is a target reachable: stood on, or (adjacent targets) stood next
    to? People (`talk`) must also be at the player's height: you can't
    talk up or down a cliff."""
    if (mid, *tile) in seen:
        return True
    if not adjacent:
        return False
    tm = W.get(mid)
    nav = Nav(W)
    here = Pos(mid, *tile)
    for dx, dy in DIRS.values():
        x, y = tile[0] + dx, tile[1] + dy
        if (mid, x, y) in seen and (not talk or nav.same_level(Pos(mid, x, y), here)):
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
            if not near(seen, m, tile, adj, W, talk=kind in ("npc", "trainer")):
                fails.append(f"{m}: {kind} {label!r} at {tile} unreachable")
    for f in fails:
        print("FAIL", f)
    print("ok" if not fails else f"{len(fails)} problems")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
