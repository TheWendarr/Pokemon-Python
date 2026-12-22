"""Per-side field state: entry hazards and screens. Weather lives on
the engine itself (it's whole-field)."""
from __future__ import annotations

from dataclasses import dataclass, field

WEATHERS = ("rain", "sun", "sandstorm", "hail", "fog")


@dataclass
class SideState:
    spikes: int = 0            # 0-3 layers
    toxic_spikes: int = 0      # 0-2 layers
    stealth_rock: bool = False
    reflect: int = 0           # turns remaining
    light_screen: int = 0
    safeguard: int = 0
    mist: int = 0
    lucky_chant: int = 0
    tailwind: int = 0
    healing_wish: bool = False
    lunar_dance: bool = False
    wish_turns: int = 0
    wish_hp: int = 0
    rainbow: int = 0           # what two pledges leave behind (Gen 5)
    sea_of_fire: int = 0
    swamp: int = 0
    future: dict = field(default_factory=dict)  # slot -> (turns, user, move)
    fell_turn: int = -9        # when one of them last fainted (Retaliate)
    echo: int = 0              # Echoed Voice: turns in a row
    echo_turn: int = -9
    # this turn only
    follow: object = None      # the battler that draws the attacks
    wide_guard: bool = False
    quick_guard: bool = False
    pledge: str = ""           # one that waits for the partner's

    def new_turn(self) -> None:
        self.follow, self.pledge = None, ""
        self.wide_guard = self.quick_guard = False

    def clear_hazards(self) -> list[str]:
        cleared = []
        if self.spikes:
            cleared.append("spikes")
        if self.toxic_spikes:
            cleared.append("toxic-spikes")
        if self.stealth_rock:
            cleared.append("stealth-rock")
        self.spikes = self.toxic_spikes = 0
        self.stealth_rock = False
        return cleared
