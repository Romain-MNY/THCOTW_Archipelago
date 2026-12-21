"""Per-seed client state, kept outside OneDrive in %LOCALAPPDATA%\\COTW_AP."""
import glob
import json
import os
import time
from dataclasses import asdict, dataclass, field, fields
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
    unlocked_ammo: Set[str]
    granted: Granted
    sp_confirmed_pid: Optional[int]
    backup_dir: str
    seen_kills: Set[int] = field(default_factory=set)
    clean_kills: List[List] = field(default_factory=list)  # [species key, save medal rank]
    old_profile: List[int] = field(default_factory=list)  # [level, xp] of the backed-up real profile
    starter_wiped: bool = False  # New Game's own guns, ammo and scopes were taken out
    save_dir: str = ""           # the account folder backed up by /startrun; the only one the run touches
    last_backup_dir: str = ""    # kept after /endrun so the restore can be repeated
    ended_at: float = 0
    fresh_seen: bool = False     # the run's New Game profile has been loaded at least once
    sp_ports: List[int] = field(default_factory=list)  # UDP ports open when the player typed /sp
    # what the game has written to its save, to give the rest again after a crash
    game_pid: Optional[int] = None
    applied_at: float = 0
    saved_index: int = 0
    saved_wiped: bool = False

    @classmethod
    def new(cls, seed: str, slot: str, run_start: int, backup_dir: str) -> "RunState":
        return cls(seed, slot, run_start, 0, set(), Granted(), None, backup_dir)

    def begin(self, save_dir: str, backup_dir: str, old_profile: List[int], now: int) -> None:
        """/startrun: New Game wipes storage, so every received item is due again."""
        self.backup_dir, self.old_profile, self.run_start = backup_dir, old_profile, now
        self.save_dir, self.last_backup_dir = save_dir, backup_dir
        self.applied_index, self.starter_wiped, self.fresh_seen = 0, False, False
        self.game_pid, self.applied_at, self.saved_index, self.saved_wiped = None, 0, 0, False

    def end(self) -> None:
        """/endrun: the real save is back; nothing may touch it."""
        self.last_backup_dir, self.backup_dir, self.ended_at = self.backup_dir, "", time.time()

    def sync_with_save(self, pid: int, saved_at: float) -> None:
        """Items live in the game's memory until it saves. If the game was restarted before
        that, count back to what its save file holds, so the rest is given again."""
        if self.game_pid is None or saved_at > self.applied_at + 1:
            self.saved_index, self.saved_wiped = self.applied_index, self.starter_wiped
        if self.game_pid not in (None, pid):
            self.applied_index, self.starter_wiped = self.saved_index, self.saved_wiped
        self.game_pid = pid

    def save(self, path: str) -> None:
        d = asdict(self)
        for k in ("unlocked_ammo", "seen_kills"):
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
    for k in ("unlocked_ammo", "seen_kills"):
        d[k] = set(d.get(k, []))
    known = {f.name for f in fields(RunState)}  # skip fields older clients wrote
    return RunState(**{k: v for k, v in d.items() if k in known})


def open_run(seed: str, slot: str) -> Tuple[str, RunState, bool]:
    """(path, state, is new) for this seed and slot."""
    path = state_path(seed, slot)
    if os.path.exists(path):
        return path, load(path), False
    run = RunState.new(seed, slot, int(time.time()), "")
    run.save(path)
    return path, run, True


def last_ended() -> Optional[str]:
    """State file of the run that was ended last."""
    runs = [(load(p).ended_at, p) for p in glob.glob(os.path.join(glob.escape(state_root()), "*", "state.json"))]
    return max((r for r in runs if r[0]), default=(0, None))[1]


def active_run() -> Optional[str]:
    """State file of a run (any seed) whose real save is still waiting in a backup."""
    for path in glob.glob(os.path.join(glob.escape(state_root()), "*", "state.json")):
        if load(path).backup_dir:
            return path
    return None
