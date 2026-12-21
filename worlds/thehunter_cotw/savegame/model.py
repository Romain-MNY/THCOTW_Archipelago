"""Typed views of the COTW save files the client needs."""
import os
import struct
from dataclasses import dataclass
from typing import Optional, Set

from .adf import parse_adf
from .savefile import read_save

TROPHY_FILE = "trophy_lodges_adf"
LOG_FILE = "hunting_log_adf"
PROFILE_FILE = "thp_player_profile_adf"


@dataclass(frozen=True)
class Shot:
    weapon: int
    ammo: int
    scope: int
    distance: float


@dataclass(frozen=True)
class Harvest:
    species_hash: int
    reserve_id: int
    harvested_at: int
    score_rank: int
    trophy_score: float
    integrity: int
    shots: tuple


@dataclass(frozen=True)
class LogEntry:
    species_hash: int
    region_hash: int
    timestamp: int
    medal_rank: int
    score: float


@dataclass(frozen=True)
class Profile:
    level: int
    xp: int
    skill_points: int
    perk_points: int
    cash: int
    owned: tuple
    amounts: tuple
    spent_fingerprint: bytes
    owned_fingerprint: bytes


def _find(node, key):
    if isinstance(node, dict):
        if key in node:
            return node[key]
        for v in node.values():
            r = _find(v, key)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = _find(v, key)
            if r is not None:
                return r
    return None


def _harvest(h: dict) -> Optional[Harvest]:
    if not h or not h.get("HarvestedAt"):
        return None
    shots = tuple(Shot(s["WeaponHash"], s["AmmoHash"], s["ScopeHash"], s["ShotDistance"])
                  for s in h["ProjectileHitInfo"])
    return Harvest(h["Type"], h["HarvestReserve"], h["HarvestedAt"], h["ScoreRank"],
                   h["TrophyScore"], h["IntegrityCheckResult"], shots)


def read_harvests(save_dir: str):
    root = parse_adf(read_save(os.path.join(save_dir, TROPHY_FILE))).root
    last = _harvest(_find(root, "LastHarvest"))
    saved = [x for x in (_harvest(h) for h in _find(root, "SavedHarvests") or []) if x]
    return last, saved


def read_hunting_log(save_dir: str) -> list:
    root = parse_adf(read_save(os.path.join(save_dir, LOG_FILE))).root
    entries = [LogEntry(e["SpeciesName"], e["RegionName"], e["Timestamp"], e["TrophyScore"], e["Score"])
               for e in _find(root, "HarvestHistory") or []]
    return sorted(entries, key=lambda e: e.timestamp, reverse=True)


def read_profile(save_dir: str) -> Profile:
    r = parse_adf(read_save(os.path.join(save_dir, PROFILE_FILE))).root
    spent = struct.pack("<16I", *r["SkillPointsSpent"]) + struct.pack("<16I", *r["PerkPointsSpent"])
    owned = tuple(r["EquipmentOwned"])
    return Profile(r["Level"], r["Xp"], r["SkillPoints"], r["PerkPoints"], r["Cash"],
                   owned, tuple(r["EquipmentAmount"]), spent, struct.pack("<16I", *owned[:16]))


def claimed_icons(save_dir: str, reserve_id: int) -> Set[int]:
    """Ids of the map icons at State 2 (claimed/discovered) in found_icons_<reserve_id>."""
    path = os.path.join(save_dir, f"found_icons_{reserve_id}")
    if not os.path.exists(path):
        return set()
    return {i["Id"] for i in parse_adf(read_save(path)).root.get("IconData") or [] if i.get("State") == 2}
