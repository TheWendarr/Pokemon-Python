"""Helpers shared by the menu scenes."""
from __future__ import annotations

import pygame

from ..config import DOWN, UP, SCALE as S


def dex_place(game, sid) -> tuple:
    """Where `sid` comes in the Pokedex, and the number it goes by there.
    That is its National number or, with the feature `regional_numbers`, its
    place in the region's `dex`; one from outside the region comes after the
    rest and has no number."""
    national = getattr(game.data.species(sid), "dex", 0) or 0
    if not game.feature("regional_numbers", False):
        return (0, national), f"#{national:03d}"
    roster = game.state.regiondex
    if sid in roster:
        no = roster.index(sid) + 1
        return (0, no), f"#{no:03d}"
    return (1, national), "#---"


def nav_list(scene, inp, n) -> None:
    before = scene.cursor
    if DOWN in inp.pressed:
        scene.cursor = min(max(0, n - 1), scene.cursor + 1)
    if UP in inp.pressed:
        scene.cursor = max(0, scene.cursor - 1)
    if scene.cursor != before:
        scene.game.audio.play_sfx("menu_move")


def scroll(top: int, cursor: int, shown: int, n: int) -> int:
    """The first row to show of a list of `n` with room for `shown`: `top`,
    moved no further than it takes to bring the cursor into view."""
    if cursor < top:
        top = cursor
    elif cursor >= top + shown:
        top = cursor - shown + 1
    return max(0, min(top, n - shown))


def draw_more(surf, rect, color, above: bool, below: bool) -> None:
    """Arrows at the right edge of a list's box where it goes on."""
    cx = rect.right - 9 * S
    for there, y, way in ((above, rect.y + 6 * S, -1),
                          (below, rect.bottom - 6 * S, 1)):
        if there:
            pygame.draw.polygon(surf, color, [(cx - 3 * S, y), (cx + 3 * S, y),
                                              (cx, y + 3 * S * way)])
