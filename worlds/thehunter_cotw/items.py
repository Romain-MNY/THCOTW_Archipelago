from typing import Dict, List, Optional, Set

from BaseClasses import Item, ItemClassification

from .data.gamedata import GameData

GAME = "theHunter Call of the Wild"
BASE_ID = 0xC070000
BLOCK = {"reserve": 0x0000, "weapon": 0x1000, "ammo": 0x2000, "scope": 0x3000, "bundle": 0x4000, "filler": 0x5000, "tent": 0x6000}
TENT, TENT_HASH = "Tent", 1536931832  # equipment_tent_01 (camo) in equipment_data.bin
FILLER = ["Cash", "Skill Point", "Perk Point"]
FILLER_WEIGHTS = [60, 20, 20]


class COTWItem(Item):
    game = GAME


def reserve_item(data: GameData, key: str) -> str:
    return f"Reserve: {data.reserves[key].name}"


def bundle_item(data: GameData, weapon: str) -> str:
    return f"{data.weapons[weapon].name} + Ammo"


def item_table(data: GameData) -> Dict[str, int]:
    """Every item and its ID. New seeds have no guns or ammo on their own; seeds up to v0.1.3 can, so they keep their IDs."""
    t: Dict[str, int] = {}
    for i, k in enumerate(sorted(data.reserves)):
        t[reserve_item(data, k)] = BASE_ID + BLOCK["reserve"] + i
    for i, k in enumerate(sorted(data.weapons)):
        t[data.weapons[k].name] = BASE_ID + BLOCK["weapon"] + i
        t[bundle_item(data, k)] = BASE_ID + BLOCK["bundle"] + i
    for i, k in enumerate(sorted(data.ammo)):
        t[data.ammo[k].name] = BASE_ID + BLOCK["ammo"] + i
    for i, k in enumerate(sorted(data.scopes)):
        t[data.scopes[k].name] = BASE_ID + BLOCK["scope"] + i
    for i, n in enumerate(FILLER):
        t[n] = BASE_ID + BLOCK["filler"] + i
    t[TENT] = BASE_ID + BLOCK["tent"]
    return t


def ammo_for(data: GameData, weapon: str, ammo: Optional[Set[str]] = None) -> List[str]:
    """Ammo keys that fit `weapon`, limited to `ammo` if given."""
    return sorted(k for k, a in data.ammo.items() if weapon in a.weapons and (ammo is None or k in ammo))


def item_hashes(data: GameData, ammo: Optional[Set[str]] = None) -> Dict[str, List[int]]:
    """Game item hashes each AP item puts in storage (bundles: gun + every fitting ammo in `ammo`)."""
    out: Dict[str, List[int]] = {TENT: [TENT_HASH]}
    for k, w in data.weapons.items():
        out[w.name] = [w.hash]
        out[bundle_item(data, k)] = [w.hash] + [data.ammo[a].hash for a in ammo_for(data, k, ammo)]
    for t in (data.ammo, data.scopes):
        for e in t.values():
            out[e.name] = [e.hash]
    return out


def classification(name: str, data: GameData) -> ItemClassification:
    if name in FILLER:
        return ItemClassification.filler
    if name == TENT or any(name == s.name for s in data.scopes.values()):
        return ItemClassification.useful
    return ItemClassification.progression
