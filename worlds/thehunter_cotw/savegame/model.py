"""Typed views of the COTW save files the client needs."""
import os
import struct
from dataclasses import dataclass
from typing import Optional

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


STATS_FILE = "statistics_adf"
TOWER_STAT = 2431309712  # lookout towers claimed (findings Step 3)


def read_stat(save_dir: str, name_hash: int) -> Optional[int]:
    """IntValue of the first stat with this name hash, or None."""
    r = parse_adf(read_save(os.path.join(save_dir, STATS_FILE))).root
    names = r["StatsNameHash"]
    return r["StatsData"][names.index(name_hash)]["IntValue"] if name_hash in names else None


def count_claimed_icons(save_dir: str, reserve_id: int) -> int:
    """Map icons at State 2 in found_icons_<reserve_id> (0 if the file is missing)."""
    path = os.path.join(save_dir, f"found_icons_{reserve_id}")
    if not os.path.exists(path):
        return 0
    return sum(1 for i in parse_adf(read_save(path)).root.get("IconData") or [] if i.get("State") == 2)
