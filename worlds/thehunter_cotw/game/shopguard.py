"""Shop guard: find shop buys of locked gear and say what to take back and refund."""
from dataclasses import dataclass
from typing import Dict, List

from ..data.gamedata import GameData
from .judge import Granted


@dataclass(frozen=True)
class Action:
    kind: str  # "remove_refund"
    hash: int
    refund: int


def check_owned(before: Dict[int, int], after: Dict[int, int], granted: Granted,
                unlocked_ammo: set, data: GameData) -> List[Action]:
    acts = []
    for h, amount in after.items():
        gained = amount - before.get(h, 0)
        if gained <= 0:
            continue
        key = data.by_hash(h)
        if key in data.weapons and key not in granted.weapons:
            acts.append(Action("remove_refund", h, data.weapons[key].price))
        elif key in data.scopes and key not in granted.scopes:
            acts.append(Action("remove_refund", h, data.scopes[key].price))
        elif key in data.ammo and key not in unlocked_ammo:
            a = data.ammo[key]
            boxes = -(-gained // a.box_size)
            acts.append(Action("remove_refund", h, boxes * a.price))
    return acts
