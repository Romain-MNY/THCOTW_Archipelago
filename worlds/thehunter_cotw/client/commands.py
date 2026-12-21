"""/startrun and /endrun: which account folder is backed up, and which one is put back."""
import ctypes
import os
import sys
import time
from typing import List, Tuple

from ..savegame.model import read_profile
from ..savegame.savefile import SaveBusy
from . import runctl
from .state import active_run, damaged_runs, last_ended, load

BUSY = "Busy with the game right now; try again in a few seconds."


def documents_dir() -> str:
    if sys.platform == "win32":
        import uuid
        buf = ctypes.c_wchar_p()
        guid = uuid.UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")  # FOLDERID_Documents
        g = (ctypes.c_byte * 16).from_buffer_copy(guid.bytes_le)
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(buf)) == 0:
            return buf.value
    return os.path.join(os.path.expanduser("~"), "Documents")


def save_dirs() -> List[str]:
    """Every Steam account folder with a COTW profile."""
    root = os.path.join(documents_dir(), "Avalanche Studios", "COTW", "Saves")
    if not os.path.isdir(root):
        return []
    return sorted(os.path.join(root, d) for d in os.listdir(root)
                  if os.path.exists(os.path.join(root, d, "thp_player_profile_adf")))


def describe(save_dir: str) -> str:
    try:
        p = read_profile(save_dir)
    except SaveBusy:
        return f"{os.path.basename(save_dir)}: unreadable profile"
    return f"{os.path.basename(save_dir)}: level {p.level}, ${p.cash}"


def pick(command: str, account: str) -> Tuple[str, str]:
    """(save folder, "") or ("", what to tell the player). Never guesses between two accounts."""
    dirs = save_dirs()
    if not dirs:
        return "", "COTW save folder not found (Documents/Avalanche Studios/COTW/Saves)."
    found = [d for d in dirs if os.path.basename(d).endswith(account)]
    if len(found) == 1:
        return found[0], ""
    lines = "\n".join("  " + describe(d) for d in dirs)
    return "", (f"Which Steam account do you play on? Type {command} and the last digits of its ID, "
                f"for example: {command} {os.path.basename(dirs[0])[-4:]}\n{lines}")


def damaged_note(folders: List[str]) -> str:
    return ("The state.json file here is damaged, but the folder holds a save backup:\n" +
            "\n".join(f"  {f}" for f in folders) +
            "\nIf that is your real save and it is not back yet, copy the backup folder's files into your save folder (see 'Restore by hand' in the setup guide). Then delete that state.json.")


def start(ctx, *args: str) -> str:
    """Back up the real save; returns the message for the player."""
    if getattr(ctx, "ticking", False):
        return BUSY
    if not ctx.run:
        return "Connect to the server first."
    if active_run():
        return "A run is already active. Type /endrun first, so your real save is put back."
    if damaged_runs():
        return "No run started. " + damaged_note(damaged_runs())
    save_dir, ask = pick("/startrun", next((a for a in args if a != "force"), ""))
    if ask:
        return ask
    try:
        p = read_profile(save_dir)
        backup = runctl.start_run(save_dir, os.path.dirname(ctx.state_path), "force" in args)
    except runctl.GameRunning:
        return "Close the game first."
    except runctl.NotRealSave as e:
        return (f"{e} Nothing was backed up. Put your real save back first, then type /startrun again before "
                "you pick New Game. If this really is your own save, add the word force to the command.")
    except (OSError, SaveBusy) as e:
        return f"Backup failed, no run started: {e}"
    ctx.run.begin(save_dir, backup, [p.level, p.xp], int(time.time()))
    ctx.run.save(ctx.state_path)
    ctx.__dict__.pop("_cotw", None)
    return f"Backed up {describe(save_dir)} to {backup}. Start the game and pick NEW GAME."


def end(ctx, *args: str) -> str:
    """Put the real save back, for the active run of any seed; no connection needed."""
    if getattr(ctx, "ticking", False):
        return BUSY
    again = "again" in args
    path = last_ended() if again else active_run()
    if not path and damaged_runs():
        return "No readable run to end. " + damaged_note(damaged_runs())
    if not path:
        return "No run to end. If Steam put the run's save back after /endrun, type /endrun again (both words)."
    run = ctx.run if ctx.run and ctx.state_path == path else load(path)
    backup = run.last_backup_dir if again else run.backup_dir
    save_dir = run.save_dir
    if not save_dir:  # started with an older client
        save_dir, ask = pick("/endrun", next((a for a in args if a != "again"), ""))
        if ask:
            return ask
    try:
        if again:
            p = read_profile(save_dir)
            if active_run() or [p.level, p.xp] >= list(run.old_profile):
                return f"Nothing changed: {describe(save_dir)} is not an old run's save. The backup is in {backup}."
        ap = runctl.end_run(save_dir, backup)
    except runctl.GameRunning:
        return "Close the game first."
    except (OSError, SaveBusy) as e:
        return (f"Your real save is NOT fully back yet: {e}\nClose anything using the save folder and type "
                f"/endrun{' again' if again else ''} once more. Your backup is safe in {backup}.")
    if not again:
        run.end()
    run.save(path)
    ctx.__dict__.pop("_cotw", None)
    return f"Real save restored: {describe(save_dir)}. Backup: {backup}. AP save kept in {ap}."
