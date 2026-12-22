"""Trainers who fight again: the Vs. Seeker, and those who ask by phone.

A trainer object with `rematch` can be fought more than once. It lists the
parties they bring, one after the other, each perhaps waiting for a flag:

    "krabby:20|krabby:21; badge_5? kingler:34; badge_8? kingler:52"

They bring the next one each time they lose, as far as the flags allow, and
then stay with the last. `"same"` is the party they started with.

What the save remembers is in `GameState.rematch`: `won` (rematches won, by
trainer flag), `ready` (flags of those who want to battle again) and
`seeker` (the step count when the Vs. Seeker was last used).
"""
from __future__ import annotations

import json

from .config import LOGICAL_H, LOGICAL_W, TILE
from .people import Trainer

SEEKER_STEPS = 100              # to recharge
SEEKER_CHANCE = 0.5             # that a beaten trainer in view responds


def tiers(spec) -> list[tuple]:
    """[(flag or "", party)] of a `rematch` property."""
    if not spec:
        return []
    if isinstance(spec, str):
        spec = json.loads(spec) if spec.lstrip().startswith("[") \
            else [t for t in spec.split(";") if t.strip()]
    out = []
    for t in spec:
        flag = ""
        if isinstance(t, str):
            t = t.strip()
            if "?" in t:
                flag, _, t = (p.strip() for p in t.partition("?"))
        out.append((flag, t))
    return out


class Rematches:
    def __init__(self, ow):
        self.ow = ow
        self.game = ow.game

    @property
    def st(self):
        return self.game.state

    @property
    def ready(self) -> list:
        return self.st.rematch.setdefault("ready", [])

    # ── who fights ───────────────────────────────────────────────────
    def open(self, trainer) -> bool:
        """Does this trainer want to battle (still, or again)?"""
        return trainer.flag not in self.st.flags or trainer.flag in self.ready

    def party(self, trainer):
        """What they bring this time."""
        if trainer.flag not in self.st.flags:
            return trainer.party
        now = self._open_tiers(trainer.rematch)
        if not now:
            return trainer.party
        won = self.st.rematch.get("won", {}).get(trainer.flag, 0)
        party = now[min(won, len(now) - 1)]
        return trainer.party if party == "same" else party

    def _open_tiers(self, spec) -> list:
        """The parties up to the first one whose flag isn't set."""
        out = []
        for flag, party in tiers(spec):
            if flag and flag not in self.st.flags:
                break
            out.append(party)
        return out

    def can_ask(self, trainer) -> bool:
        """Beaten, with a rematch to offer. Works on a map's spawn too."""
        return trainer.flag in self.st.flags \
            and bool(self._open_tiers(trainer.rematch))

    def ask(self, flag: str) -> None:
        if flag not in self.ready:
            self.ready.append(flag)

    def won(self, flags) -> None:
        """These trainers were beaten in a rematch."""
        for flag in flags:
            if flag in self.ready:
                self.ready.remove(flag)
            won = self.st.rematch.setdefault("won", {})
            won[flag] = won.get(flag, 0) + 1

    # ── the Vs. Seeker ───────────────────────────────────────────────
    def in_view(self) -> list:
        cx, cy = self.ow._camera()
        return [n for n, x, y in self.ow._people_in_view(cx, cy)
                if isinstance(n, Trainer)
                and cx - TILE < x < cx + LOGICAL_W
                and cy - TILE < y < cy + LOGICAL_H]

    def seek(self) -> str:
        """The Vs. Seeker was used. Returns a note if nobody responds."""
        st = self.st
        left = SEEKER_STEPS - (st.steps
                               - st.rematch.get("seeker", -SEEKER_STEPS))
        if left > 0:
            return f"The battery is flat. It needs {left} more steps."
        near = [n for n in self.in_view() if n.flag not in self.ready
                and self.can_ask(n)]
        if not near:
            return "There is nobody around to battle again."
        st.rematch["seeker"] = st.steps
        keen = [n for n in near if st.rng.random() < SEEKER_CHANCE]
        if not keen:
            return "Nobody feels like another battle yet."
        for n in keen:
            self.ask(n.flag)
        self.game.audio.play_sfx("alert")
        return ""
