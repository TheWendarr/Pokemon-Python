"""The Safari Zone: a paid visit with its own balls, a step limit and
battles without your own Pokemon.

The script command `safari {balls, steps}` starts a visit where the player
stands and `safari: null` ends it. While it lasts, wild Pokemon on maps with
the property `safari` are met in a `SafariBattle`. It ends at once on
stepping onto a map without the property, and with an announcement and a
walk back to the entrance when the steps or the balls run out.

`GameState.safari` is {} or {"balls", "steps" (-1: no limit), "map",
"tile", "facing"}; the last three are the way back.
"""
from __future__ import annotations

import pygame

from ..battle.events import E, Event
from ..battle.state import CatchAction, P1, P2
from .battle_scene import BattleScene
from .config import SCALE as S
from .dialog import BOX_BORDER, PANEL_DARK, draw_panel

BALL = "safari-ball"
BALLS, STEPS = 30, 500
KEYS = {"balls", "steps"}
FLEE = 90                       # of 255: chance to flee each turn, by default
SIDE_EFFECT = 0.9               # how often bait and mud do harm as well


def stage(n: int) -> float:
    """What a stage from -6 to 6 multiplies a rate by: 1/4 to 4."""
    return (2 + n) / 2 if n >= 0 else 2 / (2 - n)


# ── the visit ────────────────────────────────────────────────────────
def begin(st, spec) -> None:
    spec = spec if isinstance(spec, dict) else {}
    st.safari = {"balls": int(spec.get("balls", BALLS)),
                 "steps": int(spec.get("steps", STEPS)) or -1,
                 "map": st.map_id, "tile": list(st.tile), "facing": st.facing}


def on_visit(st, tm) -> bool:
    return bool(st.safari) and bool(tm.props.get("safari"))


def left(st, old, new) -> None:
    """The player went from one map to another: out of the zone?"""
    if st.safari and old is not None and old.props.get("safari") \
            and not new.props.get("safari"):
        st.safari = {}


def goodbye(st, why: str) -> list:
    """The script that ends a visit and brings the player to the entrance."""
    s = st.safari
    x, y = s["tile"]
    return [*([{"say": why}] if why else []), {"safari": None},
            {"warp": {"map": s["map"], "x": x, "y": y,
                      "facing": s["facing"]}}]


def stepped(ow) -> bool:
    """One step of the visit. True: it was the last."""
    st = ow.game.state
    if not on_visit(st, ow.map) or st.safari["steps"] < 0:
        return False
    st.safari["steps"] -= 1
    if st.safari["steps"] > 0:
        return False
    ow.start_script(goodbye(st, "Ding-dong! Time's up!|Your Safari Game "
                                "is over."))
    return True


def after_battle(ow) -> None:
    st = ow.game.state
    if on_visit(st, ow.map) and st.safari["balls"] <= 0 and ow.script is None:
        ow.start_script(goodbye(st, "Ding-dong! You're out of Safari Balls!|"
                                    "Your Safari Game is over."))


def status(st) -> list[str]:
    s = st.safari
    return [f"Balls {s['balls']}"] + (
        [f"Steps {s['steps']}"] if s["steps"] >= 0 else [])


# ── battles ──────────────────────────────────────────────────────────
class SafariBattle(BattleScene):
    """You against a wild Pokemon with balls, bait and mud. The engine
    only holds the creature and does the catching: no turns are fought."""

    def __init__(self, game, foe, *, flee: int = FLEE, **kw):
        self.flee_rate = flee
        self.catch_stage = self.flee_stage = 0
        super().__init__(game, [foe], wild=True, **kw)

    def _enqueue_intro(self, trainer_name=None) -> None:
        self._enqueue([e for e in self.eng._start_events
                       if e.type == E.SEND_IN and e.side == P2])

    def _menu_items(self) -> list:
        return ["BALL", "BAIT", "MUD", "RUN"]

    def _pick_menu(self, item: str) -> None:
        foe, visit = self.eng.active(P2), self.game.state.safari
        events: list = []
        if item == "BALL":
            visit["balls"] -= 1
            self.ball_used = BALL
            self.eng.catch_mult = stage(self.catch_stage)
            self.eng._do_catch(P1, CatchAction(BALL), events)
            self._enqueue(events)
            if not self.eng.over and visit["balls"] <= 0:
                self._say_page(["You're out of Safari Balls!"])
                self.eng._end_battle("escaped", [])
        elif item == "RUN":
            events.append(Event(E.RUN_SUCCESS, P1, {}))
            self.eng._end_battle("escaped", events)
            self._enqueue(events)
        elif item == "BAIT":
            self._say_page([f"You threw some bait at {foe.name}!"])
            self._shift("flee_stage", -1)
            if self.eng.rng.random() < SIDE_EFFECT:
                self._shift("catch_stage", -1)
        else:
            self._say_page([f"You threw some mud at {foe.name}!"])
            self._shift("catch_stage", 1)
            if self.eng.rng.random() < SIDE_EFFECT:
                self._shift("flee_stage", 1)
        if not self.eng.over:
            self._foe_turn(foe, item)
        self.mode, self.cur = "anim", None

    def _shift(self, name: str, by: int) -> None:
        setattr(self, name, max(-6, min(6, getattr(self, name) + by)))

    def _foe_turn(self, foe, item: str) -> None:
        if self.eng.rng.randrange(255) < self.flee_rate * stage(self.flee_stage):
            events = [self.eng.event(E.RUN_SUCCESS, foe,
                                     {"pokemon": foe.name}, side=P2)]
            self.eng._end_battle("escaped", events)
            self._enqueue(events)
        else:
            self._say_page([f"{foe.name} is " + {
                "BAIT": "eating!", "MUD": "angry!"}.get(
                    item, "watching carefully!")])

    def _draw_battle(self, surf) -> None:
        super()._draw_battle(surf)
        font = self.game.assets.font
        text = f"SAFARI BALLS  {self.game.state.safari.get('balls', 0)}"
        box = pygame.Rect(0, 0, font.size(text)[0] + 14 * S, 20 * S)
        box.bottomright = self._info_rect(P1).bottomright
        draw_panel(surf, box, PANEL_DARK, BOX_BORDER, radius=4 * S)
        surf.blit(font.render(text, True, (245, 248, 255)),
                  (box.x + 7 * S, box.centery - font.get_height() // 2))
