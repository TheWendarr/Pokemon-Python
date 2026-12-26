"""Text boxes the player can choose from, in OPTIONS on the pause menu.

game.json lists them; a new game starts with the first:

    "text_boxes": [
      {"id": "wood", "name": "Old wood",
       "colors": {"box": [244, 234, 208], "box_text": [64, 48, 44]}},
      {"id": "plain", "name": "Plain"}
    ]

`colors` are theme colour tokens (theme.py) laid over the game's own
theme. The window art is `ui/boxes/<id>/box.png` and `panel.png` (9-slice,
see ui.py); without them the box has the game's usual frames. The choice
is part of the save: `state.options["text_box"]`.

This module does not import pygame, so the linter can use `validate`.
"""
from __future__ import annotations

import re

from . import theme

KEYS = {"id", "name", "colors"}
_ID = re.compile(r"[a-z0-9_-]+")


def listed(manifest) -> list[dict]:
    """The game's text boxes, in menu order (those with a usable id)."""
    given = manifest.get("text_boxes")
    return [b for b in given if isinstance(b, dict)
            and _ID.fullmatch(str(b.get("id") or ""))] \
        if isinstance(given, list) else []


def name(box: dict) -> str:
    return str(box.get("name") or box["id"].replace("-", " ").capitalize())


def chosen(game) -> dict | None:
    """The save's text box, else the game's first; None without a list."""
    boxes = listed(game.manifest)
    pick = game.state.options.get("text_box")
    return next((b for b in boxes if b["id"] == pick),
                boxes[0] if boxes else None)


def install(game) -> None:
    """Draw every window with the save's text box from now on."""
    from . import ui
    box = chosen(game)
    ui.set_skin(ui.Skin(game.game_dir, box["id"] if box else ""))
    theme.apply(themed(game.manifest, box))


def choose(game, step: int) -> None:
    """Move `step` places along the list, round the end."""
    boxes = listed(game.manifest)
    if boxes:
        i = (boxes.index(chosen(game)) + step) % len(boxes)
        game.state.options["text_box"] = boxes[i]["id"]
        install(game)


def themed(manifest, box: dict | None):
    """The game's theme with the box's colours laid over it."""
    own = manifest.get("theme")
    colors = (box or {}).get("colors")
    if not isinstance(colors, dict):
        return own
    own = own if isinstance(own, dict) else {}
    base = own.get("colors") if isinstance(own.get("colors"), dict) else {}
    return {**own, "colors": {**base, **colors}}


def validate(manifest) -> list[str]:
    """Problems with the list, as messages (empty when fine)."""
    given = manifest.get("text_boxes")
    if given is None:
        return []
    if not isinstance(given, list):
        return ["text_boxes must be a list"]
    out, seen = [], set()
    for i, b in enumerate(given):
        at = f"text_boxes[{i}]"
        if not isinstance(b, dict) or set(b) - KEYS:
            out.append(f"{at} takes {', '.join(sorted(KEYS))}")
            continue
        bid = b.get("id")
        if not isinstance(bid, str) or not _ID.fullmatch(bid):
            out.append(f"{at} needs an id of lowercase letters, digits, "
                       "'-' and '_'")
        elif bid in seen:
            out.append(f"{at}: id {bid!r} is used twice")
        seen.add(str(bid))
        out += [f"{at}: {msg}" for msg in
                theme.validate({"colors": b.get("colors", {})})]
    return out
