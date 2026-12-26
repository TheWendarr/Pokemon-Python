"""pkmn-playtest: play a game headless along a route, and report how it went.

    pkmn-playtest examples/velmire                 # <game>/route.json
    pkmn-playtest examples/velmire --hero 1 --seed 3 --until Hesper -v

The bot plays the real game: scripts, dialogs, choices and battles run
as they would for a player. In battle it uses the engine's GreedyAI
(damage-only moves, no switching) and drinks up to three potions a
trainer battle when low. A real player should do better than the bot,
so a boss it clears in a try or two is "medium".

route.json is the game's walkthrough, a list of beats run in order:

    {"walk": true,                     # move by walking (false: teleport)
     "items": {"battle": "potion", "heal": {"potion": 5}},
     "beats": [
       {"wait": true},                 # let autorun scripts play out
       {"goto": "town:12,14"},         # walk there (warp: teleport there)
       {"warp": "lamplight_point", "via": "salt_mine_deep"},  # a warp's landing
       {"talk": "Elder"},              # walk up to someone and press A
       {"talk": "Capt. Hale", "map": "bureau_post", "expect": "checked_in"},
       {"talk": {"Wren": "Tamsin", "Tamsin": "Wren"}},   # by player name
       {"choose": 1},                  # answer the next choice with 1
       {"fight_all": "route1"},        # every unbeaten trainer on the map
       {"boss": "Sister Hesper", "flag": "beat_hesper", "map": "chapel"},
       {"battle": "any"},              # walk in tall grass until a wild battle
       {"heal": true},                 # heal the party, top up `items.heal`
       {"expect_flag": "met_elder"},  {"expect_map": "town"},
       {"chapter": "Hesper"}]}         # report levels and time so far

`--hero N` answers the game's first choice with N. `--until NAME` stops
after the chapter called NAME, `--chapters N` after N chapters (CI runs
`--chapters 1`). Exits 1 if a beat fails.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
from collections import deque


class BeatFailed(Exception):
    pass


class Bot:
    def __init__(self, game_dir, *, seed=1, hero=None, walk=True, items=None,
                 verbose=False, out=print):
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"
        os.environ["PKMN_NO_SPRITE_FETCH"] = "1"
        from ..game.overworld import OverworldScene
        from ..game.scene import Game
        self.g = Game(headless=True, seed=seed, game_dir=game_dir, mute=True,
                      daynight="day")
        self.ow = OverworldScene(self.g)
        self.ow.roam = False           # people hold still: runs repeat exactly
        self.g.push(self.ow)
        self.st = self.g.state
        self.walk = walk
        items = items or {}
        self.battle_item = items.get("battle", "potion")
        self.heal_items = items.get("heal", {self.battle_item: 6})
        self.verbose = verbose
        self.out = out
        self.choices = [] if hero is None else [hero]
        self.log: list = []
        self.stats = {"battles": 0, "won": 0, "lost": 0, "dialog_pages": 0,
                      "frames": 0, "potions": 0}
        self.boss_tries: dict = {}
        self.retries: set = set()
        self.chapters: list = []          # (name, levels, frames)
        self._chapter_frames = 0

    # ── driving the game ─────────────────────────────────────────────
    def press_a(self):
        from ..game.config import A
        self.g.input.press(A)
        self.g.tick()
        self.g.input.release(A)

    def battle_step(self, b):
        from ..battle.ai import GreedyAI
        from ..battle.state import P1
        st, eng = self.st, b.eng
        if b.doubles:
            if b.mode in ("menu", "moves", "d_target"):
                b.pending_actions = GreedyAI(P1, random.Random(1)).choose_actions(
                    eng, n=len(eng.active_slots[P1]))
                b._submit_doubles()
                return
            if b.mode == "party":
                b._pick_doubles_replacement(
                    GreedyAI(P1, random.Random(1)).choose_replacement(eng))
                return
            if b.mode == "learn":
                mon, _ = b.pending_learns[0]
                b.cursor = len(mon.moves)
            self.press_a()
            return
        if b.mode == "menu":
            me = eng.active(P1)
            if (not b.wild and me.current_hp < me.max_hp * 0.3
                    and st.bag.get(self.battle_item, 0) > 0 and b._potions < 3):
                b._potions += 1
                self.stats["potions"] += 1
                b._use_item(self.battle_item)
                return
            b._submit(GreedyAI(P1, random.Random(1)).choose_action(eng))
        elif b.mode == "party":
            b._pick_party(GreedyAI(P1, random.Random(1)).choose_replacement(eng))
        elif b.mode == "learn":
            mon, _ = b.pending_learns[0]
            b.cursor = len(mon.moves)              # keep the old moves
            self.press_a()
        else:
            self.press_a()

    def _script_pick(self, picker) -> None:
        """Answer a script's party picker with the first member it takes."""
        for i in range(len(self.st.party)):
            picker._pick(i)
            if self.g.top is not picker:
                return
        self.g.pop()

    def idle(self) -> bool:
        ow = self.ow
        return (self.g.top is ow and ow.script is None and not ow.moving
                and ow.fade_out is None and not ow._pending_entry
                and not ow.cutscene and not ow.fleet.busy())

    def run(self, limit=200000):
        """Tick until the overworld is idle (no script, no scenes above),
        playing whatever comes up on the way."""
        from ..game.battle_scene import BattleScene
        from ..game.dialog import DialogScene
        from ..game.menus import NameEntryScene, PartyScene, PCScene
        from ..game.menus.choice import ChoiceScene
        g, ow = self.g, self.ow
        for _ in range(limit):
            top = g.top
            self.stats["frames"] += 1
            if isinstance(top, BattleScene):
                if not getattr(top, "_counted", False):
                    top._counted = True
                    self.stats["battles"] += 1
                    top._name = "wild" if top.wild else "trainer"
                    top._potions = 0
                self.battle_step(top)
                if g.top is not top:
                    won = g.last_battle == "p1"
                    self.stats["won" if won else "lost"] += 1
                    lv = [m.level for m in self.st.party]
                    self.log.append(f"  battle {top._name}: {'won' if won else 'LOST'} party={lv}")
                    if self.verbose:
                        self.out(self.log[-1])
                continue
            if isinstance(top, ChoiceScene):
                top.cursor = self.choices.pop(0) if self.choices else 0
                self.press_a()
                continue
            if isinstance(top, DialogScene):
                self.stats["dialog_pages"] += 1
                self.press_a()
                continue
            if top is ow:
                if self.idle():
                    return
                g.tick()
                continue
            if isinstance(top, NameEntryScene):  # take the default name
                top.text = top.text or top.default or "Bot"
                top._key("OK")
                continue
            if isinstance(top, PartyScene) and top.purpose == "item":
                self._script_pick(top)           # a trade: whoever fits
                continue
            if isinstance(top, PCScene):
                g.pop()
                continue
            self.press_a()                       # any other menu: close it
        raise BeatFailed(f"stuck on {g.top}")

    # ── moving ───────────────────────────────────────────────────────
    def teleport(self, map_id, tile=None):
        self.ow.load_map(map_id, tile)
        self.run()

    def _nav(self):
        from ..game.nav import Nav
        from ..game.overworld import _LiveFlags
        from ..game.people import in_the_way
        ow, st = self.ow, self.st

        def occupied(mid, x, y):
            if mid == ow.map.id:
                return ow._occupied(x, y)
            tm = ow.world.get(mid)
            return in_the_way(tm, x, y, st.flags)
        return Nav(ow.world, _LiveFlags(self.g), occupied, docks=True)

    def _plan(self, goals) -> list | None:
        """Directions from here to the nearest cell in `goals` (a set of
        (map, x, y)), walking and taking warps; None if there's no way."""
        from ..game.nav import Pos
        ow, st = self.ow, self.st
        nav = self._nav()
        start = (ow.map.id, *st.tile)
        if start in goals:
            return []
        prev = {start: None}
        q = deque([start])
        while q:
            node = q.popleft()
            mid, x, y = node
            for d, _step, dest in nav.neighbours(Pos(mid, x, y, st.z), self.ow.surfing
                                                 if node == start else None):
                nxt = (dest.map_id, dest.x, dest.y)
                w = ow.world.get(nxt[0]).warps.get(nxt[1:])
                if w:                                 # stepping on it warps
                    nxt = (w.to_map, *w.to_tile)
                if nxt in prev:
                    continue
                prev[nxt] = (node, d)
                if nxt in goals:
                    path = []
                    while prev[nxt] is not None:
                        nxt, d = prev[nxt]
                        path.append(d)
                    return path[::-1]
                q.append(nxt)
        return None

    def step(self, d):
        """Hold direction `d` until the player has moved (or given up);
        "" waits to be carried."""
        ow, st, g = self.ow, self.st, self.g
        before = (ow.map.id, st.tile)
        if d:
            g.input.press(d)
        for _ in range(60):
            g.tick()
            self.stats["frames"] += 1
            if ow.moving or (ow.map.id, st.tile) != before or not self.idle():
                break
        if d:
            g.input.release(d)
        self.run()

    def walk_to(self, goals, what="there"):
        goals = set(goals)
        for _ in range(2000):
            path = self._plan(goals)
            if path is None:
                raise BeatFailed(f"no way from {self.ow.map.id}{self.st.tile} to {what}")
            if not path:
                return
            self.step(path[0])
        raise BeatFailed(f"gave up walking to {what}")

    def goto(self, map_id, tile=None):
        if not self.walk:
            self.teleport(map_id, tile)
            return
        tm = self.ow.world.get(map_id)
        tile = tuple(tile) if tile else tuple(tm.spawn)
        self.walk_to({(map_id, *tile)}, f"{map_id}{tile}")

    # ── people ───────────────────────────────────────────────────────
    def _npc(self, name):
        npc = next((n for n in self.ow.npcs if n.name == name and not n.hidden), None)
        if npc is None:
            raise BeatFailed(f"{name} not on {self.st.map_id}: "
                             f"{[n.name for n in self.ow.npcs if not n.hidden]}")
        return npc

    def _find_map_of(self, name):
        """The first map (by the order maps load) where `name` stands."""
        w = self.ow.world
        mdir = os.path.join(self.g.game_dir, "maps")
        names = sorted(f[:-4] for f in os.listdir(mdir) if f.endswith(".tmx"))
        for mid in [self.ow.map.id] + names:
            tm = w.get(mid)
            if any(o.name == name for o in tm.npcs + tm.trainers):
                return mid
        return None

    def talk(self, name, map_id=None):
        """Stand next to `name` and press A."""
        from ..game.overworld import DIRS
        ow, st = self.ow, self.st
        st.repel_steps = 10**6
        if map_id and (not self.walk):
            self.teleport(map_id)
        if self.walk and (map_id or self._find_map_of(name)) not in (None, ow.map.id):
            self.goto(map_id or self._find_map_of(name))
        npc = self._npc(name)
        if self.walk:
            spots = {}
            for facing, (dx, dy) in DIRS.items():
                x, y = npc.tile[0] - dx, npc.tile[1] - dy
                if ow._is_counter(x, y):
                    x, y = x - dx, y - dy
                spots[(ow.map.id, x, y)] = facing
            self.walk_to(set(spots), name)
            npc = self._npc(name)
            st.facing = spots[(ow.map.id, *st.tile)]
            ow._interact()
            self.run()
            return
        for facing, (dx, dy) in DIRS.items():
            x, y = npc.tile[0] - dx, npc.tile[1] - dy
            if ow._walkable(x, y) or (ow._is_counter(x, y) and ow._walkable(x - dx, y - dy)):
                if ow._is_counter(x, y):
                    x, y = x - dx, y - dy
                st.tile = (x, y)
                st.facing = facing
                ow._interact()
                self.run()
                return
        raise BeatFailed(f"no free side next to {name}")

    def heal(self):
        self.st.heal_party()
        for item, n in self.heal_items.items():
            self.st.bag[item] = max(self.st.bag.get(item, 0), n)

    def fight_all(self, map_id):
        st, done = self.st, set()
        while True:
            if st.map_id != map_id:
                self.goto(map_id)
            todo = [n for n in self.ow.npcs if type(n).__name__ == "Trainer"
                    and n.flag not in st.flags and not n.hidden and n.name not in done]
            if not todo:
                return
            n = todo[0]
            able = sorted((m for m in st.party if m.current_hp > 0), key=lambda m: m.level)
            if able:                   # lead with the weakest: spread XP like a player
                st.party.remove(able[0])
                st.party.insert(0, able[0])
            before = self.stats["lost"]
            self.talk(n.name)
            if self.stats["lost"] > before:
                self.out(f"  ! lost to {n.name} on {map_id}; healing and retrying")
                self.heal()
                if n.name in self.retries:
                    done.add(n.name)
                self.retries.add(n.name)

    def boss(self, name, flag, map_id=None, tile=None, tries=5):
        for attempt in range(1, tries + 1):
            if map_id or tile:
                self.goto(map_id or self.st.map_id, tile)
            self.talk(name)
            if flag in self.st.flags:
                self.boss_tries[name] = attempt
                return
            self.heal()
        raise BeatFailed(f"could not beat {name} in {tries} tries")

    def wild_battle(self, limit=4000):
        """Walk back and forth in tall grass until a wild battle happens."""
        ow, st = self.ow, self.st
        st.repel_steps = 0
        before = self.stats["battles"]
        tm = ow.map
        grass = {(tm.id, x, y) for y in range(tm.height) for x in range(tm.width)
                 if tm.is_grass(x, y)}
        if not grass:
            raise BeatFailed(f"no tall grass on {tm.id}")
        self.walk_to(grass, "tall grass")
        from ..game.nav import Pos
        for _ in range(limit):
            if self.stats["battles"] > before:
                st.repel_steps = 10**6
                return
            nav = self._nav()
            here = Pos(ow.map.id, *st.tile, st.z)
            moves = [d for d, _s, dest in nav.neighbours(here)
                     if d and (dest.map_id, dest.x, dest.y) in grass]
            if not moves:
                self.walk_to(grass, "tall grass")
                continue
            self.step(moves[self.stats["frames"] % len(moves)])
        raise BeatFailed("no wild battle in the grass")

    # ── report ───────────────────────────────────────────────────────
    def chapter(self, name):
        lv = [m.level for m in self.st.party]
        frames = self.stats["frames"] - self._chapter_frames
        self._chapter_frames = self.stats["frames"]
        self.chapters.append({"name": name, "levels": lv, "frames": frames})
        self.log.append(f"{name}: party levels {lv}")
        self.out(self.log[-1])


def _tile(text):
    mid, _, t = text.partition(":")
    return mid, (tuple(int(v) for v in t.split(",")) if t else None)


def run_route(bot: Bot, route: dict, until=None, chapters=None) -> None:
    st = bot.st
    bot.run()
    for i, beat in enumerate(route.get("beats", [])):
        where = f"beat {i + 1} {json.dumps(beat)}"
        try:
            if "wait" in beat:
                bot.run()
            elif "goto" in beat:
                bot.goto(*_tile(beat["goto"]))
            elif "warp" in beat:
                mid, tile = _tile(beat["warp"])
                if beat.get("via"):
                    tile = next(w.to_tile for w in bot.ow.world.get(beat["via"]).warps.values()
                                if w.to_map == mid)
                bot.teleport(mid, tile)
            elif "talk" in beat:
                who = beat["talk"]
                if isinstance(who, dict):
                    who = who[st.player_name]
                bot.talk(who, beat.get("map"))
            elif "choose" in beat:
                bot.choices.append(int(beat["choose"]))
            elif "fight_all" in beat:
                bot.fight_all(beat["fight_all"])
            elif "boss" in beat:
                bot.boss(beat["boss"], beat["flag"], beat.get("map"),
                         tuple(beat["tile"]) if beat.get("tile") else None)
            elif "battle" in beat:
                bot.wild_battle()
            elif "heal" in beat:
                bot.heal()
            elif "chapter" in beat:
                bot.chapter(beat["chapter"])
                if until and beat["chapter"] == until:
                    return
                if chapters and len(bot.chapters) >= chapters:
                    return
            elif not ({"expect_flag", "expect_map"} & set(beat)):
                raise BeatFailed("unknown beat")
            for f in ([beat["expect_flag"]] if "expect_flag" in beat else []) + \
                    ([beat["expect"]] if "expect" in beat else []):
                if f not in st.flags:
                    raise BeatFailed(f"flag {f!r} not set (on {st.map_id})")
            if "expect_map" in beat and st.map_id != beat["expect_map"]:
                raise BeatFailed(f"on {st.map_id}, not {beat['expect_map']}")
        except BeatFailed as e:
            raise BeatFailed(f"{where}: {e}") from None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pkmn-playtest", description=__doc__.split("\n")[0])
    ap.add_argument("game")
    ap.add_argument("--route", help="route file (default: <game>/route.json)")
    ap.add_argument("--hero", type=int, help="answer the first choice with N")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--until", help="stop after this chapter")
    ap.add_argument("--chapters", type=int, help="stop after N chapters")
    ap.add_argument("--json", action="store_true", help="print a JSON report")
    ap.add_argument("-v", "--verbose", action="store_true")
    a = ap.parse_args(argv)
    path = a.route or os.path.join(a.game, "route.json")
    with open(path, encoding="utf-8") as f:
        route = json.load(f)
    quiet = (lambda *_: None) if a.json else print
    bot = Bot(a.game, seed=a.seed, hero=a.hero, walk=route.get("walk", True),
              items=route.get("items"), verbose=a.verbose, out=quiet)
    ok, error = True, None
    try:
        run_route(bot, route, a.until, a.chapters)
    except BeatFailed as e:
        ok, error = False, str(e)
    report = {"ok": ok, "error": error, "map": bot.st.map_id,
              "chapters": bot.chapters, "boss_tries": bot.boss_tries,
              "stats": bot.stats}
    if a.json:
        print(json.dumps(report, indent=1))
    else:
        print(bot.stats)
        print("boss tries", bot.boss_tries)
        print("ok" if ok else f"FAIL {error}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
