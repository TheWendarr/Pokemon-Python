"""The weather on a map: what the `weather` property may say, what each
kind looks like out there and what it is in a battle.

    "rain"                     always
    "rain:30, fog:10, none:60" one of them each day, by weight

A script's `weather` command overrules the property; what it set is kept
in `GameState.weather` ({map id: kind}) until it says "default".
"""
from __future__ import annotations

from .contract import WEATHERS

NONE = "none"
# in battle; the others only for show
BATTLE = {"rain": "rain", "thunderstorm": "rain", "sun": "sun",
          "sandstorm": "sandstorm", "hail": "hail", "blizzard": "hail",
          "fog": "fog"}
TINT = {"rain": (40, 70, 130, 60), "thunderstorm": (24, 32, 72, 104),
        "sandstorm": (180, 150, 70, 60), "hail": (200, 220, 240, 55),
        "blizzard": (206, 222, 240, 90), "sun": (255, 220, 120, 35),
        "cloudy": (56, 66, 92, 52), "ash": (92, 84, 84, 56)}
FADE = 45                       # frames for one weather to give way


def parse(text) -> list[tuple[str, float]]:
    """[(kind, weight)] of a `weather` property. Raises ValueError."""
    out = []
    for part in str(text or "").split(","):
        kind, _, share = part.strip().partition(":")
        kind = kind.strip()
        if not kind:
            continue
        if kind != NONE and kind not in WEATHERS:
            raise ValueError(f"unknown weather {kind!r}")
        try:
            weight = float(share) if share.strip() else 1.0
        except ValueError:
            weight = -1.0
        if weight < 0:
            raise ValueError(f"bad weight for {kind!r}: {share.strip()!r}")
        out.append((kind, weight))
    if len(out) > 1 and not sum(w for _, w in out):
        raise ValueError("no weather has any weight")
    return out


def on_map(ow, tm) -> str | None:
    """The weather on map `tm` now, before Defog."""
    kind = ow.game.state.weather.get(tm.id)
    if kind is None:
        options = parse(tm.props.get("weather"))
        if not options:
            return None
        kind = options[0][0]
        if len(options) > 1:
            kind = ow.wild._daily(f"weather:{tm.id}").choices(
                [k for k, _ in options], [w for _, w in options])[0]
    return None if kind == NONE else kind


def set_by_script(ow, spec) -> None:
    """The `weather` command: a kind, or {"kind", "map"}."""
    spec = spec if isinstance(spec, dict) else {"kind": spec}
    where = spec.get("map") or ow.map.id
    kind = spec.get("kind") or NONE
    if kind == "default":
        ow.game.state.weather.pop(where, None)
    else:
        ow.game.state.weather[where] = kind


class Sky:
    """What the overworld shows: one weather at a time, fading over to
    the next as the player walks from map to map."""

    def __init__(self, size):
        self.size = size
        self.fx = None                 # weather_fx.Weather
        self.kind: str | None = None
        self.level = 0.0               # 0 gone .. 1 in full
        self.at_once = True            # just arrived through a door

    def update(self, want: str | None) -> None:
        step = 1.0 if self.at_once else 1 / FADE
        if self.kind != want:
            self.level = 0.0 if self.at_once or self.kind is None \
                else max(0.0, self.level - step)
            if self.level == 0.0:
                self.kind, self.fx = want, None
                if want in _drawn():
                    from .weather_fx import Weather
                    self.fx = Weather(want, self.size, density=0.6)
        if self.kind is not None and self.kind == want:
            self.level = min(1.0, self.level + step)
        self.at_once = False
        if self.fx is not None:
            self.fx.level = self.level
            self.fx.update()

    def draw(self, surf) -> None:
        import pygame
        r, g, b, a = TINT.get(self.kind, (0, 0, 0, 0))
        if a * self.level >= 1:
            overlay = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
            overlay.fill((r, g, b, int(a * self.level)))
            surf.blit(overlay, (0, 0))
        if self.fx is not None:
            self.fx.draw(surf)


def _drawn():
    from .weather_fx import KINDS
    return KINDS
