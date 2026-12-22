"""Wild Pokemon on the map: which ones can appear where and when, and the
special ways to meet them (swarms, honey trees, the Poke Radar and
roaming Pokemon). The overworld says when a step or an action might bring
one; `WildLife` decides which, starts the battle and deals with its end.

What the save remembers sits in `GameState.wild`: the seed for daily
events, slathered trees, where roamers are and when the radar was used.
"""
from __future__ import annotations

import math
import random

import pygame

from ..core.pokemon import PokemonState
from .config import SCALE as S, TILE
from . import field_abilities, safari

ANYWHERE = "*"                  # encounters.json: tables for the whole game
HONEY_WAIT, HONEY_GONE = 6, 24  # hours until something comes, and leaves
HONEY_EMPTY = 0.1               # chance that nothing comes
ROCK_CHANCE = 1 / 3             # something lives under a smashed rock
ROAMER_CHANCE = 0.5             # an encounter on its map is the roamer
ROAMER_LEAP = 1 / 16            # it goes anywhere on its route, not next door

RADAR_STEPS = 50                # to recharge
RADAR_REACH = 8                 # tiles from every patch that end the chain
# chance that a shaking patch hides the chained species, by its distance
RADAR_SAME = {1: 0.28, 2: 0.48, 3: 0.68, 4: 0.88}
RADAR_CAUGHT = 0.1              # added after a catch
SLOT_KEYS = {"species", "min", "max", "weight", "time", "swarm", "radar",
             "if_flag", "unless_flag", "flee"}


def shiny_patch_odds(chain: int) -> float:
    """Chance that a patch of the chained species hides a shiny one."""
    return math.ceil(65535 / (8200 - 200 * min(chain, 40))) / 65536


class WildLife:
    def __init__(self, ow):
        self.ow = ow
        self.game = ow.game
        self.fight: dict | None = None     # what the current battle is about
        self.chain: dict | None = None     # radar: {species, level, n}
        self.patches: dict = {}            # radar: tile -> {same, shiny}

    @property
    def st(self):
        return self.game.state

    # ── tables ───────────────────────────────────────────────────────
    def raw(self, method: str, map_id: str) -> list:
        """A map's slots for a method, whatever the time. A bare list is
        the `land` table."""
        t = self.ow._encounters.get(map_id) or {}
        if isinstance(t, list):
            t = {"land": t}
        return t.get(method) or []

    def _flags_ok(self, slot) -> bool:
        need, block = slot.get("if_flag"), slot.get("unless_flag")
        return (not need or need in self.st.flags) \
            and not (block and block in self.st.flags)

    def table(self, method: str, radar: bool = False) -> list:
        """The slots that can appear here right now."""
        here = self.st.map_id
        slots = self.raw(method, here)
        if method == "honey" and not slots:
            slots = self.raw(method, ANYWHERE)
        phase, out = self.game.time_phase(), []
        for s in slots:
            when = s.get("time")
            if when and phase not in {p.strip() for p in when.split(",")}:
                continue
            if s.get("radar") and not radar or not self._flags_ok(s):
                continue
            if s.get("swarm") and self.swarm() != (here, s["species"]):
                continue
            out.append(s)
        return out

    def pick(self, table: list) -> tuple:
        """(species, level) drawn from the slots by weight."""
        rng, table = self.st.rng, field_abilities.narrow(self.game, table)
        slot = rng.choices(table, weights=[e.get("weight", 1) for e in table],
                           k=1)[0]
        return slot["species"], field_abilities.level(
            self.game, slot, rng.randint(slot["min"], slot["max"]))

    def make(self, species: str, level: int, shiny=None) -> PokemonState:
        return PokemonState.generate(self.st.data, species, level,
                                     shiny=shiny, rng=self.st.rng,
                                     **field_abilities.traits(self.game,
                                                              species))

    # ── battles ──────────────────────────────────────────────────────
    def meet(self, mon, about: dict | None = None, flees: bool = False) -> None:
        from .battle_scene import BattleScene
        if not (about and about.get("radar")):
            self.end_chain()
        self.fight = about
        if about is None and safari.on_visit(self.st, self.ow.map) \
                and not isinstance(mon, (list, tuple)):
            self.game.push(safari.SafariBattle(
                self.game, mon, flee=self._flee_rate(mon.species_id)))
            return
        mons = list(mon) if isinstance(mon, (list, tuple)) else [mon]
        pair = {"format": "double", "partner": self.st.partner} \
            if len(mons) > 1 else {}
        self.game.push(BattleScene(self.game, mons, wild=True, flees=flees,
                                   weather=self.ow.battle_weather(), **pair))

    def roll(self, method: str) -> bool:
        """An encounter happens: with what? False if nothing lives here."""
        visit = safari.on_visit(self.st, self.ow.map)
        if method in ("land", "surf", "cave") and not visit \
                and self._meet_roamer():
            return True
        table = self.table(method)
        if not table:
            return False
        if visit:
            self.meet(self.make(*self.pick(table)))
            return True
        # with someone along, they come in pairs
        who = [self.pick(table) for _ in range(2 if self.st.partner else 1)]
        if method in ("land", "surf", "cave") \
                and field_abilities.scared_off(self.game, who[0][1]):
            return False
        self.meet([self.make(*w) for w in who])
        return True

    def _flee_rate(self, species: str) -> int:
        """The Safari Zone's: `flee` of a slot for the species here."""
        return next((int(s["flee"]) for s in self._all_slots(self.st.map_id)
                     if s["species"] == species and "flee" in s), safari.FLEE)

    def after_battle(self) -> None:
        """The overworld is back: what did the battle change?"""
        about, self.fight = self.fight, None
        if about is None:
            return
        result = self.game.last_battle
        if "roamer" in about:
            self._roamer_met(about, result)
        if "radar" in about:
            self._radar_fought(about, result)

    # ── swarms ───────────────────────────────────────────────────────
    def _daily(self, what: str) -> random.Random:
        """Random numbers that stay the same all day, for this save."""
        if "seed" not in self.st.wild:
            self.st.wild["seed"] = self.st.rng.randrange(1 << 30)
        return random.Random(
            f"{self.st.wild['seed']}:{what}:{self.game.today()}")

    def swarm(self) -> tuple | None:
        """Today's swarm as (map id, species), among the `swarm` slots."""
        spots = sorted({(m, s["species"]) for m in self.ow._encounters
                        if m != ANYWHERE
                        for s in self._all_slots(m)
                        if s.get("swarm") and self._flags_ok(s)})
        return self._daily("swarm").choice(spots) if spots else None

    def _all_slots(self, map_id: str) -> list:
        t = self.ow._encounters.get(map_id) or {}
        return t if isinstance(t, list) else [s for v in t.values() for s in v]

    def words(self) -> dict:
        """What {swarm} and {swarm_place} stand for in text."""
        now = self.swarm()
        if now is None:
            return {"swarm": "nothing", "swarm_place": "nowhere"}
        tm = self.ow.world._try(now[0])
        props = tm.props if tm else {}
        return {"swarm": self.st.data.species(now[1]).name,
                "swarm_place": str(props.get("place") or props.get("fly_name")
                                   or now[0].replace("_", " ").title())}

    # ── honey trees ──────────────────────────────────────────────────
    def tree(self, key: str) -> tuple:
        """(state, entry) of a honey tree: "bare", "waiting" or "ready"."""
        e = self.st.wild.get("trees", {}).get(key)
        if e is None:
            return "bare", None
        age = self.game.now() - e["t"]
        if age >= HONEY_GONE:
            return "bare", None
        return ("ready" if age >= HONEY_WAIT and e.get("species")
                else "waiting"), e

    def use_tree(self, key: str) -> None:
        from .dialog import DialogScene
        from .menus.choice import ask
        st, (state, e) = self.st, self.tree(key)

        def say(*lines):
            self.game.push(DialogScene(self.game, list(lines)))

        if state == "ready":
            if st.first_able():
                del st.wild["trees"][key]
                self.meet(self.make(e["species"], e["level"]))
            return
        if state == "waiting":
            say("The bark is slathered with Honey. Nothing has come yet.")
            return
        table = self.table("honey") if self.game.feature("encounters") else []
        if not table or st.bag.get("honey", 0) <= 0:
            say("There is a sweet scent in the air...")
            return

        def slather(i):
            if i != 0:
                return
            st.bag["honey"] -= 1
            if st.bag["honey"] <= 0:
                del st.bag["honey"]
            entry = {"t": self.game.now()}
            if st.rng.random() >= HONEY_EMPTY:
                entry["species"], entry["level"] = self.pick(table)
            st.wild.setdefault("trees", {})[key] = entry
            self.game.audio.play_sfx("confirm")
            say("The bark was slathered with Honey. Maybe a wild POKEMON "
                "will come for it later.")
        ask(self.game, "There is a sweet scent in the air... Slather Honey "
                       "on the tree?", ["YES", "NO"], slather)

    # ── roaming Pokemon ──────────────────────────────────────────────
    def roamers(self) -> list:
        """(entry of encounters.json, saved state) of each one at large."""
        out, saved = [], self.st.wild.setdefault("roam", {})
        for e in self.raw("roaming", ANYWHERE):
            if not e.get("maps") or not self._flags_ok(e):
                continue
            key = e.get("id") or e["species"]
            if key not in saved:
                saved[key] = {"map": self.st.rng.choice(e["maps"])}
            if not saved[key].get("gone"):
                out.append((e, saved[key]))
        return out

    def move_roamers(self) -> None:
        """The player changed maps, and so does everyone on the run: to
        the map before or after theirs on their route, now and then to
        any of them."""
        rng = self.st.rng
        for e, s in self.roamers():
            maps = e["maps"]
            i = maps.index(s["map"]) if s["map"] in maps else 0
            if rng.random() < ROAMER_LEAP:
                i = rng.randrange(len(maps))
            else:
                i = (i + rng.choice((-1, 1))) % len(maps)
            s["map"] = maps[i]

    def _meet_roamer(self) -> bool:
        here = [(e, s) for e, s in self.roamers()
                if s["map"] == self.st.map_id]
        if not here or self.st.rng.random() >= ROAMER_CHANCE:
            return False
        e, s = here[0]
        if "mon" in s:                      # keeps its wounds
            mon = PokemonState.from_dict(s["mon"], self.st.data).bind(self.st.data)
        else:
            mon = self.make(e["species"], int(e.get("level", 5)))
        s["seen"] = True
        self.meet(mon, {"roamer": s, "mon": mon},
                  flees=bool(e.get("flees", True)))
        return True

    def _roamer_met(self, about: dict, result) -> None:
        s, mon = about["roamer"], about["mon"]
        if result == "caught" or mon.current_hp <= 0:
            s.clear()
            s["gone"] = "caught" if result == "caught" else "beaten"
        else:
            s["mon"] = mon.to_dict()
            self.move_roamers()

    # ── Poke Radar ───────────────────────────────────────────────────
    def use_radar(self) -> str:
        """The Poke Radar was used. Returns a note if it did nothing."""
        ow, st = self.ow, self.st
        if st.bike or ow.surfing or not ow.map.is_grass(*st.tile, st.z) \
                or not self.game.feature("encounters"):
            return "It can only be used in tall grass."
        left = RADAR_STEPS - (st.steps - st.wild.get("radar", -RADAR_STEPS))
        if left > 0:
            return f"The battery is flat. It needs {left} more steps."
        st.wild["radar"] = st.steps
        if not self.scan():
            return "The grass remained silent..."
        return ""

    def scan(self, caught: bool = False) -> bool:
        """Shake up to four patches of grass, one at each distance."""
        self.patches = {}
        rng, (px, py) = self.st.rng, self.st.tile
        tm, z = self.ow.map, self.st.z
        if self.table("land", radar=True):
            for d in RADAR_SAME:
                ring = [(px + x, py + y) for x in range(-d, d + 1)
                        for y in range(-d, d + 1) if max(abs(x), abs(y)) == d]
                spot = rng.choice(ring)
                if not (tm.in_bounds(*spot) and tm.is_grass(*spot, z)
                        and not self.ow._someone_at(tm.id, *spot)):
                    continue
                same = self.chain is not None and rng.random() < \
                    RADAR_SAME[d] + (RADAR_CAUGHT if caught else 0)
                self.patches[spot] = {"same": same, "shiny": same and
                                      rng.random() < shiny_patch_odds(
                                          self.chain["n"])}
        if not self.patches:
            self.chain = None
            return False
        self.game.audio.play_sfx("stairs")
        return True

    def end_chain(self) -> None:
        self.chain, self.patches = None, {}

    def stepped(self) -> bool:
        """The player took a step: into a shaking patch? True: a battle
        begins."""
        if not self.patches:
            return False
        x, y = self.st.tile
        patch = self.patches.get((x, y))
        if patch is None or not self.st.first_able():
            if self.st.bike or all(max(abs(px - x), abs(py - y)) > RADAR_REACH
                                   for px, py in self.patches):
                self.end_chain()
            return False
        if patch["same"]:
            who = self.chain["species"], self.chain["level"]
        else:
            table = self.table("land", radar=True)
            if not table:
                self.end_chain()
                return False
            who = self.pick(table)
        self.patches = {}
        self.meet(self.make(*who, shiny=patch["shiny"] or None),
                  {"radar": who})
        return True

    def _radar_fought(self, about: dict, result) -> None:
        if result not in ("p1", "caught"):
            self.end_chain()
            return
        species, level = about["radar"]
        same = self.chain is not None and self.chain["species"] == species
        self.chain = {"species": species, "n": 1 + (same and self.chain["n"]),
                      "level": level}
        best = self.st.poketch.get("chain")
        if not best or self.chain["n"] > best[1]:
            self.st.poketch["chain"] = [species, self.chain["n"]]
        self.scan(caught=result == "caught")

    def draw_patches(self, surf, cam_x: int, cam_y: int) -> None:
        t = self.ow.fx_t
        for (x, y), p in self.patches.items():
            r = pygame.Rect(x * TILE - cam_x, y * TILE - cam_y, TILE, TILE)
            if not surf.get_rect().contains(r):
                continue
            if t % 48 < 24:                          # shake, rest, shake
                lean = (-2, 2)[t // 4 % 2] * S
                blades = surf.subsurface(r).copy()
                top = pygame.Rect(0, 0, TILE, TILE - 4 * S)
                surf.set_clip(r)
                surf.blit(blades, (r.x + lean, r.y), top)
                surf.set_clip(None)
                for i in range(3):
                    surf.fill((160, 224, 120),
                              (r.x + (3 + 5 * i) * S,
                               r.y + (4 - (t // 4 + i) % 4) * S, 2 * S, S))
            if p["shiny"]:
                for i, (dx, dy) in enumerate(((3, 3), (12, 5), (7, 11))):
                    if (t // 6 + i) % 3 == 0:
                        cx, cy = r.x + dx * S, r.y + dy * S
                        surf.fill((255, 255, 255), (cx - 2 * S, cy, 5 * S, S))
                        surf.fill((255, 255, 255), (cx, cy - 2 * S, S, 5 * S))
