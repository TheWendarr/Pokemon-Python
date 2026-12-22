"""The PC storage screen: party on the left, a 6 x 5 box on the right."""
from __future__ import annotations

import pygame

from ..boxes import BOX_SIZE, COLS, ROWS
from ..config import (A, B, DOWN, LEFT, LOGICAL_H, LOGICAL_W, RIGHT,
                      SCALE as S, UP)
from ..dialog import (BOX_BORDER, PANEL_DARK, PANEL_MID, TEXT,
                      draw_box, draw_panel, draw_type_badge, fit_text)
from ..raising import egg_image
from ..scene import Scene
from ..ui import draw_backdrop, draw_cursor
from .choice import ChoiceScene
from .naming import NameEntryScene
from .party import HeldItemPicker
from .summary import SummaryScene

# box wallpapers: (background, pattern) colours
WALLPAPERS = (
    ("Forest", (104, 168, 104), (120, 184, 116)),
    ("City", (152, 160, 176), (166, 174, 190)),
    ("Desert", (216, 188, 128), (226, 200, 144)),
    ("Savanna", (196, 176, 88), (208, 190, 104)),
    ("Crag", (160, 128, 104), (174, 142, 116)),
    ("Volcano", (184, 96, 80), (200, 112, 92)),
    ("Snow", (184, 212, 232), (202, 226, 242)),
    ("Sea", (88, 144, 200), (104, 160, 212)),
)
PCOLS, PROWS = 2, 3
PARTY, BOX, HEAD = "party", "box", "head"


class PCScene(Scene):
    """A on a creature opens its menu (deposit or withdraw, move, summary,
    item, release); MOVE picks it up and A drops it, swapping if the slot
    is taken. LEFT/RIGHT on the box's name change box, A there renames it
    or changes its wallpaper. The last able party member can't leave."""
    translucent = False

    def __init__(self, game):
        super().__init__(game)
        st = game.state
        st.pc.resize(int(game.setting("pc_boxes", 0) or 0))
        self.zone = BOX if len(st.pc) else PARTY
        self.cell = 0                     # slot in the zone
        self.held = None                  # (zone, box, slot) being moved
        self.menu = None                  # {'acts', 'i'} while open
        self.ask = None                   # what an open ChoiceScene is for
        self.note = ""
        self.t = 0

    # ── slots ────────────────────────────────────────────────────────
    @property
    def pc(self):
        return self.game.state.pc

    @property
    def box(self):
        return self.pc.boxes[self.pc.current]

    def _here(self):
        return self.zone, self.pc.current if self.zone == BOX else 0, self.cell

    def _get(self, spot):
        zone, b, i = spot
        row = self.game.state.party if zone == PARTY else self.pc.boxes[b].slots
        return row[i] if i < len(row) else None

    def mon(self):
        return None if self.zone == HEAD else self._get(self._here())

    def _swap(self, a, b) -> bool:
        """Exchange two slots. Refuses (and changes nothing) if that would
        leave nobody in the party able to battle."""
        party = list(self.game.state.party) + [None] * 6
        ma, mb = self._get(a), self._get(b)
        for (zone, _, i), m in ((a, mb), (b, ma)):
            if zone == PARTY:
                party[i] = m
        party = [m for m in party if m is not None]
        if not any(m.current_hp > 0 for m in party):
            self._say("That's your last able POKéMON!", bad=True)
            return False
        for (zone, bi, i), m in ((a, mb), (b, ma)):
            if zone == BOX:
                self.pc.boxes[bi].slots[i] = m
                if m is not None:
                    rest(m)
        self.game.state.party[:] = party
        return True

    def _say(self, text: str, bad: bool = False) -> None:
        self.note = text
        self.game.audio.play_sfx("bump" if bad else "confirm")

    # ── input ────────────────────────────────────────────────────────
    def update(self) -> None:
        self.t += 1

    def on_resume(self) -> None:
        if self.ask is None:              # back from a summary or a picker
            return
        what, mon = self.ask
        self.ask = None
        pick = self.game.last_choice
        if what == "release" and pick == 0:
            self._release(mon)
        elif what == "wallpaper" and pick < len(WALLPAPERS):
            self.box.wallpaper = pick
        elif what == "box" and pick == 0:
            box = self.box
            self.game.push(NameEntryScene(
                self.game, "Name this box:", lambda n: setattr(box, "name", n),
                default=box.name, text=box.name, max_len=8))
        elif what == "box" and pick == 1:
            self._choose("wallpaper", None, "Which wallpaper?",
                         [w[0] for w in WALLPAPERS] + ["CANCEL"])

    def _choose(self, what, mon, prompt, labels) -> None:
        self.ask = (what, mon)
        self.game.push(ChoiceScene(self.game, prompt, labels))

    def handle(self, inp) -> None:
        if self.menu is not None:
            self._handle_menu(inp)
            return
        for d in (UP, DOWN, LEFT, RIGHT):
            if d in inp.pressed:
                self.note = ""
                self._move(d)
                return
        if B in inp.pressed:
            self.game.audio.play_sfx("menu_back")
            if self.held is not None:
                self.held = None
            else:
                self.game.pop()
        elif A in inp.pressed:
            self._press()

    def _move(self, d) -> None:
        before = (self.zone, self.cell, self.pc.current)
        if self.zone == HEAD:
            if d == DOWN:
                self.zone, self.cell = BOX, COLS // 2 - 1
            elif d != UP:
                n = len(self.pc.boxes)
                self.pc.current = (self.pc.current
                                   + (1 if d == RIGHT else -1)) % n
        else:
            cols, rows = (COLS, ROWS) if self.zone == BOX else (PCOLS, PROWS)
            r, c = divmod(self.cell, cols)
            if d == LEFT and self.zone == BOX and c == 0:
                self.zone, self.cell = PARTY, min(r, PROWS - 1) * PCOLS + 1
            elif d == RIGHT and self.zone == PARTY and c == PCOLS - 1:
                self.zone, self.cell = BOX, r * COLS
            elif d == UP and self.zone == BOX and r == 0:
                self.zone = HEAD
            else:
                r = min(rows - 1, max(0, r + (d == DOWN) - (d == UP)))
                c = min(cols - 1, max(0, c + (d == RIGHT) - (d == LEFT)))
                self.cell = r * cols + c
        if before != (self.zone, self.cell, self.pc.current):
            self.game.audio.play_sfx("menu_move")

    def _press(self) -> None:
        if self.zone == HEAD:
            if self.held is None:
                self._choose("box", None, f"{self.box.name}: do what?",
                             ["RENAME", "WALLPAPER", "CANCEL"])
            return
        if self.held is not None:
            if self.held == self._here() or self._swap(self.held, self._here()):
                self.held = None
                self.game.audio.play_sfx("confirm")
            return
        mon = self.mon()
        if mon is None:
            return
        self.menu = {"i": 0, "acts": (
            "DEPOSIT" if self.zone == PARTY else "WITHDRAW", "MOVE", "SUMMARY",
            *(() if mon.egg else
              ("TAKE ITEM" if mon.held_item else "GIVE ITEM", "RELEASE")),
            "CANCEL")}
        self.game.audio.play_sfx("confirm")

    def _handle_menu(self, inp) -> None:
        m = self.menu
        if UP in inp.pressed or DOWN in inp.pressed:
            m["i"] = (m["i"] + (1 if DOWN in inp.pressed else -1)) % len(m["acts"])
            self.game.audio.play_sfx("menu_move")
        elif B in inp.pressed:
            self.menu = None
        elif A in inp.pressed:
            self.menu = None
            self._act(m["acts"][m["i"]])

    def _act(self, act: str) -> None:
        st, mon, here = self.game.state, self.mon(), self._here()
        if act == "DEPOSIT":
            box = self.pc.boxes.index(next(
                (b for b in [self.box, *self.pc.boxes] if None in b.slots),
                None) or self._new_box())
            spot = (BOX, box, self.pc.boxes[box].slots.index(None))
            if self._swap(here, spot):
                self._say(f"{mon.name} went to {self.pc.boxes[box].name}.")
        elif act == "WITHDRAW":
            if len(st.party) >= 6:
                self._say("Your party is full!", bad=True)
            elif self._swap(here, (PARTY, 0, len(st.party))):
                self._say(f"{mon.name} joined the party.")
        elif act == "MOVE":
            self.held = here
        elif act == "SUMMARY":
            self.game.push(SummaryScene(self.game, mon))
        elif act == "TAKE ITEM":
            st.bag[mon.held_item] = st.bag.get(mon.held_item, 0) + 1
            it = st.data.item(mon.held_item)
            mon.held_item = None
            self._say(f"Took the {it.name if it else 'item'}.")
        elif act == "GIVE ITEM":
            self.game.push(HeldItemPicker(self.game, mon))
        elif act == "RELEASE":
            if self.zone == PARTY and not any(
                    p.current_hp > 0 for p in st.party if p is not mon):
                self._say("That's your last able POKéMON!", bad=True)
            else:
                self._choose("release", mon, f"Release {mon.name} for good?",
                             ["YES", "NO"])

    def _new_box(self):
        self.pc.resize(len(self.pc.boxes) + 1)
        return self.pc.boxes[-1]

    def _release(self, mon) -> None:
        st = self.game.state
        if mon.held_item:                 # its item comes back to the bag
            st.bag[mon.held_item] = st.bag.get(mon.held_item, 0) + 1
        if any(m is mon for m in st.party):
            st.party[:] = [m for m in st.party if m is not mon]
        else:
            self.pc.remove(mon)
        self._say(f"Bye-bye, {mon.name}!")

    # ── drawing ──────────────────────────────────────────────────────
    def draw(self, surf) -> None:
        font = self.game.assets.font
        fh = font.get_height()
        draw_backdrop(surf, self.t)
        M, foot_h = 5 * S, 20 * S
        left = pygame.Rect(M, M, 84 * S, LOGICAL_H - 3 * M - foot_h)
        right = pygame.Rect(left.right + M, M,
                            LOGICAL_W - left.right - 2 * M, left.h)
        shown = self._get(self.held) if self.held else self.mon()
        info = pygame.Rect(left.x, left.y, left.w, 84 * S)
        self._draw_info(surf, info, shown)
        self._draw_party(surf, pygame.Rect(left.x, info.bottom + 3 * S, left.w,
                                           left.bottom - info.bottom - 3 * S))
        self._draw_box(surf, right)
        foot = pygame.Rect(M, LOGICAL_H - M - foot_h, LOGICAL_W - 2 * M, foot_h)
        draw_panel(surf, foot, PANEL_DARK, BOX_BORDER)
        hint = self.note or (
            "Choose where to put it. B: put back" if self.held else
            "LEFT/RIGHT: change box   A: options" if self.zone == HEAD else
            "A: options   B: close")
        surf.blit(font.render(fit_text(font, hint, foot.w - 12 * S), True,
                              (235, 242, 255)),
                  (foot.x + 6 * S, foot.centery - fh // 2))
        if self.menu is not None:
            acts, rh = self.menu["acts"], 14 * S
            r = pygame.Rect(0, 0, 76 * S, rh * len(acts) + 8 * S)
            r.bottomright = (LOGICAL_W - M, foot.y - 2 * S)
            draw_box(surf, r)
            for i, act in enumerate(acts):
                y = r.y + 4 * S + i * rh
                surf.blit(font.render(act, True, TEXT),
                          (r.x + 14 * S, y + (rh - fh) // 2))
                if i == self.menu["i"]:
                    draw_cursor(surf, r.x + 10 * S, y + rh // 2, TEXT, self.t)

    def _draw_info(self, surf, r, mon) -> None:
        font = self.game.assets.font
        fh = font.get_height()
        draw_panel(surf, r, PANEL_MID, BOX_BORDER)
        if mon is None:
            return
        sp = mon.species
        if mon.egg:
            icon = egg_image(self.game, 34 * S)
        else:
            icon = self.game.assets.icon(mon.species_id, sp.name, 34 * S,
                                         dex=sp.dex)
        surf.blit(icon, icon.get_rect(midbottom=(r.centerx, r.y + 38 * S)))
        white = (245, 248, 255)
        y = r.y + 40 * S
        mark = {"male": ("\u2642", (120, 176, 248)),
                "female": ("\u2640", (248, 136, 152))}.get(mon.gender)
        if mon.egg:
            surf.blit(font.render(mon.name, True, white), (r.x + 5 * S, y))
            return
        lv = font.render(f"Lv{mon.level}", True, white)
        surf.blit(font.render(fit_text(font, mon.name, r.w - 10 * S), True, white),
                  (r.x + 5 * S, y))
        y += fh + 2 * S
        surf.blit(lv, (r.x + 5 * S, y))
        if mark:
            surf.blit(font.render(mark[0], True, mark[1]),
                      (r.x + 9 * S + lv.get_width(), y))
        y += fh + 3 * S
        x = r.x + 5 * S
        for t in sp.types:
            badge = draw_type_badge(surf, font, t, x, y)
            x = badge.right + 2 * S

    def _draw_party(self, surf, r) -> None:
        draw_panel(surf, r, PANEL_DARK, BOX_BORDER)
        cw, ch = (r.w - 6 * S) // PCOLS, (r.h - 6 * S) // PROWS
        for i in range(PCOLS * PROWS):
            row, col = divmod(i, PCOLS)
            cell = pygame.Rect(r.x + 3 * S + col * cw, r.y + 3 * S + row * ch,
                               cw, ch)
            draw_panel(surf, cell.inflate(-2 * S, -2 * S), PANEL_MID, None,
                       radius=S)
            self._draw_slot(surf, cell, (PARTY, 0, i))

    def _draw_box(self, surf, r) -> None:
        big = self.game.assets.font_big
        _, bg, dot = WALLPAPERS[self.box.wallpaper % len(WALLPAPERS)]
        draw_panel(surf, r, bg, BOX_BORDER)
        for y in range(r.y + 24 * S, r.bottom - 4 * S, 8 * S):
            shift = 4 * S if ((y - r.y) // (8 * S)) % 2 else 0
            for x in range(r.x + 4 * S + shift, r.right - 5 * S, 8 * S):
                surf.fill(dot, (x, y, 2 * S, 2 * S))
        head = pygame.Rect(r.x + 16 * S, r.y + 4 * S, r.w - 32 * S, 18 * S)
        draw_box(surf, head)
        name = big.render(self.box.name, True, TEXT)
        surf.blit(name, name.get_rect(center=head.center))
        if self.zone == HEAD:
            draw_cursor(surf, head.right + 9 * S, head.centery, (255, 255, 255),
                        self.t)
            draw_cursor(surf, head.x - 9 * S, head.centery, (255, 255, 255),
                        self.t, left=True)
        grid = pygame.Rect(r.x + 4 * S, head.bottom + 2 * S, r.w - 8 * S,
                           r.bottom - head.bottom - 5 * S)
        cw, ch = grid.w // COLS, grid.h // ROWS
        for i in range(BOX_SIZE):
            row, col = divmod(i, COLS)
            self._draw_slot(surf, pygame.Rect(grid.x + col * cw,
                                              grid.y + row * ch, cw, ch),
                            (BOX, self.pc.current, i))

    def _draw_slot(self, surf, cell, spot) -> None:
        on = self.zone != HEAD and spot == self._here()
        if on:
            draw_panel(surf, cell, (96, 136, 208), (248, 248, 255), radius=2 * S)
        mon = self._get(spot)
        lifted = self.held is not None and on
        if lifted:                        # the creature in hand hovers here
            mon = self._get(self.held)
        elif spot == self.held:
            return
        if mon is None:
            return
        sp = mon.species
        size = min(cell.w, cell.h) - 4 * S
        icon = egg_image(self.game, size) if mon.egg else self.game.assets.icon(
            mon.species_id, sp.name, size, dex=sp.dex)
        bob = -3 * S if lifted else -S if on and (self.t // 15) % 2 else 0
        surf.blit(icon, icon.get_rect(center=(cell.centerx, cell.centery + bob)))
        if mon.held_item:
            draw_panel(surf, pygame.Rect(cell.right - 7 * S, cell.bottom - 7 * S,
                                         5 * S, 5 * S),
                       (240, 176, 64), (60, 40, 20), radius=0)


def rest(mon) -> None:
    """Going into a box restores a creature completely."""
    if mon.egg:
        return
    mon.current_hp, mon.status = mon.max_hp, None
    for slot in mon.moves:
        slot.pp = slot.pp_max
