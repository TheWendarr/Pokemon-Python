"""Persistent game-session state: the player's party, bag, and place in
the world. The battle engine mutates party PokemonState objects
directly, so HP/PP/status persist after battles like on cartridge."""
from __future__ import annotations

import copy
import datetime
import random
from dataclasses import dataclass, field

from ..core.ids import Capability
from ..core.pokemon import PokemonState
from ..data.repository import GameData
from .boxes import Boxes


@dataclass
class GameState:
    data: GameData
    party: list = field(default_factory=list)
    bag: dict = field(default_factory=dict)
    map_id: str = ""           # set from the region manifest / save
    tile: tuple = None  # None -> use the map's spawn object
    facing: str = "down"
    z: int = 0                 # current elevation level (0 = ground; higher = bridge/overpass)
    rng: random.Random = field(default_factory=random.Random)
    flags: set = field(default_factory=set)   # event/progress flags (booleans)
    vars: dict = field(default_factory=dict)  # integer event variables
    self_switches: set = field(default_factory=set)  # "map:event:SW" keys
    money: int = 1500
    pc: Boxes = field(default_factory=Boxes)  # PC storage (PokemonState)
    seen: set = field(default_factory=set)    # Pokedex: species encountered
    caught: set = field(default_factory=set)  # Pokedex: species owned
    regiondex: list = field(default_factory=list)  # region roster (dex order)
    repel_steps: int = 0                      # remaining steps of repel
    badges: set = field(default_factory=set)  # earned badge ids (strings)
    visited_maps: set = field(default_factory=set)  # map ids seen (for Fly)
    player_name: str = ""     # ask_name or set_player; fills {player} in text
    player_sprite: str = ""   # character sheet; "" -> the game's player.png
    steps: int = 0            # tiles walked, ever
    bike: str = ""            # "" on foot, else the gear: "low" or "high"
    registered: str = ""      # key item SELECT uses
    plots: dict = field(default_factory=dict)  # berry plots (core/berries.py)
    wild: dict = field(default_factory=dict)   # swarms, trees, roamers (wild.py)
    rematch: dict = field(default_factory=dict)  # who fights again (rematch.py)
    phone: dict = field(default_factory=dict)  # numbers and calls (phone.py)
    partner: dict = field(default_factory=dict)  # who is along (partners.py)
    daycare: list = field(default_factory=list)  # left there (raising.py)
    nursery: dict = field(default_factory=dict)  # their levels, steps, egg
    safari: dict = field(default_factory=dict)  # a visit (safari.py)
    poketch: dict = field(default_factory=dict)  # the watch (poketch.py)
    weather: dict = field(default_factory=dict)  # set by scripts, per map
    platforms: dict = field(default_factory=dict)   # object -> stop (platforms.py)
    seals: dict = field(default_factory=dict)  # case and capsules (seals.py)
    names: dict = field(default_factory=dict)  # ask_name answers: {rival} in text
    options: dict = field(default_factory=dict)  # the player's: text_boxes.py
    trainer_id: int = 0       # the ID No. on the trainer card
    started: str = ""         # the day the game was begun, YYYY-MM-DD
    playtime: float = 0.0     # seconds played (counted while not on the title)

    @classmethod
    def new_game(cls, data: GameData, *, manifest: dict | None = None,
                 seed: int | None = None) -> "GameState":
        m = manifest or {}
        rng = random.Random(seed)
        st = cls(data=data, rng=rng)
        st.trainer_id = random.Random(seed).randrange(1, 65536)
        st.started = datetime.date.today().isoformat()
        starter = m.get("starter")
        if starter:  # absent or null -> begin with an empty party
            st.party.append(PokemonState.generate(
                data, starter["species"], int(starter.get("level", 10)),
                rng=rng, moves=starter.get("moves")))
        st.bag = dict(m.get("bag", {"potion": 5, "poke-ball": 10}))
        st.money = int(m.get("money", 1500))
        start = m.get("start", {})
        st.map_id = start.get("map", "")
        st.tile = tuple(start["tile"]) if start.get("tile") else None
        st.facing = start.get("facing", "down")
        st.flags = set(m.get("flags", []))
        st.regiondex = list(m.get("dex", []))    # roster for the Pokedex view
        for p in st.party:                        # you own your starter
            st.register_caught(p.species_id)
        return st

    # ── Pokedex ──────────────────────────────────────────────────────
    def register_seen(self, species_id: str) -> None:
        self.seen.add(species_id)

    def register_caught(self, species_id: str) -> None:
        self.caught.add(species_id)
        self.seen.add(species_id)
        past = self.poketch.setdefault("history", [])   # the last twelve
        past[:] = [s for s in past if s != species_id][-11:] + [species_id]

    def heal_party(self) -> None:
        for p in self.party:
            p.bind(self.data)
            if not p.egg:
                p.current_hp = p.max_hp
            p.status = None
            for slot in p.moves:
                slot.pp = slot.pp_max

    def first_able(self):
        for p in self.party:
            if p.current_hp > 0:
                return p
        return None

    @property
    def id_no(self) -> str:
        """The trainer ID as it is written: five digits."""
        return f"{self.trainer_id:05d}"

    # field-move capabilities, granted like HMs via flags
    @property
    def can_surf(self) -> bool:
        return Capability.SURF in self.flags

    @property
    def can_cut(self) -> bool:
        return Capability.CUT in self.flags

    @property
    def can_strength(self) -> bool:
        return Capability.STRENGTH in self.flags

    @property
    def can_rock_smash(self) -> bool:
        return Capability.ROCK_SMASH in self.flags

    @property
    def can_flash(self) -> bool:
        return Capability.FLASH in self.flags

    @property
    def can_waterfall(self) -> bool:
        return Capability.WATERFALL in self.flags

    @property
    def can_dive(self) -> bool:
        return Capability.DIVE in self.flags

    @property
    def can_fly(self) -> bool:
        return Capability.FLY in self.flags

    @property
    def can_headbutt(self) -> bool:
        return Capability.HEADBUTT in self.flags

    @property
    def can_rock_climb(self) -> bool:
        return Capability.ROCK_CLIMB in self.flags

    @property
    def can_whirlpool(self) -> bool:
        return Capability.WHIRLPOOL in self.flags

    @property
    def can_defog(self) -> bool:
        return Capability.DEFOG in self.flags

    # ── persistence ──────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {"version": 2,
                "party": [p.to_dict() for p in self.party],
                "pc": [p.to_dict() for p in self.pc],
                "pc_layout": self.pc.layout(),
                "bag": dict(self.bag), "money": self.money,
                "flags": sorted(self.flags),
                "vars": dict(self.vars),
                "self_switches": sorted(self.self_switches),
                "map_id": self.map_id, "tile": list(self.tile or (0, 0)),
                "facing": self.facing, "z": self.z,
                "seen": sorted(self.seen), "caught": sorted(self.caught),
                "regiondex": list(self.regiondex),
                "repel_steps": self.repel_steps,
                "badges": sorted(self.badges),
                "visited_maps": sorted(self.visited_maps),
                "player_name": self.player_name,
                "player_sprite": self.player_sprite,
                "names": dict(self.names), "options": dict(self.options),
                "steps": self.steps,
                "bike": self.bike, "registered": self.registered,
                "plots": {k: dict(v) for k, v in self.plots.items()},
                "wild": copy.deepcopy(self.wild),
                "rematch": copy.deepcopy(self.rematch),
                "phone": copy.deepcopy(self.phone),
                "partner": copy.deepcopy(self.partner),
                "safari": copy.deepcopy(self.safari),
                "poketch": copy.deepcopy(self.poketch),
                "weather": dict(self.weather),
                "seals": copy.deepcopy(self.seals),
                "platforms": dict(self.platforms),
                "daycare": [p.to_dict() for p in self.daycare],
                "nursery": {**self.nursery, **(
                    {"egg": self.nursery["egg"].to_dict()}
                    if self.nursery.get("egg") else {})},
                "trainer_id": self.trainer_id, "started": self.started,
                "playtime": round(self.playtime, 1)}

    @classmethod
    def from_dict(cls, data: GameData, d: dict,
                  rng: random.Random | None = None) -> "GameState":
        st = cls(data=data, rng=rng or random.Random())
        st.party = [PokemonState.from_dict(p, data).bind(data) for p in d["party"]]
        st.pc = Boxes.restore(
            [PokemonState.from_dict(p, data).bind(data) for p in d.get("pc", [])],
            d.get("pc_layout"))
        st.bag = dict(d.get("bag", {}))
        st.money = int(d.get("money", 0))
        st.flags = set(d.get("flags", []))
        st.vars = {k: int(v) for k, v in d.get("vars", {}).items()}
        st.self_switches = set(d.get("self_switches", []))
        st.map_id = d.get("map_id", "")
        st.tile = tuple(d.get("tile") or (0, 0))
        st.facing = d.get("facing", "down")
        st.z = int(d.get("z", 0))
        st.seen = set(d.get("seen", []))
        st.caught = set(d.get("caught", []))
        st.regiondex = list(d.get("regiondex", []))
        st.repel_steps = int(d.get("repel_steps", 0))
        st.badges = set(d.get("badges", []))
        st.visited_maps = set(d.get("visited_maps", []))
        st.player_name = d.get("player_name", "")
        st.player_sprite = d.get("player_sprite", "")
        st.trainer_id = int(d.get("trainer_id")
                            or random.Random(st.player_name).randrange(1, 65536))
        st.started = d.get("started", "")
        st.steps = int(d.get("steps", 0))
        st.bike = d.get("bike", "")
        st.registered = d.get("registered", "")
        st.plots = {k: dict(v) for k, v in d.get("plots", {}).items()}
        for k in ("wild", "rematch", "phone", "partner", "safari",
                  "poketch", "weather", "seals", "platforms", "options"):
            setattr(st, k, copy.deepcopy(d.get(k) or {}))
        st.daycare = [PokemonState.from_dict(p, data)
                      for p in d.get("daycare", [])]
        st.nursery = copy.deepcopy(d.get("nursery") or {})
        if st.nursery.get("egg"):
            st.nursery["egg"] = PokemonState.from_dict(st.nursery["egg"], data)
        st.names = {str(k): str(v) for k, v in d.get("names", {}).items()}
        st.playtime = float(d.get("playtime", 0) or 0)
        return st
