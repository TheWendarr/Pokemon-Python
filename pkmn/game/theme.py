"""Theme tokens: the optional `theme` block of game.json.

    "theme": {
      "colors": {"panel": [24,28,44], "panel_text": [196,202,216], ...},
      "frame":  {"corner_step": 2, "bevel": true},
      "timing": {"fade_frames": 18, "text_speed": "mid", "cursor_nudge": true}
    }

Every token stands for one or more module constants (`dialog.PANEL_DARK`,
`battle_timing.GREEN`, ...); today's values are the defaults. The UI
modules import those constants by name, so `apply` rebinds the name in
every loaded `pkmn.game` module that holds it. Drawing code reads the
names at call time and picks the theme up without knowing about it.
`apply` restores the defaults first, so loading a second game (or a game
without a theme) starts clean.

This module does not import pygame, so the linter can use `TOKENS`,
`validate` and `contrast` too.
"""
from __future__ import annotations

import sys

# token -> (constant names, default). A colour token rebinds each name.
COLORS: dict[str, tuple[tuple[str, ...], tuple]] = {
    "panel":      (("PANEL_DARK",), (22, 27, 40)),     # dark menus, battle boxes
    "panel_mid":  (("PANEL_MID",), (34, 42, 60)),      # lighter panel rows
    "panel_sel":  (("PANEL_SEL",), (48, 70, 110)),     # selected row
    "panel_text": (("GRID_TEXT",), (196, 202, 216)),   # text on the dark panel
    "box":        (("BOX_BG",), (248, 248, 240)),      # light text box
    "box_border": (("BOX_BORDER",), (60, 70, 90)),     # its outline
    "box_text":   (("TEXT",), (40, 44, 52)),           # text in the light box
    "accent":     (("ACCENT",), (255, 255, 255)),      # the ▶ cursor
    "hp_high":    (("GREEN",), (88, 200, 96)),
    "hp_mid":     (("YELLOW",), (232, 200, 64)),
    "hp_low":     (("RED",), (216, 72, 64)),
}
FRAME: dict[str, tuple[tuple[str, ...], object]] = {
    "corner_step": (("CORNER_STEP",), 2),   # 0 square, 1 or 2 stepped corners
    "bevel":       (("BEVEL",), True),      # light/dark edge inside panels
}
TIMING: dict[str, tuple[tuple[str, ...], object]] = {
    "fade_frames":  (("FADE_OUT", "FADE_IN"), None),   # warp fade, both halves
    "text_speed":   (("DEFAULT_TEXT_SPEED",), "mid"),
    "cursor_nudge": (("CURSOR_NUDGE",), True),
}
TOKENS = {"colors": COLORS, "frame": FRAME, "timing": TIMING}
TEXT_SPEEDS = ("slow", "mid", "fast", "instant")

# Pairs the contrast check looks at: (text, background).
CONTRAST_PAIRS = [("panel_text", "panel"), ("panel_text", "panel_mid"),
                  ("panel_text", "panel_sel"), ("box_text", "box")]
MIN_CONTRAST = 4.5

_PACKAGE = "pkmn.game"
_defaults: dict[str, object] = {}     # constant name -> engine default
_current: dict[str, object] = {}      # constant name -> value applied now


def validate(theme) -> list[str]:
    """Problems with a theme block, as messages (empty when fine)."""
    if theme is None:
        return []
    if not isinstance(theme, dict):
        return ["theme must be an object"]
    out = []
    for group, value in theme.items():
        if group not in TOKENS:
            out.append(f"unknown theme group {group!r} (known: {sorted(TOKENS)})")
            continue
        if not isinstance(value, dict):
            out.append(f"theme.{group} must be an object")
            continue
        for key, v in value.items():
            if key not in TOKENS[group]:
                out.append(f"unknown theme.{group} token {key!r} "
                           f"(known: {sorted(TOKENS[group])})")
            elif group == "colors" and not _is_color(v):
                out.append(f"theme.colors.{key} must be [r, g, b] with 0-255 values")
            elif key == "corner_step" and v not in (0, 1, 2):
                out.append("theme.frame.corner_step must be 0, 1 or 2")
            elif key in ("bevel", "cursor_nudge") and not isinstance(v, bool):
                out.append(f"theme.{group}.{key} must be true or false")
            elif key == "fade_frames" and not (isinstance(v, int)
                                               and not isinstance(v, bool)
                                               and 1 <= v <= 120):
                out.append("theme.timing.fade_frames must be a whole number 1-120")
            elif key == "text_speed" and v not in TEXT_SPEEDS:
                out.append(f"theme.timing.text_speed must be one of {list(TEXT_SPEEDS)}")
    return out


def _is_color(v) -> bool:
    return (isinstance(v, (list, tuple)) and len(v) in (3, 4)
            and all(isinstance(c, int) and not isinstance(c, bool)
                    and 0 <= c <= 255 for c in v))


def colors(theme) -> dict[str, tuple]:
    """Every colour token's value under `theme` (defaults filled in)."""
    given = (theme or {}).get("colors") or {}
    return {k: tuple(given.get(k, d)[:3]) for k, (_, d) in COLORS.items()}


def _luminance(c) -> float:
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in c[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b) -> float:
    """WCAG contrast ratio between two colours, 1.0 to 21.0."""
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def low_contrast(theme) -> list[tuple[str, str, float]]:
    """(text token, background token, ratio) for pairs under 4.5:1."""
    c = colors(theme)
    return [(t, bg, round(contrast(c[t], c[bg]), 2)) for t, bg in CONTRAST_PAIRS
            if contrast(c[t], c[bg]) < MIN_CONTRAST]


def _modules():
    return [m for name, m in list(sys.modules.items())
            if m is not None and (name == _PACKAGE or name.startswith(_PACKAGE + "."))]


def _record_defaults() -> None:
    """Remember each constant's engine value the first time we see it."""
    for m in _modules():
        for group in TOKENS.values():
            for names, _ in group.values():
                for n in names:
                    if n not in _defaults and hasattr(m, n):
                        _defaults[n] = getattr(m, n)


def _rebind(name: str, value) -> None:
    """Set `name` in every pkmn.game module that holds the current value."""
    old = _current.get(name, _defaults.get(name))
    for m in _modules():
        if name in vars(m) and vars(m)[name] == old:
            setattr(m, name, value)
    _current[name] = value


def apply(theme) -> None:
    """Install `theme` (a game.json theme block, or None for the
    defaults). Invalid tokens are ignored; the linter reports them."""
    # Import the modules that own the constants, so they can be rebound.
    from . import battle_timing, dialog, overworld, ui  # noqa: F401
    from . import menus  # noqa: F401
    _record_defaults()
    for name, value in list(_defaults.items()):
        _rebind(name, value)
    if validate(theme):
        theme = {g: {k: v for k, v in (theme.get(g) or {}).items()
                     if not validate({g: {k: v}})}
                 for g in TOKENS if isinstance(theme, dict)
                 and isinstance(theme.get(g), dict)}
    for group, table in TOKENS.items():
        for key, value in ((theme or {}).get(group) or {}).items():
            names, _ = table[key]
            if group == "colors":
                value = tuple(value[:3])
            for n in names:
                if n in _defaults:
                    _rebind(n, value)
