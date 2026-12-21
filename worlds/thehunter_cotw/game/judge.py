"""Decide whether a kill counts (spec §5.2 and §5.8)."""
from dataclasses import dataclass, field
from typing import List, Optional, Set

from ..data.gamedata import GameData
from .tracker import Kill

MEDAL = {0: "diamond", 1: "gold", 2: "silver", 3: "bronze", 4: None}  # provisional, see Task 8


@dataclass
class Granted:
    weapons: Set[str] = field(default_factory=set)
    ammo: Set[str] = field(default_factory=set)
    scopes: Set[str] = field(default_factory=set)
    reserves: Set[str] = field(default_factory=set)


@dataclass
class Verdict:
    ok: bool
    species: Optional[str]
    medal: Optional[str]
    reasons: List[str]


def _check_gear(h, granted: Granted, data: GameData, reasons: List[str]) -> None:
    kinds = (("weapon", data.weapons, granted.weapons), ("ammo", data.ammo, granted.ammo),
             ("scope", data.scopes, granted.scopes))
    for s in h.shots:
        for (label, table, have), value in zip(kinds, (s.weapon, s.ammo, s.scope)):
            if label == "scope" and value == 0:
                continue
            key = data.by_hash(value)
            if key is None or key not in table:
                msg = f"unknown {label}: {value}"
            elif key in have:
                continue
            else:
                msg = f"{label} not received: {table[key].name}"
            if msg not in reasons:
                reasons.append(msg)


def judge(kill: Kill, granted: Granted, data: GameData) -> Verdict:
    reasons: List[str] = []
    h, e = kill.harvest, kill.log
    species = (data.species_by_harvest_hash(h.species_hash) if h else None) or data.species_by_log_hash(e.species_hash)
    reserve = data.reserve_by_region_hash(e.region_hash) or (data.reserve_by_id(h.reserve_id) if h else None)
    if species is None:
        reasons.append("unknown species")
    if reserve is None:
        reasons.append("unknown reserve")
    elif reserve not in granted.reserves:
        reasons.append(f"reserve not received: {data.reserves[reserve].name}")
    if h:
        if h.integrity != 0:
            reasons.append("harvest check failed")
        _check_gear(h, granted, data, reasons)
    else:  # the game keeps the details of the last kill only
        reasons.append("could not be checked: the game kept no harvest details (another kill came after it, "
                       "or the client was closed)")
    rank = h.score_rank if h else e.medal_rank
    return Verdict(not reasons, species, MEDAL.get(rank), reasons)
