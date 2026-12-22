"""Ribbons: keepsakes a Pokemon wears for good. Scripts give them with
the `ribbon` command; the summary shows them on a page of their own.

A game adds its own, or changes these, under "ribbons" in game.json:
{"ribbons": {"harbor": {"name": "Harbor Ribbon", "text": "...",
"color": "#4080c0"}}}.
"""
from __future__ import annotations

import pygame

from .config import SCALE as S

KEYS = {"name", "text", "color"}


def _r(name: str, text: str, color: tuple) -> dict:
    return {"name": f"{name} Ribbon", "text": text, "color": color}


GOLD, PLAIN = (240, 200, 72), (200, 88, 88)
RIBBONS: dict[str, dict] = {
    "champion": _r("Champion", "Beat the Champion and entered the Hall of "
                               "Fame.", GOLD),
    "effort": _r("Effort", "Trained as hard as it possibly could.",
                 (104, 168, 232)),
    "footprint": _r("Footprint", "Its trainer's closest friend.",
                    (232, 136, 176)),
    "legend": _r("Legend", "Won a battle that will be told for ages.",
                 (168, 120, 224)),
    "record": _r("Record", "Set a record nobody expected.", (96, 184, 168)),
    "gorgeous": _r("Gorgeous", "An extraordinarily gorgeous ribbon.",
                   (232, 160, 80)),
    "royal": _r("Royal", "An incredibly regal ribbon.", (88, 104, 208)),
    "gorgeous-royal": _r("Gorgeous Royal", "Gorgeous and regal at once.",
                         (208, 96, 208)),
    **{day: _r(day.title(), text, color) for day, text, color in (
        ("alert", "Recalls a lively start to the week.", (232, 96, 80)),
        ("shock", "Recalls something surprising.", (240, 200, 72)),
        ("downcast", "Recalls a gloomy day.", (104, 144, 216)),
        ("careless", "Recalls a careless mistake.", (112, 192, 112)),
        ("relax", "Recalls a refreshing rest.", (136, 208, 216)),
        ("snooze", "Recalls a long, deep sleep.", (152, 136, 208)),
        ("smile", "Recalls a day of smiles.", (240, 152, 176)))},
    **{f"{kind}-{rank}": _r(f"{kind.title()} {rank.title()}",
                            f"Won the {rank} rank {kind} contest.", color)
       for kind, color in (("cool", (224, 80, 72)), ("beauty", (80, 128, 224)),
                           ("cute", (240, 136, 184)), ("smart", (88, 176, 96)),
                           ("tough", (216, 176, 64)))
       for rank in ("normal", "great", "ultra", "master")},
}


def known(manifest: dict | None) -> dict[str, dict]:
    """Every ribbon of a game: the ones above and its own."""
    out = dict(RIBBONS)
    for rid, spec in ((manifest or {}).get("ribbons") or {}).items():
        out[rid] = {"name": rid.replace("-", " ").title() + " Ribbon",
                    "text": "", "color": PLAIN, **out.get(rid, {}), **spec}
    return out


def give(game, spec) -> list:
    """The `ribbon` command: an id, or {"id", "who": "lead" (default) or
    "party"}. Returns who got one it didn't have."""
    spec = spec if isinstance(spec, dict) else {"id": spec}
    party = [m for m in game.state.party if not m.egg]
    out = [m for m in (party if spec.get("who") == "party" else party[:1])
           if spec["id"] not in m.ribbons]
    for m in out:
        m.ribbons.append(spec["id"])
    return out


def draw(surf, cx: int, cy: int, color) -> None:
    """A rosette with two tails, about 14 pixels high."""
    c = pygame.Color(color)
    dark = c.lerp((0, 0, 0), 0.35)
    for side in (-1, 1):
        pygame.draw.polygon(surf, dark, [
            (cx, cy), (cx + side * 5 * S, cy + 9 * S),
            (cx + side * 2 * S, cy + 7 * S), (cx, cy + 9 * S)])
    pygame.draw.circle(surf, dark, (cx, cy), 6 * S)
    pygame.draw.circle(surf, c, (cx, cy), 5 * S)
    pygame.draw.circle(surf, c.lerp((255, 255, 255), 0.6), (cx, cy), 2 * S)
