"""theHunter: Call of the Wild client: save-file checks, live RAM grants, shop guard."""
import asyncio
import ctypes
import logging
import os
import sys
import time
from types import SimpleNamespace
from typing import Callable, Dict, List, Optional, Tuple

from ..data.gamedata import load_gamedata
from ..game.judge import Granted, judge
from ..game.memory import Win32Memory, find_pid, udp_bound
from ..game.ram import InventoryFull, NotFound, ProfileRam
from ..game.shopguard import check_owned
from ..game.tracker import KillTracker
from ..items import FILLER, ammo_for, bundle_item, item_hashes, item_table, reserve_item
from ..locations import MEDALS, kill_location, location_table, medal_location, tower_location
from ..savegame.model import claimed_icons, read_harvests, read_hunting_log, read_profile
from ..savegame.savefile import SaveBusy
from . import runctl
from .state import RunState, active_run, open_run

logger = logging.getLogger("COTWClient")
DATA = load_gamedata()
ITEM_NAMES = {v: k for k, v in item_table(DATA).items()}
LOC_IDS = location_table(DATA)
HASHES = item_hashes(DATA)
GAME = "theHunter Call of the Wild"
POLL_SECONDS = 2.0

# AP item name -> (kind, game key)
_KIND: Dict[str, Tuple[str, str]] = {}
for _k in DATA.reserves:
    _KIND[reserve_item(DATA, _k)] = ("reserve", _k)
for _k, _w in DATA.weapons.items():
    _KIND[_w.name] = ("weapon", _k)
    _KIND[bundle_item(DATA, _k)] = ("bundle", _k)
for _k, _a in DATA.ammo.items():
    _KIND[_a.name] = ("ammo", _k)
for _k, _s in DATA.scopes.items():
    _KIND[_s.name] = ("scope", _k)


START_BOXES = 2         # boxes of each ammo type that come with the starting gun
NEW_GAME_MAX_LEVEL = 5  # above this it cannot be the run's New Game profile


def granted_from(names: List[str]) -> Granted:
    g = Granted()
    for n in names:
        kind, key = _KIND.get(n, ("", ""))
        if kind == "reserve":
            g.reserves.add(key)
        elif kind == "weapon":
            g.weapons.add(key)
        elif kind == "ammo":
            g.ammo.add(key)
        elif kind == "scope":
            g.scopes.add(key)
        elif kind == "bundle":
            g.weapons.add(key)
            g.ammo.update(ammo_for(DATA, key))
    return g


def _core(ctx):
    if not hasattr(ctx, "_cotw"):
        ctx._cotw = SimpleNamespace(pid=None, ram=None, last_owned=None, held_warned=False, wipe_warned=False,
                                    tracker=KillTracker(ctx.run.run_start, ctx.run.seen_kills))
    return ctx._cotw


def _say(ctx, msg: str) -> None:
    (getattr(ctx, "log", None) or logger.info)(msg)


def medal_and_goal(run: RunState, slot: dict) -> Tuple[List[str], bool]:
    """Milestone location names earned so far, and whether the goal is met."""
    ranks = [r for _, r in run.clean_kills]
    names = [medal_location(m, n) for m, rank, ns in MEDALS for n in ns
             if sum(1 for r in ranks if r <= rank) >= n]
    amount = slot.get("goal_amount", 15)
    goal = slot.get("goal", "unique_species")
    if goal == "gold_trophies":
        done = sum(1 for r in ranks if r <= 1) >= amount
    elif goal == "diamond_trophies":
        done = sum(1 for r in ranks if r == 0) >= amount
    else:
        done = len({s for s, _ in run.clean_kills}) >= amount
    return names, done


def check_towers(save_dir: str) -> List[str]:
    """Tower locations earned so far: the n-th tower claimed in a reserve is its check #n.
    Read from each tower's own map icon; the game's tower statistic is a lifetime total."""
    out: List[str] = []
    for r, icons in DATA.tower_icons.items():
        try:
            claimed = icons & claimed_icons(save_dir, DATA.reserves[r].reserve_id)
        except (SaveBusy, OSError, KeyError):
            continue
        out += [tower_location(DATA, f"{r}_{n}") for n in range(1, len(claimed) + 1) if f"{r}_{n}" in DATA.towers]
    return out


def apply_one(ram: ProfileRam, name: str, slot: dict) -> None:
    if name == "Cash":
        ram.add_cash(int(slot.get("cash_filler_amount", 5000)))
    elif name == "Skill Point":
        ram.add_skill_points(1)
    elif name == "Perk Point":
        ram.add_perk_points(1)
    elif not name.startswith("Reserve: "):
        for h in slot.get("item_hash", {}).get(name) or HASHES.get(name, []):
            key = DATA.by_hash(h)
            boxes = START_BOXES if name in slot.get("start_kit", ()) else 1
            ram.add_item(h, boxes * DATA.ammo[key].box_size if key in DATA.ammo else 1)


def _gear(key: str):
    """The gun, ammo or scope behind a key, else None."""
    return DATA.weapons.get(key) or DATA.ammo.get(key) or DATA.scopes.get(key)


def wipe_starter(ctx, ram: ProfileRam, level: int) -> None:
    """Take out the guns, ammo and scopes New Game hands out, before the first grant."""
    run = ctx.run
    if run.starter_wiped or run.applied_index:
        return
    if level > NEW_GAME_MAX_LEVEL:  # not a new game: never strip a real profile
        if not ctx._cotw.wipe_warned:
            ctx._cotw.wipe_warned = True
            _say(ctx, f"This profile is level {level}, not a new game: its gear was left alone.")
        return
    for h, _ in ram.owned():
        if _gear(DATA.by_hash(h)):
            ram.remove_item(h)
    run.starter_wiped = True
    run.save(ctx.state_path)
    _say(ctx, "Starter guns, ammo and scopes removed.")


def _apply_items(ctx, core, granted: Granted, level: int) -> None:
    run = ctx.run
    ram = core.ram
    try:
        wipe_starter(ctx, ram, level)
        for i in range(run.applied_index, len(ctx.items_received)):
            name = ITEM_NAMES.get(ctx.items_received[i].item, "")
            apply_one(ram, name, ctx.slot_data)
            run.applied_index = i + 1
            run.save(ctx.state_path)
            if name and name not in FILLER and not name.startswith("Reserve: "):
                _say(ctx, f"Put in storage: {name}")
        owned = dict(ram.owned())
        if core.last_owned is not None:
            for act in check_owned(core.last_owned, owned, granted, granted.ammo, DATA):
                ram.remove_item(act.hash)
                ram.add_cash(act.refund)
                _say(ctx, f"Locked item taken back and refunded ${act.refund}: {_gear(DATA.by_hash(act.hash)).name}")
            owned = dict(ram.owned())
        core.last_owned = owned
    except InventoryFull:
        _say(ctx, "Storage is full: free a slot and the item will be retried.")
    except NotFound:
        core.ram = None
        _say(ctx, "Could not find your profile in game memory yet; retrying.")


async def tick(ctx, save_dir: str, game_pid: Callable[[], Optional[int]] = find_pid,
               is_sp: Callable[[int], bool] = lambda pid: not udp_bound(pid),
               ram_factory: Optional[Callable[[int, str], ProfileRam]] = None) -> None:
    """One poll of the game: checks, goal, grants and shop guard."""
    run = getattr(ctx, "run", None)
    if run is None or not getattr(ctx, "slot_data", None):
        return
    pid = game_pid()
    if pid is None:
        return
    core = _core(ctx)
    if not run.backup_dir:  # before /startrun or after /endrun: this is the player's real profile
        if not core.held_warned:
            core.held_warned = True
            _say(ctx, "No run started: close the game and type /startrun before you pick New Game. "
                      "Nothing is sent or given until then.")
        return
    if pid != core.pid:
        core.pid, core.ram, core.last_owned = pid, None, None
        if run.sp_confirmed_pid != pid:
            run.sp_confirmed_pid = None
    try:
        log = read_hunting_log(save_dir)
        last, saved = read_harvests(save_dir)
        profile = read_profile(save_dir)
    except SaveBusy:
        return

    hold = bool(run.old_profile) and [profile.level, profile.xp] == list(run.old_profile)
    if hold and not core.held_warned:
        core.held_warned = True
        _say(ctx, "The loaded profile is your old real one (Steam Cloud may have restored your old save). "
                  "Nothing will be given until the AP profile is back.")

    names = [ITEM_NAMES.get(i.item, "") for i in ctx.items_received]
    granted = granted_from(names)
    run.granted, run.unlocked_ammo = granted, set(granted.ammo)

    earned: List[str] = []
    for kill in core.tracker.update(log, last, saved):
        v = judge(kill, granted, DATA)
        sp_name = DATA.species[v.species].name if v.species else "unknown animal"
        if v.ok and not hold:
            rank = kill.harvest.score_rank if kill.harvest else kill.log.medal_rank
            run.clean_kills.append([v.species, rank])
            earned.append(kill_location(DATA, v.species))
        elif not v.ok:
            _say(ctx, f"Kill not counted ({sp_name}): " + "; ".join(v.reasons))
    run.seen_kills = set(core.tracker.seen)
    medals, goal_done = medal_and_goal(run, ctx.slot_data)
    earned += medals
    if not hold:
        earned += check_towers(save_dir)

    allowed = set(ctx.slot_data.get("location_ids", []))
    new = sorted({LOC_IDS[n] for n in earned if n in LOC_IDS} & allowed - run.checks_sent)
    if new:
        await ctx.send_msgs([{"cmd": "LocationChecks", "locations": new}])
        run.checks_sent |= set(new)
    if goal_done and not ctx.finished_game:
        await ctx.send_msgs([{"cmd": "StatusUpdate", "status": 30}])  # ClientStatus.CLIENT_GOAL
        ctx.finished_game = True

    if not hold and (run.sp_confirmed_pid == pid or is_sp(pid)):
        # memory scans can take seconds: keep them off the event loop so the window stays alive
        await asyncio.to_thread(_grant, ctx, core, granted, profile.level, pid, save_dir, ram_factory)
    run.save(ctx.state_path)


def _grant(ctx, core, granted, level: int, pid: int, save_dir: str, ram_factory) -> None:
    if core.ram is None:
        core.ram = (ram_factory or _default_ram)(pid, save_dir)
    if core.ram is not None:
        _apply_items(ctx, core, granted, level)


def _default_ram(pid: int, save_dir: str) -> Optional[ProfileRam]:
    mem = Win32Memory.attach()
    return ProfileRam(mem, lambda: read_profile(save_dir)) if mem else None


# ---------------------------------------------------------------------------- CommonClient glue

def documents_dir() -> str:
    if sys.platform == "win32":
        import uuid
        buf = ctypes.c_wchar_p()
        guid = uuid.UUID("{FDD39AD0-238F-46AF-ADB4-6C85480369C7}")  # FOLDERID_Documents
        g = (ctypes.c_byte * 16).from_buffer_copy(guid.bytes_le)
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(buf)) == 0:
            return buf.value
    return os.path.join(os.path.expanduser("~"), "Documents")


def find_save_dir() -> Optional[str]:
    root = os.path.join(documents_dir(), "Avalanche Studios", "COTW", "Saves")
    if not os.path.isdir(root):
        return None
    dirs = [os.path.join(root, d) for d in os.listdir(root)
            if os.path.exists(os.path.join(root, d, "thp_player_profile_adf"))]
    return max(dirs, key=os.path.getmtime) if dirs else None


def launch(*args) -> None:
    from CommonClient import ClientCommandProcessor, CommonContext, get_base_parser, gui_enabled, \
        handle_url_arg, server_loop

    class COTWCommandProcessor(ClientCommandProcessor):
        def _cmd_startrun(self, force: str = "") -> bool:
            """Back up your real save. Do this BEFORE you pick New Game."""
            ctx = self.ctx
            if not ctx.run:
                self.output("Connect to the server first.")
                return False
            active = active_run()
            if active:
                self.output(f"A run is already active ({os.path.basename(os.path.dirname(active))}). "
                            "Connect to that seed and type /endrun first, so your real save is put back.")
                return False
            try:
                p = read_profile(ctx.save_dir)
                backup = runctl.start_run(ctx.save_dir, os.path.dirname(ctx.state_path), force == "force")
            except runctl.GameRunning:
                self.output("Close the game first.")
                return False
            except runctl.NotRealSave as e:
                self.output(f"{e} Nothing was backed up. Put your real save back first, then type /startrun "
                            "again before you pick New Game. If this really is your own save, type /startrun force.")
                return False
            ctx.run.begin(backup, [p.level, p.xp], int(time.time()))
            ctx.run.save(ctx.state_path)
            ctx.__dict__.pop("_cotw", None)
            self.output(f"Your save is backed up to {ctx.run.backup_dir}. Start the game and pick NEW GAME.")
            return True

        def _cmd_endrun(self) -> bool:
            """Put your real save back (keeps a copy of the AP save)."""
            ctx = self.ctx
            if not ctx.run or not ctx.run.backup_dir:
                self.output("No run backup to restore.")
                return False
            try:
                ap = runctl.end_run(ctx.save_dir, ctx.run.backup_dir)
            except runctl.GameRunning:
                self.output("Close the game first.")
                return False
            ctx.run.end()
            ctx.run.save(ctx.state_path)
            ctx.__dict__.pop("_cotw", None)
            self.output(f"Real save restored. AP save kept in {ap}.")
            return True

        def _cmd_sp(self) -> bool:
            """Confirm this game session is single-player (allows item grants)."""
            pid = find_pid()
            if self.ctx.run and pid:
                self.ctx.run.sp_confirmed_pid = pid
                self.output("Single-player confirmed for this game session.")
                return True
            self.output("Game not running or not connected.")
            return False

        def _cmd_status(self) -> bool:
            """Show run progress."""
            r = self.ctx.run
            if not r:
                self.output("Not connected.")
                return False
            species = {s for s, _ in r.clean_kills}
            self.output(f"Clean kills: {len(r.clean_kills)} ({len(species)} species). "
                        f"Items applied: {r.applied_index}/{len(self.ctx.items_received)}. "
                        f"Checks sent: {len(r.checks_sent)}. Save: {self.ctx.save_dir}")
            return True

    class COTWContext(CommonContext):
        game = GAME
        items_handling = 0b111
        command_processor = COTWCommandProcessor

        def __init__(self, server_address, password):
            super().__init__(server_address, password)
            self.run: Optional[RunState] = None
            self.state_path = ""
            self.save_dir = find_save_dir() or ""

        def log(self, msg: str) -> None:
            logger.info(msg)

        async def server_auth(self, password_requested: bool = False):
            if password_requested and not self.password:
                await super().server_auth(password_requested)
            await self.get_username()
            await self.send_connect()

        def on_package(self, cmd: str, args: dict):
            if cmd == "Connected":
                self.slot_data = args.get("slot_data", {})
                self.state_path, self.run, new = open_run(self.server_seed_name, self.auth or str(self.slot))
                if new:
                    logger.info("New run: close the game and type /startrun BEFORE you pick New Game.")
                self.__dict__.pop("_cotw", None)

    async def poll(ctx):
        while not ctx.exit_event.is_set():
            try:
                if ctx.save_dir:
                    await tick(ctx, ctx.save_dir)
            except Exception:
                logger.exception("Tick failed")
            await asyncio.sleep(POLL_SECONDS)

    async def main(a):
        ctx = COTWContext(a.connect, a.password)
        ctx.auth = a.name
        ctx.server_task = asyncio.create_task(server_loop(ctx), name="server loop")
        poller = asyncio.create_task(poll(ctx), name="cotw poll")
        if gui_enabled:
            ctx.run_gui()
        ctx.run_cli()
        if not ctx.save_dir:
            logger.warning("COTW save folder not found (Documents/Avalanche Studios/COTW/Saves).")
        await ctx.exit_event.wait()
        poller.cancel()
        await ctx.shutdown()

    parser = get_base_parser(description="theHunter: Call of the Wild Archipelago client")
    parser.add_argument("--name", default=None, help="Slot name to connect as.")
    parser.add_argument("url", nargs="?", help="Archipelago connection url")
    a = handle_url_arg(parser.parse_args(args), parser=parser)
    asyncio.run(main(a))
