"""Battle UI: drives the pure BattleEngine and renders its Event stream
as a *sequenced* animation timeline.

The engine resolves a whole turn at once and hands back an ordered list
of Events. Rather than dump them, the scene translates each event into
timed steps and plays them one at a time: the attacker lunges while its
move text shows, then the target's HP bar drains (with a hit flash),
then any "super effective!" line, then the next mover repeats, then
faints sink away. Sending a mon out throws a pokeball that bursts into
the creature ("Go X!"); a wild capture throws a ball, sucks the foe in,
and the ball *wobbles on screen* (no "*shake*" text) before it clicks
shut or breaks open. Text stays aligned with the action and lingers a
readable beat (~2s); pressing A/B skips a line and holding A/B
fast-forwards. The FIGHT/BAG/PKMN cursors and your last move slot are
remembered between turns (the move slot resets when you switch). Battle
text still comes from the same format_event used by the CLI demo.

The class is assembled from mixins: battle_timeline (the step
timeline), battle_draw (rendering) and battle_doubles (double battles);
constants live in battle_timing."""
from __future__ import annotations

from ..battle.ai import FleeingAI, GreedyAI, RandomAI
from ..battle.tactics import TrainerAI
from ..battle.engine import BattleEngine, Phase
from ..battle.state import (CatchAction, ItemAction, MoveAction, P1, P2,
                            RunAction, SwitchAction)
from ..core import obedience
from . import partners
from .battle_doubles import DoublesMixin
from .battle_draw import DrawMixin
from .battle_effects import EffectsMixin
from .battle_timeline import TimelineMixin
from .config import A, B, DOWN, LEFT, RIGHT, UP
from .contract import battle_bg_base
from .dialog import text_speed, TextReveal
from .scene import Scene
# Re-exported so existing imports from battle_scene keep working.
from .battle_timing import (
    _BACKDROPS, _WEATHER_SKY, GREEN, YELLOW, RED, LUNGE_DUR,
    INTRO_FLASH, INTRO_CLOSE, INTRO_OPEN, INTRO_DUR, LUNGE_AMP,
    FAINT_DUR, FLASH_DUR, HP_LERP, HP_SNAP, EXP_FILL_DUR, LEVELUP_DUR,
    THROW_ARC, THROW_DUR, CATCH_FLY, CATCH_ABSORB, CATCH_DROP,
    CATCH_THROW_DUR, CATCH_SHAKE_DUR, CATCH_CLICK_DUR,
    CATCH_BREAK_DUR, BALL_D, FOE_BOX, PLAYER_BOX, DOUBLE_FOE_BOX,
    DOUBLE_PLAYER_BOX)


__all__ = ["BattleScene"] + [
    "_BACKDROPS",
    "_WEATHER_SKY",
    "GREEN",
    "YELLOW",
    "RED",
    "LUNGE_DUR",
    "INTRO_FLASH",
    "INTRO_CLOSE",
    "INTRO_OPEN",
    "INTRO_DUR",
    "LUNGE_AMP",
    "FAINT_DUR",
    "FLASH_DUR",
    "HP_LERP",
    "HP_SNAP",
    "EXP_FILL_DUR",
    "LEVELUP_DUR",
    "THROW_ARC",
    "THROW_DUR",
    "CATCH_FLY",
    "CATCH_ABSORB",
    "CATCH_DROP",
    "CATCH_THROW_DUR",
    "CATCH_SHAKE_DUR",
    "CATCH_CLICK_DUR",
    "CATCH_BREAK_DUR",
    "BALL_D",
    "FOE_BOX",
    "PLAYER_BOX",
    "DOUBLE_FOE_BOX",
    "DOUBLE_PLAYER_BOX",
]


class BattleScene(TimelineMixin, DrawMixin, EffectsMixin, DoublesMixin, Scene):
    def __init__(self, game, foe_party, *, wild: bool = True,
                 trainer_name: str | None = None, weather: str | None = None,
                 backdrop: str | None = None, format: str = "single",
                 music: str | None = None, victory: str | None = None,
                 last_music: str | None = None,
                 portrait: str | None = None, flees: bool = False,
                 items=None, ai: str = "", owners: list | None = None,
                 partner: dict | None = None, style: str = "",
                 leader: bool = False):
        """`items` and `ai`: what a trainer carries and how they choose
        (contract.TRAINER_AI, `style`: TRAINER_STYLES). `leader`: a gym
        leader, whom it means something to face. `owners`: which of two foes each party
        member belongs to. `partner`: who fights at the player's side
        (partners.py), always two on two. `last_music`: the song from the
        moment a trainer sends in the last of several Pokemon."""
        super().__init__(game)
        self.partner = partner or None
        # the opposing trainer's battle art (assets.trainer_portrait):
        # on the foe's platform for the intro, off-screen while their
        # Pokemon fight, back on when they lose. 0 = on its spot, 1 = gone
        self.portrait = (None if wild else
                         game.assets.trainer_portrait(portrait))
        self.portrait_off = 0.0
        # a trainer with a banner picture (assets.trainer_banner) stands
        # large in front of it and the field, not on the platform
        self.banner_art = (game.assets.trainer_banner(portrait)
                           if self.portrait is not None else None)
        self.banner_size = 1.0               # its height, 0 = gone
        self._portrait_shadow = None         # drawn once, then kept
        st = game.state
        self.wild = wild
        self.format = format
        # Intro transition over a snapshot of the screen we came from.
        self._snapshot = game.canvas.copy()
        self.intro_t = 0
        self.t = 0
        game.audio.play_sfx("battle_start")
        self.doubles = format == "double"
        here = getattr(game.scenes[-1] if game.scenes else None,
                       "battle_ground", None)
        self.backdrop = (backdrop or (here and here())
                         or getattr(game, "battle_bg", "field"))
        mine, sides = list(st.party), {P2: owners} if owners else {}
        if self.partner:
            help_ = partners.team(self.partner, game.data)
            sides[P1] = [0] * len(mine) + [1] * len(help_)
            mine += help_
        self.eng = BattleEngine(game.data, mine, foe_party,
                                wild=wild, rng=st.rng,
                                dex_caught=len(st.caught), format=format,
                                owners=sides)
        self.eng.terrain = battle_bg_base(self.backdrop)  # for Nature Power
        self.eng.obey_cap = obedience.cap(
            game.setting("obedience", False), len(st.badges))
        self.bursts: dict = {}           # battler key -> seals.Burst
        self.partner_ai = self.partner and self._trainer_ai(
            P1, self.partner.get("items"), self.partner.get("ai", ""),
            self.partner.get("style", ""))
        # Doubles UI: collected per-slot move choices, and which slot we are
        # currently picking a move for.
        self.pending_actions: list = []
        self.pick_slot = 0
        self.target_choice = 0
        for fp in foe_party:                 # Pokedex: these have been seen
            st.register_seen(fp.species_id)
        self.leader = leader
        self.ai = (self._trainer_ai(P2, items, ai, style) if not wild
                   else FleeingAI(P2, st.rng) if flees
                   else RandomAI(P2, st.rng))
        default = "battle_wild" if wild else "battle_trainer"
        game.audio.play_music(music if music and game.audio.has_music(music)
                              else default)
        # victory jingle: explicit, else victory_wild / victory_trainer,
        # else the plain "victory" every game has
        v = victory or ("victory_wild" if wild else "victory_trainer")
        self.victory_music = v if game.audio.has_music(v) else "victory"
        self.mode = "anim"
        self.cursor = 0
        self.cursors = {"menu": 0, "moves": 0, "bag": 0}   # remembered per mode
        self._faced: dict = {}           # id(foe) -> those who fought it
        self.ball_used = ""              # the last ball thrown
        self._pending_evos: list = []
        self.pending_learns: list = []   # (PokemonState, move_id)

        # ── animation timeline state ─────────────────────────────────
        self.steps: list = []            # queue of step dicts
        self.cur: dict | None = None     # step currently playing
        self.message: list = []          # text lines shown in the box
        self.text_hold = 0               # frames a text step lingers
        self.reveal = TextReveal()       # letter-by-letter message text
        self.text_rate = text_speed(game)
        self.anim: dict | None = None    # active lunge / faint animation
        # Per-battler tables are keyed by side in singles and by a
        # (side, slot) pair in doubles (see battle_doubles).
        self._board: dict = {}           # doubles: battler key -> name
        self._down: set = set()          # doubles: keys shown fainted
        self._ev_keys: dict = {}         # id(event) -> battler key
        keys = self._keys()
        self.flash = {k: 0 for k in keys}      # hit-blink frames remaining
        self.faint = {k: 0.0 for k in keys}    # sink progress 0..1
        self.disp_hp = {k: float(self._mon(k).current_hp) for k in keys}
        self.hp_target = dict(self.disp_hp)
        # display_mon tracks which BattlePokemon is *visually* on field at
        # each position — it lags the engine's active pointer so that the
        # faint animation always shows the fainted mon's sprite, not the
        # replacement.
        self.display_mon = {k: self._mon(k) for k in keys}
        # shown[key] is the (species, name) it goes by there: Transform and
        # Illusion make that somebody else's
        self.shown: dict = {}
        # revealed[key] gates drawing: info boxes and sprites are hidden
        # until the send-in animation (throw/send step) starts there.
        self.revealed = {k: False for k in keys}
        # EXP bar: animated display position (0.0–1.0 within the current level).
        self.disp_exp_frac = self._exp_frac(self.eng.active(P1).state)
        self.foe_absorbed = False         # foe is currently inside a ball
        self.ball_pos = None              # resting ball position when absorbed
        self._ball_img = None             # cached pokeball surface

        if weather in ("rain", "sun", "sandstorm", "hail", "fog"):
            ev: list = []
            self.eng.set_weather(weather, -1, ev)
            self.eng.log.extend(ev)
            self.eng._start_events = list(self.eng._start_events) + ev
        self._init_effects()
        # the iris closes on the player's spot on the screen we came from
        below = game.scenes[-1] if game.scenes else None
        self.intro_focus = getattr(below, "player_screen_pos", lambda: None)()
        self._enqueue_intro(trainer_name)
        # set after the intro: whoever brings one Pokemon keeps `music`
        if not wild and game.audio.has_music(last_music or ""):
            self.last_music = last_music

    def _trainer_ai(self, side, items, ai: str, style: str = ""):
        smart = (ai or self.game.setting("trainer_ai", "basic")) == "smart"
        if not smart and not items:
            return GreedyAI(side, self.game.state.rng)
        return TrainerAI(side, self.game.state.rng, items=items or (),
                         smart=smart, style=style)

    # ── input ────────────────────────────────────────────────────────
    def handle(self, inp) -> None:
        if self.intro_t < INTRO_DUR:
            return                               # input waits for the intro
        held = getattr(inp, "held", ())
        self._ff = (A in held) or (B in held)    # hold A/B: fast-forward text
        m = self.mode
        if self.doubles and m in ("menu", "moves", "d_target", "party"):
            self._handle_doubles(inp)
            return
        if m == "anim":
            if (A in inp.pressed or B in inp.pressed) and self.cur:
                self._skip_step()
        elif m == "done":
            if A in inp.pressed or B in inp.pressed:
                self.game.last_battle = self.eng.winner
                self.game.pop()
        elif m == "menu":
            self._nav(inp, self._menu_items(), columns=2)
            if A in inp.pressed:
                self._pick_menu(self._menu_items()[self.cursor])
        elif m == "moves":
            acts = self._move_actions()
            self._nav(inp, acts, columns=2)
            if A in inp.pressed:
                self._submit(acts[self.cursor])
            elif B in inp.pressed:
                self._enter("menu")
        elif m == "learn":
            mon, new_move = self.pending_learns[0]
            options = len(mon.moves) + 1          # 4 moves + give up
            self._nav(inp, range(options), columns=1)
            if A in inp.pressed:
                name = self.game.data.move(new_move).name
                if self.cursor < len(mon.moves):
                    old = self.game.data.move(mon.moves[self.cursor].move_id)
                    md = self.game.data.move(new_move)
                    from ..core.pokemon import MoveSlot
                    mon.moves[self.cursor] = MoveSlot(md.id, md.pp, md.pp)
                    self._say_page(["1, 2, and... poof!",
                                    f"Forgot {old.name} and learned {name}!"])
                else:
                    self._say_page([f"Gave up on learning {name}."])
                self.pending_learns.pop(0)
                self.mode = "anim"
                self.cur = None
                self.cursor = 0
            elif B in inp.pressed:
                self._say_page(["Gave up on learning "
                                f"{self.game.data.move(new_move).name}."])
                self.pending_learns.pop(0)
                self.mode = "anim"
                self.cur = None
                self.cursor = 0
        elif m == "party":                       # forced switch after a faint
            self._open_party(forced=True)

    def _nav(self, inp, items, *, columns: int) -> None:
        n = max(1, len(items))
        c = self.cursor
        if RIGHT in inp.pressed and columns > 1:
            c += 1
        if LEFT in inp.pressed and columns > 1:
            c -= 1
        if DOWN in inp.pressed:
            c += columns
        if UP in inp.pressed:
            c -= columns
        new = c % n                               # wrap around
        if new != self.cursor:
            self.game.audio.play_sfx("menu_move")
        self.cursor = new
        if self.mode in self._MEMO:
            self.cursors[self.mode] = self.cursor

    _MEMO = ("menu", "moves", "bag")

    def _enter(self, mode: str) -> None:
        """Switch UI mode, restoring the remembered cursor for menus that
        keep it, so re-opening FIGHT lands on your last move (BAG and the
        main menu likewise). Move memory resets when a mon is switched."""
        self.mode = mode
        if mode in self._MEMO:
            n = len(self._list_for(mode))
            self.cursor = min(self.cursors.get(mode, 0), n - 1) if n else 0
        else:
            self.cursor = 0

    def _list_for(self, mode: str) -> list:
        if mode == "moves":
            return self._move_actions()
        if mode == "bag":
            return self._bag_items()
        return self._menu_items()

    def _menu_items(self) -> list:
        return ["FIGHT", "BAG", "PKMN", "RUN"]

    def _pick_menu(self, item: str) -> None:
        if item == "FIGHT":
            self._enter("moves")
        elif item == "BAG":
            from .menus import BagScene
            self.game.push(BagScene(self.game, battle=self))
        elif item == "PKMN":
            self._open_party()
        elif item == "RUN":
            self._submit(RunAction())

    def _move_actions(self) -> list:
        if self.doubles:
            return self._doubles_move_actions(self.pick_slot)
        return [a for a in self.eng.legal_actions(P1)
                if isinstance(a, MoveAction)]

    def _bag_items(self) -> list:
        return [(k, v) for k, v in sorted(self.game.state.bag.items()) if v > 0]

    def _open_party(self, forced: bool = False) -> None:
        """Full-screen party: SHIFT sends the chosen POKEMON out."""
        from .menus import PartyScene
        if self.game.top is not self:
            return
        self.game.push(PartyScene(
            self.game, purpose="switch", on_pick=self._party_switch,
            can_cancel=not forced, active=self.eng.active_idx[P1],
            prompt=("Send out which POKEMON?" if forced
                    else "Switch to which POKEMON?")))

    def _party_switch(self, idx: int):
        """PartyScene callback: an error to show, or None once switched."""
        mon = self.game.state.party[idx]
        name = mon.nickname or mon.species_id.replace("-", " ").title()
        eng = self.eng
        if mon.egg:
            return "An EGG can't battle!"
        if mon.current_hp <= 0:
            return f"{name} has no energy left to battle!"
        if idx == eng.active_idx[P1] and not eng.parties[P1][idx].fainted:
            return f"{name} is already in battle!"
        if eng.phase == Phase.WAITING_REPLACEMENT:
            if idx not in eng.bench(P1):
                return f"{name} can't battle right now."
        elif not any(isinstance(a, SwitchAction) and a.party_index == idx
                     for a in eng.legal_actions(P1)):
            return f"{eng.active(P1).name} can't be switched out!"
        self._pick_party(idx)
        return None

    def use_bag_item(self, item_id: str, target: int = -1) -> None:
        """BagScene callback: spend the item and use it this turn."""
        if self.doubles:
            self._doubles_bag_item(item_id, target)
            return
        item = self.game.data.item(item_id)
        self.game.state.bag[item_id] -= 1
        if item is not None and item.is_ball:
            self.ball_used = item_id
            self._submit(CatchAction(item_id))
        else:
            self._submit(ItemAction(item_id, target))

    def _use_item(self, item_id: str) -> None:
        item = self.game.data.item(item_id)
        self.game.state.bag[item_id] -= 1
        if item is not None and item.is_ball:
            self.ball_used = item_id
            self._submit(CatchAction(item_id))
        else:
            self._submit(ItemAction(item_id))

    def _pick_party(self, idx: int) -> None:
        eng = self.eng
        if eng.phase == Phase.WAITING_REPLACEMENT:
            if idx in eng.bench(P1):
                self.cursors["moves"] = 0
                self._replace(P1, idx)
                self._auto_replace_foe()
                self.mode = "anim"
                self.cur = None
        else:
            if any(isinstance(a, SwitchAction) and a.party_index == idx
                   for a in eng.legal_actions(P1)):
                self.cursors["moves"] = 0
                self._submit(SwitchAction(idx))
