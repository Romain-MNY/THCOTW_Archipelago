"""Per-seed client state, kept outside OneDrive in %LOCALAPPDATA%\\COTW_AP."""
import glob
import json
import os
import time
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Set, Tuple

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
    clean_kills: List[List] = field(default_factory=list)  # [species key, save medal rank]
    tower_stat: Optional[int] = None  # last seen value of the tower stat
    icon_counts: Dict[str, int] = field(default_factory=dict)  # reserve key -> claimed icons
    towers_done: Dict[str, int] = field(default_factory=dict)  # reserve key -> towers credited
    old_profile: List[int] = field(default_factory=list)  # [level, xp] of the backed-up real profile

    @classmethod
    def new(cls, seed: str, slot: str, run_start: int, backup_dir: str) -> "RunState":
        return cls(seed, slot, run_start, 0, [], set(), set(), Granted(), None, backup_dir)

    def begin(self, backup_dir: str, old_profile: List[int], now: int) -> None:
        """/startrun: New Game wipes storage, so every received item is due again."""
        self.backup_dir, self.old_profile, self.run_start = backup_dir, old_profile, now
        self.applied_index, self.pending = 0, []
        self.tower_stat, self.icon_counts = 0, {}

    def end(self) -> None:
        """/endrun: the real save is back; nothing may touch it."""
        self.backup_dir = ""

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


def open_run(seed: str, slot: str) -> Tuple[str, RunState, bool]:
    """(path, state, is new) for this seed and slot."""
    path = state_path(seed, slot)
    if os.path.exists(path):
        return path, load(path), False
    run = RunState.new(seed, slot, int(time.time()), "")
    run.save(path)
    return path, run, True


def active_run() -> Optional[str]:
    """State file of a run (any seed) whose real save is still waiting in a backup."""
    for path in glob.glob(os.path.join(glob.escape(state_root()), "*", "state.json")):
        if load(path).backup_dir:
            return path
    return None
