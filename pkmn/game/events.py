"""Python authoring API for the event runtime (Phase 8).

Write events in Python instead of raw JSON. An ``Event`` is a fluent
builder whose ``.build()`` returns the command list the runtime executes,
and the condition helpers build the condition dicts used by ``if_`` /
``while_`` and multi-page events. This is the pure-Python authoring path:
a whole region's logic can be written without touching scripts.json.

    from pkmn.game.events import Event, var, flag, self_switch

    # a "give the starter once" NPC, in Python
    oak = (Event()
        .if_(~self_switch("A"),
             Event()
               .say("Take this POKEMON!")
               .give_pokemon("charmander", level=5)
               .set_self_switch("A"),
             Event().say("How is it doing?"))
        .build())

    # a variable-driven gym puzzle
    gym = (Event()
        .while_(var("switches") < 3,
                Event().say("Step on a switch.").add_var("switches", 1))
        .set_flag("gym_solved")
        .build())

Multi-page events use ``pages``:

    from pkmn.game.events import Event, page, self_switch
    rival = [page(~self_switch("A"), Event().say("Let's battle!")...),
             page(self_switch("A"), Event().say("Good luck!"))]
    # -> {"pages": rival}  (or use Event.pages([...]))
"""
from __future__ import annotations


# ── conditions ───────────────────────────────────────────────────────
class Cond:
    """A condition expression. Combine with & (all), | (any), ~ (not)."""
    def __init__(self, d: dict):
        self.d = d

    def __and__(self, other: "Cond") -> "Cond":
        return Cond({"all": [self.d, _cd(other)]})

    def __or__(self, other: "Cond") -> "Cond":
        return Cond({"any": [self.d, _cd(other)]})

    def __invert__(self) -> "Cond":
        return Cond({"not": self.d})


def _cd(c):
    return c.d if isinstance(c, Cond) else (c or {})


class _Var:
    def __init__(self, name: str):
        self.name = name

    def _c(self, op: str, v) -> Cond:
        return Cond({"var": self.name, "op": op, "value": int(v)})

    def __eq__(self, v): return self._c("==", v)
    def __ne__(self, v): return self._c("!=", v)
    def __lt__(self, v): return self._c("<", v)
    def __le__(self, v): return self._c("<=", v)
    def __gt__(self, v): return self._c(">", v)
    def __ge__(self, v): return self._c(">=", v)
    __hash__ = None


def var(name: str) -> _Var:
    return _Var(name)


def flag(name: str) -> Cond:
    return Cond({"flag": name})


def self_switch(sw: str = "A") -> Cond:
    return Cond({"self_switch": sw})


def item(item_id: str, qty: int = 1) -> Cond:
    return Cond({"item": item_id, "qty": qty})


def lead(**need) -> Cond:
    """The first in the party: level, friendship, evs (at least), species
    or ribbon."""
    return Cond({"lead": need})


def money(amount: int) -> Cond:
    return Cond({"money": amount})


def page(when, do: "Event"):
    """One page of a multi-page event: active when `when` holds."""
    return {"when": _cd(when), "do": do.build() if isinstance(do, Event) else list(do)}


# ── the event builder ────────────────────────────────────────────────
class Event:
    def __init__(self):
        self.steps: list = []

    def build(self) -> list:
        return list(self.steps)

    def _add(self, step):
        self.steps.append(step)
        return self

    # dialogue / flow
    def say(self, text): return self._add({"say": text})
    def wait(self, frames): return self._add({"wait": int(frames)})
    def pc(self): return self._add({"pc": True})
    def town_map(self): return self._add({"town_map": True})
    def trade(self, want, give, **kw):
        return self._add({"trade": {"want": want, "give": give, **kw}})
    def trade_machine(self, **kw): return self._add({"trade_machine": kw})
    def safari(self, balls=30, steps=500):
        return self._add({"safari": {"balls": balls, "steps": steps}})
    def end_safari(self): return self._add({"safari": None})
    def poketch(self, *apps): return self._add({"poketch": list(apps)})
    def ribbon(self, rid, who="lead"):
        return self._add({"ribbon": {"id": rid, "who": who}})
    def give_seals(self, **counts):
        """star_yellow=3 gives three `star-yellow`."""
        return self._add({"give_seals": {k.replace("_", "-"): n
                                         for k, n in counts.items()}})
    def seals(self): return self._add({"seals": True})
    def weather(self, kind, map=None):
        return self._add({"weather": {"kind": kind, "map": map} if map
                          else kind})
    def daycare(self): return self._add({"daycare": True})
    def relearn_move(self, **fee):
        return self._add({"relearn_move": fee or True})
    def teach_move(self, *moves, **kw):
        return self._add({"teach_move": {"moves": list(moves), **kw}})
    def forget_move(self): return self._add({"forget_move": True})
    def ask_name(self, who="player", **kw):
        return self._add({"ask_name": {"for": who, **kw}})
    def shop(self, items, prices=None):
        return self._add({"shop": {"items": list(items), "prices": prices or {}}})

    def choice(self, prompt, options):
        """options: list of (label, Event) pairs."""
        return self._add({"choice": {"prompt": prompt, "options": [
            {"label": lbl, "then": ev.build() if isinstance(ev, Event) else list(ev)}
            for lbl, ev in options]}})

    # flags / money / items
    def heal(self, by="", machine=(), **more):
        """At once, or `by` someone who walks to their `machine` with the
        party (x, y, width and height in tiles; see healing.py)."""
        return self._add({"heal": {"by": by, "machine": list(machine), **more}
                          if by else True})
    def set_flag(self, n): return self._add({"set_flag": n})
    def clear_flag(self, n): return self._add({"clear_flag": n})
    def give_item(self, item_id, qty=1):
        return self._add({"give_item": {"item": item_id, "qty": qty}})
    def give_money(self, n): return self._add({"give_money": int(n)})
    def take_money(self, n): return self._add({"take_money": int(n)})
    def give_pokemon(self, species, level=5, moves=None, held=None):
        g = {"species": species, "level": level}
        if moves: g["moves"] = moves
        if held: g["item"] = held
        return self._add({"give_pokemon": g})

    # variables / self-switches
    def set_var(self, name, value): return self._add({"set_var": {"var": name, "value": int(value)}})
    def add_var(self, name, by=1): return self._add({"add_var": {"var": name, "by": int(by)}})
    def set_self_switch(self, sw="A"): return self._add({"set_self_switch": sw})
    def clear_self_switch(self, sw="A"): return self._add({"clear_self_switch": sw})

    # world / npcs
    def warp(self, map_id, x, y, facing="down"):
        return self._add({"warp": {"map": map_id, "x": x, "y": y, "facing": facing}})
    def move_npc(self, name, to, around=False):
        spec = {"name": name, "to": list(to)}
        return self._add({"move_npc": {**spec, "around": True} if around else spec})
    def move_player(self, to, facing=None):
        spec = {"to": list(to)}
        return self._add({"move_player": {**spec, "facing": facing} if facing else spec})
    def camera(self, to=None, frames=30):
        return self._add({"camera": {"frames": frames} if to is None
                          else {"to": list(to), "frames": frames}})
    def move_route(self, name, route):
        return self._add({"move_route": {"name": name, "route": list(route)}})
    def face_npc(self, name, facing): return self._add({"face_npc": {"name": name, "facing": facing}})
    def hide_npc(self, name): return self._add({"hide_npc": name})
    def move_platform(self, name, to=None, wait=True):
        spec = {"name": name, "wait": wait}
        return self._add({"move_platform": spec if to is None
                          else {**spec, "to": to}})
    def battle(self, party, trainer=None, prize=None, flag=None, **more):
        b = {"party": party, **more}
        if prize is not None or "trainer_class" not in more:
            b["prize"] = prize or 0
        if trainer: b["trainer"] = trainer
        if flag: b["flag"] = flag
        return self._add({"battle": b})
    def screen(self, **spec): return self._add({"screen": spec})

    # control flow
    def if_(self, cond, then: "Event", else_: "Event | None" = None):
        step = {"if": _cd(cond),
                "then": then.build() if isinstance(then, Event) else list(then)}
        if else_ is not None:
            step["else"] = else_.build() if isinstance(else_, Event) else list(else_)
        return self._add(step)

    def while_(self, cond, body: "Event"):
        return self._add({"while": _cd(cond),
                          "do": body.build() if isinstance(body, Event) else list(body)})

    def label(self, name): return self._add({"label": name})
    def goto(self, name): return self._add({"goto": name})

    # multi-page wrapper
    @staticmethod
    def pages(pages: list) -> dict:
        return {"pages": list(pages)}
