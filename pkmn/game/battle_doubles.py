"""Double battles: per-slot move and target selection, turn
submission, replacements and the two-on-two layout."""
from __future__ import annotations

import pygame

from ..battle.engine import Phase
from ..battle.events import E
from ..battle.state import MoveAction, P1, P2
from ..cli.battle_demo import format_event
from . import battle_fx, ui
from .battle_timing import DOUBLE_FOE_BOX, DOUBLE_PLAYER_BOX
from .config import A, B, LOGICAL_H, LOGICAL_W, SCALE as S
from .dialog import BOX_BORDER, draw_panel, fit_text, hp_color, PANEL_DARK


class DoublesMixin:
    """Input, turn flow and drawing specific to double battles."""

    # ── doubles UI (minimal but playable) ────────────────────────────
    def _doubles_move_actions(self, slot: int) -> list:
        return [a for a in self.eng.legal_actions(P1, slot)
                if isinstance(a, MoveAction)]

    def _handle_doubles(self, inp) -> None:
        eng = self.eng
        # Replacement first: fill any of our fainted slots in turn.
        if eng.phase == Phase.WAITING_REPLACEMENT:
            self._enter_doubles_replacement()
            return
        if eng.over:
            self.mode = "d_done"
            if A in inp.pressed or B in inp.pressed:
                self.game.last_battle = eng.winner
                self.game.pop()
            return
        if self.mode in ("menu",):
            # Begin choosing moves for slot 0.
            self.pending_actions = []
            self.pick_slot = 0
            self.mode = "d_move"
            self.cursor = 0
        if self.mode == "d_move":
            acts = self._doubles_move_actions(self.pick_slot)
            self._nav(inp, acts or [0], columns=2)
            if A in inp.pressed and acts:
                self._chosen_move = acts[self.cursor]
                mv = (None if self._chosen_move.move_id
                      in ("struggle", "recharge")
                      else self.game.data.move(self._chosen_move.move_id))
                spread = mv is not None and mv.target == "all-other-pokemon"
                self_t = mv is not None and (mv.targets_user
                                             or mv.target == "user")
                if spread or self_t:
                    self._commit_doubles_move(self._chosen_move.move_id,
                                              target_slot=0)
                else:
                    self.target_choice = 0
                    self.cursor = 0
                    self.mode = "d_target"
        elif self.mode == "d_target":
            foes = [b for b in self.eng.actives(P2)]
            self._nav(inp, foes, columns=2)
            if A in inp.pressed:
                self._commit_doubles_move(self._chosen_move.move_id,
                                          target_slot=self.cursor)
            elif B in inp.pressed:
                self.mode = "d_move"
                self.cursor = 0

    def _commit_doubles_move(self, move_id: str, target_slot: int) -> None:
        self.pending_actions.append(MoveAction(move_id, target_slot=target_slot))
        n_slots = len(self.eng.active_slots[P1])
        if self.pick_slot + 1 < n_slots:
            self.pick_slot += 1
            self.mode = "d_move"
            self.cursor = 0
        else:
            self._submit_doubles()

    def _submit_doubles(self) -> None:
        eng = self.eng
        foe_actions = self.ai.choose_actions(eng, n=len(eng.active_slots[P2]))
        ev = eng.submit_turn(self.pending_actions, foe_actions)
        self._award_exp(ev)
        self.message = [format_event(e) for e in ev
                        if "remaining_hp" in e.data or e.type == E.MOVE_USED][-4:] \
            or ["..."]
        for s in (P1, P2):
            self.disp_hp[s] = float(self.eng.active(s).current_hp)
            self.hp_target[s] = self.disp_hp[s]
        self.pending_actions = []
        self.pick_slot = 0
        if eng.over:
            self.mode = "d_done"
        elif eng.phase == Phase.WAITING_REPLACEMENT:
            self._enter_doubles_replacement()
        else:
            self.mode = "menu"
        self.cursor = 0

    def _enter_doubles_replacement(self) -> None:
        eng = self.eng
        # Auto-handle the foe; let the player pick for their own slots.
        for item in list(eng.pending_replacements):
            s, slot = item if isinstance(item, tuple) else (item, 0)
            if s == P2 and eng.bench(P2):
                eng.submit_replacement(P2, self.ai.choose_replacement(eng, slot),
                                       slot=slot)
        # Player replacements: pick the first benched mon for each slot.
        for item in list(eng.pending_replacements):
            s, slot = item if isinstance(item, tuple) else (item, 0)
            if s == P1 and eng.bench(P1):
                eng.submit_replacement(P1, eng.bench(P1)[0], slot=slot)
        for s in (P1, P2):
            self.disp_hp[s] = float(self.eng.active(s).current_hp)
            self.hp_target[s] = self.disp_hp[s]
        self.mode = "d_done" if eng.over else "menu"

    def _doubles_anchor(self, side, slot):
        """Screen point where a doubles battler's feet rest."""
        cx, cy, _w, _h = battle_fx.DOUBLE_PLATFORMS[
            "player" if side == P1 else "foe"][slot]
        return (cx * S, (cy + 2) * S)

    def _doubles_pos(self, side, slot):
        """Top-left of a doubles battler sprite (feet on its platform)."""
        w, h = self._doubles_sprite(side, slot).get_size()
        ax, ay = self._doubles_anchor(side, slot)
        return (ax - w // 2, ay - h)

    def _doubles_sprite(self, side, slot):
        bp = self.eng.actives(side)[slot]
        dex = getattr(self.game.data.species(bp.state.species_id), "dex", None)
        box = DOUBLE_PLAYER_BOX if side == P1 else DOUBLE_FOE_BOX
        return self.game.assets.battler_fit(bp.state.species_id, bp.name, box,
                                            dex=dex, back=(side == P1))

    def _draw_doubles(self, surf) -> None:
        self._draw_backdrop(surf)
        font = self.game.assets.font
        # far slots first (higher on screen) so nearer battlers overlap them
        order = sorted(((side, slot) for side in (P2, P1) for slot in (0, 1)),
                       key=lambda k: self._doubles_anchor(*k)[1])
        for side, slot in order:
            actives = self.eng.actives(side)
            if slot >= len(actives) or actives[slot].fainted:
                continue
            surf.blit(self._doubles_sprite(side, slot),
                      self._doubles_pos(side, slot))
        # Compact info boxes, one per active slot: the foe's stacked top
        # left, yours stacked on the right above the command panel.
        boxes = {
            (P2, 0): pygame.Rect(6 * S, 6 * S, 96 * S, 22 * S),
            (P2, 1): pygame.Rect(6 * S, 30 * S, 96 * S, 22 * S),
            (P1, 0): pygame.Rect(LOGICAL_W - 102 * S, 92 * S, 96 * S, 22 * S),
            (P1, 1): pygame.Rect(LOGICAL_W - 102 * S, 116 * S, 96 * S, 22 * S),
        }
        for side in (P1, P2):
            for slot, bp in enumerate(self.eng.actives(side)):
                rect = boxes[(side, slot)]
                draw_panel(surf, rect, PANEL_DARK, BOX_BORDER, radius=4 * S)
                label = fit_text(font, f"{bp.name} Lv{bp.level}",
                                 rect.width - 8 * S)
                surf.blit(font.render(label, True, (255, 255, 255)),
                          (rect.x + 4 * S, rect.y + 2 * S))
                frac = max(0.0, min(1.0, bp.current_hp / bp.max_hp))
                bar = pygame.Rect(rect.x + 4 * S, rect.y + 14 * S,
                                  rect.width - 8 * S, 4 * S)
                ui.draw_bar(surf, bar, frac, hp_color(frac))
        rect = pygame.Rect(4 * S, LOGICAL_H - 52 * S, LOGICAL_W - 8 * S, 48 * S)
        draw_panel(surf, rect, PANEL_DARK, BOX_BORDER, radius=5 * S)
        if self.mode in ("menu", "d_done"):
            self._draw_msg(surf, rect)
        elif self.mode == "d_move":
            user = self.eng.actives(P1)[self.pick_slot].name
            head = font.render(f"What will {user} do?", True, (255, 255, 255))
            surf.blit(head, (rect.x + 8 * S, rect.y + 4 * S))
            labels = []
            for a in self._doubles_move_actions(self.pick_slot):
                if a.move_id in ("struggle", "recharge"):
                    labels.append(a.move_id.title())
                else:
                    labels.append(self.game.data.move(a.move_id).name)
            self._draw_grid(surf, pygame.Rect(rect.x, rect.y + 14 * S,
                                              rect.width, rect.height - 14 * S),
                            labels, columns=2)
        elif self.mode == "d_target":
            surf.blit(font.render("Which target?", True, (255, 255, 255)),
                      (rect.x + 8 * S, rect.y + 4 * S))
            labels = [f"Foe {bp.name}"
                      for bp in self.eng.actives(P2)]
            self._draw_grid(surf, pygame.Rect(rect.x, rect.y + 14 * S,
                                              rect.width, rect.height - 14 * S),
                            labels, columns=2)
