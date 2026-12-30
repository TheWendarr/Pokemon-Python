"""PokemonState: the ONE persistent representation of a Pokemon.

Architecture note. The old code had three competing sources of truth
(roster JSON dicts, Pokemon instances, and the engine's deep-copied
clones with HP reset to full), which is where most of its state bugs
lived. The replacement model:

  * PokemonState owns everything that persists between battles:
    species, level, IVs/EVs, nature, ability, move slots with PP,
    current HP, and non-volatile status. Exactly like the cartridge.
  * pkmn.battle.state.BattlePokemon wraps a PokemonState during battle
    and owns only battle-volatile data (stat stages, confusion, toxic
    counter...). Damage, PP use, and status mutate the PokemonState
    directly -- so, as in the real games, they persist after the battle
    with no copy-back step to forget.
  * Serialization is to_dict/from_dict; whoever owns the save file does
    the disk I/O. The engine never touches disk.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field
from typing import Optional

from ..data.models import STAT_KEYS, HP
from ..data.repository import GameData
from . import stats as statmath


@dataclass
class MoveSlot:
    move_id: str
    pp: int
    pp_max: int

    def to_dict(self) -> dict:
        return {"move": self.move_id, "pp": self.pp, "pp_max": self.pp_max}


@dataclass
class PokemonState:
    species_id: str
    level: int
    ivs: dict
    evs: dict
    nature: str
    ability: str
    moves: list                      # list[MoveSlot]
    current_hp: int = -1             # -1 -> set to max on bind
    status: Optional[str] = None
    nickname: Optional[str] = None
    held_item: Optional[str] = None
    exp: int = -1                    # -1 -> set to curve total on bind
    gender: str = "genderless"       # 'male' | 'female' | 'genderless'
    shiny: bool = False
    friendship: int = 70
    ball: str = "poke-ball"          # the ball it was caught in
    ot: str = ""                     # original trainer; "" is the player
    met: dict = field(default_factory=dict)      # {"place", "level"}
    contest: dict = field(default_factory=dict)  # condition: beauty, cool, ...
    pokerus: list = field(default_factory=list)  # [strain, days left]
    ribbons: list = field(default_factory=list)  # ids (pkmn/game/ribbons.py)
    capsule: int = 0                 # the Ball Capsule its ball wears, 1-12
    egg: int = 0                     # steps until it hatches; 0: not an egg

    # Derived (filled by bind()):
    stats: dict = field(default_factory=dict, repr=False)
    _data: Optional[GameData] = field(default=None, repr=False)

    # ── construction ─────────────────────────────────────────────────
    def bind(self, data: GameData) -> "PokemonState":
        """Attach game data and compute stats. Idempotent."""
        self._data = data
        species = data.species(self.species_id)
        nature = data.natures.get(self.nature.lower())
        if nature is None:
            raise ValueError(f"Unknown nature: {self.nature!r}")
        self.stats = statmath.calc_all_stats(
            species.base_stats, self.ivs, self.evs, self.level, nature)
        if self.current_hp < 0:
            self.current_hp = self.max_hp
        self.current_hp = min(self.current_hp, self.max_hp)
        if self.exp < 0:
            from .experience import exp_total
            self.exp = exp_total(self.species.growth_rate, self.level)
        return self

    @staticmethod
    def generate(data: GameData, species_id, level: int, *,
                 ivs: Optional[dict] = None, evs: Optional[dict] = None,
                 nature: Optional[str] = None, ability: Optional[str] = None,
                 moves: Optional[list] = None, gender: Optional[str] = None,
                 shiny: Optional[bool] = None, friendship: Optional[int] = None,
                 rng: Optional[random.Random] = None) -> "PokemonState":
        """Build a Pokemon the way the games do: random IVs, zero EVs,
        random nature/ability, last four level-up moves."""
        rng = rng or random.Random()
        species = data.species(species_id)
        ivs = {s: ivs.get(s) if ivs and ivs.get(s) is not None else rng.randint(0, 31)
               for s in STAT_KEYS} if ivs else {s: rng.randint(0, 31) for s in STAT_KEYS}
        evs = {s: (evs or {}).get(s, 0) for s in STAT_KEYS}
        nature = nature or rng.choice(sorted(data.natures.keys()))
        ability = ability or (rng.choice(species.abilities) if species.abilities else "")
        gr = species.gender_rate                         # eighths female; -1 none
        if gender is None:
            gender = ("genderless" if gr < 0 else
                      "female" if rng.randint(1, 8) <= gr else "male")
        if shiny is None:
            shiny = (rng.randint(1, getattr(data, "shiny_odds", 4096)) == 1)
        if friendship is None:
            friendship = species.base_friendship
        if moves is None:
            moves = species.level_up_moves(level)[-4:]  # last four learned
        slots = []
        for mid in moves[:4]:
            if not data.has_move(mid):
                continue  # tolerate dataset gaps in learnsets
            md = data.move(mid)
            slots.append(MoveSlot(md.id, md.pp, md.pp))
        if not slots:
            slots.append(MoveSlot("tackle", 35, 35))
        ps = PokemonState(species_id=species.id, level=level, ivs=ivs, evs=evs,
                          nature=nature, ability=ability, moves=slots,
                          gender=gender, shiny=shiny, friendship=friendship)
        return ps.bind(data)

    # ── accessors ────────────────────────────────────────────────────
    @property
    def species(self):
        return self._data.species(self.species_id)

    @property
    def name(self) -> str:
        return "EGG" if self.egg else self.nickname or self.species.name

    @property
    def max_hp(self) -> int:
        return self.stats[HP]

    @property
    def fainted(self) -> bool:
        return self.current_hp <= 0

    def move_slot(self, move_id: str) -> Optional[MoveSlot]:
        for s in self.moves:
            if s.move_id == move_id:
                return s
        return None

    # ── mutation ─────────────────────────────────────────────────────
    def take_damage(self, amount: int) -> int:
        dealt = min(amount, self.current_hp)
        self.current_hp -= dealt
        return dealt

    def heal(self, amount: int) -> int:
        healed = min(amount, self.max_hp - self.current_hp)
        self.current_hp += healed
        return healed

    def rest(self) -> None:
        """As after a Pokémon Center: full HP and PP, nothing wrong with it.
        An egg stays at 0 HP, so it can't battle."""
        if not self.egg:
            self.current_hp = self.max_hp
        self.status = None
        for slot in self.moves:
            slot.pp = slot.pp_max

    # ── serialization ────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {
            "species": self.species_id,
            "level": self.level,
            "ivs": dict(self.ivs),
            "evs": dict(self.evs),
            "nature": self.nature,
            "ability": self.ability,
            "moves": [s.to_dict() for s in self.moves],
            "current_hp": self.current_hp,
            "status": self.status,
            "nickname": self.nickname,
            "held_item": self.held_item,
            "exp": self.exp,
            "gender": self.gender,
            "shiny": self.shiny,
            "friendship": self.friendship,
            "ball": self.ball,
            "ot": self.ot,
            "met": dict(self.met),
            "contest": dict(self.contest),
            **({"pokerus": list(self.pokerus)} if self.pokerus else {}),
            **({"ribbons": list(self.ribbons)} if self.ribbons else {}),
            **({"capsule": self.capsule} if self.capsule else {}),
            **({"egg": self.egg} if self.egg else {}),
        }

    @staticmethod
    def from_dict(d: dict, data: GameData) -> "PokemonState":
        slots = []
        for m in d.get("moves", []):
            if isinstance(m, str):  # tolerate bare move-name lists
                md = data.move(m)
                slots.append(MoveSlot(md.id, md.pp, md.pp))
            else:
                slots.append(MoveSlot(m["move"], int(m["pp"]), int(m["pp_max"])))
        ps = PokemonState(
            species_id=d["species"],
            level=int(d["level"]),
            ivs={k: int(v) for k, v in d.get("ivs", {}).items()},
            evs={k: int(v) for k, v in d.get("evs", {}).items()},
            nature=d.get("nature", "hardy"),
            ability=d.get("ability", ""),
            moves=slots,
            current_hp=int(d.get("current_hp", -1)),
            status=d.get("status"),
            nickname=d.get("nickname"),
            held_item=d.get("held_item"),
            exp=int(d.get("exp", -1)),
            gender=d.get("gender", "genderless"),
            shiny=bool(d.get("shiny", False)),
            friendship=int(d.get("friendship", 70)),
            ball=d.get("ball") or "poke-ball",
            ot=d.get("ot") or "",
            met=dict(d.get("met") or {}),
            contest=dict(d.get("contest") or {}),
            pokerus=[int(v) for v in d.get("pokerus") or []],
            ribbons=[str(r) for r in d.get("ribbons") or []],
            capsule=int(d.get("capsule") or 0),
            egg=int(d.get("egg") or 0),
        )
        # Fill missing IV/EV keys so partial save data can't KeyError.
        from ..data.models import norm_stat
        ps.ivs = {s: int(ps.ivs.get(s, ps.ivs.get(norm_stat(s), 0))) for s in STAT_KEYS}
        ps.evs = {s: int(ps.evs.get(s, 0)) for s in STAT_KEYS}
        return ps.bind(data)


# ── growth (Phase 5) ─────────────────────────────────────────────────

def moves_due(state: "PokemonState", data, level: int | None = None,
              known=None) -> list[str]:
    """The moves it learns on reaching `level` (by default its own) that
    are not among `known`, by default the moves it has."""
    have = {s.move_id for s in (state.moves if known is None else known)}
    return [e.move for e in state.species.learnset.get("level_up", [])
            if e.level == (state.level if level is None else level)
            and data.has_move(e.move) and e.move not in have]


def _grow(state: "PokemonState", data, around=None, learn=True) -> dict:
    """Process pending level-ups after an exp change. Returns
    {'levels': [...], 'hp': [(HP, max HP) at each], 'moves': [...],
    'full_moves': [...], 'evolution': species_id|None}."""
    from . import evolution, friendship
    from .experience import exp_total
    out = {"levels": [], "hp": [], "moves": [], "full_moves": [],
           "evolution": None}
    sp = state.species
    while state.level < 100 and state.exp >= exp_total(sp.growth_rate,
                                                       state.level + 1):
        state.level += 1
        out["levels"].append(state.level)
        friendship.change(state, "level_up")
        old_max = state.max_hp
        state.bind(data)                       # recalc stats at new level
        state.current_hp = min(state.max_hp,
                               state.current_hp + state.max_hp - old_max)
        out["hp"].append((state.current_hp, state.max_hp))
        for move in moves_due(state, data) if learn else ():
            if len(state.moves) < 4:
                md = data.move(move)
                state.moves.append(MoveSlot(md.id, md.pp, md.pp))
                out["moves"].append(md.id)
            else:
                out["full_moves"].append(move)   # needs a replacement prompt
    if out["levels"] and learn:
        out["evolution"] = evolution.by_level(state, around)
    return out


def gain_exp(state: "PokemonState", data, amount: int, around=None,
             learn: bool = True) -> dict:
    """Add EXP and apply any level-ups. `around` (evolution.Surroundings)
    is the time and place, for evolutions that depend on them. Without
    `learn` the new moves and the evolution are left to the caller, who
    asks `moves_due` level by level and then `evolution.by_level`: a move
    chosen on the way can decide both."""
    if state.level >= 100:
        return {"levels": [], "hp": [], "moves": [], "full_moves": [],
                "evolution": None}
    state.exp += max(0, int(amount))
    return _grow(state, data, around, learn)


def evolve(state: "PokemonState", data, target_species: str) -> None:
    """Turn into `target_species`: stats, ability slot and, if this way of
    evolving needs one, the held item."""
    from . import evolution
    old_max = state.max_hp
    state.ability = evolution.ability_after(state, data.species(target_species))
    if evolution.item_spent(state, target_species):
        state.held_item = None
    state.species_id = target_species
    state.bind(data)
    state.current_hp = min(state.max_hp,
                           state.current_hp + state.max_hp - old_max)
