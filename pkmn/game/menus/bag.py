"""The overworld bag: pockets, item use, TMs and the move picker
used by PP restores and TMs."""
from __future__ import annotations

import pygame

from ..config import (A, B, DOWN, LEFT, LOGICAL_H, LOGICAL_W, RIGHT,
                      SCALE as S, UP)
from ..dialog import (BOX_BORDER, draw_box, draw_panel, PANEL_DARK,
                      PANEL_MID, PANEL_SEL, TEXT)
from ..scene import Scene
from ..ui import draw_cursor
from .common import nav_list


# Bag pocket tabs: (label, filter_fn(ItemData, item_id) → bool)
_POCKETS = [
    ("ALL",   lambda it, _: True),
    ("MED",   lambda it, _: it is not None and bool(it.heal or it.cures or it.revive)),
    ("BALLS", lambda it, _: it is not None and bool(it.is_ball)),
    ("TMs",   lambda it, _: it is not None and it.pocket == "machines"),
    ("HELD",  lambda it, _: (it is not None and bool(it.holdable)
                              and not bool(it.is_ball)
                              and it.pocket != "machines"
                              and not bool(it.heal or it.cures or it.revive))),
]


_VITAMIN_STAT = {
    "hp-up":   "hp",
    "protein":  "attack",
    "iron":     "defense",
    "calcium":  "special_attack",
    "zinc":     "special_defense",
    "carbos":   "speed",
}


_EV_BERRY_STAT = {
    "pomeg-berry":  "hp",
    "kelpsy-berry": "attack",
    "qualot-berry": "defense",
    "hondew-berry": "special_attack",
    "grepa-berry":  "special_defense",
    "tamato-berry": "speed",
}


_PP_RESTORE_ONE = {"ether": 10, "max-ether": None}   # None = full restore


_PP_RESTORE_ALL = {"elixir": 10, "max-elixir": None}  # None = full restore


def _tm_move_id(item) -> str | None:
    """Parse move ID from a TM/HM short_effect text."""
    eff = getattr(item, "short_effect", "") or ""
    if not eff.startswith("Teaches "):
        return None
    try:
        name = eff[8:].split(" to ")[0]
        return name.lower().replace(" ", "-")
    except Exception:
        return None


class BagScene(Scene):
    """Overworld bag: medicine, vitamins, PP items, evolution stones, TMs."""
    translucent = True

    def __init__(self, game):
        super().__init__(game)
        self.cursor = 0
        self.pocket = 0                    # active pocket tab index
        self.picking: str | None = None    # item id awaiting a party target
        self.pick_cursor = 0
        self.note = ""

    def items(self) -> list:
        all_items = [(k, v) for k, v in sorted(self.game.state.bag.items()) if v > 0]
        _, filt = _POCKETS[self.pocket]
        return [(k, v) for k, v in all_items
                if filt(self.game.data.item(k), k)]

    def _item_needs_target(self, item_id, it) -> bool:
        """True if the item needs a party-member target before use."""
        if it is None:
            return False
        if it.heal or it.cures or it.revive:
            return True
        if item_id in _VITAMIN_STAT:
            return True
        if item_id in _EV_BERRY_STAT:
            return True
        if item_id in _PP_RESTORE_ONE or item_id in _PP_RESTORE_ALL:
            return True
        if it.category == "pp-max-effect" or "pp-up" in item_id:
            return True
        if it.category == "evolution":
            return True
        if it.pocket == "machines":
            return True
        return False

    def handle(self, inp) -> None:
        st = self.game.state
        if self.picking is None:
            # Pocket switching
            if LEFT in inp.pressed:
                self.pocket = (self.pocket - 1) % len(_POCKETS)
                self.cursor = 0
                self.game.audio.play_sfx("menu_move")
            if RIGHT in inp.pressed:
                self.pocket = (self.pocket + 1) % len(_POCKETS)
                self.cursor = 0
                self.game.audio.play_sfx("menu_move")
            nav_list(self, inp, len(self.items()))
            if B in inp.pressed:
                self.game.pop()
            elif A in inp.pressed and self.items():
                item_id = self.items()[min(self.cursor,
                                           len(self.items()) - 1)][0]
                it = self.game.data.item(item_id)
                if self._item_needs_target(item_id, it):
                    self.picking = item_id
                    self.pick_cursor = 0
                elif not self._field_use(item_id, it):
                    self.note = "Can't use that here."
            return
        # choosing a target party member
        before = self.pick_cursor
        if DOWN in inp.pressed:
            self.pick_cursor = min(len(st.party) - 1, self.pick_cursor + 1)
        if UP in inp.pressed:
            self.pick_cursor = max(0, self.pick_cursor - 1)
        if self.pick_cursor != before:
            self.game.audio.play_sfx("menu_move")
        if B in inp.pressed:
            self.picking = None
            return
        if A in inp.pressed:
            mon = st.party[self.pick_cursor]
            item_id = self.picking
            self.picking = None
            self._dispatch(item_id, mon)

    def _dispatch(self, item_id, mon) -> None:
        """Route the item→mon combination to the right handler."""
        it = self.game.data.item(item_id)
        if it is None:
            self.note = "Unknown item."
            return
        # Vitamins
        if item_id in _VITAMIN_STAT:
            self._apply_vitamin(item_id, it, mon)
            return
        # EV-reducing berries
        if item_id in _EV_BERRY_STAT:
            self._apply_ev_berry(item_id, it, mon)
            return
        # PP restore all moves (Elixir / Max Elixir)
        if item_id in _PP_RESTORE_ALL:
            self._apply_elixir(item_id, it, mon)
            return
        # PP restore one move or PP Up/Max → push move picker
        if item_id in _PP_RESTORE_ONE or it.category == "pp-max-effect" \
                or "pp-up" in item_id:
            if mon.current_hp <= 0:
                self.note = "That Pokémon has fainted."
                return
            self.game.push(_MovePickerScene(self.game, item_id, mon))
            return
        # Evolution stones
        if it.category == "evolution":
            self._apply_stone(item_id, it, mon)
            return
        # TMs / HMs
        if it.pocket == "machines":
            self.game.push(_MovePickerScene(self.game, item_id, mon))
            return
        # Default: heal/cure/revive
        self._apply(item_id, mon)

    def _field_use(self, item_id, it) -> bool:
        """Field items used straight from the bag (no party target)."""
        st = self.game.state
        name = it.name if it else item_id.replace("-", " ").title()
        if "repel" in item_id:
            steps = {"repel": 100, "super-repel": 200,
                     "max-repel": 250}.get(item_id, 100)
            st.repel_steps = steps
            st.bag[item_id] = st.bag.get(item_id, 0) - 1
            self.note = f"Used {name}! Wild Pokemon will stay away ({steps})."
            return True
        if item_id == "escape-rope":
            mid, tile, facing = self.game.whiteout_location()
            if mid:
                st.bag[item_id] = st.bag.get(item_id, 0) - 1
                self.game.pending_warp = (mid, tile, facing)
                while len(self.game.scenes) > 1:
                    self.game.pop()
            return True
        return False

    def _apply(self, item_id, mon) -> None:
        st = self.game.state
        it = self.game.data.item(item_id)
        did = False
        if it.revive and mon.current_hp <= 0:
            mon.current_hp = max(1, int(mon.max_hp * it.revive))
            mon.status = None
            did = True
        elif mon.current_hp > 0:
            if it.heal and mon.current_hp < mon.max_hp:
                amount = mon.max_hp if it.heal == -1 else it.heal
                mon.current_hp = min(mon.max_hp, mon.current_hp + amount)
                did = True
            if it.cures and mon.status and ("all" in it.cures
                                            or mon.status in it.cures):
                mon.status = None
                did = True
        if did:
            st.bag[item_id] -= 1
            self.note = f"Used the {it.name}!"
        else:
            self.note = "It won't have any effect."

    def _apply_vitamin(self, item_id, it, mon) -> None:
        """Add 10 EVs to the stat corresponding to this vitamin."""
        stat = _VITAMIN_STAT[item_id]
        evs = mon.evs
        total_evs = sum(evs.get(s, 0) for s in evs)
        current = evs.get(stat, 0)
        if current >= 100 or total_evs >= 510:
            self.note = "It won't have any effect."
            return
        add = min(10, 100 - current, 510 - total_evs)
        mon.evs[stat] = current + add
        mon.bind(self.game.data)  # recalculate stats
        self.game.state.bag[item_id] -= 1
        self.note = f"Used the {it.name}! ({stat.replace('_',' ').title()} EVs: {mon.evs[stat]})"
        self.game.audio.play_sfx("confirm")

    def _apply_ev_berry(self, item_id, it, mon) -> None:
        """EV-reducing berries (Pomeg/Kelpsy/Qualot/Hondew/Grepa/Tamato):
        reduce the target stat's EVs by 10, minimum 0."""
        stat = _EV_BERRY_STAT[item_id]
        evs = mon.evs
        current = evs.get(stat, 0)
        if current <= 0:
            self.note = "It won't have any effect."
            return
        evs[stat] = max(0, current - 10)
        mon.bind(self.game.data)
        self.game.state.bag[item_id] -= 1
        self.note = f"Used the {it.name}! ({stat.replace('_', ' ').title()} EVs: {mon.evs[stat]})"
        self.game.audio.play_sfx("confirm")

    def _apply_elixir(self, item_id, it, mon) -> None:
        """Elixir / Max Elixir: restore PP for all moves."""
        if mon.current_hp <= 0:
            self.note = "That Pokémon has fainted."
            return
        max_restore = _PP_RESTORE_ALL[item_id]  # None = full
        restored = False
        for slot in mon.moves:
            if slot.pp < slot.pp_max:
                if max_restore is None:
                    slot.pp = slot.pp_max
                else:
                    slot.pp = min(slot.pp_max, slot.pp + max_restore)
                restored = True
        if restored:
            self.game.state.bag[item_id] -= 1
            self.note = f"Used the {it.name}!"
            self.game.audio.play_sfx("confirm")
        else:
            self.note = "PP is already full."

    def _apply_stone(self, item_id, it, mon) -> None:
        """Evolution stone: trigger EvolutionScene if applicable."""
        if mon.current_hp <= 0:
            self.note = "That Pokémon has fainted."
            return
        sp = self.game.data.species(mon.species_id)
        if sp is None:
            self.note = "It won't have any effect."
            return
        target_species = None
        for evo in sp.evolves_to:
            if isinstance(evo, dict):
                trigger = evo.get("trigger")
                evo_item = evo.get("item")
            else:
                trigger = getattr(evo, "trigger", None)
                evo_item = getattr(evo, "item", None)
            if trigger == "use-item" and evo_item == item_id:
                target_species = evo.get("species") if isinstance(evo, dict) \
                    else getattr(evo, "species", None)
                break
        if target_species is None:
            self.note = f"It won't have any effect on {mon.nickname or mon.species_id.title()}."
            return
        from ..evolution import EvolutionScene
        self.game.state.bag[item_id] -= 1
        self.game.push(EvolutionScene(self.game, mon, target_species))

    def draw(self, surf) -> None:
        font = self.game.assets.font
        FH = font.get_height()
        items = self.items()
        MARGIN = 8 * S

        # ── pocket tabs ───────────────────────────────────────────────
        TAB_W = 34 * S
        TAB_H = 14 * S
        tabs_y = MARGIN
        for ti, (tlbl, _) in enumerate(_POCKETS):
            tx = MARGIN + ti * (TAB_W + 2 * S)
            is_active = (ti == self.pocket)
            bg = (60, 100, 170) if is_active else (30, 38, 58)
            draw_panel(surf, pygame.Rect(tx, tabs_y, TAB_W, TAB_H), bg, None, radius=3 * S)
            col = (255, 255, 255) if is_active else (205, 225, 252)
            surf.blit(font.render(tlbl, True, col),
                      (tx + (TAB_W - font.size(tlbl)[0]) // 2,
                       tabs_y + (TAB_H - FH) // 2))

        # ── item list panel ───────────────────────────────────────────
        LIST_W = 120 * S
        list_y = tabs_y + TAB_H + 3 * S
        list_h = LOGICAL_H - list_y - MARGIN - 24 * S
        lrect = pygame.Rect(MARGIN, list_y, LIST_W, list_h)
        draw_panel(surf, lrect, PANEL_DARK, BOX_BORDER, radius=4 * S)
        ROW_H = 14 * S
        avail = max(1, (list_h - 4 * S) // ROW_H)
        top = (0 if len(items) <= avail
               else max(0, min(self.cursor - avail // 2,
                               len(items) - avail)))
        if not items:
            surf.blit(font.render("(empty)", True, (188, 205, 228)),
                      (lrect.x + 8 * S, lrect.y + 8 * S))
        for ri, idx in enumerate(range(top, min(top + avail, len(items)))):
            k, v = items[idx]
            ry = lrect.y + 2 * S + ri * ROW_H
            is_sel = (idx == self.cursor and self.picking is None)
            if is_sel:
                draw_panel(surf, pygame.Rect(lrect.x + 2 * S, ry,
                                             lrect.width - 4 * S, ROW_H), PANEL_SEL, None, radius=3 * S)
            name = k.replace("-", " ").title()
            surf.blit(font.render(name, True,
                                  (255, 255, 255) if is_sel else (230, 242, 255)),
                      (lrect.x + 6 * S, ry + (ROW_H - FH) // 2))
            qty = str(v)
            qw = font.size(qty)[0]
            surf.blit(font.render(qty, True, (210, 230, 255)),
                      (lrect.right - qw - 6 * S, ry + (ROW_H - FH) // 2))

        # ── detail panel (right of list) ──────────────────────────────
        DETAIL_X = MARGIN + LIST_W + 4 * S
        DETAIL_W = LOGICAL_W - DETAIL_X - MARGIN
        drect = pygame.Rect(DETAIL_X, list_y, DETAIL_W, list_h)
        draw_panel(surf, drect, PANEL_MID, BOX_BORDER, radius=4 * S)
        if items and self.picking is None:
            k, _ = items[min(self.cursor, len(items) - 1)]
            it = self.game.data.item(k)
            if it:
                dy = drect.y + 8 * S
                surf.blit(font.render(it.name, True, (230, 245, 255)),
                          (drect.x + 8 * S, dy))
                dy += 16 * S
                if hasattr(it, "short_effect") and it.short_effect:
                    from ..dialog import wrap_text as _wt
                    for line in _wt(font, it.short_effect, drect.width - 16 * S)[:4]:
                        surf.blit(font.render(line, True, (212, 230, 252)),
                                  (drect.x + 8 * S, dy))
                        dy += 14 * S

        # ── party picker overlay ──────────────────────────────────────
        if self.picking is not None:
            party = self.game.state.party
            pw = 120 * S
            ph = len(party) * 20 * S + 8 * S
            px = LOGICAL_W // 2 - pw // 2
            py = LOGICAL_H // 2 - ph // 2
            prect = pygame.Rect(px, py, pw, ph)
            draw_panel(surf, prect, PANEL_DARK, BOX_BORDER, radius=6 * S)
            surf.blit(font.render("Use on:", True, (238, 248, 255)),
                      (prect.x + 8 * S, prect.y + 4 * S))
            for i, p in enumerate(party):
                ry = prect.y + 20 * S + i * 20 * S
                is_sel = (i == self.pick_cursor)
                if is_sel:
                    draw_panel(surf, pygame.Rect(prect.x + 2 * S, ry,
                                                 prect.width - 4 * S, 20 * S), PANEL_SEL, None, radius=3 * S)
                name = p.nickname or p.species_id.title()
                hp = f"{max(0,p.current_hp)}/{p.max_hp}"
                surf.blit(font.render(f"{name}  {hp}", True,
                                      (255, 255, 255) if is_sel else (170, 200, 230)),
                          (prect.x + 8 * S, ry + (20 * S - FH) // 2))

        # ── note bar ──────────────────────────────────────────────────
        note_y = LOGICAL_H - MARGIN - 22 * S
        draw_panel(surf, pygame.Rect(MARGIN, note_y, LOGICAL_W - MARGIN * 2, 22 * S),
                   PANEL_DARK, radius=4 * S)
        note = self.note or "< / > switch pocket   A: use   B: back"
        surf.blit(font.render(note, True, (210, 230, 255)),
                  (MARGIN + 6 * S, note_y + (22 * S - FH) // 2))


class _MovePickerScene(Scene):
    """Sub-scene for picking a move slot when using PP items or TMs."""
    translucent = True

    def __init__(self, game, item_id: str, mon):
        super().__init__(game)
        self.item_id = item_id
        self.mon = mon
        self.cursor = 0
        self.note = ""
        it = game.data.item(item_id)
        self._it = it
        self._is_tm = (it is not None and it.pocket == "machines")
        self._tm_move = _tm_move_id(it) if self._is_tm else None
        self._is_pp_up = (it is not None and (
            it.category == "pp-max-effect" or "pp-up" in item_id))
        self._is_ether = item_id in _PP_RESTORE_ONE

    def _moves(self):
        return self.mon.moves

    def handle(self, inp) -> None:
        moves = self._moves()
        nav_list(self, inp, len(moves))
        if B in inp.pressed:
            self.game.pop()
            return
        if A in inp.pressed and moves:
            slot = moves[min(self.cursor, len(moves) - 1)]
            if self._is_tm:
                self._teach_tm(slot)
            elif self._is_pp_up:
                self._apply_pp_up(slot)
            elif self._is_ether:
                self._apply_ether(slot)

    def _teach_tm(self, slot_to_replace) -> None:
        """Teach the TM's move, replacing the selected move slot."""
        move_id = self._tm_move
        if move_id is None:
            self.note = "Unknown TM move."
            return
        sp = self.game.data.species(self.mon.species_id)
        if sp is None or move_id not in sp.learnset.get("machine", []):
            self.note = f"{self.mon.nickname or self.mon.species_id.title()} can't learn that move!"
            return
        mv = self.game.data.move(move_id)
        if mv is None:
            self.note = "Move data not found."
            return
        # Replace the selected slot with the new move
        slot_to_replace.move_id = move_id
        slot_to_replace.pp = mv.pp
        slot_to_replace.pp_max = mv.pp
        # TMs in Gen 5 are reusable — do NOT decrement count
        self.note = f"{self.mon.nickname or self.mon.species_id.title()} learned {mv.name}!"
        self.game.audio.play_sfx("confirm")
        self.game.pop()

    def _apply_pp_up(self, slot) -> None:
        it = self._it
        mv = self.game.data.move(slot.move_id)
        if mv is None:
            self.note = "Move data not found."
            return
        base_pp = mv.pp
        max_possible = int(base_pp * 1.6)
        if slot.pp_max >= max_possible:
            self.note = "PP is already at maximum."
            return
        is_pp_max = ("pp-max" in self.item_id or
                     getattr(it, "category", "") == "pp-max-effect")
        if is_pp_max:
            slot.pp_max = max_possible
        else:
            slot.pp_max = min(max_possible, slot.pp_max + max(1, base_pp // 5))
        slot.pp = min(slot.pp, slot.pp_max)
        self.game.state.bag[self.item_id] -= 1
        mv_name = mv.name if mv else slot.move_id
        self.note = f"{mv_name}'s PP raised! (Max: {slot.pp_max})"
        self.game.audio.play_sfx("confirm")
        self.game.pop()

    def _apply_ether(self, slot) -> None:
        restore = _PP_RESTORE_ONE.get(self.item_id, 10)
        if slot.pp >= slot.pp_max:
            self.note = "PP is already full."
            return
        if restore is None:
            slot.pp = slot.pp_max
        else:
            slot.pp = min(slot.pp_max, slot.pp + restore)
        self.game.state.bag[self.item_id] -= 1
        mv = self.game.data.move(slot.move_id)
        mv_name = mv.name if mv else slot.move_id
        self.note = f"{mv_name}'s PP restored!"
        self.game.audio.play_sfx("confirm")
        self.game.pop()

    def draw(self, surf) -> None:
        font = self.game.assets.font
        mon_name = self.mon.nickname or self.mon.species_id.title()
        it_name = self._it.name if self._it else self.item_id.title()
        rect = pygame.Rect(8 * S, 8 * S, LOGICAL_W - 16 * S, LOGICAL_H - 16 * S)
        draw_box(surf, rect)
        surf.blit(font.render(f"{it_name} → {mon_name}", True, TEXT),
                  (rect.x + 8 * S, rect.y + 8 * S))
        if self._is_tm and self._tm_move:
            mv = self.game.data.move(self._tm_move)
            mv_name = mv.name if mv else self._tm_move
            surf.blit(font.render(f"Teaches: {mv_name}", True, BOX_BORDER),
                      (rect.x + 8 * S, rect.y + 20 * S))
        header = "Replace move:" if self._is_tm else "Which move?"
        surf.blit(font.render(header, True, TEXT),
                  (rect.x + 8 * S, rect.y + 32 * S))
        for i, slot in enumerate(self.mon.moves):
            y = rect.y + 46 * S + i * 14 * S
            mv = self.game.data.move(slot.move_id)
            mv_name = mv.name if mv else slot.move_id
            if i == self.cursor:
                draw_cursor(surf, rect.x + 6 * S + 7 * S, y + font.get_height() // 2, TEXT)
            pp_txt = f"  {slot.pp}/{slot.pp_max}" if not self._is_tm else ""
            surf.blit(font.render(f" {mv_name}{pp_txt}", True, TEXT),
                      (rect.x + 16 * S, y))
        if self.note:
            nrect = pygame.Rect(4 * S, LOGICAL_H - 24 * S,
                                LOGICAL_W - 8 * S, 20 * S)
            draw_box(surf, nrect)
            surf.blit(font.render(self.note, True, TEXT),
                      (nrect.x + 6 * S, nrect.y + 5 * S))
