"""The pause menu and the small screens it opens directly:
controls, badges and the fly map. (OPTIONS is in options.py.)"""
from __future__ import annotations

import pygame

from .. import keybinds, poketch, seals
from ..config import A, B, LOGICAL_H, LOGICAL_W, SCALE as S
from ..dialog import BOX_BORDER, draw_box, draw_panel, PANEL_DARK, TEXT
from ..scene import Scene
from .. import ui
from ..ui import draw_cursor
from .bag import BagScene
from .card import TrainerCardScene
from .choice import ask
from .common import nav_list
from .dex import PokedexScene
from .options import OptionsScene
from .party import PartyScene
from .phone import PhoneScene
from .townmap import TownMapScene, fly_to, travel_words


_PAUSE_ACCENTS = {
    "POKEMON":  ( 88, 200,  96),
    "BAG":      (248, 208,  48),
    "SAVE":     ( 72, 136, 220),
    "POKEDEX":  (216,  72,  64),
    "BADGES":   (224, 160,  64),
    "CONTROLS": (136, 136, 160),
    "OPTIONS":  (136, 136, 160),
    "FLY":      (168, 144, 240),
    "FAST TRAVEL": (168, 144, 240),
    "MAP":      ( 96, 192, 200),
    "RETIRE":   (134,  96,  60),
    "CARD":     (120, 160, 232),
    "POKETCH":  (120, 176, 104),
    "SEALS":    (240, 152, 120),
    "PHONE":    (232, 128, 176),
    "CLOSE":    ( 80,  88, 100),
}


class PauseScene(Scene):
    translucent = True

    def __init__(self, game):
        super().__init__(game)
        self.cursor = 0
        self.t = 0                       # frame counter (cursor nudge)
        self.unfold = ui.Unfold()        # opens with a 6 f unfold (5.3)
        self.note = ""
        self.OPTIONS = tuple(
            o for o, feat, default in (
                ("POKEMON", "menu_party", True), ("BAG", "menu_bag", True),
                ("SAVE", "saving", True), ("POKEDEX", "pokedex", True),
                ("BADGES", "badges", False))
            if game.feature(feat, default)) + (
            ("OPTIONS",) if OptionsScene.wanted(game) else       # controls too
            ("CONTROLS",) if game.feature("controls", True) else ()) + (
            ("MAP",) if game.feature("region_map", False) else ()) + (
            ("CARD",) if game.feature("trainer_card", False) else ()) + (
            ("POKETCH",) if poketch.has(game.state) else ()) + (
            ("SEALS",) if game.state.seals else ()) + (
            ("PHONE",) if game.feature("phone", False) else ()) + (
            ("FAST TRAVEL",) if game.feature("fast_travel", False) else
            ("FLY",) if (game.feature("fly", False) and game.state.can_fly) else ()
        ) + (("RETIRE",) if game.state.safari else ()) + ("CLOSE",)

    def update(self) -> None:
        self.t += 1
        self.unfold.tick()

    def handle(self, inp) -> None:
        nav_list(self, inp, len(self.OPTIONS))
        if B in inp.pressed:
            self.game.pop()
            return
        if A in inp.pressed:
            pick = self.OPTIONS[self.cursor]
            if pick == "POKEDEX":
                self.game.push(PokedexScene(self.game))
            elif pick == "BADGES":
                self.game.push(BadgesScene(self.game))
            elif pick == "FLY":
                self.game.push(fly_scene(self.game))
            elif pick == "FAST TRAVEL":
                if self.game.overworld().can_fast_travel():
                    self.game.push(fly_scene(self.game))
                else:
                    self.game.audio.play_sfx("bump")
                    self.note = "Can't fast travel from here."
            elif pick == "CARD":
                self.game.push(TrainerCardScene(self.game))
            elif pick == "POKETCH":
                self.game.push(poketch.PoketchScene(self.game))
            elif pick == "SEALS":
                self.game.push(seals.SealScene(self.game))
            elif pick == "MAP":
                self.game.push(TownMapScene(self.game))
            elif pick == "RETIRE":
                self._retire()
            elif pick == "PHONE":
                self.game.push(PhoneScene(self.game))
            elif pick == "CONTROLS":
                self.game.push(ControlsScene(self.game))
            elif pick == "OPTIONS":
                self.game.push(OptionsScene(self.game))
            elif pick == "POKEMON":
                self.game.push(PartyScene(self.game))
            elif pick == "BAG":
                self.game.push(BagScene(self.game))
            elif pick == "SAVE":
                try:
                    self.game.save()
                    self.game.audio.play_sfx("save")
                    self.note = "Game saved!"
                except OSError:
                    self.game.audio.play_sfx("bump")
                    self.note = "Couldn't save the game."
            else:
                self.game.pop()

    def _retire(self) -> None:
        """Leave the Safari Zone early."""
        from ..safari import goodbye

        def done(i):
            if i == 0:
                self.game.pop()                # this menu
                self.game.overworld().start_script(
                    goodbye(self.game.state, ""))
        ask(self.game, "Leave the Safari Zone now?", ["YES", "NO"], done)

    def _draw_visit(self, surf) -> None:
        from ..safari import status
        font = self.game.assets.font
        lines = status(self.game.state)
        r = pygame.Rect(6 * S, 8 * S, 70 * S, (14 * len(lines) + 8) * S)
        draw_panel(surf, r, PANEL_DARK, BOX_BORDER, radius=4 * S)
        for i, ln in enumerate(lines):
            surf.blit(font.render(ln, True, (235, 248, 255)),
                      (r.x + 8 * S, r.y + (5 + 14 * i) * S))

    def label(self, option: str) -> str:
        """How an entry is written: the card goes by its owner's name."""
        return (self.game.state.player_name or option) if option == "CARD" \
            else option

    def draw(self, surf) -> None:
        font = self.game.assets.font
        if self.game.state.safari:
            self._draw_visit(surf)
        ROW = min(20 * S, (LOGICAL_H - 26 * S) // len(self.OPTIONS))
        W = 100 * S
        H = ROW * len(self.OPTIONS) + 10 * S
        rect = pygame.Rect(LOGICAL_W - W - 6 * S, 8 * S, W, H)
        draw_panel(surf, self.unfold.rect(rect), PANEL_DARK, BOX_BORDER,
                   radius=6 * S)
        if not self.unfold.shown:
            return
        for i, label in enumerate(self.OPTIONS):
            y = rect.y + 5 * S + i * ROW
            accent = _PAUSE_ACCENTS.get(label, (80, 88, 100))
            if i == self.cursor:
                hl = pygame.Surface((rect.width - 4 * S, ROW), pygame.SRCALPHA)
                hl.fill((*accent[:3], 55))
                surf.blit(hl, (rect.x + 2 * S, y))
            ab = pygame.Rect(rect.x + 4 * S, y + 3 * S, 4 * S, ROW - 6 * S)
            draw_panel(surf, ab, accent, None, radius=S)
            col = (255, 255, 255) if i == self.cursor else (230, 242, 255)
            surf.blit(font.render(self.label(label), True, col),
                      (rect.x + 14 * S, y + (ROW - font.get_height()) // 2))
            if i == self.cursor:
                draw_cursor(surf, rect.right - 9 * S, y + ROW // 2,
                            ui.ACCENT, self.t, left=True)
        if self.note:
            nrect = pygame.Rect(4 * S, LOGICAL_H - 26 * S, 140 * S, 22 * S)
            draw_panel(surf, nrect, PANEL_DARK, BOX_BORDER, radius=4 * S)
            surf.blit(font.render(self.note, True, (235, 248, 255)),
                      (nrect.x + 6 * S, nrect.y + (22 * S - font.get_height()) // 2))


class ControlsScene(Scene):
    """Remap keys to the game's actions. Up/Down choose an action, Confirm
    starts a rebind (then press any key; Esc aborts), Cancel goes back, and
    a Reset row restores the defaults. Changes save immediately."""
    translucent = True

    def __init__(self, game):
        super().__init__(game)
        self.cursor = 0
        self.binding = False
        self.rows = list(keybinds.ACTION_IDS) + ["__reset__"]
        self.note = "Confirm: rebind    Cancel: back"

    def handle(self, inp) -> None:
        if self.binding:
            for code in sorted(inp.raw):
                name = keybinds.key_name(code)
                if name == "escape":
                    self.binding = False
                    self.note = "Rebind cancelled."
                    return
                if name == "?" or name in keybinds.RESERVED:
                    continue
                action = self.rows[self.cursor]
                self.game.apply_bindings(
                    keybinds.rebind(self.game.bindings, action, name))
                self.binding = False
                self.game.audio.play_sfx("confirm")
                self.note = f"{keybinds.label(action)} -> '{name}'"
                return
            return
        nav_list(self, inp, len(self.rows))
        if B in inp.pressed:
            self.game.audio.play_sfx("menu_back")
            self.game.pop()
            return
        if A in inp.pressed:
            row = self.rows[self.cursor]
            if row == "__reset__":
                self.game.apply_bindings(keybinds.default_bindings())
                self.game.audio.play_sfx("confirm")
                self.note = "Restored default controls."
            else:
                self.binding = True
                self.note = f"Press a key for {keybinds.label(row)}  (Esc: cancel)"

    def draw(self, surf) -> None:
        font, big = self.game.assets.font, self.game.assets.font_big
        rect = pygame.Rect(8 * S, 8 * S, LOGICAL_W - 16 * S, LOGICAL_H - 16 * S)
        draw_box(surf, rect)
        surf.blit(big.render("CONTROLS", True, TEXT), (rect.x + 8 * S, rect.y + 8 * S))
        y = rect.y + 32 * S
        for i, row in enumerate(self.rows):
            sel = (i == self.cursor)
            if sel:
                draw_cursor(surf, rect.x + 6 * S + 7 * S, y + font.get_height() // 2, TEXT)
            if row == "__reset__":
                surf.blit(font.render("Reset to defaults", True, TEXT),
                          (rect.x + 16 * S, y))
            else:
                keys = ("< press a key >" if sel and self.binding
                        else keybinds.keys_label(self.game.bindings, row))
                surf.blit(font.render(f"{keybinds.label(row):<9} {keys}",
                                      True, TEXT), (rect.x + 16 * S, y))
            y += 13 * S
        surf.blit(font.render(self.note, True, BOX_BORDER),
                  (rect.x + 8 * S, rect.bottom - 20 * S))


class BadgesScene(Scene):
    """Display earned badges."""
    translucent = True

    def __init__(self, game):
        super().__init__(game)

    def handle(self, inp) -> None:
        if A in inp.pressed or B in inp.pressed:
            self.game.pop()

    def draw(self, surf) -> None:
        font, big = self.game.assets.font, self.game.assets.font_big
        rect = pygame.Rect(8 * S, 8 * S, LOGICAL_W - 16 * S, LOGICAL_H - 16 * S)
        draw_box(surf, rect)
        surf.blit(big.render("BADGES", True, TEXT), (rect.x + 8 * S, rect.y + 8 * S))
        badges = sorted(self.game.state.badges)
        if not badges:
            surf.blit(font.render("No badges yet.", True, TEXT),
                      (rect.x + 8 * S, rect.y + 32 * S))
        else:
            for i, badge in enumerate(badges):
                y = rect.y + 32 * S + i * 14 * S
                surf.blit(font.render(f"  {badge.replace('-', ' ').title()} Badge",
                                      True, TEXT), (rect.x + 8 * S, y))
        surf.blit(font.render(f"Total: {len(badges)}", True, BOX_BORDER),
                  (rect.x + 8 * S, rect.bottom - 20 * S))


def fly_scene(game) -> Scene:
    """Where to fly: on the region map when it shows every town that can
    be flown to, else from a list."""
    regions = TownMapScene.can_show(game)
    on_map = {m for r in regions for s in r.spots for m in s.maps}
    plain = FlyScene(game)
    if regions and all(mid in on_map for _, mid, _ in plain._spots):
        return TownMapScene(game, fly=True, regions=regions)
    return plain


class FlyScene(Scene):
    """Town Map / Fly destination chooser. Only maps with `fly_name` in their
    props and present in `visited_maps` are shown."""
    translucent = True

    def __init__(self, game):
        super().__init__(game)
        self.cursor = 0
        self._spots = self._build_spots()
        self.words = travel_words(game)

    def _build_spots(self):
        """Return list of (display_name, map_id, spawn_tile) for all visited
        maps that declare a fly_name."""
        st = self.game.state
        ow = self.game.scenes[0] if self.game.scenes else None
        world = getattr(ow, "world", None)
        spots = []
        for mid in sorted(st.visited_maps):
            if world is not None:
                try:
                    tm = world.get(mid)
                    name = tm.props.get("fly_name")
                    if name:
                        spots.append((name, mid, tm.spawn))
                except Exception:
                    pass
        return spots

    def handle(self, inp) -> None:
        nav_list(self, inp, len(self._spots))
        if B in inp.pressed:
            self.game.pop()
            return
        if A in inp.pressed and self._spots:
            name, mid, spawn = self._spots[min(self.cursor, len(self._spots) - 1)]
            fly_to(self.game, mid, spawn)

    def draw(self, surf) -> None:
        font, big = self.game.assets.font, self.game.assets.font_big
        rect = pygame.Rect(8 * S, 8 * S, LOGICAL_W - 16 * S, LOGICAL_H - 16 * S)
        draw_box(surf, rect)
        surf.blit(big.render(self.words["title"], True, TEXT),
                  (rect.x + 8 * S, rect.y + 8 * S))
        if not self._spots:
            surf.blit(font.render("No destinations visited yet.", True, TEXT),
                      (rect.x + 8 * S, rect.y + 32 * S))
        else:
            for i, (name, mid, _) in enumerate(self._spots):
                y = rect.y + 32 * S + i * 14 * S
                if i == self.cursor:
                    draw_cursor(surf, rect.x + 6 * S + 7 * S, y + font.get_height() // 2, TEXT)
                surf.blit(font.render(name, True, TEXT), (rect.x + 16 * S, y))
        surf.blit(font.render(self.words["go"], True, BOX_BORDER),
                  (rect.x + 8 * S, rect.bottom - 20 * S))
