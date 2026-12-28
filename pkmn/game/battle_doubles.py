"""Double battles: per-slot commands, event-to-slot tagging,
replacements and the two-on-two layout.

A double battle plays out on the same step timeline as a single one
(battle_timeline). The difference is what a step is keyed by: in
singles every per-battler table (HP shown, hit flash, faint, sprite on
show) is keyed by side, in doubles by a (side, slot) pair. The engine
fills each event's `slot` with the field position of the battler it is
about, so `_event_keys` reads the key straight off the event. Events
about a whole side (screens, hazards) go to the battler acting.
Matching by name is only a fallback for events built without a slot;
`slot_fallbacks` counts them, and the doubles tests keep it at zero.

Each turn the player gives a command to each of their battlers in turn
(FIGHT / BAG / PKMN / RUN; B on the second goes back to the first), and
a single-target move asks which foe to aim at. A fainted battler is
replaced through the party screen, like in singles."""
from __future__ import annotations

import pygame

from ..battle.engine import Phase
from ..battle.events import E
from ..battle.state import (CatchAction, ItemAction, MoveAction, P1, P2,
                            RunAction, SwitchAction)
from . import anim, battle_fx, ui
from .battle_timing import DOUBLE_FOE_BOX, DOUBLE_PLAYER_BOX, EXP_BLUE
from .config import A, B, LOGICAL_W, SCALE as S
from .dialog import (BOX_BORDER, draw_panel, draw_status_badge,
                     fit_text, PANEL_DARK, status_badge_width)

# Move targets that let the player pick which foe to aim at.
_AIMED = {"selected-pokemon", "selected-pokemon-me-first", "random-opponent"}


def side_of(key):
    """The side ('p1'/'p2') of a battler key: a side in singles, a
    (side, slot) pair in doubles."""
    return key[0] if isinstance(key, tuple) else key


class DoublesMixin:
    """Input, event tagging and layout specific to double battles."""

    # ── battler keys ─────────────────────────────────────────────────
    def _keys(self) -> list:
        """Every battler position on the field."""
        if not self.doubles:
            return [P1, P2]
        return [(s, i) for s in (P1, P2)
                for i in range(len(self.eng.active_slots[s]))]

    def _mon(self, key):
        """The engine's current battler at `key`."""
        if isinstance(key, tuple):
            return self.eng.actives(key[0])[key[1]]
        return self.eng.active(key)

    _catch_slot = 0                      # who the last ball was thrown at

    def _catch_key(self):
        """Where a thrown ball lands (the first foe still standing)."""
        return (P2, self._catch_slot) if self.doubles else P2

    def _draw_order(self) -> list:
        """Far battlers first so nearer ones overlap them."""
        if not self.doubles:
            return [P2, P1]
        return sorted(self._keys(), key=lambda k: self._anchor(k)[1])

    # ── which battler is each event about? ───────────────────────────
    def _event_keys(self, events) -> list:
        """One battler key (or None) per event, in order."""
        if not self.doubles:
            return [e.side if e.side in (P1, P2) else None for e in events]
        board = self.__dict__.setdefault("_board", {})   # key -> name
        down = self.__dict__.setdefault("_down", set())   # fainted keys
        acted: set = set()
        actor = None
        keys = []
        for ev in events:
            side, d = ev.side, ev.data
            if ev.type == E.TURN_START:
                acted.clear()
                actor = None
            if side not in (P1, P2):
                keys.append(None)
                continue
            if ev.type == E.SEND_IN:
                k = (side, ev.slot if ev.slot is not None else d.get("slot", 0))
                board[k] = d.get("pokemon")
                down.discard(k)
                keys.append(k)
                continue
            if ev.type == E.SWAPPED:         # Ally Switch: names change place
                k, was = (side, ev.slot), (side, d["from"])
                board[k], board[was] = board.get(was), board.get(k)
                acted = {{k: was, was: k}.get(o, o) for o in acted}
                actor = k if actor == was else actor
            elif ev.slot is not None:
                k = (side, ev.slot)
            elif "pokemon" not in d and actor is not None and actor[0] == side:
                k = actor                        # a side-wide effect of a move
            else:
                k = self._guess_key(ev, board, down, acted, actor)
            if ev.type == E.MOVE_USED:
                acted.add(k)
                actor = k
            elif ev.type == E.FAINT:
                down.add(k)
            keys.append(k)
        return keys

    def _guess_key(self, ev, board, down, acted, actor):
        """Pin an event without a slot on a battler by name. Only events
        built outside `BattleEngine.event` get here."""
        if "pokemon" in ev.data:
            self.slot_fallbacks = getattr(self, "slot_fallbacks", 0) + 1
        side, d = ev.side, ev.data
        name = d.get("pokemon")
        cands = [k for k in sorted(board)
                 if k[0] == side and board[k] == name] if name else []
        if len(cands) > 1:                   # two battlers share a name
            cands = [k for k in cands if k not in down] or cands
            if ev.type == E.MOVE_USED:
                cands = [k for k in cands if k not in acted] or cands
            elif actor in cands:
                cands = [actor]
        if cands:
            k = cands[0]
        elif actor is not None and actor[0] == side:
            k = actor                        # "...but it missed!" etc.
        else:
            live = [k for k in sorted(board)
                    if k[0] == side and k not in down]
            k = live[0] if live else (side, 0)
        return k

    # ── command input ────────────────────────────────────────────────
    def _cmd_mon(self):
        """The battler the player is giving a command to."""
        if self.doubles:
            return self.eng.actives(P1)[self.pick_slot]
        return self.eng.active(P1)

    def _doubles_move_actions(self, slot: int) -> list:
        return [a for a in self.eng.legal_actions(P1, slot)
                if isinstance(a, MoveAction)]

    def _live_foe_slots(self) -> list:
        return [i for i, bp in enumerate(self.eng.actives(P2))
                if not bp.fainted]

    def _begin_doubles_turn(self) -> None:
        self.pending_actions = []
        self.pick_slot = -1
        self._next_pick()

    def _next_pick(self) -> None:
        """Move on to the next battler that needs a command; submit the
        turn once every slot has one. Fainted slots (nothing left to
        send in) get a placeholder the engine skips."""
        n = len(self.eng.active_slots[P1])
        self.pick_slot += 1
        while self.pick_slot < n and (self._cmd_mon().fainted
                                      or self.partner and self.pick_slot):
            if self._cmd_mon().fainted:
                self.pending_actions.append(MoveAction("struggle"))
            else:                            # your partner's own decision
                self.pending_actions += self.partner_ai.choose_actions(
                    self.eng, n, slots=[self.pick_slot])
            self.pick_slot += 1
        if self.pick_slot >= n:
            self._submit_doubles()
            return
        self._enter("menu")

    def _commit_doubles(self, action) -> None:
        self.game.audio.play_sfx("confirm")
        self.pending_actions.append(action)
        self._next_pick()

    def _back_doubles(self) -> None:
        """B at a later battler's menu: redo the previous one's command."""
        prev = self.pick_slot - 1
        while prev >= 0 and self.eng.actives(P1)[prev].fainted:
            prev -= 1
        if prev < 0:
            return
        self.pending_actions = self.pending_actions[:prev]
        self.pick_slot = prev
        self._enter("menu")

    def _handle_doubles(self, inp) -> None:
        m = self.mode
        if m == "party":
            self._open_doubles_replacement()
        elif m == "menu":
            items = self._menu_items()
            self._nav(inp, items, columns=2)
            if A in inp.pressed:
                pick = items[self.cursor]
                if pick == "FIGHT":
                    self._enter("moves")
                elif pick == "BAG":
                    from .menus import BagScene
                    self.game.push(BagScene(self.game, battle=self))
                elif pick == "PKMN":
                    self._open_doubles_switch()
                elif pick == "RUN":
                    self._commit_doubles(RunAction())
            elif B in inp.pressed:
                self._back_doubles()
        elif m == "moves":
            acts = self._move_actions()
            self._nav(inp, acts, columns=2)
            if A in inp.pressed and acts:
                self._pick_doubles_move(acts[self.cursor])
            elif B in inp.pressed:
                self._enter("menu")
        elif m == "d_target":
            foes = self._live_foe_slots()
            self._nav(inp, foes, columns=2)
            if A in inp.pressed and foes:
                self._commit_doubles(MoveAction(
                    self._chosen_move, target_slot=foes[self.cursor]))
            elif B in inp.pressed:
                self._enter("moves")

    def _pick_doubles_move(self, action) -> None:
        mid = action.move_id
        mv = (None if mid in ("struggle", "recharge")
              else self.game.data.move(mid))
        foes = self._live_foe_slots()
        if mv is not None and mv.target in _AIMED and not mv.targets_user \
                and len(foes) > 1:
            self._chosen_move = mid
            self.game.audio.play_sfx("confirm")
            self.mode = "d_target"
            self.cursor = 0
            return
        self._commit_doubles(MoveAction(
            mid, target_slot=foes[0] if foes else -1))

    def _doubles_bag_item(self, item_id: str, target: int) -> None:
        """BagScene callback in doubles: the item is this battler's
        command for the turn."""
        item = self.game.data.item(item_id)
        self.game.state.bag[item_id] -= 1
        if item is not None and item.is_ball:
            self.ball_used = item_id
            self._catch_slot = (self._live_foe_slots() or [0])[0]
            self._commit_doubles(CatchAction(item_id))
        else:
            if target < 0:                   # an X item, for this battler
                target = self.eng.active_slots[P1][self.pick_slot]
            self._commit_doubles(ItemAction(item_id, target))

    def _open_doubles_switch(self) -> None:
        from .menus import PartyScene
        slot = self.pick_slot
        self.game.push(PartyScene(
            self.game, purpose="switch", on_pick=self._doubles_switch_pick,
            can_cancel=True, active=self.eng.active_slots[P1][slot],
            prompt=f"Switch {self._cmd_mon().name} for which POKEMON?"))

    def _doubles_switch_pick(self, idx: int):
        mon = self.game.state.party[idx]
        name = mon.nickname or mon.species_id.replace("-", " ").title()
        eng = self.eng
        if mon.egg:
            return "An EGG can't battle!"
        if mon.current_hp <= 0:
            return f"{name} has no energy left to battle!"
        if idx in eng.active_slots[P1]:
            return f"{name} is already in battle!"
        if any(isinstance(a, SwitchAction) and a.party_index == idx
               for a in self.pending_actions):
            return f"{name} is already going in!"
        if not any(isinstance(a, SwitchAction) and a.party_index == idx
                   for a in eng.legal_actions(P1, self.pick_slot)):
            return f"{self._cmd_mon().name} can't be switched out!"
        self.cursors["moves"] = 0
        self._commit_doubles(SwitchAction(idx))
        return None

    def _submit_doubles(self) -> None:
        eng = self.eng
        foe_actions = self.ai.choose_actions(eng, n=len(eng.active_slots[P2]))
        self._note_matchup()
        ev = eng.submit_turn(list(self.pending_actions), foe_actions)
        self.pending_actions = []
        self.pick_slot = 0
        self._enqueue(ev)
        self._award_exp(ev)
        self._auto_replace_foe()
        self.mode = "anim"
        self.cur = None
        self.cursor = 0

    # ── replacements ─────────────────────────────────────────────────
    def _pending_slots(self, side) -> list:
        return sorted(sl for s, sl in (
            t if isinstance(t, tuple) else (t, 0)
            for t in self.eng.pending_replacements) if s == side)

    def _auto_replace_foe_doubles(self) -> None:
        """Trainers send in who comes next: the foe, and a partner."""
        eng = self.eng
        while eng.phase == Phase.WAITING_REPLACEMENT:
            todo = [(P2, s, self.ai) for s in self._pending_slots(P2)]
            if self.partner:
                todo += [(P1, s, self.partner_ai)
                         for s in self._pending_slots(P1) if s]
            if not todo:
                return
            side, slot, ai = todo[0]
            idx = ai.choose_replacement(eng, slot)
            self._replace(side, idx, slot)

    def _open_doubles_replacement(self) -> None:
        from .menus import PartyScene
        if self.game.top is not self:
            return
        slots = self._pending_slots(P1)
        if not slots:
            self._decide()
            return
        self.game.push(PartyScene(
            self.game, purpose="switch", on_pick=self._doubles_replace,
            can_cancel=False, active=self.eng.active_slots[P1][slots[0]],
            prompt="Send out which POKEMON?"))

    def _doubles_replace(self, idx: int):
        eng = self.eng
        mon = self.game.state.party[idx]
        name = mon.nickname or mon.species_id.replace("-", " ").title()
        if mon.egg:
            return "An EGG can't battle!"
        if mon.current_hp <= 0:
            return f"{name} has no energy left to battle!"
        if idx not in eng.bench(P1, (self._pending_slots(P1) or [0])[0]):
            return f"{name} is already in battle!"
        self._pick_doubles_replacement(idx)
        return None

    def _pick_doubles_replacement(self, idx: int) -> None:
        """Send party member `idx` into the player's first empty slot."""
        slots = self._pending_slots(P1)
        if not slots:
            return
        self.cursors["moves"] = 0
        self._replace(P1, idx, slots[0])
        self._auto_replace_foe()
        self.mode = "anim"
        self.cur = None

    # ── trading places (Ally Switch) ─────────────────────────────────
    def _trade_places(self, a, b) -> None:
        """All that is on show at `a` goes to `b`, and the other way."""
        gone = object()
        for table in (self.disp_hp, self.hp_target, self.disp_exp,
                      self.display_mon, self.shown, self.revealed, self.faint,
                      self.flash, self.landed, self.appear, self.bursts):
            was = {b: table.pop(a, gone), a: table.pop(b, gone)}
            table.update((k, v) for k, v in was.items() if v is not gone)
        for banner in self.banners:
            banner["key"] = {a: b, b: a}.get(banner["key"], banner["key"])

    # ── layout ───────────────────────────────────────────────────────
    def _doubles_anchor(self, side, slot):
        """Screen point where a doubles battler's feet rest."""
        spots = battle_fx.DOUBLE_PLATFORMS["player" if side == P1 else "foe"]
        cx, cy = spots[slot][:2]
        a = self.anim
        if a and a.get("type") == "swap" and a["side"][0] == side:
            tx, ty = spots[1 - slot][:2]         # on the way over
            k = anim.swap(a["t"])
            cx, cy = round(cx + (tx - cx) * k), round(cy + (ty - cy) * k)
        return (cx * S, (cy + 2) * S)

    def _doubles_pos(self, side, slot):
        """Top-left of a doubles battler sprite (feet on its platform)."""
        w, h = self._doubles_sprite(side, slot).get_size()
        ax, ay = self._doubles_anchor(side, slot)
        return (ax - w // 2, ay - h)

    def _doubles_sprite(self, side, slot, bp=None):
        bp = bp or self.eng.actives(side)[slot]
        sid, name = self._identity((side, slot), bp)
        dex = getattr(self.game.data.species(sid), "dex", None)
        box = DOUBLE_PLAYER_BOX if side == P1 else DOUBLE_FOE_BOX
        return self.game.assets.battler_fit(sid, name, box,
                                            dex=dex, back=(side == P1))

    _DOUBLE_BOXES = {
        (P2, 0): (6, 4), (P2, 1): (6, 30),
        (P1, 0): (LOGICAL_W // S - 100, 90), (P1, 1): (LOGICAL_W // S - 100, 115),
    }

    def _draw_doubles_info(self, surf) -> None:
        """A compact box per battler: name, status, level and HP bar, on
        your side with numbers and the EXP bar. The foe's stack top left,
        yours right."""
        font = self.game.assets.font
        for key in self._keys():
            if not self.revealed.get(key) or self.faint.get(key, 0) >= 1.0:
                continue
            bp = self.display_mon.get(key) or self._mon(key)
            x, y = self._DOUBLE_BOXES[key]
            rect = pygame.Rect(x * S, y * S, (104 if side_of(key) == P2
                                              else 96) * S, 24 * S)
            choosing = (key == (P1, self.pick_slot)
                        and self.mode in ("menu", "moves", "d_target"))
            draw_panel(surf, rect, PANEL_DARK,
                       (255, 255, 255) if choosing else BOX_BORDER,
                       radius=4 * S)
            level, max_hp, _ = self._grown_to(bp.state)
            lv = f"Lv{level}"
            lw = font.size(lv)[0]
            lx = rect.right - lw - 4 * S
            surf.blit(font.render(lv, True, (220, 236, 255)),
                      (lx, rect.y + 2 * S))
            right = lx - 3 * S
            status = bp.state.status
            bw = status_badge_width(font, status) if status else 0
            if bw:
                right -= bw
                draw_status_badge(surf, font, status, right, rect.y + S)
                right -= 3 * S
            name = fit_text(font, self._identity(key, bp)[1],
                            right - rect.x - 5 * S)
            surf.blit(font.render(name, True, (250, 252, 255)),
                      (rect.x + 5 * S, rect.y + 2 * S))
            hp = self.disp_hp.get(key, bp.current_hp)
            frac = max(0.0, min(1.0, hp / max_hp))
            bar_w = rect.width - 10 * S
            if side_of(key) == P1:
                txt = f"{max(0, int(round(hp)))}/{max_hp}"
                tw = font.size(txt)[0]
                bar_w -= tw + 4 * S
                surf.blit(font.render(txt, True, (228, 244, 255)),
                          (rect.right - tw - 4 * S, rect.y + 13 * S))
            grows = key in self.disp_exp         # yours: the EXP bar below
            y = rect.y + (14 if grows else 16) * S
            ui.draw_bar(surf, pygame.Rect(rect.x + 5 * S, y, bar_w, 4 * S),
                        frac, self._hp_bar_color(key, frac))
            if grows:                            # they share an outline
                ui.draw_bar(surf, pygame.Rect(rect.x + 5 * S, y + 3 * S,
                                              bar_w, 4 * S),
                            self.disp_exp[key], EXP_BLUE)

    def _draw_target_pick(self, surf, rect) -> None:
        font = self.game.assets.font
        surf.blit(font.render("Which POKEMON is the target?", True,
                              (255, 255, 255)), (rect.x + 8 * S, rect.y + 4 * S))
        labels = [self.eng.actives(P2)[i].name for i in self._live_foe_slots()]
        self._draw_grid(surf, pygame.Rect(rect.x, rect.y + 14 * S,
                                          rect.width, rect.height - 14 * S),
                        labels, columns=2)

    def _aimed_key(self):
        """The foe the target cursor is on (it blinks)."""
        if self.mode != "d_target":
            return None
        foes = self._live_foe_slots()
        return (P2, foes[self.cursor % len(foes)]) if foes else None
