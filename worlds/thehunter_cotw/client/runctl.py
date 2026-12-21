"""Run start / end (spec §5.5, findings Step 5).

Start: back up the whole save folder outside OneDrive; the player then picks New Game,
which makes a clean level-1 profile with $0. End: keep a copy of the AP save, move away
files New Game added, and put every backup file back.
"""
import filecmp
import glob
import os
import shutil
import time

from ..game.memory import find_pid
from ..savegame.model import read_profile
from ..savegame.savefile import SaveBusy


class GameRunning(Exception):
    pass


class NotRealSave(Exception):
    """The current profile looks like a New Game, so backing it up would lose track of the real one."""


def is_game_running() -> bool:
    return find_pid() is not None


def _same_tree(a: str, b: str) -> bool:
    c = filecmp.dircmp(a, b)
    if c.left_only or c.right_only or c.funny_files:
        return False
    if any(not filecmp.cmp(os.path.join(a, f), os.path.join(b, f), shallow=False) for f in c.common_files):
        return False
    return all(_same_tree(os.path.join(a, s), os.path.join(b, s)) for s in c.common_dirs)


def _check_real(save_dir: str) -> None:
    if is_fresh(save_dir):
        raise NotRealSave("The current profile is a new game (level 1, nothing earned).")
    now = read_profile(save_dir)
    for slot in sorted(glob.glob(os.path.join(glob.escape(save_dir), "slots", "*"))):  # the game's older saves
        if os.path.exists(os.path.join(slot, "thp_player_profile_adf")):
            try:
                old = read_profile(slot)
            except (SaveBusy, OSError):
                continue
            if (old.level, old.xp) > (now.level, now.xp):
                raise NotRealSave(f"The current profile is level {now.level}, but the game's older save "
                                  f"in {slot} is level {old.level}.")


def start_run(save_dir: str, state_dir: str, force: bool = False) -> str:
    """Copy the save folder to <state_dir>/backup_<time>; returns that path. Changes nothing in save_dir."""
    if is_game_running():
        raise GameRunning()
    if not force:
        _check_real(save_dir)
    backup = os.path.join(state_dir, time.strftime("backup_%Y%m%d_%H%M%S"))
    shutil.copytree(save_dir, backup)
    if not _same_tree(save_dir, backup):
        raise OSError(f"backup does not match the save folder: {backup}")
    return backup


def is_fresh(save_dir: str) -> bool:
    """True once the player has picked New Game: level 1, no xp, no cash."""
    p = read_profile(save_dir)
    return p.level <= 1 and p.xp == 0 and p.cash == 0


def end_run(save_dir: str, backup_dir: str, keep_ap_copy: bool = True) -> str:
    """Restore the backup into save_dir. Returns the AP copy folder (or "")."""
    if is_game_running():
        raise GameRunning()
    ap_copy = ""
    if keep_ap_copy:
        ap_copy = backup_dir.rstrip("\\/") + "_ap_copy"
        shutil.copytree(save_dir, ap_copy, dirs_exist_ok=True)
    keep = set(os.listdir(backup_dir))
    for name in os.listdir(save_dir):
        if name not in keep:
            path = os.path.join(save_dir, name)
            if not ap_copy:  # never lose a file without a copy
                raise OSError(f"{path} is not in the backup; run with keep_ap_copy")
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    shutil.copytree(backup_dir, save_dir, dirs_exist_ok=True)
    if not _same_tree(save_dir, backup_dir):
        raise OSError("restore does not match the backup")
    return ap_copy
