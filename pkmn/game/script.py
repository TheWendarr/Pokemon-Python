"""The event runtime (Phase 8).

Event scripts are lists of command dicts (game/assets/scripts.json, or
built programmatically by trainers and the Python authoring API in
events.py). A script is *compiled* into a flat instruction array with
explicit jumps, then executed by a small VM with an instruction pointer.
This is what lets control flow -- if/else, while loops, label/goto -- work
properly alongside the blocking commands (dialogue, battle, NPC walks,
timed waits) that suspend the VM and resume it when the scene pops.

State model
-----------
* flags          -- booleans (set/clear/if via `flag` conditions)
* vars           -- integers (set_var/add_var/if via `var` conditions)
* self_switches  -- per-event booleans A/B/C/D (the "I already did this"
                    backbone), keyed by the running event's identity

Conditions (used by `if`, `while`, and multi-page event selection) are
dicts: {"flag": n} | {"var": n, "op": ">=", "value": k} |
{"self_switch": "A"} | {"item": id, "qty": k} | {"money": k} |
{"not": c} | {"all": [..]} | {"any": [..]}.

Commands -- leaf: say, heal, give_item, give_money, take_money, set_flag,
clear_flag, set_var, add_var, set_self_switch, clear_self_switch, warp,
move_npc, move_player, camera, move_route, face_npc, hide_npc, wait, shop, give_pokemon, pc,
battle, screen, cutscene (pkmn/game/cutscene.py).  structured (compiled): if/then/else, if_flag, if_money,
if_var, if_self_switch, while/do, label, goto, choice.

Extension seam: register_command(name, fn) lets a game add its own leaf
commands without forking the engine; fn(runner, payload) -> None|WAIT|DONE.
"""
from __future__ import annotations

import json

import operator
import random

from ..core import breeding, pokerus
from ..core.pokemon import PokemonState
from . import (partners, poketch, raising, ribbons, safari, seals,
               trainer_class, weather)
from .contract import SCRIPT_COMMANDS
from .dialog import DialogScene, fill_text
from .healing import Healing

WAIT, DONE = "wait", "done"

# ── extension registry ───────────────────────────────────────────────
_COMMANDS: dict = {}            # name -> fn(runner, payload) -> None|WAIT|DONE


def register_command(name: str, fn) -> None:
    """Register a custom leaf command. Games call this at load time to
    extend the runtime without modifying the engine."""
    _COMMANDS[name] = fn


# ── conditions ───────────────────────────────────────────────────────
_CMP = {"==": operator.eq, "!=": operator.ne, "<": operator.lt,
        "<=": operator.le, ">": operator.gt, ">=": operator.ge}


def _lead_is(mon, need: dict) -> bool:
    """The `lead` condition, on the first in the party: at least this
    level, friendship or sum of effort values, this species or ribbon."""
    have = {"level": mon.level, "friendship": mon.friendship,
            "evs": sum(mon.evs.values())}
    return not mon.egg and all(
        v in mon.ribbons if k == "ribbon" else mon.species_id == v
        if k == "species" else have.get(k, -1) >= int(v)
        for k, v in need.items())


def eval_condition(cond, st, event_key: str = "") -> bool:
    """Evaluate a condition dict against game state. Pure; also used to
    pick the active page of a multi-page event."""
    if not cond:
        return True
    if "flag" in cond:
        return cond["flag"] in st.flags
    if "var" in cond:
        cur = int(st.vars.get(cond["var"], 0))
        return _CMP.get(cond.get("op", "=="), operator.eq)(
            cur, int(cond.get("value", 0)))
    if "self_switch" in cond:
        return f"{event_key}:{cond['self_switch']}" in st.self_switches
    if "item" in cond:
        return st.bag.get(cond["item"], 0) >= int(cond.get("qty", 1))
    if "money" in cond:
        return st.money >= int(cond["money"])
    if "not" in cond:
        return not eval_condition(cond["not"], st, event_key)
    if "all" in cond:
        return all(eval_condition(c, st, event_key) for c in cond["all"])
    if "any" in cond:
        return any(eval_condition(c, st, event_key) for c in cond["any"])
    if "badge" in cond:
        return cond["badge"] in st.badges
    if "badge_count" in cond:
        cur = len(st.badges)
        return _CMP.get(cond.get("op", ">="), operator.ge)(
            cur, int(cond.get("value", 0)))
    if "lead" in cond:
        return bool(st.party) and _lead_is(st.party[0], cond["lead"])
    if "pokerus" in cond:                       # someone has it now
        return any(pokerus.contagious(m) for m in st.party) \
            == bool(cond["pokerus"])
    if "visited" in cond:
        return cond["visited"] in st.visited_maps
    return False


def resolve_script(defn, st, event_key: str = "") -> list:
    """A script definition is either a flat command list or a multi-page
    event {"pages": [{"when": cond, "do": [...]}, ...]}. Returns the command
    list to run: the *last* page whose condition holds (RMXP page priority),
    or [] if none."""
    if isinstance(defn, dict) and "pages" in defn:
        chosen = []
        for page in defn["pages"]:
            if eval_condition(page.get("when"), st, event_key):
                chosen = page.get("do", [])
        return list(chosen)
    return list(defn or [])


# ── condition extraction for the structured commands ─────────────────
def _cond_of(step):
    if "if" in step:
        return step["if"]
    if "if_flag" in step:
        return {"flag": step["if_flag"]}
    if "if_money" in step:
        return {"money": step["if_money"].get("amount", 0)}
    if "if_var" in step:
        v = step["if_var"]
        return {"var": v["var"], "op": v.get("op", "=="),
                "value": v.get("value", 0)}
    if "if_self_switch" in step:
        return {"self_switch": step["if_self_switch"].get("switch", "A")}
    if "while" in step:
        return step["while"]
    return None


_IF_KEYS = ("if", "if_flag", "if_money", "if_var", "if_self_switch")


def _then_else(step):
    """`then`/`else` live in the payload for if_money/if_var/if_self_switch,
    but top-level for `if`/`if_flag` (matching existing content)."""
    for k in ("if_money", "if_var", "if_self_switch"):
        if k in step:
            p = step[k]
            return p.get("then", []), p.get("else", [])
    return step.get("then", []), step.get("else", [])


# ── compiler: nested command list -> flat instruction array ──────────
def compile_program(steps):
    instrs: list = []          # each: [op, ...]
    labels: dict = {}
    gotos: list = []           # (instr_index, label_name)

    def emit(instr):
        instrs.append(instr)
        return len(instrs) - 1

    def comp(seq):
        for step in seq:
            keys = set(step)
            if keys & set(_IF_KEYS):
                cond = _cond_of(step)
                then_body, else_body = _then_else(step)
                jf = emit(["JFALSE", cond, None])
                comp(then_body)
                jend = emit(["JUMP", None])
                instrs[jf][2] = len(instrs)            # -> else
                comp(else_body)
                instrs[jend][1] = len(instrs)          # -> end
            elif "while" in step:
                top = len(instrs)
                jf = emit(["JFALSE", step["while"], None])
                comp(step.get("do", []))
                emit(["JUMP", top])
                instrs[jf][2] = len(instrs)
            elif "label" in step:
                labels[step["label"]] = len(instrs)
            elif "goto" in step:
                gotos.append((emit(["JUMP", None]), step["goto"]))
            elif "choice" in step:
                c = step["choice"]
                opts = c.get("options", [])
                ch = emit(["CHOICE", c.get("prompt", ""),
                           [o.get("label", "?") for o in opts], None])
                entries, ends = [], []
                for o in opts:
                    entries.append(len(instrs))
                    comp(o.get("then", []))
                    ends.append(emit(["JUMP", None]))
                end = len(instrs)
                for e in ends:
                    instrs[e][1] = end
                instrs[ch][3] = entries
            else:
                emit(["OP", step])

    comp(list(steps))
    for idx, name in gotos:                            # back-patch gotos
        instrs[idx][1] = labels.get(name, len(instrs))
    return instrs


def parse_party(spec, data, rng) -> list:
    """Build a battle party. Two forms are accepted:

    * compact string -- 'species:level@held-item|species:level' (trainers,
      legacy content);
    * rich list -- [{"species", "level", "ivs", "evs", "nature", "ability",
      "moves", "item", "gender"}, ...] for full per-mon control (EVs/IVs/
      nature/ability/moveset/held item), the Tier-3 trainer spec.
    """
    if isinstance(spec, str) and spec.lstrip().startswith("["):
        spec = json.loads(spec)          # a rich party written on a map object
    if isinstance(spec, list):
        out = []
        for m in spec:
            mon = PokemonState.generate(
                data, m["species"], int(m.get("level", 5)),
                ivs=m.get("ivs"), evs=m.get("evs"), nature=m.get("nature"),
                ability=m.get("ability"), moves=m.get("moves"),
                gender=m.get("gender"), shiny=m.get("shiny"), rng=rng)
            if m.get("item"):
                mon.held_item = m["item"]
            if m.get("nickname"):
                mon.nickname = m["nickname"]
            out.append(mon)
        return out
    out = []
    for part in str(spec).split("|"):
        species, _, rest = part.strip().partition(":")
        level, _, item = rest.partition("@")
        mon = PokemonState.generate(data, species, int(level or 5), rng=rng)
        if item:
            mon.held_item = item
        out.append(mon)
    return out


def party_entries(spec) -> list[dict]:
    """A party in either form (see parse_party) as a list of dicts."""
    if isinstance(spec, str) and spec.lstrip().startswith("["):
        spec = json.loads(spec)
    if isinstance(spec, list):
        return list(spec)
    out = []
    for part in str(spec).split("|"):
        species, _, rest = part.strip().partition(":")
        level, _, item = rest.partition("@")
        out.append({"species": species, "level": int(level or 5),
                    **({"item": item} if item else {})})
    return out


def trainer_party(b: dict, data) -> list:
    """The team of a `battle` step, the same in every fight. What its party
    leaves out (IVs, nature, ability, gender) is drawn from the trainer's name
    and flag and the Pokemon's place in the team, not from luck, and nothing is
    shiny unless the party says so. Of two trainers fighting together (`ids`,
    `owners`) each has the team they would have alone."""
    ids = b.get("ids") or [trainer_id(b)]
    owners, place, out = b.get("owners") or [], {}, []
    for i, m in enumerate(party_entries(b["party"])):
        own = owners[i] if i < len(owners) else 0
        n = place[own] = place.get(own, -1) + 1
        out += parse_party([{"shiny": False, **m}], data, random.Random(
            f"trainer:{ids[own]}:{n}:{m['species']}"))
    return out


def trainer_id(b: dict) -> str:
    return f"{b.get('trainer') or ''}:{b.get('flag') or ''}"


class ScriptRunner:
    """Compiles a script and runs it. `event_key` identifies the running
    event so self-switches are scoped to it; `parallel` runners never push
    blocking scenes."""

    def __init__(self, game, overworld, steps, event_key: str = "",
                 parallel: bool = False):
        self.game = game
        self.ow = overworld
        self.event_key = event_key
        self.parallel = parallel
        self.instrs = compile_program(steps)
        self.ip = 0
        self.pending_battle: dict | None = None
        self.pending_choice: list | None = None     # entry addresses
        self.wait_frames = 0
        self.last_given = None          # creature the last give_pokemon gave

    # ── conditions ───────────────────────────────────────────────────
    def eval_cond(self, cond) -> bool:
        return eval_condition(cond, self.game.state, self.event_key)

    def _ss(self, sw: str) -> str:
        return f"{self.event_key}:{sw}"

    # ── resume hook: called after a scene pops / walk ends / wait ends ─
    def resume(self) -> str:
        if self.pending_choice is not None:
            entries, self.pending_choice = self.pending_choice, None
            idx = max(0, min(len(entries) - 1,
                             int(getattr(self.game, "last_choice", 0))))
            self.ip = entries[idx]
            return self.advance()
        if self.pending_battle is not None:
            step, self.pending_battle = self.pending_battle, None
            if self.game.last_battle not in ("p1", "caught"):
                return DONE                          # lost/fled: abort
            st = self.game.state
            if step.get("flag"):
                st.flags.add(step["flag"])
            st.money += int(step.get("prize") or 0)
            if step.get("again"):
                self.ow.rematches.won(step["again"])
            if self.game.last_battle == "caught" and step.get("caught_flag"):
                st.flags.add(step["caught_flag"])
        return self.advance()

    # ── the VM ───────────────────────────────────────────────────────
    def advance(self) -> str:
        budget = 100000                              # runaway-loop guard
        while 0 <= self.ip < len(self.instrs):
            budget -= 1
            if budget <= 0:
                return DONE
            instr = self.instrs[self.ip]
            op = instr[0]
            if op == "JUMP":
                self.ip = instr[1]
                continue
            if op == "JFALSE":
                self.ip = self.ip + 1 if self.eval_cond(instr[1]) else instr[2]
                continue
            if op == "CHOICE":
                if self.parallel:                    # no UI in parallel
                    self.ip = (instr[3] or [self.ip + 1])[0]
                    continue
                from .menus import ChoiceScene
                self.pending_choice = instr[3]
                self.game.push(ChoiceScene(
                    self.game, fill_text(self.game, instr[1]),
                    [fill_text(self.game, label) for label in instr[2]]))
                return WAIT
            # op == "OP"
            r = self.exec_op(instr[1])
            if r == DONE:
                return DONE
            self.ip += 1
            if r == WAIT:
                return WAIT
        return DONE

    def _ask_name(self, spec):
        """Open the name-entry screen; the answer is the player's name, a
        party member's nickname, or a stored name ({rival} in text)."""
        st = self.game.state
        who = spec.get("for", "player")
        mon = None
        if who == "pokemon":
            slot = spec.get("slot")
            mon = self.last_given if slot is None else (
                st.party[int(slot)] if 0 <= int(slot) < len(st.party) else None)
            mon = mon or (st.party[-1] if st.party else None)
            if mon is None:
                return None
        default = str(spec.get("default", mon.species.name if mon else
                               st.player_name if who == "player" else
                               st.names.get(who, "")))
        prompt = spec.get("prompt") or (
            f"{mon.species.name}'s nickname?" if mon else
            "Your name?" if who == "player" else f"The {who}'s name?")
        if mon is not None:
            def done(name):
                mon.nickname = name if name != mon.species.name else None
        elif who == "player":
            def done(name):
                st.player_name = name
        else:
            def done(name):
                st.names[who] = name
        if self.parallel:
            return None
        from .menus import NameEntryScene
        self.game.push(NameEntryScene(self.game, prompt, done, default=default,
                                      max_len=int(spec.get("max", 10))))
        return WAIT

    def _trade(self, spec, *, machine: bool):
        """`trade`: swap a party member of the species `want` for `give`.
        `trade_machine`: a party member goes through and comes back. Either
        way it counts as a trade, so it can evolve. The script goes on
        whether or not the player went through with it; `flag` is set if
        they did."""
        from ..core import evolution
        from .evolution import EvolutionScene
        from .menus import PartyScene
        game, st = self.game, self.game.state
        want = spec.get("want")
        if self.parallel or not st.party:
            return None

        def pick(idx):
            mine = st.party[idx]
            if mine.egg:
                return "An EGG can't be traded."
            if want and mine.species_id != want:
                return f"That isn't {st.data.species(want).name}."
            got, target = mine, None
            if machine:
                target = evolution.by_trade(mine)
                if target is None:
                    return f"{mine.name} came back just the same."
            else:
                got = parse_party([{"level": mine.level, **spec["give"]}],
                                  st.data, st.rng)[0]
                got.ot = str(spec.get("ot") or "someone")
                got.met = {"place": game.place_name(), "level": got.level}
                target = evolution.by_trade(got, mine.species_id)
                st.party[idx] = got
                st.register_caught(got.species_id)
            if spec.get("flag"):
                st.flags.add(spec["flag"])
            game.pop_quietly()                      # the party screen
            if target and game.feature("evolution"):
                game.push(EvolutionScene(game, got, target, can_cancel=False))
            if not machine:
                game.audio.play_sfx("confirm")
                game.push(DialogScene(game, [
                    f"{{player}} traded {mine.name} for {got.name}!"]))
            return ""                               # it is closed already

        prompt = (f"Trade away which {st.data.species(want).name}?" if want
                  else "Which POKEMON?")
        game.push(PartyScene(game, purpose="item", prompt=prompt, on_pick=pick))
        return WAIT

    def _battle_weather(self):
        return self.ow.battle_weather() \
            if getattr(self.ow, "map", None) is not None else None

    # ── leaf command execution ───────────────────────────────────────
    def exec_op(self, step):
        st = self.game.state
        key = next(iter(step))
        # --- dialogue / flow-blocking ---
        if key == "say":
            if self.parallel:
                return None
            self.game.push(DialogScene(self.game, step["say"].split("|")))
            return WAIT
        if key == "wait":
            self.wait_frames = max(0, int(step["wait"]))
            return WAIT if self.wait_frames and not self.parallel else None
        if key == "warp":
            w = step["warp"]
            st.facing = w.get("facing", st.facing)
            self.ow.load_map(w["map"], (int(w["x"]), int(w["y"])))
            return DONE                              # load_map drops the script
        if key == "move_npc":
            m = step["move_npc"]
            npc = self.ow.find_npc(m["name"])
            if npc:
                self.ow.start_npc_walk(npc, tuple(m["to"]),
                                       around=bool(m.get("around")))
                return WAIT if npc.path else None    # there already
            return None
        if key == "move_player":
            m = step["move_player"]
            if self.parallel:
                return None
            return WAIT if self.ow.lead_player(
                tuple(m["to"]), m.get("facing") or "") else None
        if key == "camera":                    # {} or null: back to the player
            c = step["camera"] or {}
            frames = max(0, int(c.get("frames", 30)))
            self.ow.look_at(c.get("to"), frames)
            if self.parallel:
                return None
            self.wait_frames = frames
            return WAIT if frames else None
        if key == "move_platform":
            waits = self.ow.fleet.send(step["move_platform"], self)
            return WAIT if waits else None
        if key == "move_route":
            m = step["move_route"]
            npc = self.ow.find_npc(m["name"])
            if npc:
                self.ow.start_npc_route(npc, list(m.get("route", [])))
                return None if self.parallel else WAIT
            return None
        if key == "battle":
            if self.parallel:
                return None
            from .battle_scene import BattleScene
            b = trainer_class.fill(self.game, step["battle"])
            party = trainer_party(b, st.data)
            self.pending_battle = b
            partner = partners.of_step(b, st)
            self.game.push(BattleScene(self.game, party, wild=False,
                                       trainer_name=b.get("trainer"),
                                       weather=self._battle_weather(),
                                       format="double" if partner else
                                       b.get("format", "single"),
                                       partner=partner,
                                       owners=b.get("owners"),
                                       items=b.get("items"),
                                       ai=b.get("ai", ""),
                                       style=b.get("style", ""),
                                       leader=bool(b.get("leader")),
                                       music=b.get("music") or None,
                                       last_music=b.get("last_music") or None,
                                       victory=b.get("victory") or None,
                                       portrait=(b.get("portrait")
                                                 or b.get("sprite") or None)))
            return WAIT
        if key == "wild":                      # one that waits for you
            if self.parallel or not st.first_able():
                return None
            from .battle_scene import BattleScene
            b = step["wild"]
            self.pending_battle = b
            self.game.push(BattleScene(
                self.game, parse_party([b], st.data, st.rng), wild=True,
                weather=self._battle_weather(), music=b.get("music") or None,
                victory=b.get("victory") or None,
                flees=bool(b.get("flees"))))
            return WAIT
        if key == "safari":                    # a visit starts, or (null) ends
            if step["safari"]:
                safari.begin(st, step["safari"])
            else:
                st.safari = {}
            return None
        if key == "partner":                   # joins, or (null) leaves
            st.partner = dict(step["partner"] or {})
            return None
        if key == "poketch":
            if poketch.give(st, step["poketch"]):
                self.game.audio.play_sfx("confirm")
            return None
        if key == "ribbon":
            if ribbons.give(self.game, step["ribbon"]):
                self.game.audio.play_sfx("confirm")
            return None
        if key == "give_seals":
            seals.give(st, step["give_seals"])
            self.game.audio.play_sfx("confirm")
            return None
        if key == "seals":
            if self.parallel:
                return None
            self.game.push(seals.SealScene(self.game))
            return WAIT
        if key == "weather":
            weather.set_by_script(self.ow, step["weather"])
            return None
        if key == "phone":
            p, phone = step["phone"], self.ow.phone
            if p.get("add"):
                phone.add(p["add"])
            if p.get("remove"):
                phone.remove(p["remove"])
            if p.get("call") and not self.parallel:
                phone.ring(p["call"], p.get("say", "..."))
                return WAIT
            return None
        if key == "cutscene":
            if self.parallel:
                return None
            from .cutscene import CutsceneScene
            self.ow.backdrop = None
            self.game.push(CutsceneScene(self.game, step["cutscene"], self.ow))
            return WAIT
        if key == "music":
            m = step["music"]
            name, loop = ((m.get("name"), m.get("loop", True))
                          if isinstance(m, dict) else (m, True))
            if name:
                self.game.audio.play_music(name, loop=loop)
            else:
                self.game.audio.stop_music()
            # a looping song (or silence) becomes the field's track, so it
            # comes back after menus and battles; a one-shot jingle doesn't
            if loop and hasattr(self.ow, "field_music"):
                self.ow.field_music = name or None
            return None
        if key == "shop":
            if self.parallel:
                return None
            from .menus import ShopScene
            sh = step["shop"]
            self.game.push(ShopScene(self.game, sh.get("items", []),
                                     sh.get("prices", {})))
            return WAIT
        if key == "ask_name":
            return self._ask_name(step["ask_name"])
        if key in ("trade", "trade_machine"):
            return self._trade(step[key] if isinstance(step[key], dict) else {},
                               machine=key == "trade_machine")
        if key in ("daycare", "relearn_move", "teach_move", "forget_move"):
            if self.parallel or not (st.party or key == "daycare"):
                return None
            self.game.push(raising.command(self.game, key, step[key]))
            return WAIT
        if key == "pc":
            if self.parallel:
                return None
            from .menus import PCScene
            self.game.push(PCScene(self.game))
            return WAIT
        if key == "town_map":                         # to look at, not to travel
            if self.parallel:
                return None
            from .menus import TownMapScene
            self.game.push(TownMapScene(self.game) if TownMapScene.can_show(self.game)
                           else DialogScene(self.game, ["There is no map of this place."]))
            return WAIT
        # --- non-blocking state mutations ---
        if key == "heal":
            if isinstance(step["heal"], dict) and st.party and not self.parallel:
                show = Healing(self.ow, step["heal"], self)
                if show.possible:                 # the nurse and her machine
                    self.ow.healing = show
                    return WAIT
            st.heal_party()
            self.game.audio.play_sfx("heal")
        elif key == "give_item":
            g = step["give_item"]
            st.bag[g["item"]] = st.bag.get(g["item"], 0) + int(g.get("qty", 1))
        elif key == "give_money":
            st.money += int(step["give_money"])
        elif key == "take_money":
            st.money = max(0, st.money - int(step["take_money"]))
        elif key == "set_flag":
            st.flags.add(step["set_flag"])
        elif key == "clear_flag":
            st.flags.discard(step["clear_flag"])
        elif key == "set_var":
            v = step["set_var"]
            st.vars[v["var"]] = int(v.get("value", 0))
        elif key == "add_var":
            v = step["add_var"]
            st.vars[v["var"]] = int(st.vars.get(v["var"], 0)) + int(v.get("by", 1))
        elif key == "set_self_switch":
            st.self_switches.add(self._ss(step["set_self_switch"]))
        elif key == "clear_self_switch":
            st.self_switches.discard(self._ss(step["clear_self_switch"]))
        elif key == "face_npc":
            f = step["face_npc"]
            npc = self.ow.find_npc(f["name"])
            if npc:
                npc.facing = f["facing"]
        elif key == "hide_npc":
            self.ow.hide_npc(step["hide_npc"])
        elif key == "give_badge":
            st.badges.add(step["give_badge"])
        elif key == "give_pokemon":
            g = step["give_pokemon"]
            mon = PokemonState.generate(
                st.data, g["species"], int(g.get("level", 5)),
                rng=st.rng, moves=g.get("moves"), nature=g.get("nature"),
                ability=g.get("ability"), ivs=g.get("ivs"), evs=g.get("evs"),
                gender=g.get("gender"), shiny=g.get("shiny"))
            if g.get("item"):
                mon.held_item = g["item"]
            if g.get("nickname"):
                mon.nickname = g["nickname"]
            mon.ribbons = list(g.get("ribbons") or [])
            if g.get("egg"):
                breeding.as_egg(mon)
            (st.party if len(st.party) < 6 else st.pc).append(mon)
            self.last_given = mon
            if not mon.egg:
                st.register_caught(mon.species_id)
        elif key == "set_player":
            p = step["set_player"]
            st.player_name = p.get("name", st.player_name)
            st.player_sprite = p.get("sprite", st.player_sprite)
            self.game.assets.use_player(st.player_sprite)
        elif key == "screen":
            return self._screen(step["screen"])
        elif key in _COMMANDS:                        # extension command
            return _COMMANDS[key](self, step[key])
        elif key not in SCRIPT_COMMANDS:
            raise ValueError(f"unknown script command: {key}")
        return None

    def _screen(self, spec):
        """Screen overlay for `frames` frames: kind flash | fade | tint,
        with color [r, g, b] and peak alpha (drawn by the overworld)."""
        if self.parallel:
            return None
        self.ow.screen_fx = dict(spec)
        self.wait_frames = int(spec.get("frames", 12))
        return WAIT if self.wait_frames else None
