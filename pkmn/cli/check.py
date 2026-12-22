"""pkmn-check: can the player get everywhere they should, and nowhere
they shouldn't yet?

    pkmn-check examples/velmire            # stages from <game>/gates.json
    pkmn-check examples/velmire --json     # machine-readable, for CI

Flood-fills the world the way the player moves: the engine's own
movement rules (pkmn/game/nav.py: seamless edges, ledges, elevation and
stairs, Surf, Cut, Rock Smash, Waterfall), warps, and NPCs standing in
the way. Each stage of `gates.json` lists the story flags it has and the
maps it must (and must not yet) reach:

    {"start": {"map": "ferrows_landing", "trigger": "arrive_landing"},
     "also_start": [{"map": "marguerite"}],
     "stages": [
       {"name": "A", "flags": ["arrived"], "reach": ["mossgrave_chapel"],
        "not_reach": ["saltreach"]},
       {"name": "B", "flags": ["arrived", "can_cut"], "reach": ["glowcap_wood:4,7"]}],
     "ignore_unreachable": ["marguerite:npc:Deckhand"]}

`start` is a tile ({"map", "tile"}), a trigger's tile ({"map",
"trigger"}) or a map's spawn ({"map"}); without it, the manifest start.
`reach` entries are map ids or "map:x,y" tiles.

Then, with every field move and NPCs out of the way, it reports every
NPC, trainer, sign, warp and trigger the player can never get to, and
every map nothing reaches. A game without gates.json gets that last
check only. Exits 1 on any failure.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import deque
from dataclasses import dataclass, field

from ..core.ids import Capability

DIRS = ((0, -1), (0, 1), (-1, 0), (1, 0))
ALL_MOVES = frozenset(c.value for c in Capability)


@dataclass
class Report:
    stages: list = field(default_factory=list)   # {name, maps, missing, early}
    unreachable: list = field(default_factory=list)
    unreached_maps: list = field(default_factory=list)
    errors: list = field(default_factory=list)   # bad gates.json

    @property
    def failures(self) -> list:
        out = list(self.errors)
        for s in self.stages:
            out += [f"stage {s['name']}: cannot reach {m}" for m in s["missing"]]
            out += [f"stage {s['name']}: reaches {m} too early" for m in s["early"]]
        out += self.unreachable
        out += [f"{m}: no stage reaches this map" for m in self.unreached_maps]
        return out

    @property
    def ok(self) -> bool:
        return not self.failures

    def as_dict(self) -> dict:
        return {"ok": self.ok, "stages": self.stages,
                "unreachable": self.unreachable,
                "unreached_maps": self.unreached_maps, "errors": self.errors,
                "failures": self.failures}


class Checker:
    def __init__(self, game_dir: str):
        os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
        import pygame
        pygame.init()
        if pygame.display.get_surface() is None:
            pygame.display.set_mode((1, 1))
        from ..game.nav import Nav, Pos
        from ..game.tilemap import World
        self.Nav, self.Pos = Nav, Pos
        self.dir = game_dir
        self.W = World(game_dir)
        self.map_ids = sorted(f[:-4] for f in os.listdir(os.path.join(game_dir, "maps"))
                              if f.endswith(".tmx"))
        for m in self.map_ids:
            self.W.get(m)
        with open(os.path.join(game_dir, "game.json"), encoding="utf-8") as f:
            self.manifest = json.load(f)

    # ── the flood fill ───────────────────────────────────────────────
    def nav(self, flags, npcs=True):
        flags = set(flags)

        from ..game.people import in_the_way

        def occupied(mid, x, y):
            if not npcs:
                return False
            r = self.W.resolve(mid, x, y)
            if not r:
                return False
            tm, lx, ly = r
            return in_the_way(tm, lx, ly, flags)
        # Cut / Rock Smash obstacles count as open once you have the move
        return self.Nav(self.W, flags, occupied, clear_obstacles=True)

    def flood(self, starts, flags, npcs=True) -> set:
        nav = self.nav(flags, npcs)
        seen = set()
        q = deque(starts)
        while q:
            node = q.popleft()
            if node in seen:
                continue
            seen.add(node)
            mid, x, y = node
            w = self.W.get(mid).warps.get((x, y))
            if w and node not in starts:
                q.append((w.to_map, *w.to_tile))
            for _d, _step, dest in nav.neighbours(self.Pos(mid, x, y)):
                q.append((dest.map_id, dest.x, dest.y))
        return seen

    # ── gates.json ───────────────────────────────────────────────────
    def start_node(self, spec) -> tuple:
        mid = spec["map"]
        if mid not in self.map_ids:
            raise ValueError(f"start map {mid!r} not found")
        tm = self.W.get(mid)
        if spec.get("tile"):
            return (mid, *spec["tile"])
        if spec.get("trigger"):
            t = next((t for t in tm.triggers if t.script == spec["trigger"]), None)
            if t is None:
                raise ValueError(f"no trigger {spec['trigger']!r} on {mid}")
            return (mid, *t.tile)
        return (mid, *tm.spawn)

    def _target(self, entry):
        """'map' or 'map:x,y' -> (map, tile or None)."""
        mid, _, tile = entry.partition(":")
        if mid not in self.map_ids:
            raise ValueError(f"unknown map {mid!r}")
        if tile:
            x, y = (int(v) for v in tile.split(","))
            return mid, (x, y)
        return mid, None

    @staticmethod
    def _reached(seen, mid, tile) -> bool:
        if tile is None:
            return any(n[0] == mid for n in seen)
        return (mid, *tile) in seen

    # ── objects ──────────────────────────────────────────────────────
    @staticmethod
    def targets(tm):
        """(kind, label, tile, talk-from-beside?) for every object."""
        out = []
        for o in tm.npcs:
            out.append(("npc", o.name, o.tile, True))
        for o in tm.trainers:
            out.append(("trainer", o.name, o.tile, True))
        for o in tm.things:
            if o.kind != "boulder":
                out.append((o.kind, o.props.get("item") or o.kind, o.tile, True))
        for t, s in tm.signs.items():
            out.append(("sign", (s.dialog or [s.script])[0][:24], t, True))
        for t, w in tm.warps.items():
            out.append(("warp", w.to_map, t, False))
        for t in tm.triggers:
            out.append(("trigger", t.script, t.tile, False))
        return out

    def near(self, seen, mid, tile, adjacent, talk=False) -> bool:
        """Stood on, or (for things you talk to) stood beside at the same
        height, or across a counter."""
        if (mid, *tile) in seen:
            return True
        if not adjacent:
            return False
        tm = self.W.get(mid)
        nav = self.Nav(self.W)
        here = self.Pos(mid, *tile)
        for dx, dy in DIRS:
            x, y = tile[0] + dx, tile[1] + dy
            if (mid, x, y) in seen and (not talk or nav.same_level(self.Pos(mid, x, y), here)):
                return True
            if tm.in_bounds(x, y) and tm._merged(x, y).get("counter") \
                    and (mid, x + dx, y + dy) in seen:
                return True
        return False

    # ── run ──────────────────────────────────────────────────────────
    def run(self, gates: dict | None, log=print) -> Report:
        rep = Report()
        gates = gates or {}
        try:
            start = self.start_node(gates.get("start") or self.manifest["start"])
            extra = [self.start_node(s) for s in gates.get("also_start", [])]
        except (KeyError, ValueError) as e:
            rep.errors.append(f"gates.json: {e}")
            return rep
        for st in gates.get("stages", []):
            name = st.get("name", "?")
            flags = set(st.get("flags", []))
            seen = self.flood([start], flags)
            res = {"name": name, "maps": len({n[0] for n in seen}),
                   "missing": [], "early": []}
            for key, want in (("reach", True), ("not_reach", False)):
                for entry in st.get(key, []):
                    try:
                        mid, tile = self._target(entry)
                    except ValueError as e:
                        rep.errors.append(f"gates.json stage {name}: {e}")
                        continue
                    if self._reached(seen, mid, tile) != want:
                        res["missing" if want else "early"].append(entry)
            rep.stages.append(res)
            log(f"{name}: {res['maps']} maps reachable")
        # everything, with every field move and nobody in the way
        ignore = set(gates.get("ignore_unreachable", []))
        seen = self.flood([start, *extra], ALL_MOVES, npcs=False)
        for m in self.map_ids:
            if m in ignore:
                continue
            if not any(n[0] == m for n in seen):
                rep.unreached_maps.append(m)
                continue
            for kind, label, tile, adj in self.targets(self.W.get(m)):
                if f"{m}:{kind}:{label}" in ignore or f"{m}:{kind}" in ignore:
                    continue
                if not self.near(seen, m, tile, adj, talk=kind in ("npc", "trainer",
                                                                 "item", "berry_plot",
                                                                 "honey_tree")):
                    rep.unreachable.append(f"{m}: {kind} {label!r} at {tile} unreachable")
        return rep


def load_gates(game_dir: str) -> dict | None:
    path = os.path.join(game_dir, "gates.json")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pkmn-check", description=__doc__.split("\n")[0])
    ap.add_argument("game", nargs="?", help="game folder")
    ap.add_argument("--game", dest="game_opt", help=argparse.SUPPRESS)
    ap.add_argument("--gates", help="gates file (default: <game>/gates.json)")
    ap.add_argument("--json", action="store_true", help="print a JSON report")
    a = ap.parse_args(argv)
    game = a.game or a.game_opt
    if not game:
        ap.error("give a game folder")
    if a.gates:
        with open(a.gates, encoding="utf-8") as f:
            gates = json.load(f)
    else:
        gates = load_gates(game)
    rep = Checker(game).run(gates, log=(lambda *_: None) if a.json else print)
    if a.json:
        print(json.dumps(rep.as_dict(), indent=1))
    else:
        if gates is None:
            print("no gates.json: checking that everything is reachable")
        for f in rep.failures:
            print("FAIL", f)
        print("ok" if rep.ok else f"{len(rep.failures)} problems")
    return 0 if rep.ok else 1


if __name__ == "__main__":
    sys.exit(main())
