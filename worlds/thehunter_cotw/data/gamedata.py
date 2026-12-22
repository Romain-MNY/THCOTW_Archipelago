"""Game data tables (species, reserves, equipment, towers) shipped with the world."""
import json
import pkgutil
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional

from .dlc import dlc_of


@dataclass(frozen=True)
class Species:
    key: str
    name: str
    harvest_hash: int
    log_hash: Optional[int]
    animal_class: int
    reserves: FrozenSet[str]


@dataclass(frozen=True)
class Reserve:
    key: str
    name: str
    reserve_id: int
    region_hashes: FrozenSet[int]
    dlc: str


@dataclass(frozen=True)
class Equip:
    key: str
    name: str
    hash: int
    dlc: str
    price: int


@dataclass(frozen=True)
class Ammo(Equip):
    weapons: FrozenSet[str] = frozenset()
    class_min: int = 1
    class_max: int = 9
    box_size: int = 10


@dataclass(frozen=True)
class Tower:
    key: str
    name: str
    reserve: str


@dataclass
class GameData:
    species: Dict[str, Species]
    reserves: Dict[str, Reserve]
    weapons: Dict[str, Equip]
    ammo: Dict[str, Ammo]
    scopes: Dict[str, Equip]
    towers: Dict[str, Tower] = field(default_factory=dict)
    tower_icons: Dict[str, FrozenSet[int]] = field(default_factory=dict)  # reserve key -> map icon ids
    ids: Dict[str, List[str]] = field(default_factory=dict)  # kind -> game keys in item/check ID order: only ever add at the end

    def __post_init__(self):
        self._by_hash = {}
        for kind in (self.weapons, self.ammo, self.scopes):
            for e in kind.values():
                self._by_hash[e.hash] = e.key
        self._sp_harvest = {s.harvest_hash: s.key for s in self.species.values()}
        self._sp_log = {s.log_hash: s.key for s in self.species.values() if s.log_hash is not None}
        self._res_id = {r.reserve_id: r.key for r in self.reserves.values()}
        self._res_region = {h: r.key for r in self.reserves.values() for h in r.region_hashes}

    def by_hash(self, h: int) -> Optional[str]:
        return self._by_hash.get(h)

    def species_by_harvest_hash(self, h: int) -> Optional[str]:
        return self._sp_harvest.get(h)

    def species_by_log_hash(self, h: int) -> Optional[str]:
        return self._sp_log.get(h)

    def reserve_by_id(self, i: int) -> Optional[str]:
        return self._res_id.get(i)

    def reserve_by_region_hash(self, h: int) -> Optional[str]:
        return self._res_region.get(h)


def _load(name: str):
    return json.loads(pkgutil.get_data(__package__, name).decode("utf-8"))


def load_gamedata() -> GameData:
    sp = {k: Species(k, v["name"], v["harvest_hash"], v.get("log_hash"), v["class"],
                     frozenset(v["reserves"]))
          for k, v in _load("species.json")["species"].items()}
    rs = {k: Reserve(k, v["name"], v["reserve_id"], frozenset(v["region_hashes"]), v["dlc"])
          for k, v in _load("reserves.json")["reserves"].items()}
    eq = _load("equipment.json")
    weapons = {k: Equip(k, v["name"], v["hash"], dlc_of(v["name"]), v["price"]) for k, v in eq["weapons"].items()}
    scopes = {k: Equip(k, v["name"], v["hash"], dlc_of(v["name"]), v["price"]) for k, v in eq["scopes"].items()}
    ammo = {k: Ammo(k, v["name"], v["hash"], dlc_of(v["name"]), v["price"], frozenset(v["weapons"]),
                    v["class_min"], v["class_max"], v["box_size"]) for k, v in eq["ammo"].items()}
    icons = {k: frozenset(v) for k, v in _load("tower_icons.json")["tower_icons"].items()}
    towers = {f"{r}_{n}": Tower(f"{r}_{n}", f"{rs[r].name} {n}", r)
              for r, ids in icons.items() for n in range(1, len(ids) + 1)}
    return GameData(sp, rs, weapons, ammo, scopes, towers, icons, _load("ids.json"))


def load_pictures() -> Dict[str, Dict[str, int]]:
    """Table -> game key -> hash of its picture in the game archives (made by tools/extract_pictures.py)."""
    return _load("pictures.json")
