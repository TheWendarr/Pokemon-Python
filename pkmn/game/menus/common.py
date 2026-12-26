"""Helpers shared by the menu scenes."""
from __future__ import annotations

from ..config import DOWN, UP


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
