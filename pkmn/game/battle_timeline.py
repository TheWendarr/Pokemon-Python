"""Builds and plays the battle's step timeline: engine events become
timed text, HP, faint, throw, catch, EXP and level-up steps."""
from __future__ import annotations

import random

from ..battle.engine import Phase
from ..battle.events import E
from ..battle.state import P1, P2
from ..cli.battle_demo import format_event
from ..core import evolution, friendship, pokerus
from ..core.breeding import POWER_ITEMS
from ..core.ids import Status, Volatile
from ..core.experience import battle_exp, exp_total
from ..core.pokemon import MoveSlot, gain_exp, moves_due
from . import anim, field_abilities, seals
from .battle_doubles import side_of
from .battle_fx import fx_timing
from .battle_timing import (CATCH_BREAK_DUR, CATCH_CLICK_DUR,
                            CATCH_SHAKE_DUR, CATCH_THROW_DUR, EXP_FILL_DUR,
                            FAINT_DUR, FLASH_DUR, FX_STEP_DUR, HP_LERP,
                            HP_SNAP, INTRO_DUR, LEVELUP_DUR, LUNGE_DUR,
                            LUNGE_HIT, THROW_ARC, THROW_DUR)
from .config import LOGICAL_W, SCALE as S

TRAINER_SLIDE_DUR = 16   # frames for trainer art to leave / come back
BANNER_SIZE_DUR = 14     # frames for its banner to shrink away / open
from .dialog import fill_text, wrap_chunks, wrap_text

# Sheet animation played on a battler for each status condition.
STATUS_FX = {Status.BURN: "burn", Status.POISON: "poison_bubbles",
             Status.TOXIC: "poison_bubbles", Status.PARALYSIS: "para_sparks",
             Status.SLEEP: "sleep_z", Status.FREEZE: "ice_glint",
             Volatile.CONFUSION: "confusion", Volatile.CURSE: "cloud_dark"}
EVENT_FX = {E.ASLEEP: "sleep_z", E.FROZEN: "ice_glint",
            E.FULLY_PARALYZED: "para_sparks", E.CONFUSED: "confusion"}


_AIM_EVENTS = (E.DAMAGE, E.STATUS_APPLIED, E.STAT_CHANGE, E.MOVE_IMMUNE,
               E.PROTECTED, E.CONFUSED, E.LEECH_SEED, E.TRAPPED)


def _move_outcome(events, keys, i) -> dict:
    """Look ahead from the MOVE_USED at events[i] (up to the next move) to
    see whether it missed, landed or crit, which battlers it hit and who
    it was aimed at, so the effect can show it. `keys` holds each
    event's battler key (a side in singles, (side, slot) in doubles)."""
    me = keys[i]
    out = {"miss": False, "hit": False, "crit": False, "hits": [],
           "target": None, "super": False, "immune": False, "nhits": 1,
           "kind": None, "status": None}
    count: dict = {}
    for ev, k in zip(events[i + 1:], keys[i + 1:]):
        if ev.type == E.MOVE_USED:
            break
        d = ev.data
        if ev.type == E.MOVE_MISSED:
            out["miss"] = True
        elif ev.type == E.MOVE_IMMUNE:
            out["immune"] = True
        elif ev.type == E.DAMAGE and k is not None and k != me:
            out["hit"] = True
            out["crit"] = out["crit"] or bool(d.get("crit"))
            out["super"] = out["super"] or d.get("effectiveness", 1.0) > 1
            if k not in out["hits"]:
                out["hits"].append(k)
            count[k] = count.get(k, 0) + 1
        if out["kind"] is None:                 # what a status move does
            out["kind"] = _status_kind(ev, k, me)
            if out["kind"] == "inflict":
                out["status"] = d.get("status")
        if (out["target"] is None and k is not None and k != me
                and ev.type in _AIM_EVENTS):
            out["target"] = k
    out["nhits"] = max(count.values(), default=1)
    return out


def _status_kind(ev, k, me):
    """docs/ANIMATIONS.md 2.3: which status-move effect an event shows."""
    t, d = ev.type, ev.data
    if t == E.STAT_CHANGE and d.get("change"):
        return "boost" if d["change"] > 0 and k == me else (
            "drop" if d["change"] < 0 and k != me else None)
    if t == E.STATUS_APPLIED and k != me:
        return "inflict"
    if t == E.HEAL and k == me:
        return "heal"
    if t == E.PROTECTED and d.get("setup"):
        return "protect"
    if t == E.WEATHER_START:
        return "weather"
    return None


# Money lost on whiting out, per level of the party's highest, by badges.
WHITEOUT_PAY = (8, 16, 24, 36, 48, 60, 80, 100, 120)


def whiteout_loss(game) -> int:
    """What a lost battle costs, with the setting `whiteout_loss`."""
    st = game.state
    if not game.setting("whiteout_loss", False):
        return 0
    top = max((m.level for m in st.party if not m.egg), default=0)
    pay = WHITEOUT_PAY[min(len(st.badges), len(WHITEOUT_PAY) - 1)]
    return min(max(0, st.money), top * pay)


class TimelineMixin:
    """Turn the engine's events into timed steps and play them in order."""

    # ── building the timeline ────────────────────────────────────────
    def _say(self, text: str, anim=None) -> None:
        """Wrap a string into one or more text steps (the lunge anim, if
        any, rides only the first page)."""
        if not text:
            return
        for i, lines in enumerate(wrap_chunks(self.game.assets.font,
                                              text.strip(), LOGICAL_W - 28 * S)):
            self.steps.append({"kind": "text", "lines": lines,
                               "anim": anim if i == 0 else None})

    def _say_page(self, lines, anim=None) -> None:
        self.steps.append({"kind": "text", "lines": list(lines), "anim": anim})

    def _say_first(self, *texts) -> None:
        """Say `texts` before whatever the timeline still holds."""
        rest, self.steps = self.steps, []
        for text in texts:
            self._say(text)
        self.steps += rest

    def _fx_step(self, side, name) -> None:
        if side is not None and name:
            self.steps.append({"kind": "fx", "side": side, "name": name})

    def _enqueue(self, events) -> None:
        keys = self._event_keys(events)
        self._ev_keys.update({id(ev): k for ev, k in zip(events, keys)})
        for i, ev in enumerate(events):
            # `side` is the battler key the event is about: a side in
            # singles, a (side, slot) pair in doubles.
            t, d, side = ev.type, ev.data, keys[i]
            if t in (E.TURN_START, E.BATTLE_END):
                continue
            if t == E.MOVE_USED:
                fx = {"type": d.get("type", "normal"),
                      "category": d.get("category", "physical"),
                      "self": bool(d.get("self")),
                      "seed": len(self.steps),
                      "sheets": self._move_sheets(d.get("move_id")),
                      **_move_outcome(events, keys, i)}
                self._say(format_event(ev), anim=("lunge", side, fx))
            elif t == E.SWITCH_OUT:
                self._say(format_event(ev))
                if side is not None:
                    self.steps.append({"kind": "recall", "side": side})
            elif t == E.SWAPPED:
                self.steps.append({"kind": "swap", "side": side})
                self._say(format_event(ev))
            elif t in (E.ABILITY, E.ITEM_HELD):
                if side is not None:
                    self.steps.append({"kind": "banner", "side": side,
                                       "ability": d.get("ability"),
                                       "item": d.get("item"),
                                       "looks": d.get("looks"),
                                       "name": d.get("pokemon")})
                self._say(format_event(ev))
            elif t in (E.WEATHER_START, E.WEATHER_DAMAGE, E.WEATHER_END):
                if t == E.WEATHER_END:
                    self.steps.append({"kind": "sky", "weather": None})
                elif t == E.WEATHER_START:
                    self.steps.append({"kind": "sky", "weather": d.get("weather")})
                    self.steps.append({"kind": "gust"})
                elif not self._gusted:
                    self.steps.append({"kind": "gust"})
                    self._gusted = True
                self._say(format_event(ev))
                if "remaining_hp" in d and side is not None:
                    self.steps.append({"kind": "hp", "side": side,
                                       "to": d["remaining_hp"]})
            elif t in (E.STATUS_APPLIED, E.STATUS_DAMAGE):
                self._fx_step(side, STATUS_FX.get(d.get("status")))
                self._say(format_event(ev))
                if "remaining_hp" in d and side is not None:
                    self.steps.append({"kind": "hp", "side": side,
                                       "to": d["remaining_hp"]})
            elif t in EVENT_FX:
                if t != E.CONFUSED or d.get("start", True) is not False:
                    self._fx_step(side, EVENT_FX[t])
                self._say(format_event(ev))
            elif t == E.STAT_CHANGE:
                ch = d.get("change", 0)
                if ch:
                    self._fx_step(side, "stat_up" if ch > 0 else "stat_down")
                self._say(format_event(ev))
            elif t == E.HEAL:
                self._fx_step(side, "heal")
                self._say(format_event(ev))
                if "remaining_hp" in d and side is not None:
                    self.steps.append({"kind": "hp", "side": side,
                                       "to": d["remaining_hp"]})
            elif t == E.DAMAGE:
                self.steps.append({"kind": "hp", "side": side,
                                   "to": d["remaining_hp"]})
                extra = []
                if d.get("crit"):
                    extra.append("A critical hit!")
                eff = d.get("effectiveness", 1.0)
                if eff > 1:
                    extra.append("It's super effective!")
                elif 0 < eff < 1:
                    extra.append("It's not very effective...")
                if extra:
                    self._say_page([" ".join(extra)])
            elif t == E.FAINT:
                self.steps.append({"kind": "faint", "side": side, "sfx": "faint"})
                self._say(format_event(ev))
            elif t == E.SEND_IN:
                name = d.get("pokemon", "")
                pi = d.get("party_index")
                mon = (self.eng.parties[side_of(side)][pi]
                       if pi is not None else self._mon(side))
                step = {"side": side, "mon": mon, "hp": d.get("hp"),
                        "cry": self._cry_for(mon, d.get("looks")),
                        "looks": d.get("looks"), "name": name or mon.name}
                if side_of(side) == P1:              # player throws a ball
                    who = self.eng.owners.get(P1)
                    self._say(f"{self.partner['name']} sent out {name}!"
                              if who and pi is not None and who[pi]
                              else f"Go {name}!")
                    self.steps.append({"kind": "throw", **step})
                elif self.wild:                      # wild foe just appears
                    self.steps.append({"kind": "appear", **step})
                    self._say(f"A wild {name} appeared!")
                else:                                # trainer sends a ball
                    if self.last_music and d.get("bench") == 0:
                        self.steps.append({"kind": "music",
                                           "name": self.last_music})
                    self._say(f"{name} was sent out!")
                    self.steps.append({"kind": "throw", **step})
            elif t == E.CATCH_ATTEMPT:
                self._say(format_event(ev))          # "Threw a Ball at X!"
                self.steps.append({"kind": "catch_throw", "sfx": "ball_throw"})
            elif t == E.CATCH_SHAKE:
                self.steps.append({"kind": "catch_shake", "sfx": "ball_shake"})
            elif t == E.CATCH_SUCCESS:
                self.steps.append({"kind": "catch_click", "sfx": "ball_click"})
                self._say(format_event(ev))          # "Gotcha! X was caught!"
            elif t == E.CATCH_FAIL:
                self.steps.append({"kind": "catch_break", "sfx": "ball_break"})
                self._say(format_event(ev))          # "It broke free!"
            elif "remaining_hp" in d and side is not None:
                self._say(format_event(ev))
                self.steps.append({"kind": "hp", "side": side,
                                   "to": d["remaining_hp"]})
            else:
                self._say(format_event(ev))

    last_music = None        # song for a trainer's last Pokemon
    _gusted = False          # one gust per end-of-turn weather damage

    def _move_sheets(self, move_id):
        """The move's own effect sheets (move data `fx`, 2.5), or None."""
        if not move_id:
            return None
        own = (self.game.manifest.get("move_fx") or {}).get(move_id)
        if own:                                   # game.json move_fx wins
            from ..data.models import _move_fx
            return _move_fx(own)
        try:
            return getattr(self.game.data.move(move_id), "fx", None)
        except (KeyError, ValueError, AttributeError):
            return None

    @staticmethod
    def _hold(lines) -> int:
        # linger ~2s (longer for longer text); always A/B-skippable
        return max(110, min(190, 40 + sum(len(s) for s in lines) * 2))

    @staticmethod
    def _exp_frac(st) -> float:
        """EXP bar fill fraction (0–1) for the given PokemonState."""
        if st.level >= 100:
            return 1.0
        exp_at  = exp_total(st.species.growth_rate, st.level)
        exp_nxt = exp_total(st.species.growth_rate, st.level + 1)
        return max(0.0, min(1.0, (st.exp - exp_at) / max(1, exp_nxt - exp_at)))

    def _enqueue_intro(self, trainer_name: str | None = None) -> None:
        """Build the battle intro in the correct visual order:
        trainer text → foe sends out → player sends out → entry effects."""
        events = self.eng._start_events
        p2_sendins = [e for e in events if e.type == E.SEND_IN and e.side == P2]
        p1_sendins = [e for e in events if e.type == E.SEND_IN and e.side == P1]
        others = [e for e in events
                  if e.type not in (E.BATTLE_START, E.SEND_IN)]
        if trainer_name:
            self._say(f"{trainer_name} wants to battle!")
            if getattr(self, "banner_art", None) is not None:
                self.steps[-1]["wait"] = True    # until A or B is pressed
        if getattr(self, "portrait", None) is not None:
            self.steps.append({"kind": "trainer_slide", "to": 1.0})
            if getattr(self, "banner_art", None) is not None:
                self.steps.append({"kind": "banner_size", "to": 0.0})
        self._enqueue(p2_sendins)   # foe comes out first (trainer throws / wild appears)
        self._enqueue(p1_sendins)   # player sends out second
        self._enqueue(others)       # entry ability/weather effects after both are on field

    # ── turn submission ──────────────────────────────────────────────
    def _submit(self, action) -> None:
        self._note_matchup()
        ev = self.eng.submit_turn(action, self.ai.choose_action(self.eng))
        self._gusted = False
        self._enqueue(ev)
        self._award_exp(ev)
        self._auto_replace_foe()
        self.mode = "anim"
        self.cur = None
        self.cursor = 0

    def _note_matchup(self) -> None:
        """Remember who has faced each foe: they share its EXP."""
        mine = [bp.state for bp in self.eng.actives(P1) if not bp.fainted]
        if self.leader:
            for m in mine:
                if m in self.game.state.party and not any(
                        m is s for seen in self._faced.values() for s in seen):
                    friendship.change(m, "leader")
        for foe in self.eng.actives(P2):
            seen = self._faced.setdefault(id(foe.state), [])
            seen += [m for m in mine if not any(m is s for s in seen)]

    def _award_exp(self, events) -> None:
        self._note_matchup()
        for ev in events:
            if ev.type == E.FAINT and ev.side == P1:
                self._own_faint(self._mon(self._ev_keys.get(id(ev), P1)).state)
        if not self.game.feature("experience"):
            return
        for ev in events:
            if ev.type == E.FAINT and ev.side == P2:
                foe = self._mon(self._ev_keys.get(id(ev), P2))
                for mon, amount in self._exp_shares(foe.state):
                    self._give_exp(mon, amount, foe.state)

    def _own_faint(self, mon) -> None:
        top = max(bp.level for bp in self.eng.actives(P2))
        friendship.change(mon, "faint_outclassed" if top - mon.level >= 30
                          else "faint")

    def _exp_shares(self, foe) -> list[tuple]:
        """(creature, EXP) for everyone a fallen foe rewards. The battlers
        still standing earn it, or with `exp_split` everyone who faced the
        foe and still stands, sharing it out. Exp. Share holders take half
        between them; one that fought too gets both parts."""
        game, party = self.game, self.game.state.party
        up = [bp.state for bp in self.eng.actives(P1) if not bp.fainted]
        split = bool(game.setting("exp_split", False))
        if split:
            faced = self._faced.get(id(foe), up)
            fought = [m for m in party if m.current_hp > 0
                      and any(m is f for f in faced)]
        else:
            fought = up
        holders = [m for m in party
                   if m.held_item == "exp-share" and m.current_hp > 0]
        flat = game.setting("exp_formula", "scaled") == "flat"

        def part(m, among: int) -> int:
            return battle_exp(foe.species.base_experience, foe.level,
                              trainer=not self.wild,
                              winner_level=None if flat else m.level,
                              participants=among)

        half = 2 if holders else 1
        out = []
        for m in party:
            got = 0
            if any(m is f for f in fought):
                got += part(m, half * (len(fought) if split else 1))
            if any(m is h for h in holders):
                got += part(m, 2 * len(holders))
            if not got:
                continue
            if m.ot:                               # traded: learns faster
                got = got * 3 // 2
            if m.held_item == "lucky-egg":
                got = got * 3 // 2
            out.append((m, got))
        # whoever is out on the field first, then the rest in party order
        return sorted(out, key=lambda p: not any(p[0] is u for u in up))

    def _give_exp(self, st, amount: int, foe) -> None:
        """One creature's EXP, a level at a time: the bar fills, the level
        and HP in its box change with the text, then come that level's
        moves, and so on until the EXP is used up. The bench has neither
        bar nor box. The EXP counts at once, the screen follows
        (`_grown_to`)."""
        key = next(((P1, i) if self.doubles else P1
                    for i, bp in enumerate(self.eng.actives(P1))
                    if bp.state is st), None)
        self._award_evs(st, foe.species.ev_yield)
        frac, hp = self._exp_frac(st), st.current_hp
        if key is not None:
            self._behind.setdefault(id(st), (st.level, st.max_hp, frac))
        res = gain_exp(st, self.game.data, amount, learn=False)
        self._say(f"{st.name} gained {amount} EXP!")
        for level, (now, top) in zip(res["levels"], res["hp"]):
            if key is not None:
                self.steps.append({"kind": "exp", "key": key,
                                   "from": frac, "to": 1.0})
                frac = 0.0 if level < 100 else 1.0
                self.steps.append({"kind": "levelup", "key": key, "mon": st,
                                   "level": level, "max_hp": top,
                                   "healed": now - hp, "frac": frac})
            hp = now
            self._say(f"{st.name} grew to Lv{level}!")
            if key is None:
                self.steps[-1]["sfx"] = "level_up"
            self.steps.append({"kind": "new_moves", "mon": st, "level": level})
        if key is not None and self._exp_frac(st) != frac:
            self.steps.append({"kind": "exp", "key": key, "from": frac,
                               "to": self._exp_frac(st)})
        if res["levels"] and not any(st is m for m in self._grown):
            self._grown.append(st)

    def _grown_to(self, mon) -> tuple:
        """(level, max HP, EXP bar) as far as the player has seen `mon`
        grow."""
        return self._behind.get(id(mon)) or (mon.level, mon.max_hp,
                                             self._exp_frac(mon))

    # ── new moves ────────────────────────────────────────────────────
    def _battler_of(self, mon):
        """`mon` as a battler, if it is on the field."""
        return next((bp for bp in self.eng.actives(P1) if bp.state is mon),
                    None)

    def _own_moves(self, mon) -> list:
        bp = self._battler_of(mon)
        return bp.own_moves() if bp else list(mon.moves)

    def _learn(self, mon, move, index: int | None = None) -> None:
        new, bp = MoveSlot(move.id, move.pp, move.pp), self._battler_of(mon)
        if bp:
            bp.learn(new, index)
        elif index is None:
            mon.moves.append(new)
        else:
            mon.moves[index] = new

    def _teach(self, mon, move_id: str) -> bool:
        """A move its level brings: learned at once with a slot free, else
        the player is asked (mode "learn"). True while they are."""
        own, move = self._own_moves(mon), self.game.data.move(move_id)
        if any(s.move_id == move.id for s in own):
            return False
        if len(own) < 4:
            self._learn(mon, move)
            self._say_first(f"{mon.name} learned {move.name}!")
        elif not self.game.feature("move_replacement"):
            self._say_first(f"{mon.name} couldn't learn {move.name}...")
        else:
            self.learning = (mon, move)
            self._ask_learn()
            return True
        return False

    def _ask_learn(self, giving_up: bool = False) -> None:
        from .menus.learn import give_up_words, offer_words
        mon, move = self.learning
        self.giving_up = giving_up
        self.message = [line for text in (
            [give_up_words(move)] if giving_up else offer_words(mon, move))
            for line in wrap_text(self.game.assets.font, text,
                                  LOGICAL_W - 28 * S)]
        self.mode, self.cursor = "learn", 0

    def _answer_learn(self, yes: bool) -> None:
        """YES or NO to learning the move, or to giving up on it."""
        from .menus.learn import LearnMoveScene
        mon, move = self.learning
        if self.giving_up:
            if yes:
                self._learn_picked(None)
            else:
                self._ask_learn()
        elif yes:
            self.game.push(LearnMoveScene(self.game, mon, move.id,
                                          self._learn_picked,
                                          moves=self._own_moves(mon)))
        else:
            self._ask_learn(giving_up=True)

    def _learn_picked(self, index: int | None) -> None:
        """The move to forget is chosen (None: the new one), so the
        timeline goes on."""
        from .menus.learn import outcome_words
        mon, move = self.learning
        own = self._own_moves(mon)
        old = None if index is None else self.game.data.move(own[index].move_id)
        if old:
            self._learn(mon, move, index)
            self.game.audio.play_sfx("confirm")
        self._say_first(*outcome_words(mon, move, old))
        self.learning, self.message = None, []
        self.mode, self.cur, self.cursor = "anim", None, 0

    @staticmethod
    def _award_evs(ps, ev_yield: dict) -> None:
        """Award effort values from ev_yield, capping 252/stat and 510
        total. Macho Brace doubles them; a Power item adds 4 of its own."""
        gains = {k.replace("-", "_"): v for k, v in (ev_yield or {}).items()}
        power = POWER_ITEMS.get(ps.held_item)
        if power:
            gains[power] = gains.get(power, 0) + 4
        if ps.held_item == "macho-brace":
            gains = {k: v * 2 for k, v in gains.items()}
        if ps.pokerus:                      # even once it is over
            gains = {k: v * 2 for k, v in gains.items()}
        total = sum(ps.evs.values())
        for stat, amount in gains.items():
            if total >= 510:
                break
            current = ps.evs.get(stat, 0)
            gain = min(amount, 252 - current, 510 - total)
            if gain > 0:
                ps.evs[stat] = current + gain
                total += gain

    def _auto_replace_foe(self) -> None:
        if self.doubles:
            self._auto_replace_foe_doubles()
            return
        while (self.eng.phase == Phase.WAITING_REPLACEMENT
               and P2 in self.eng.pending_replacements):
            idx = self.ai.choose_replacement(self.eng)
            self._replace(P2, idx)

    def _replace(self, side: str, idx: int, slot: int = 0) -> None:
        """Send someone in. After U-turn or Baton Pass the rest of the
        turn follows, with whoever falls in it."""
        ev = self.eng.submit_replacement(side, idx, slot)
        self._enqueue(ev)
        self._award_exp(ev)

    # ── when the timeline drains ─────────────────────────────────────
    def _decide(self) -> None:
        self._behind.clear()                 # all growth has been shown
        if self.eng.over and not self._posted:
            self._queue_post_battle()
            if self.steps:
                return                       # play them, then decide again
        if self.eng.over:
            if self._pending_evos:
                from .evolution import EvolutionScene
                for state, target in reversed(self._pending_evos):
                    self.game.push(EvolutionScene(self.game, state, target))
                self._pending_evos = []
                return    # suspended under EvolutionScene(s); resumes after pop
            self.mode = "done"
            return
        if self.eng.phase == Phase.WAITING_REPLACEMENT:
            self._enter("party")
            return
        if self.doubles:
            self._begin_doubles_turn()
            return
        self._enter("menu")

    _posted = False

    def _queue_post_battle(self) -> None:
        if self._posted:
            return
        self._posted = True
        st = self.game.state
        # when the last ones faint together, nobody is left to go on with
        beaten = self.eng.winner in (P2, "draw")
        if self.eng.winner == P1:
            self.game.audio.play_music(
                getattr(self, "victory_music", "victory"), loop=False)
            if getattr(self, "portrait", None) is not None:
                if getattr(self, "banner_art", None) is not None:
                    self.steps.append({"kind": "banner_size", "to": 1.0})
                self.steps.append({"kind": "trainer_slide", "to": 0.0})
        if self.eng.winner == "caught" and self.eng.caught_pokemon is not None:
            mon = self.eng.caught_pokemon
            st.register_caught(mon.species_id)
            mon.ball = self.ball_used or "poke-ball"
            mon.met = {"place": self.game.place_name(), "level": mon.level}
            if len(st.party) < 6:
                st.party.append(mon)
            else:
                box, _ = st.pc.append(mon)
                self._say_page([f"{mon.name} was sent to "
                                f"{st.pc.boxes[box].name} on the PC."])
        if self.eng.winner == P1:
            if self.eng.coins:                      # Pay Day
                st.money += self.eng.coins
                self._say_page([f"You picked up ${self.eng.coins}!"])
            for m, item in field_abilities.find_items(self.game):
                self._say_page([f"{m.name} found one "
                                f"{self.game.data.item(item).name}!"])
        if not beaten and self.game.setting("pokerus", False):
            pokerus.after_battle(st.party, random.Random(
                f"{st.trainer_id}:{st.steps}:{st.playtime}"))
        # Whoever gained a level, won and still stands may evolve, knowing
        # the moves chosen on the way. The cutscene (EvolutionScene) handles
        # the evolve() call and text.
        if self.eng.winner == P1 and self.game.feature("evolution"):
            around = self.game.surroundings()
            self._pending_evos = [
                (m, into) for m in self._grown if m.current_hp > 0
                for into in [evolution.by_level(m, around)] if into]
        if beaten:
            lost = whiteout_loss(self.game)
            st.money -= lost
            st.heal_party()
            st.map_id, st.tile, st.facing = self.game.whiteout_location()
            if lost:
                self._say_page([fill_text(self.game, "{player} " + (
                    f"panicked and dropped ${lost}..." if self.wild else
                    f"paid ${lost} to the winner..."))])
            self._say_page([fill_text(self.game, "{player} whited out!"),
                            "You rushed back home to recover."])
        elif self.partner and self.partner.get("heal"):
            st.heal_party()
            self._say_page([f"{self.partner['name']} healed your POKEMON!"])

    def _skip_step(self) -> None:
        k = self.cur["kind"]
        if k == "text":
            if not self.reveal.done:         # first press: finish the line
                self.reveal.finish()
                return
            self.text_hold = 0
            self.cur.pop("wait", None)
            if self.anim and self.anim["type"] == "lunge":
                self.anim = None
        elif k == "hp":
            s = self.cur["side"]
            self.disp_hp[s] = self.hp_target[s]
            self.flash[s] = 0
        elif k in ("faint", "fx", "swap"):
            if self.anim:
                self.anim["t"] = self.anim["dur"]

    # ── frame update: drive the timeline ─────────────────────────────
    def update(self) -> None:
        self.t += 1                              # frame counter (cursor bob)
        self._tick_effects()                     # banners, weather, low HP
        for key, burst in list(self.bursts.items()):
            burst.update()
            if burst.done:
                del self.bursts[key]
        if self.intro_t < INTRO_DUR:
            self.intro_t += 1                    # timeline starts after it
            return
        if self.mode in ("anim", "done", "learn"):
            self.reveal.sync(self.message or ["..."])
            self.reveal.tick(self.text_rate
                             * (4 if getattr(self, "_ff", False) else 1))
        for s in self._keys():
            if self.flash[s] > 0:
                self.flash[s] -= 1
            cur, tgt = self.disp_hp[s], self.hp_target[s]
            self.disp_hp[s] = tgt if abs(cur - tgt) < HP_SNAP \
                else cur + (tgt - cur) * HP_LERP
        if self.anim:
            self.anim["t"] += 1
            if (self.anim["type"] == "appear"
                    and self.anim["t"] == anim.WILD_SLIDE + anim.WILD_REVEAL):
                self.game.audio.play_cry(self.anim["cry"])   # with the hop
            if self.anim["type"] == "exp_fill":
                a = self.anim
                progress = min(1.0, a["t"] / a["dur"])
                self.disp_exp[a["key"]] = (
                    a["from"] + (a["to"] - a["from"]) * progress)
            if self.anim["t"] >= self.anim["dur"]:
                kind = self.anim["type"]
                if kind == "faint":
                    self.faint[self.anim["side"]] = 1.0
                elif kind == "catch_throw":
                    self.foe_absorbed = True          # foe now inside the ball
                    self.ball_pos = self._ball_rest()
                elif kind == "catch_break":
                    self.foe_absorbed = False          # foe pops back out
                elif kind == "exp_fill":
                    self.disp_exp[self.anim["key"]] = self.anim["to"]
                elif kind == "levelup":              # empty again
                    self.disp_exp[self.anim["key"]] = self.anim["frac"]
                elif kind == "recall":
                    self.revealed[self.anim["side"]] = False
                elif kind == "swap":
                    side, slot = self.anim["side"]
                    self._trade_places((side, slot), (side, 1 - slot))
                elif kind == "appear":
                    self.appear.pop(self.anim["side"], None)
                elif kind == "throw":
                    self.landed[self.anim["side"]] = self.t
                elif kind == "trainer_slide":
                    self.portrait_off = self.anim["to"]
                elif kind == "banner_size":
                    self.banner_size = self.anim["to"]
                self.anim = None
        if self.mode != "anim":
            return
        if self.cur is None:
            self._advance_steps()
            return
        if self._step_done():
            self.cur = None
            self._advance_steps()

    def _step_done(self) -> bool:
        k = self.cur["kind"]
        if k == "text":
            if not self.reveal.done or self.cur.get("wait"):
                return False
            if self.text_hold > 0:
                self.text_hold -= 4 if getattr(self, "_ff", False) else 1
            return self.text_hold <= 0 and self.anim is None
        if k == "hp":
            s = self.cur["side"]
            return (abs(self.disp_hp[s] - self.hp_target[s]) < HP_SNAP
                    and self.flash[s] == 0)
        if k in ("faint", "fx", "throw", "exp", "levelup", "catch_throw",
                 "catch_shake", "catch_click", "catch_break", "recall",
                 "appear", "swap", "trainer_slide", "banner_size"):
            return self.anim is None
        return True

    def _cry_for(self, mon, looks=None):
        sp = self.game.data.species(looks) if looks else mon.state.species
        return getattr(sp, "dex", 0) or 0

    def _identity(self, key, bp) -> tuple[str, str]:
        """(species id, name) a battler is drawn as."""
        return self.shown.get(key) or (bp.state.species_id, bp.name)

    def _show_battler(self, step) -> None:
        """A send-out puts this battler on show, at the HP it came in at."""
        s = step["side"]
        mon = step.get("mon") or self._mon(s)
        self.revealed[s] = True
        self.display_mon[s] = mon
        self.shown[s] = (step.get("looks") or mon.state.species_id,
                         step.get("name") or mon.name)
        self.faint[s] = 0.0
        hp = step.get("hp")
        v = float(mon.current_hp if hp is None else hp)
        self.disp_hp[s] = self.hp_target[s] = v
        if s in self.disp_exp:
            self.disp_exp[s] = self._grown_to(mon.state)[2]

    def _advance_steps(self) -> None:
        while self.cur is None:
            if not self.steps:
                self._decide()
                return
            step = self.steps.pop(0)
            self.cur = step
            if step.get("sfx"):
                self.game.audio.play_sfx(step["sfx"])
            kind = step["kind"]
            if step.get("cry") and kind != "appear":
                self.game.audio.play_cry(step["cry"])
            if kind == "text":
                self.message = step["lines"]
                self.text_hold = self._hold(step["lines"])
                if step.get("anim"):
                    atype, aside, *rest = step["anim"]
                    fx = rest[0] if rest else None
                    dur = LUNGE_DUR
                    if fx:
                        dur = max(dur, LUNGE_HIT + fx_timing(fx)[0])
                    self.anim = {"type": atype, "side": aside, "t": 0,
                                 "dur": dur, "fx": fx}
            elif kind == "hp":
                s = step["side"]
                if step["to"] < self.disp_hp[s] - 0.5:
                    self.flash[s] = FLASH_DUR
                    self.game.audio.play_sfx("hit")
                self.hp_target[s] = float(step["to"])
            elif kind == "faint":
                self.anim = {"type": "faint", "side": step["side"],
                             "t": 0, "dur": FAINT_DUR}
            elif kind == "fx":
                if not self.revealed.get(step["side"]):
                    self.cur = None
                    continue
                self.anim = {"type": "fx", "side": step["side"],
                             "name": step["name"], "t": 0,
                             "dur": FX_STEP_DUR}
            elif kind == "send":
                self._show_battler(step)
                self.cur = None                  # instantaneous; load next
                continue
            elif kind == "appear":               # wild: silhouette, reveal, hop
                s = step["side"]
                self._show_battler(step)
                t0 = self.appear.setdefault(s, self.t - anim.WILD_SLIDE)
                at = self.t - t0
                dur = anim.WILD_DUR + (self._shiny_extra()
                                       if step["mon"].state.shiny else 0)
                if at >= anim.WILD_SLIDE + anim.WILD_REVEAL:
                    self.game.audio.play_cry(step["cry"])
                self.anim = {"type": "appear", "side": s, "t": at,
                             "dur": max(at + 1, dur), "cry": step["cry"]}
            elif kind == "recall":
                s = step["side"]
                if not self.revealed.get(s) or self.faint.get(s, 0) >= 1.0:
                    self.cur = None
                    continue
                self.anim = {"type": "recall", "side": s, "t": 0,
                             "dur": anim.RECALL_DUR}
            elif kind == "swap":
                self.anim = {"type": "swap", "side": step["side"], "t": 0,
                             "dur": anim.SWAP_DUR}
            elif kind == "trainer_slide":
                self.anim = {"type": "trainer_slide", "t": 0,
                             "dur": TRAINER_SLIDE_DUR,
                             "from": self.portrait_off, "to": step["to"]}
            elif kind == "banner_size":
                self.anim = {"type": "banner_size", "t": 0,
                             "dur": BANNER_SIZE_DUR,
                             "from": self.banner_size, "to": step["to"]}
            elif kind == "banner":
                self._add_banner(step)
                if step.get("looks"):
                    self.shown[step["side"]] = (step["looks"], step["name"])
                self.cur = None
                continue
            elif kind == "music":
                self.game.audio.play_music(step["name"])
                self.cur = None
                continue
            elif kind == "gust":
                self._start_gust()
                self.cur = None
                continue
            elif kind == "sky":
                self._set_sky(step["weather"])
                self.cur = None
                continue
            elif kind == "throw":
                s = step["side"]
                self._show_battler(step)
                self.anim = {"type": "throw", "side": s,
                             "t": 0, "dur": THROW_DUR}
                stuck = seals.on_ball(self.game.state, step["mon"].state) \
                    if side_of(s) == P1 else []
                if stuck:
                    self.bursts[s] = seals.Burst(
                        stuck, delay=THROW_ARC, font=self.game.assets.font_big)
            elif kind == "exp":
                span = abs(step["to"] - step["from"])
                dur = max(20, int(span * EXP_FILL_DUR))
                self.disp_exp[step["key"]] = step["from"]
                self.anim = {"type": "exp_fill", "t": 0, "dur": dur,
                             "key": step["key"], "from": step["from"],
                             "to": step["to"]}
            elif kind == "levelup":
                self.game.audio.play_sfx("level_up")
                key = step["key"]
                self._behind[id(step["mon"])] = (step["level"], step["max_hp"],
                                                 step["frac"])
                self.disp_hp[key] += step["healed"]
                self.hp_target[key] += step["healed"]
                self.anim = {"type": "levelup", "t": 0, "dur": LEVELUP_DUR,
                             "key": key, "frac": step["frac"]}
            elif kind == "new_moves":
                mon = step["mon"]
                self.steps[:0] = [
                    {"kind": "teach", "mon": mon, "move": m}
                    for m in moves_due(mon, self.game.data, step["level"],
                                       self._own_moves(mon))]
                self.cur = None
                continue
            elif kind == "teach":
                if not self._teach(step["mon"], step["move"]):
                    self.cur = None
                    continue
            elif kind == "catch_throw":
                self.anim = {"type": "catch_throw", "t": 0,
                             "dur": CATCH_THROW_DUR}
            elif kind == "catch_shake":
                self.anim = {"type": "catch_shake", "t": 0,
                             "dur": CATCH_SHAKE_DUR}
            elif kind == "catch_click":
                self.anim = {"type": "catch_click", "t": 0,
                             "dur": CATCH_CLICK_DUR}
            elif kind == "catch_break":
                self.anim = {"type": "catch_break", "t": 0,
                             "dur": CATCH_BREAK_DUR}
            return
