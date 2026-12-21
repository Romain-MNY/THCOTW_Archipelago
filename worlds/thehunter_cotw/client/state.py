"""Per-seed client state, kept outside OneDrive in %LOCALAPPDATA%\\COTW_AP."""
import glob
import hashlib
import json
import os
import re
import sys
import time
from dataclasses import asdict, dataclass, field, fields
from typing import Iterator, List, Optional, Set, Tuple

from ..game.judge import Granted


def state_root() -> str:
    return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "COTW_AP")


def state_path(seed: str, slot: str) -> str:
    name = slot
    if not re.fullmatch(r"[A-Za-z0-9 _-]*[A-Za-z0-9_-]", slot):  # not safe as a Windows folder name
        name = re.sub(r"[^A-Za-z0-9_-]", "_", slot) + "_" + hashlib.sha256(slot.encode()).hexdigest()[:8]
    return os.path.join(state_root(), f"{seed}_{name}", "state.json")


def lock_client():
    """An open file only one client can hold, or None. Two clients would give every item twice.
    Windows drops the lock when the client ends, however it ends."""
    os.makedirs(state_root(), exist_ok=True)
    f = open(os.path.join(state_root(), "client.lock"), "a")
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


class StateDamaged(Exception):
    """A state.json that cannot be read. Its folder may still hold a real save."""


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
            f.flush()
            os.fsync(f.fileno())  # a power cut must not leave an empty file
        os.replace(tmp, path)


def load(path: str) -> RunState:
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        d["granted"] = Granted(**{k: set(v) for k, v in d["granted"].items()})
        for k in ("unlocked_ammo", "seen_kills"):
            d[k] = set(d.get(k, []))
        known = {f.name for f in fields(RunState)}  # skip fields older clients wrote
        return RunState(**{k: v for k, v in d.items() if k in known})
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise StateDamaged(f"{path}: {e}") from e


def open_run(seed: str, slot: str) -> Tuple[str, RunState, bool]:
    """(path, state, is new) for this seed and slot."""
    path = state_path(seed, slot)
    if os.path.exists(path):
        return path, load(path), False
    run = RunState.new(seed, slot, int(time.time()), "")
    run.save(path)
    return path, run, True


def _state_files() -> List[str]:
    return sorted(glob.glob(os.path.join(glob.escape(state_root()), "*", "state.json")))


def _runs() -> Iterator[Tuple[str, RunState]]:
    for path in _state_files():
        try:
            yield path, load(path)
        except StateDamaged:
            continue  # damaged_runs() reports it


def damaged_runs() -> List[str]:
    """Run folders whose state cannot be read but that hold a backup: maybe a real save waiting."""
    out = []
    for path in _state_files():
        folder = os.path.dirname(path)
        try:
            load(path)
        except StateDamaged:
            if glob.glob(os.path.join(glob.escape(folder), "backup_*")):
                out.append(folder)
    return out


def last_ended() -> Optional[str]:
    """State file of the run that was ended last."""
    return max(((run.ended_at, path) for path, run in _runs() if run.ended_at), default=(0, None))[1]


def active_run() -> Optional[str]:
    """State file of a run (any seed) whose real save is still waiting in a backup."""
    return next((path for path, run in _runs() if run.backup_dir), None)
