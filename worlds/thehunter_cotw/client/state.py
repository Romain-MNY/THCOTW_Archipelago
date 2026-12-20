"""Per-seed client state, kept outside OneDrive in %LOCALAPPDATA%\\COTW_AP."""
import json
import os
from dataclasses import asdict, dataclass, field
from typing import List, Optional, Set

from ..game.judge import Granted


def state_root() -> str:
    return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "COTW_AP")


def state_path(seed: str, slot: str) -> str:
    return os.path.join(state_root(), f"{seed}_{slot}", "state.json")


@dataclass
class RunState:
    seed: str
    slot: str
    run_start: int
    applied_index: int
    pending: List[int]
    checks_sent: Set[int]
    unlocked_ammo: Set[str]
    granted: Granted
    sp_confirmed_pid: Optional[int]
    backup_dir: str
    seen_kills: Set[int] = field(default_factory=set)

    @classmethod
    def new(cls, seed: str, slot: str, run_start: int, backup_dir: str) -> "RunState":
        return cls(seed, slot, run_start, 0, [], set(), set(), Granted(), None, backup_dir)

    def save(self, path: str) -> None:
        d = asdict(self)
        for k in ("checks_sent", "unlocked_ammo", "seen_kills"):
            d[k] = sorted(d[k])
        d["granted"] = {k: sorted(v) for k, v in d["granted"].items()}
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
        os.replace(tmp, path)


def load(path: str) -> RunState:
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    d["granted"] = Granted(**{k: set(v) for k, v in d["granted"].items()})
    for k in ("checks_sent", "unlocked_ammo", "seen_kills"):
        d[k] = set(d.get(k, []))
    return RunState(**d)
