"""theHunter: Call of the Wild client: save-file checks, live RAM grants, shop guard."""
import asyncio
import logging
import os
import time
from types import SimpleNamespace
from typing import Callable, Dict, FrozenSet, List, Optional, Set, Tuple

from ..data.gamedata import load_gamedata
from ..game.judge import Granted, judge
from ..game.memory import Win32Memory, find_pid, udp_ports
from ..game.ram import InventoryFull, NotFound, ProfileRam
from ..game.shopguard import check_owned
from ..game.tracker import KillTracker
from ..items import FILLER, GAME, ammo_for, bundle_item, item_hashes, item_table, reserve_item
from ..locations import MEDALS, kill_location, location_table, medal_location, tower_location, weapon_location
from ..savegame.model import PROFILE_FILE, LogEntry, Profile, claimed_icons, read_harvests, read_hunting_log, \
    read_profile
from ..savegame.savefile import SaveBusy
from . import commands
from .state import RunState, StateDamaged, lock_client, open_run, state_path

logger = logging.getLogger("Client")  # the only logger the client window shows
DATA = load_gamedata()
ITEM_NAMES = {v: k for k, v in item_table(DATA).items()}
LOC_IDS = location_table(DATA)
HASHES = item_hashes(DATA)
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


def goal_count(run: RunState, slot: dict) -> Tuple[int, int]:
    """How much of the goal is done, and how much it takes."""
    ranks = [r for _, r in run.clean_kills]
    goal = slot.get("goal", "unique_species")
    if goal == "gold_trophies":
        have = sum(1 for r in ranks if r <= 1)
    elif goal == "diamond_trophies":
        have = sum(1 for r in ranks if r == 0)
    else:
        have = len({s for s, _ in run.clean_kills})
    return have, slot.get("goal_amount", 15)


def medal_and_goal(run: RunState, slot: dict) -> Tuple[List[str], bool]:
    """Milestone location names earned so far, and whether the goal is met."""
    ranks = [r for _, r in run.clean_kills]
    names = [medal_location(m, n) for m, rank, ns in MEDALS for n in ns
             if sum(1 for r in ranks if r <= rank) >= n]
    have, amount = goal_count(run, slot)
    return names, have >= amount


def tracker_window(ui: type) -> type:
    """The client window with the Tracker tab, or as it was if the tab cannot load."""
    try:
        from .board_tab import with_board
        return with_board(ui)
    except Exception:
        logger.exception("The Tracker tab could not be loaded")
        return ui


def start_message(slot: dict) -> str:
    """The run's starting reserve and gear, from the seed. Empty if the seed does not say."""
    kit = slot.get("start_kit") or []
    reserve = next((n[len("Reserve: "):] for n in kit if n.startswith("Reserve: ")), "")
    gear = [n for n in kit if not n.startswith("Reserve: ")]
    if not reserve:
        return ""
    return f"Starting reserve: {reserve}." + (f" Starting gear: {', '.join(gear)}." if gear else "")


def reserves_text(names: List[str]) -> str:
    """The reserves received so far: where the player may hunt."""
    have = sorted(DATA.reserves[k].name for k in granted_from(names).reserves)
    return f"Reserves: {', '.join(have) or 'none yet'}."


def check_towers(save_dir: str, reserves: Set[str]) -> List[str]:
    """Tower locations earned so far in the received reserves: the n-th tower claimed is check #n.
    Read from each tower's own map icon; the game's tower statistic is a lifetime total."""
    out: List[str] = []
    for r, icons in DATA.tower_icons.items():
        if r not in reserves:
            continue
        try:
            claimed = icons & claimed_icons(save_dir, DATA.reserves[r].reserve_id)
        except (SaveBusy, OSError, KeyError):
            continue
        out += [tower_location(DATA, f"{r}_{n}") for n in range(1, len(claimed) + 1) if f"{r}_{n}" in DATA.towers]
    return out


def _hashes(name: str, slot: dict) -> List[int]:
    return slot.get("item_hash", {}).get(name) or HASHES.get(name, [])


def apply_one(ram: ProfileRam, name: str, slot: dict) -> str:
    """Give one item; returns where gear went ("storage" or "your backpack")."""
    where = "storage"
    if name == "Cash":
        ram.add_cash(int(slot.get("cash_filler_amount", 5000)))
    elif name == "Skill Point":
        ram.add_skill_points(1)
    elif name == "Perk Point":
        ram.add_perk_points(1)
    elif not name.startswith("Reserve: "):
        for h in _hashes(name, slot):
            key = DATA.by_hash(h)
            start = name in slot.get("start_kit", ())
            boxes = START_BOXES if start else 1
            ram.add_item(h, boxes * DATA.ammo[key].box_size if key in DATA.ammo else 1)
            if start and key not in DATA.scopes and ram.carry(h):
                where = "your backpack"
    return where


def _gear(key: str):
    """The gun, ammo or scope behind a key, else None."""
    return DATA.weapons.get(key) or DATA.ammo.get(key) or DATA.scopes.get(key)


def is_run_profile(run: RunState, profile: Profile, log: List[LogEntry]) -> bool:
    """Is the loaded profile this run's New Game, and not the player's real one (put back by
    Steam Cloud, or New Game never picked)? New Game starts from nothing with an empty log."""
    if any(e.timestamp < run.run_start for e in log):
        return False
    now, old = [profile.level, profile.xp], list(run.old_profile)
    if (now == [1, 0] and profile.cash == 0) or now < old:  # the real profile never goes back down
        run.fresh_seen = True
        return True
    return now != old and run.fresh_seen


def confirm_sp(run: RunState, pid: int, ports: FrozenSet[int]) -> None:
    run.sp_confirmed_pid, run.sp_ports = pid, sorted(ports)


def single_player(ctx, run: RunState, pid: int, ports: Optional[FrozenSet[int]]) -> bool:
    """No UDP port open, or the player typed /sp and the ports are still the same. None = unknown = no."""
    if ports is None:
        return False
    if run.sp_confirmed_pid is not None and (run.sp_confirmed_pid != pid or sorted(ports) != run.sp_ports):
        run.sp_confirmed_pid = None
        if ports:
            _say(ctx, "The game's network use changed, so nothing is given for now. "
                      "If you are still in single-player, type /sp again.")
    return not ports or run.sp_confirmed_pid == pid


def online(ctx) -> bool:
    """Connected and logged in. While offline CommonContext forgets every received item."""
    s = getattr(getattr(ctx, "server", None), "socket", None)
    return s is not None and s.open and not s.closed and ctx.slot is not None


def connect_run(ctx, seed: str, slot: str) -> None:
    """Load the run for this seed. A reconnect keeps the same object: a tick may be using it."""
    if ctx.run is not None and ctx.state_path == state_path(seed, slot):
        return
    ctx.__dict__.pop("_cotw", None)
    try:
        ctx.state_path, ctx.run, new = open_run(seed, slot)
    except StateDamaged as e:  # do not start over: that would forget where the real save is
        ctx.state_path, ctx.run = "", None
        _say(ctx, f"This run's state file is damaged, so nothing is sent or given ({e}). Type /endrun for help.")
        return
    if new:
        _say(ctx, "New run: close the game and type /startrun BEFORE you pick New Game.")


def restart_after_new_game(ctx, tk, ram: ProfileRam, level: int) -> None:
    """New Game picked again during the run: all its starter gear is back, also what is still locked."""
    run, starter = tk.run, set(tk.run.starter)
    if not run.starter_wiped or level > NEW_GAME_MAX_LEVEL or not starter <= {h for h, _ in ram.owned()}:
        return
    if starter <= {h for n in tk.names[:run.applied_index] for h in _hashes(n, tk.slot)}:
        return  # all of it was given as items, so having it proves nothing
    run.give_all_again()
    _say(ctx, "New Game was picked again: your items are given again.")


def wipe_starter(ctx, tk, ram: ProfileRam, level: int) -> None:
    """Take out the guns, ammo and scopes New Game hands out, before the first grant."""
    run = tk.run
    if run.starter_wiped or run.applied_index:
        return
    if level > NEW_GAME_MAX_LEVEL:  # not a new game: never strip a real profile
        if not tk.core.wipe_warned:
            tk.core.wipe_warned = True
            _say(ctx, f"This profile is level {level}, not a new game: its gear was left alone.")
        return
    starter = [h for h, _ in ram.owned() if _gear(DATA.by_hash(h))]
    run.starter = run.starter or starter  # a wipe that was cut short finds only the rest
    for h in starter:
        ram.remove_item(h)
    run.starter_wiped, run.applied_at = True, time.time()
    run.save(tk.path)
    _say(ctx, "Starter guns, ammo and scopes removed.")


def _give_back_missing(tk, ram: ProfileRam) -> None:
    """Granted guns and scopes are never lost for good, whatever the game did with its save."""
    owned = dict(ram.owned())
    for name in tk.names[:tk.run.applied_index]:
        for h in _hashes(name, tk.slot):
            key = DATA.by_hash(h)  # not a tent: it leaves the inventory when placed
            if h not in owned and (key in DATA.weapons or key in DATA.scopes):
                ram.add_item(h, 1)


def _apply_items(ctx, tk, granted: Granted, level: int) -> None:
    run, core = tk.run, tk.core
    ram = core.ram
    try:
        restart_after_new_game(ctx, tk, ram, level)
        wipe_starter(ctx, tk, ram, level)
        _give_back_missing(tk, ram)
        for i in range(run.applied_index, len(tk.names)):
            name = tk.names[i]
            where = apply_one(ram, name, tk.slot)
            run.applied_index, run.applied_at = i + 1, time.time()
            run.save(tk.path)
            if name and name not in FILLER and not name.startswith("Reserve: "):
                _say(ctx, f"Put in {where}: {name}")
        owned = dict(ram.owned())
        # After the wipe everything locked is a shop buy, also one made while the client was closed.
        before = {} if run.starter_wiped else core.last_owned
        if before is not None:
            for act in check_owned(before, owned, granted, granted.ammo, DATA):
                ram.remove_item(act.hash)
                ram.add_cash(act.refund)
                _say(ctx, f"Locked item taken back and refunded ${act.refund}: {_gear(DATA.by_hash(act.hash)).name}")
            owned = dict(ram.owned())
        core.last_owned = owned
    except InventoryFull:
        _say(ctx, "Storage is full: free a slot and the item will be retried.")
    except NotFound:
        _say(ctx, "Could not find your profile in game memory yet; retrying.")


async def tick(ctx, save_dir: str, game_pid: Callable[[], Optional[int]] = find_pid,
               ports: Callable[[int], Optional[FrozenSet[int]]] = udp_ports,
               ram_factory: Optional[Callable[[int, str], ProfileRam]] = None) -> None:
    """One poll of the game: checks, goal, grants and shop guard. /startrun and /endrun wait for it."""
    ctx.ticking = True
    try:
        await _tick(ctx, save_dir, game_pid, ports, ram_factory)
    finally:
        ctx.ticking = False


async def _tick(ctx, save_dir, game_pid, ports, ram_factory) -> None:
    run, slot = getattr(ctx, "run", None), getattr(ctx, "slot_data", None)
    if run is None or not slot or not online(ctx):
        if run is not None and run.backup_dir:  # the game keeps the last kill's details only: collect them now
            try:
                _core(ctx).tracker.remember(*read_harvests(save_dir))
            except (SaveBusy, OSError):
                pass
        return
    # One snapshot for the whole tick: a disconnect, a new item or another seed can arrive during any await.
    names = [ITEM_NAMES.get(i.item, "") for i in ctx.items_received]
    if slot.get("start_kit") and not names:
        return  # logged in, but the item list is still on its way
    core = _core(ctx)
    tk = SimpleNamespace(run=run, path=ctx.state_path, slot=slot, names=names, core=core)
    try:
        pid = await asyncio.to_thread(game_pid)  # takes about 100 ms
    except OSError:
        return
    if pid is None or ctx.run is not run or not online(ctx):  # disconnected or another room meanwhile
        return
    if not run.backup_dir:  # before /startrun or after /endrun: this is the player's real profile
        if not core.held_warned:
            core.held_warned = True
            _say(ctx, "No run started: close the game and type /startrun before you pick New Game. "
                      "Nothing is sent or given until then.")
        return
    if pid != core.pid:
        core.pid, core.ram, core.last_owned = pid, None, None
    try:
        saved_at = os.path.getmtime(os.path.join(save_dir, PROFILE_FILE))
        log = read_hunting_log(save_dir)
        last, saved = read_harvests(save_dir)
        profile = read_profile(save_dir)
    except (SaveBusy, OSError):
        return

    if not is_run_profile(run, profile, log):  # judge, send and give nothing; kills wait in the log
        if not core.held_warned:
            core.held_warned = True
            _say(ctx, "The loaded profile looks like your real one (New Game not picked yet, or Steam Cloud "
                      "restored your old save). Nothing is sent or given until the run's profile is loaded.")
        return
    core.held_warned = False
    run.sync_with_save(pid, saved_at)

    granted = granted_from(names)

    for kill in core.tracker.update(log, last, saved):
        v = judge(kill, granted, DATA, slot.get("harvest_check", True))  # older seeds: always on
        sp_name = DATA.species[v.species].name if v.species else "unknown animal"
        if v.ok:
            run.clean_kills.append([v.species, kill.harvest.score_rank])
            guns = {DATA.by_hash(s.weapon) for s in kill.harvest.shots}
            if len(guns) == 1 and guns <= set(DATA.weapons) - set(run.weapon_kills):  # two guns: neither counts
                run.weapon_kills += guns
        else:
            _say(ctx, f"Kill not counted ({sp_name}): " + "; ".join(v.reasons))
    run.seen_kills = set(core.tracker.seen)
    run.save(tk.path)
    medals, goal_done = medal_and_goal(run, slot)
    earned = [kill_location(DATA, s) for s, _ in run.clean_kills] + medals + check_towers(save_dir, granted.reserves)
    earned += [weapon_location(DATA, w) for w in run.weapon_kills]

    # Compare with what the server has, not with what was sent: a message can get lost on the way.
    allowed = set(slot.get("location_ids", []))
    new = sorted({LOC_IDS[n] for n in earned if n in LOC_IDS} & allowed - ctx.checked_locations)
    if new:
        await ctx.send_msgs([{"cmd": "LocationChecks", "locations": new}])
    if goal_done and not ctx.finished_game:
        ctx.finished_game = True  # sent again on every reconnect
        await ctx.send_msgs([{"cmd": "StatusUpdate", "status": 30}])  # ClientStatus.CLIENT_GOAL

    if single_player(ctx, run, pid, ports(pid)):
        # memory scans can take seconds: keep them off the event loop so the window stays alive
        await asyncio.to_thread(_grant, ctx, tk, granted, profile.level, pid, save_dir, ram_factory)
    run.save(tk.path)


def _grant(ctx, tk, granted, level: int, pid: int, save_dir: str, ram_factory) -> None:
    core = tk.core
    if core.ram is None:
        core.ram = (ram_factory or _default_ram)(pid, save_dir)
    if core.ram is not None:
        _apply_items(ctx, tk, granted, level)


def _default_ram(pid: int, save_dir: str) -> Optional[ProfileRam]:
    mem = Win32Memory.attach()
    return ProfileRam(mem, lambda: read_profile(save_dir)) if mem else None


# ---------------------------------------------------------------------------- CommonClient glue

def launch(*args) -> None:
    from CommonClient import ClientCommandProcessor, CommonContext, get_base_parser, gui_enabled, \
        handle_url_arg, server_loop
    import Utils
    lock = lock_client()
    if lock is None:
        Utils.messagebox("theHunter COTW Client", "The client is already open. Use that window.", error=True)
        return
    Utils.init_logging("COTWClient", exception_logger="Client")

    class COTWCommandProcessor(ClientCommandProcessor):
        def _cmd_startrun(self, *args: str) -> None:
            """Back up your real save. Do this BEFORE you pick New Game. It backs up the account logged in
            to Steam. If it cannot tell, add your Steam name: /startrun YourName"""
            self.output(commands.start(self.ctx, *args))

        def _cmd_endrun(self, *args: str) -> None:
            """Put your real save back (keeps a copy of the AP save). Works without a connection."""
            self.output(commands.end(self.ctx, *args))

        def _cmd_sp(self) -> bool:
            """Confirm this game session is single-player (allows item grants)."""
            try:
                pid = find_pid()
            except OSError:
                pid = None
            now = udp_ports(pid) if pid else None
            if self.ctx.run and now is not None:
                confirm_sp(self.ctx.run, pid, now)
                self.output("Single-player confirmed until you restart the game or its network use changes.")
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
                        f"Checks sent: {len(self.ctx.checked_locations)}. Save: {r.save_dir or 'no run started'}. " +
                        reserves_text([ITEM_NAMES.get(i.item, "") for i in self.ctx.items_received]))
            return True

    class COTWContext(CommonContext):
        game = GAME
        items_handling = 0b111
        command_processor = COTWCommandProcessor

        def __init__(self, server_address, password):
            super().__init__(server_address, password)
            self.run: Optional[RunState] = None
            self.state_path = ""

        def log(self, msg: str) -> None:
            logger.info(msg)

        def make_gui(self):
            return tracker_window(super().make_gui())

        async def server_auth(self, password_requested: bool = False):
            if password_requested and not self.password:
                await super().server_auth(password_requested)
            await self.get_username()
            await self.send_connect()

        def on_package(self, cmd: str, args: dict):
            if cmd == "Connected":
                self.slot_data = args.get("slot_data", {})
                connect_run(self, self.server_seed_name, self.auth or str(self.slot))
                if start_message(self.slot_data):
                    _say(self, start_message(self.slot_data))

    async def poll(ctx):
        while not ctx.exit_event.is_set():
            try:
                if ctx.run:
                    await tick(ctx, ctx.run.save_dir)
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
        if not commands.save_dirs():
            logger.warning("COTW save folder not found (Documents/Avalanche Studios/COTW/Saves).")
        await ctx.exit_event.wait()
        poller.cancel()
        await ctx.shutdown()

    parser = get_base_parser(description="theHunter: Call of the Wild Archipelago client")
    parser.add_argument("--name", default=None, help="Slot name to connect as.")
    parser.add_argument("url", nargs="?", help="Archipelago connection url")
    a = handle_url_arg(parser.parse_args(args), parser=parser)
    with lock:  # one client at a time
        asyncio.run(main(a))
