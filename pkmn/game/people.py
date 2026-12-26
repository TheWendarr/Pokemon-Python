"""Everyone and everything that stands on a map: people, trainers, item
balls, hidden items, berry plots and boulders.

They share one list on the overworld, so all of them are drawn in depth
order, seen across seamless edges and block the way by the same code. A
`Thing` differs from a person in how it is drawn (`image`) and in what
pressing A at it does (`use`).
"""
from __future__ import annotations

import os

import pygame

from ..core import berries
from ..core.ids import Capability
from .config import SCALE as S, TILE


def visible(spawn, flags) -> bool:
    """Whether a map object stands on the map given the current flags:
    `visible_if` must be set (when given) and `visible_unless` must not.
    An item is gone once its flag says it was picked up."""
    vi = getattr(spawn, "visible_if", "")
    vu = getattr(spawn, "visible_unless", "")
    if getattr(spawn, "kind", "") in ("item", "hidden_item") \
            and spawn.flag in flags:
        return False
    return (not vi or vi in flags) and not (vu and vu in flags)


class Npc:
    solid = True                       # blocks the way
    thing = False

    def __init__(self, spawn, map_id: str = ""):
        self.spawn = spawn
        self.map_id = map_id            # the map whose frame `tile` is in
        self.tile = spawn.tile
        self.name = getattr(spawn, "name", "")
        self.facing = getattr(spawn, "facing", "down")
        self.dialog = getattr(spawn, "dialog", ["..."])
        self.heal = getattr(spawn, "heal", False)
        self.script = getattr(spawn, "script", "")
        self.sprite = getattr(spawn, "sprite", "")
        self.hidden = False
        # moving about on their own (`move`, `range`)
        self.move = getattr(spawn, "move", "")
        self.range = getattr(spawn, "range", 2)
        self.think = 0                  # frames until the next idea
        self.roaming = False            # the current step is their own idea
        # walking animation (cutscenes and roaming)
        self.path: list = []
        self.move_px = 0
        self.walk_t = 0.0

    def settle(self) -> None:
        """End a step of their own at once (a script takes over)."""
        if self.roaming and self.path:
            self.tile = self.path[0]
        self.path, self.move_px, self.walk_t = [], 0, 0.0
        self.roaming = False


class Trainer(Npc):
    def __init__(self, spawn, map_id: str = ""):
        super().__init__(spawn, map_id)
        self.sight = spawn.sight
        self.party = spawn.party
        self.prize = spawn.prize
        self.flag = spawn.flag
        self.before = spawn.before
        self.after = spawn.after
        self.music = getattr(spawn, "music", "")
        self.last_music = getattr(spawn, "last_music", "")
        self.format = getattr(spawn, "format", "single")
        self.partner = getattr(spawn, "partner", "")
        self.items = getattr(spawn, "items", "")
        self.ai = getattr(spawn, "ai", "")
        self.rematch = getattr(spawn, "rematch", "")
        self.phone = getattr(spawn, "phone", "")
        self.trainer_class = getattr(spawn, "trainer_class", "")
        self.style = getattr(spawn, "style", "")


# ── things ───────────────────────────────────────────────────────────
class Thing(Npc):
    thing = True

    def __init__(self, spawn, map_id: str = ""):
        super().__init__(spawn, map_id)
        self.props = spawn.props
        self.flag = spawn.flag
        self.sprite = spawn.props.get("sprite", "")

    @property
    def key(self) -> str:
        """Names this one object in the save."""
        x, y = self.spawn.tile
        return f"{self.map_id}:{x},{y}"

    def image(self, ow) -> pygame.Surface | None:
        """What to draw, feet on the tile's bottom edge."""
        return own_art(ow, self.sprite or self.spawn.kind) or _drawn(self.art)

    art = None                          # a painter for the built-in look

    def use(self, ow) -> bool:
        """A was pressed facing it. False: nothing here, carry on."""
        return False


def own_art(ow, name: str) -> pygame.Surface | None:
    """The game's own picture for a thing: `<name>.png` in its folder, on
    the 16 px grid (taller than a tile is fine)."""
    if not name:
        return None
    if name not in _own.setdefault(ow.game.game_dir, {}):
        path = ow.game.assets.sheet_path(ow.game.game_dir, name)
        img = None
        if os.path.isfile(path):
            try:
                img = pygame.image.load(path).convert_alpha()
                img = pygame.transform.scale(
                    img, (img.get_width() * S, img.get_height() * S))
            except pygame.error:
                img = None
        _own[ow.game.game_dir][name] = img
    return _own[ow.game.game_dir][name]


_own: dict = {}
_art: dict = {}


def _drawn(painter, *args) -> pygame.Surface | None:
    if painter is None:
        return None
    key = (painter, args)
    if key not in _art:
        small = pygame.Surface((16, 16), pygame.SRCALPHA)
        painter(small, *args)
        _art[key] = pygame.transform.scale(small, (TILE, TILE))
    return _art[key]


def _paint_ball(s) -> None:
    out, red, white = (40, 40, 52), (220, 56, 56), (244, 244, 248)
    pygame.draw.ellipse(s, (0, 0, 0, 70), (3, 12, 10, 3))
    pygame.draw.circle(s, out, (8, 9), 5)
    pygame.draw.circle(s, white, (8, 9), 4)
    s.fill(red, (5, 6, 6, 3))
    s.fill(red, (6, 5, 4, 1))
    s.fill((248, 136, 128), (6, 6, 2, 1))
    s.fill(out, (4, 9, 8, 1))
    s.fill(out, (7, 8, 3, 3))
    s.fill(white, (8, 9, 1, 1))


def _paint_boulder(s) -> None:
    pygame.draw.ellipse(s, (0, 0, 0, 80), (1, 12, 14, 4))
    pygame.draw.ellipse(s, (56, 48, 44), (0, 1, 16, 14))
    pygame.draw.ellipse(s, (136, 120, 104), (1, 2, 14, 12))
    pygame.draw.ellipse(s, (164, 148, 128), (2, 2, 10, 8))
    pygame.draw.ellipse(s, (192, 178, 156), (4, 3, 5, 3))
    for x, y in ((10, 9), (11, 10), (5, 11), (6, 11), (12, 6)):
        s.fill((104, 90, 78), (x, y, 1, 1))


def _paint_plot(s, stage: int, wet: bool, color: tuple) -> None:
    soil = (104, 76, 52) if wet else (150, 116, 80)
    pygame.draw.ellipse(s, tuple(c * 3 // 4 for c in soil), (1, 9, 14, 6))
    pygame.draw.ellipse(s, soil, (2, 9, 12, 5))
    leaf, dark = (88, 176, 80), (48, 120, 56)
    if stage == 0:
        s.fill(tuple(c // 2 for c in soil), (7, 11, 2, 1))
    elif stage == 1:
        s.fill(dark, (7, 9, 1, 3))
        s.fill(leaf, (5, 8, 2, 1))
        s.fill(leaf, (8, 8, 2, 1))
    elif stage >= 2:
        s.fill((120, 88, 56), (7, 7, 2, 5))
        top = 3 if stage == 2 else 1
        pygame.draw.ellipse(s, dark, (2, top, 12, 9))
        pygame.draw.ellipse(s, leaf, (3, top, 10, 7))
        spots = ((4, 5), (8, 3), (10, 6), (6, 7))
        if stage == 3:
            for x, y in spots:
                s.fill((252, 236, 244), (x, y, 2, 1))
        elif stage == 4:
            for x, y in spots:
                s.fill(tuple(c * 2 // 3 for c in color), (x, y, 2, 2))
                s.fill(color, (x, y, 1, 1))


def _paint_honey_tree(s, coated: bool, lean: int) -> None:
    pygame.draw.ellipse(s, (0, 0, 0, 70), (2, 12, 12, 4))
    s.fill((104, 72, 44), (6, 8, 4, 7))
    s.fill((136, 98, 60), (7, 8, 1, 7))
    gold, light = (236, 168, 40), (255, 220, 112)
    pygame.draw.ellipse(s, (60, 104, 40), (1 + lean, 0, 14, 10))
    pygame.draw.ellipse(s, (152, 168, 56), (2 + lean, 0, 12, 8))
    pygame.draw.ellipse(s, (196, 200, 88), (4 + lean, 1, 6, 3))
    if coated:
        s.fill(gold, (6, 10, 4, 3))
        s.fill(gold, (7, 13, 1, 2))
        s.fill(light, (7, 10, 1, 1))


class ItemBall(Thing):
    """An item in plain sight. Picking it up sets its flag for good."""
    art = staticmethod(_paint_ball)

    def use(self, ow) -> bool:
        self.hidden = True
        ow.game.state.flags.add(self.flag)
        ow.receive(self.props["item"], int(self.props.get("qty") or 1))
        return True


class HiddenItem(ItemBall):
    """An item you can't see: press A where it lies. It doesn't block, and
    a Dowsing Machine points the way."""
    solid = False

    def image(self, ow):
        return None


class Boulder(Thing):
    """Pushed one tile at a time by a player who can use Strength. It is
    back in its place whenever the map loads."""
    art = staticmethod(_paint_boulder)

    def use(self, ow) -> bool:
        ow.boulder_talk()
        return True


class BerryPlot(Thing):
    """Soft soil. Starts with ripe `berry` if the map gives one."""

    def plot(self, ow) -> dict:
        st = ow.game.state
        if self.key not in st.plots:
            b = self.props.get("berry", "")
            info = st.data.berry(b) if b else None
            if info is None:
                return {}
            now = ow.game.now()                 # ripe and well looked after
            return {**berries.plant(b, now - info["hours"] * berries.RIPE),
                    "w": now}
        return st.plots[self.key]

    def grown(self, ow):
        plot = self.plot(ow)
        info = ow.game.state.data.berry(plot.get("berry", ""))
        return berries.grown(plot, info, ow.game.now()) if info else None

    def image(self, ow):
        from .menus.item_icons import _hue
        g = self.grown(ow)
        b = self.plot(ow).get("berry", "")
        if g is None:
            return _drawn(_paint_plot, -1, False, (0, 0, 0))
        return _drawn(_paint_plot, g.stage, not g.dry, _hue(b))

    def use(self, ow) -> bool:
        from .plots import tend
        tend(ow, self)
        return True


class HoneyTree(Thing):
    """A tree wild Pokemon come to when it is slathered with Honey. It
    sways while one is feeding."""

    def image(self, ow):
        state, _ = ow.wild.tree(self.key)
        lean = (0, 1, 0, -1)[ow.fx_t // 6 % 4] if state == "ready" else 0
        own = own_art(ow, self.sprite or "honey_tree")
        if own is None:
            return _drawn(_paint_honey_tree, state != "bare", lean)
        if lean:
            img = pygame.Surface(own.get_size(), pygame.SRCALPHA)
            img.blit(own, (lean * S, 0))
            return img
        return own

    def use(self, ow) -> bool:
        ow.wild.use_tree(self.key)
        return True


THINGS = {"item": ItemBall, "hidden_item": HiddenItem, "boulder": Boulder,
          "berry_plot": BerryPlot, "honey_tree": HoneyTree}


def in_the_way(tm, x: int, y: int, flags) -> bool:
    """Does something the map places block this tile for good, going by
    the flags alone? For the checker and the playtest bot: people who walk
    about move on, items can be picked up, and a boulder can be pushed by
    someone with Strength."""
    for o in tm.npcs + tm.trainers:
        if o.tile == (x, y) and o.move in ("", "look") and visible(o, flags):
            return True
    return any(o.tile == (x, y) and visible(o, flags) and (
        o.kind in ("berry_plot", "honey_tree")
        or o.kind == "boulder" and Capability.STRENGTH not in flags)
        for o in tm.things)
