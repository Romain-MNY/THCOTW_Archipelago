"""Logic: what the player needs to make a clean kill (spec §5.2, §5.8)."""
from typing import Callable, Dict, List, Set, Tuple

from BaseClasses import CollectionState

from .data.gamedata import GameData
from .items import bundle_item, reserve_item

# per species: reserve items, and (ammo item or None, weapon items) pairs; any pair suffices
KillReq = Tuple[List[str], List[Tuple[str, List[str]]]]


def kill_requirements(data: GameData, reserves: Set[str], weapons: Set[str], bundle: bool) -> Dict[str, KillReq]:
    out: Dict[str, KillReq] = {}
    for sk, s in data.species.items():
        res = sorted(reserve_item(data, r) for r in s.reserves & reserves)
        if not res:
            continue
        pairs = []
        if bundle:
            for w in sorted(weapons):
                if any(w in a.weapons and a.class_min <= s.animal_class <= a.class_max for a in data.ammo.values()):
                    pairs.append(("", [bundle_item(data, w)]))
        else:
            for a in data.ammo.values():
                ws = sorted(data.weapons[w].name for w in a.weapons & weapons)
                if ws and a.class_min <= s.animal_class <= a.class_max:
                    pairs.append((a.name, ws))
        if pairs:
            out[sk] = (res, pairs)
    return out


def can_kill(state: CollectionState, player: int, req: KillReq) -> bool:
    res, pairs = req
    if not state.has_any(res, player):
        return False
    return any((not ammo or state.has(ammo, player)) and state.has_any(ws, player) for ammo, ws in pairs)


def killable_count(state: CollectionState, player: int, reqs: Dict[str, KillReq]) -> int:
    return sum(1 for r in reqs.values() if can_kill(state, player, r))


def species_rule(player: int, req: KillReq) -> Callable[[CollectionState], bool]:
    return lambda state: can_kill(state, player, req)


def count_rule(player: int, reqs: Dict[str, KillReq], n: int) -> Callable[[CollectionState], bool]:
    return lambda state: killable_count(state, player, reqs) >= n
