"""The overworld bag: pockets, item use, TMs and the move picker
used by PP restores."""
from __future__ import annotations

import pygame

from ...core import evolution, friendship
from ...core.experience import exp_total
from ...core.pokemon import gain_exp
from ..config import (A, B, DOWN, LEFT, LOGICAL_H, LOGICAL_W, RIGHT,
                      SCALE as S, UP)
from ..dialog import (BOX_BORDER, DialogScene, draw_box, draw_panel, fit_text,
                      PANEL_DARK, PANEL_MID, TEXT, wrap_text)
from ..keybinds import SELECT
from ..scene import Scene
from ..ui import draw_backdrop, draw_cursor
from .common import nav_list
from .item_icons import item_icon
from .learn import teach
from .party import PartyScene


def _pocket_of(it) -> str:
    if it is None:
        return "ITEMS"
    if it.is_ball:
        return "BALLS"
    return {"medicine": "MEDICINE", "berries": "BERRIES", "battle": "BATTLE",
            "machines": "TMs", "key": "KEY"}.get(it.pocket, "ITEMS")


# Bag pockets: (label, accent colour, filter_fn(ItemData, item_id) -> bool)
_POCKETS = [
    (name, color, (lambda it, _, n=name: _pocket_of(it) == n))
    for name, color in (("ITEMS", (196, 140, 72)), ("MEDICINE", (88, 176, 120)),
                        ("BALLS", (216, 72, 72)), ("BERRIES", (200, 96, 160)),
                        ("BATTLE", (232, 176, 56)), ("TMs", (96, 128, 216)),
                        ("KEY", (150, 150, 170)))
]
# The battle bag only shows what can be used mid-fight.
_BATTLE_POCKETS = [p for p in _POCKETS
                   if p[0] in ("MEDICINE", "BALLS", "BATTLE", "BERRIES")]


def battle_usable(it) -> bool:
    return it is not None and bool(it.is_ball or it.heal or it.cures
                                   or it.revive or it.stages or it.crit
                                   or it.guard)


def has_effect(it, mon) -> bool:
    """Would a heal / cure / revive item do anything for `mon`?"""
    if mon.egg:
        return False
    if it.revive:
        return mon.current_hp <= 0
    if mon.current_hp <= 0:
        return False
    if it.heal and mon.current_hp < mon.max_hp:
        return True
    return bool(it.cures and mon.status
                and ("all" in it.cures or mon.status in it.cures))


def _mon_name(mon) -> str:
    return mon.nickname or mon.species_id.replace("-", " ").title()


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


def _move_or_none(data, move_id):
    try:
        return data.move(move_id) if move_id else None
    except Exception:                          # not in the move data
        return None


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
    """The bag: pockets of items with icons, a detail card and a
    full-screen party picker for anything used on a Pokemon.

    `battle` is the BattleScene when opened mid-fight: only usable
    pockets show, and the chosen item (and target) goes back to it."""
    translucent = False

    def __init__(self, game, battle=None):
        super().__init__(game)
        self.battle = battle
        self.pockets = _BATTLE_POCKETS if battle is not None else _POCKETS
        self.cursor = 0
        self.note = ""
        self.t = 0
        # open on the first pocket that holds something
        self.pocket = 0
        for i in range(len(self.pockets)):
            self.pocket = i
            if self.items():
                break
        else:
            self.pocket = 0

    def items(self, pocket: int | None = None) -> list:
        _, _, filt = self.pockets[self.pocket if pocket is None else pocket]
        out = []
        for k, v in sorted(self.game.state.bag.items()):
            if v <= 0:
                continue
            it = self.game.data.item(k)
            if not filt(it, k):
                continue
            if self.battle is not None and not battle_usable(it):
                continue
            out.append((k, v))
        return out

    def _item_needs_target(self, item_id, it) -> bool:
        """True if the item needs a party-member target before use."""
        if it is None:
            return False
        if it.heal or it.cures or it.revive:
            return True
        if item_id in _VITAMIN_STAT or item_id == "rare-candy":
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

    def update(self) -> None:
        self.t += 1

    def _label(self, item_id, it) -> str:
        """Display name: TMs read 'TM26 Earthquake'."""
        if it is None:
            return item_id.replace("-", " ").title()
        if it.pocket == "machines":
            mv = _move_or_none(self.game.data, _tm_move_id(it))
            return f"{it.name.upper()} {mv.name}" if mv else it.name.upper()
        return it.name

    def handle(self, inp) -> None:
        n = len(self.pockets)
        for key, step in ((LEFT, -1), (RIGHT, 1)):
            if key in inp.pressed:
                self.pocket = (self.pocket + step) % n
                self.cursor = 0
                self.note = ""
                self.game.audio.play_sfx("menu_move")
        before = self.cursor
        nav_list(self, inp, len(self.items()))
        if self.cursor != before:
            self.note = ""
        if B in inp.pressed:
            self.game.audio.play_sfx("menu_back")
            self.game.pop()
        elif SELECT in inp.pressed and self.items() and self.battle is None:
            self._register(self.items()[min(self.cursor,
                                            len(self.items()) - 1)][0])
        elif A in inp.pressed and self.items():
            item_id = self.items()[min(self.cursor, len(self.items()) - 1)][0]
            it = self.game.data.item(item_id)
            if self.battle is not None:
                self._battle_choose(item_id, it)
            elif self._item_needs_target(item_id, it):
                self._pick_target(item_id, it, self._use_on)
            elif self._field_use(item_id, it):
                pass
            elif it is not None and it.holdable:
                self._pick_target(item_id, it, self._give_to,
                                  verb="Give")
            else:
                self.note = "There's no use for that right now."

    def _register(self, item_id) -> None:
        """SELECT on a key item: use it from the field with SELECT."""
        it, st = self.game.data.item(item_id), self.game.state
        if it is None or it.pocket != "key":
            return
        if st.registered == item_id:
            st.registered = ""
            self.note = f"{it.name} is no longer registered."
        else:
            st.registered = item_id
            self.note = f"{it.name} registered: press Select to use it."
        self.game.audio.play_sfx("menu_select")

    # ── choosing a target ────────────────────────────────────────────
    def _pick_target(self, item_id, it, then, verb="Use") -> None:
        name = self._label(item_id, it)
        tag = None
        if it is not None and it.pocket == "machines":
            move = _tm_move_id(it)

            def tag(mon, move=move):
                sp = self.game.data.species(mon.species_id)
                ok = sp is not None and move in sp.learnset.get("machine", [])
                return (("ABLE", (140, 230, 140)) if ok
                        else ("NOT ABLE", (230, 140, 140)))
        elif verb == "Give":
            def tag(mon):
                if not mon.held_item:
                    return None
                held = self.game.data.item(mon.held_item)
                return (held.name if held else mon.held_item,
                        (240, 200, 120))
        active = None
        if self.battle is not None:
            active = self.battle.eng.active_idx.get("p1")
        if verb == "Give":
            prompt = f"Give the {name} to which POKEMON?"
        elif it is not None and it.pocket == "machines":
            mv = _move_or_none(self.game.data, _tm_move_id(it))
            prompt = f"Teach {mv.name if mv else name} to which POKEMON?"
        else:
            prompt = f"Use the {name} on which POKEMON?"
        self.game.push(PartyScene(
            self.game, purpose="item", prompt=prompt, tag=tag, active=active,
            on_pick=lambda idx: then(item_id, idx)))

    def _use_on(self, item_id, idx):
        """Field use on party slot `idx`; result for the party picker."""
        st = self.game.state
        mon = st.party[idx]
        if mon.egg:
            return "It won't have any effect on an EGG."
        had = st.bag.get(item_id, 0)
        depth = len(self.game.scenes)
        self.note = ""
        self._dispatch(item_id, mon)
        if len(self.game.scenes) > depth:     # move picker / evolution
            return ""
        if st.bag.get(item_id, 0) < had:
            return ("done", self.note or "Used it!")
        return self.note or "It won't have any effect."

    def _give_to(self, item_id, idx):
        st = self.game.state
        mon = st.party[idx]
        if mon.egg:
            return "An EGG can't hold an item."
        it = self.game.data.item(item_id)
        name = it.name if it else item_id
        if mon.held_item:
            st.bag[mon.held_item] = st.bag.get(mon.held_item, 0) + 1
        st.bag[item_id] = st.bag.get(item_id, 0) - 1
        mon.held_item = item_id
        self.game.audio.play_sfx("confirm")
        return ("done", f"{_mon_name(mon)} is now holding the {name}.")

    # ── battle ───────────────────────────────────────────────────────
    def _battle_choose(self, item_id, it) -> None:
        bs = self.battle
        if it is None or not battle_usable(it):
            self.note = "That can't be used now."
        elif it.is_ball:
            if not bs.eng.wild:
                self.note = "You can't catch another trainer's POKEMON!"
            elif sum(not bp.fainted for bp in bs.eng.actives("p2")) > 1:
                self.note = "You can't aim with two of them about!"
            else:
                self.game.pop()
                bs.use_bag_item(item_id, -1)
        elif it.heal or it.cures or it.revive:
            self._pick_target(item_id, it, self._battle_target)
        else:                                  # X items act on the battler
            self.game.pop()
            bs.use_bag_item(item_id, -1)

    def _battle_target(self, item_id, idx):
        mon = self.game.state.party[idx]
        it = self.game.data.item(item_id)
        if not has_effect(it, mon):
            return "It won't have any effect."
        self.game.pop()                        # the party picker
        self.game.pop()                        # the bag
        self.battle.use_bag_item(item_id, idx)
        return None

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
        if item_id == "rare-candy":
            self._apply_candy(item_id, mon)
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
            self._teach_machine(item_id, it, mon)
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
        if item_id in ("bicycle", "mach-bike", "acro-bike"):
            ow = self.game.overworld()
            self.note = ow.toggle_bike() if ow else "You can't cycle here."
            if not self.note:                  # straight off, or on foot
                while self.game.top is not ow:
                    self.game.pop()
            return True
        if item_id == "poke-radar":
            ow = self.game.overworld()
            self.note = ow.wild.use_radar() if ow else "It can't be used here."
            if not self.note:
                while self.game.top is not ow:
                    self.game.pop()
            return True
        if item_id == "vs-seeker":
            ow = self.game.overworld()
            self.note = ow.rematches.seek() if ow else "It can't be used here."
            if not self.note:
                while self.game.top is not ow:
                    self.game.pop()
            return True
        if item_id == "town-map":
            from .townmap import TownMapScene
            if TownMapScene.can_show(self.game):
                self.game.push(TownMapScene(self.game))
            else:
                self.note = "There is no map of this place."
            return True
        if item_id in ("dowsing-machine", "itemfinder"):
            ow = self.game.overworld()
            self.note = ow.dowse() if ow else "There's no response."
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
            if item_id in friendship.EVENTS:        # bitter herbs
                friendship.change(mon, item_id)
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
        friendship.change(mon, "vitamin")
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
        if current <= 0 and mon.friendship >= 255:
            self.note = "It won't have any effect."
            return
        evs[stat] = max(0, current - 10)
        friendship.change(mon, "ev_berry")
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

    def _apply_candy(self, item_id, mon) -> None:
        """Rare Candy: one level, with its moves and evolution."""
        if mon.level >= 100:
            self.note = "It won't have any effect."
            return
        game = self.game
        need = exp_total(mon.species.growth_rate, mon.level + 1) - mon.exp
        res = gain_exp(mon, game.data, need, game.surroundings())
        if mon.current_hp <= 0:                 # it wakes a fainted one too
            mon.current_hp = 1
        game.state.bag[item_id] -= 1
        self.note = f"{mon.name} grew to Lv{mon.level}!"
        due = list(res["full_moves"])
        lines = [self.note] + [f"{mon.name} learned {game.data.move(m).name}!"
                               for m in res["moves"]]

        def after(_=None):
            if due:
                teach(game, mon, due.pop(0), after, ask=True)
            elif res["evolution"] and game.feature("evolution"):
                from ..evolution import EvolutionScene
                game.push(EvolutionScene(game, mon, res["evolution"]))
        game.audio.play_sfx("level_up")
        game.push(DialogScene(game, lines, on_close=after))

    def _teach_machine(self, item_id, it, mon) -> None:
        """TM / HM: teach its move, using it up if the game's TMs break."""
        move = _tm_move_id(it)
        if _move_or_none(self.game.data, move) is None:
            self.note = "Unknown TM move."
        elif move not in mon.species.learnset.get("machine", []):
            self.note = f"{mon.name} can't learn that move!"
        else:
            def done(learned):
                if learned:
                    friendship.change(mon, "tm")
                    if item_id.startswith("tm") and not self.game.setting(
                            "reusable_tms", True):
                        self.game.state.bag[item_id] -= 1
            teach(self.game, mon, move, done)

    def _apply_stone(self, item_id, it, mon) -> None:
        """Evolution stone: trigger EvolutionScene if applicable."""
        if mon.current_hp <= 0:
            self.note = "That Pokémon has fainted."
            return
        target_species = evolution.by_item(mon, item_id,
                                           self.game.surroundings())
        if target_species is None:
            self.note = f"It won't have any effect on {mon.nickname or mon.species_id.title()}."
            return
        from ..evolution import EvolutionScene
        self.game.state.bag[item_id] -= 1
        self.game.push(EvolutionScene(self.game, mon, target_species,
                                      can_cancel=False))
        self.note = ""

    def draw(self, surf) -> None:
        font = self.game.assets.font
        big = self.game.assets.font_big
        FH = font.get_height()
        items = self.items()
        label, accent, _ = self.pockets[self.pocket]
        draw_backdrop(surf, self.t)
        M, GAP = 6 * S, 4 * S

        # ── pocket bar: arrows, pocket name, one tab per pocket ───────
        bar = pygame.Rect(M, M, LOGICAL_W - 2 * M, 24 * S)
        draw_panel(surf, bar, PANEL_DARK, BOX_BORDER)
        tab_w = 14 * S
        tabs_w = len(self.pockets) * (tab_w + 2 * S) - 2 * S
        tx0 = bar.right - 8 * S - tabs_w
        for i, (_, col, _) in enumerate(self.pockets):
            r = pygame.Rect(tx0 + i * (tab_w + 2 * S), bar.y + 5 * S,
                            tab_w, bar.height - 10 * S)
            on = i == self.pocket
            empty = not self.items(i)
            fill = col if on else tuple(c // (4 if empty else 2) for c in col)
            draw_panel(surf, r, fill, (250, 250, 255) if on else None,
                       radius=2 * S)
        name = big.render(label, True, (255, 255, 255))
        nx = bar.x + 18 * S
        surf.blit(name, (nx, bar.centery - name.get_height() // 2))
        bob = (self.t // 15) % 2 * S              # the arrows nudge outwards
        cy, a = bar.centery, 4 * S
        lx = bar.x + 7 * S - bob
        pygame.draw.polygon(surf, accent, [(lx, cy), (lx + a, cy - a), (lx + a, cy + a)])
        rx = nx + name.get_width() + 6 * S + bob
        pygame.draw.polygon(surf, accent, [(rx + a, cy), (rx, cy - a), (rx, cy + a)])

        foot_h = 26 * S
        top = bar.bottom + GAP
        body_h = LOGICAL_H - M - foot_h - GAP - top

        # ── detail card (left) ─────────────────────────────────────────
        dw = 108 * S
        card = pygame.Rect(M, top, dw, body_h)
        draw_panel(surf, card, PANEL_MID, accent)
        sel = items[min(self.cursor, len(items) - 1)] if items else None
        if sel:
            k, qty = sel
            it = self.game.data.item(k)
            well = pygame.Rect(card.x + 6 * S, card.y + 6 * S,
                               card.width - 12 * S, 34 * S)
            draw_panel(surf, well, tuple(c // 4 for c in accent),
                       tuple(c // 2 for c in accent), radius=2 * S)
            icon = item_icon(self.game.data, k, 24 * S)
            hop = -S if (self.t // 20) % 2 else 0
            surf.blit(icon, icon.get_rect(center=(well.centerx,
                                                  well.centery + hop)))
            y = well.bottom + 5 * S
            iname = self._label(k, it)
            surf.blit(font.render(fit_text(font, iname, card.width - 12 * S),
                                  True, (255, 255, 255)), (card.x + 6 * S, y))
            y += FH + 2 * S
            surf.blit(font.render(f"In bag: {qty}", True, (180, 200, 230)),
                      (card.x + 6 * S, y))
            y += FH + 4 * S
            desc = (it.short_effect if it and it.short_effect
                    else "No description.")
            lines = wrap_text(font, desc, card.width - 12 * S)
            room = max(0, (card.bottom - 4 * S - y) // (FH + S))
            for line in lines[:room]:
                surf.blit(font.render(line, True, (212, 228, 250)),
                          (card.x + 6 * S, y))
                y += FH + S
        else:
            msg = "Nothing here."
            surf.blit(font.render(msg, True, (170, 185, 210)),
                      (card.centerx - font.size(msg)[0] // 2,
                       card.centery - FH // 2))

        # ── item list (right) ──────────────────────────────────────────
        lst = pygame.Rect(card.right + GAP, top,
                          LOGICAL_W - M - card.right - GAP, body_h)
        draw_panel(surf, lst, PANEL_DARK, BOX_BORDER)
        row_h = 18 * S
        avail = max(1, (lst.height - 6 * S) // row_h)
        first = (0 if len(items) <= avail
                 else max(0, min(self.cursor - avail // 2,
                                 len(items) - avail)))
        for ri, idx in enumerate(range(first, min(first + avail, len(items)))):
            k, v = items[idx]
            row = pygame.Rect(lst.x + 3 * S, lst.y + 3 * S + ri * row_h,
                              lst.width - 6 * S, row_h - 2 * S)
            on = idx == self.cursor
            if on:
                draw_panel(surf, row, (52, 72, 118), (248, 248, 255),
                           radius=2 * S)
            icon = item_icon(self.game.data, k, 12 * S)
            surf.blit(icon, (row.x + 3 * S, row.centery - icon.get_height() // 2))
            it = self.game.data.item(k)
            nm = self._label(k, it)
            qty = f"x{v}"
            qw = font.size(qty)[0]
            nx = row.x + 18 * S
            surf.blit(font.render(fit_text(font, nm, row.right - qw - 10 * S - nx),
                                  True, (255, 255, 255) if on else (220, 232, 250)),
                      (nx, row.centery - FH // 2))
            surf.blit(font.render(qty, True, (190, 210, 240)),
                      (row.right - qw - 5 * S, row.centery - FH // 2))
        if first > 0:
            pygame.draw.polygon(surf, accent, [(lst.centerx, lst.y + S),
                                               (lst.centerx - 3 * S, lst.y + 4 * S),
                                               (lst.centerx + 3 * S, lst.y + 4 * S)])
        if first + avail < len(items):
            b = lst.bottom - S
            pygame.draw.polygon(surf, accent, [(lst.centerx, b),
                                               (lst.centerx - 3 * S, b - 3 * S),
                                               (lst.centerx + 3 * S, b - 3 * S)])

        # ── footer, like the party screen ──────────────────────────────
        foot = pygame.Rect(M, LOGICAL_H - M - foot_h, LOGICAL_W - 2 * M, foot_h)
        draw_panel(surf, foot, PANEL_DARK, BOX_BORDER)
        hint = self.note or ("Use which item?" if self.battle is not None
                             else "Choose an item.")
        keys = "< > pocket   A: use   B: back"
        kw = font.size(keys)[0]
        surf.blit(font.render(fit_text(font, hint, foot.width - kw - 24 * S),
                              True, (235, 242, 255)),
                  (foot.x + 8 * S, foot.centery - FH // 2))
        surf.blit(font.render(keys, True, (150, 170, 205)),
                  (foot.right - kw - 8 * S, foot.centery - FH // 2))


class _MovePickerScene(Scene):
    """Sub-scene for picking a move slot for PP items."""
    translucent = True

    def __init__(self, game, item_id: str, mon):
        super().__init__(game)
        self.item_id = item_id
        self.mon = mon
        self.cursor = 0
        self.note = ""
        it = game.data.item(item_id)
        self._it = it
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
            if self._is_pp_up:
                self._apply_pp_up(slot)
            elif self._is_ether:
                self._apply_ether(slot)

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
        header = "Which move?"
        surf.blit(font.render(header, True, TEXT),
                  (rect.x + 8 * S, rect.y + 32 * S))
        for i, slot in enumerate(self.mon.moves):
            y = rect.y + 46 * S + i * 14 * S
            mv = self.game.data.move(slot.move_id)
            mv_name = mv.name if mv else slot.move_id
            if i == self.cursor:
                draw_cursor(surf, rect.x + 6 * S + 7 * S, y + font.get_height() // 2, TEXT)
            pp_txt = f"  {slot.pp}/{slot.pp_max}"
            surf.blit(font.render(f" {mv_name}{pp_txt}", True, TEXT),
                      (rect.x + 16 * S, y))
        if self.note:
            nrect = pygame.Rect(4 * S, LOGICAL_H - 24 * S,
                                LOGICAL_W - 8 * S, 20 * S)
            draw_box(surf, nrect)
            surf.blit(font.render(self.note, True, TEXT),
                      (nrect.x + 6 * S, nrect.y + 5 * S))
