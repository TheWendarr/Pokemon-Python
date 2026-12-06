"""Helpers shared by the menu scenes."""
from __future__ import annotations

from ..config import DOWN, UP


def nav_list(scene, inp, n) -> None:
    before = scene.cursor
    if DOWN in inp.pressed:
        scene.cursor = min(max(0, n - 1), scene.cursor + 1)
    if UP in inp.pressed:
        scene.cursor = max(0, scene.cursor - 1)
    if scene.cursor != before:
        scene.game.audio.play_sfx("menu_move")
