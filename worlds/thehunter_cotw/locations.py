from typing import Dict, List, Tuple

from BaseClasses import Location

from .data.gamedata import GameData
from .items import BASE_ID, GAME

LOC_BLOCK = {"kill": 0x0000, "tower": 0x1000, "medal": 0x2000, "weapon": 0x3000}
MEDALS: List[Tuple[str, int, Tuple[int, ...]]] = [  # name, save rank, milestones
    ("Bronze", 3, (1, 5, 10, 20)), ("Silver", 2, (1, 5, 10, 20)),
    ("Gold", 1, (1, 5, 10, 20)), ("Diamond", 0, (1, 2, 5)),
]
SPECIES_PER_TROPHY = {"Bronze": 1, "Silver": 1, "Gold": 1, "Diamond": 2}


class COTWLocation(Location):
    game = GAME


def kill_location(data: GameData, species: str) -> str:
    return f"Clean Kill: {data.species[species].name}"


def tower_location(data: GameData, tower: str) -> str:
    t = data.towers[tower]
    return f"Tower: {data.reserves[t.reserve].name} #{tower.rsplit('_', 1)[1]}"


def weapon_location(data: GameData, weapon: str) -> str:
    return f"Weapon Kill: {data.weapons[weapon].name}"


def medal_location(medal: str, n: int) -> str:
    return f"{medal} Trophies: {n}"


def location_table(data: GameData) -> Dict[str, int]:
    t: Dict[str, int] = {}
    for i, k in enumerate(sorted(data.species)):
        t[kill_location(data, k)] = BASE_ID + LOC_BLOCK["kill"] + i
    for i, k in enumerate(sorted(data.towers)):
        t[tower_location(data, k)] = BASE_ID + LOC_BLOCK["tower"] + i
    i = 0
    for medal, _, ns in MEDALS:
        for n in ns:
            t[medal_location(medal, n)] = BASE_ID + LOC_BLOCK["medal"] + i
            i += 1
    for i, k in enumerate(sorted(data.weapons)):
        t[weapon_location(data, k)] = BASE_ID + LOC_BLOCK["weapon"] + i
    return t
