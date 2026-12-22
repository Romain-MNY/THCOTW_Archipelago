"""Opens the real client window with a made-up run in all 20 reserves, measures the Tracker tab and saves pictures of it.

usage, from the Archipelago folder:  python -m worlds.thehunter_cotw.test.board_window <folder> [--game]
--game: use the pictures of the installed game. Do not commit what it saves.
"""
import asyncio
import json
import os
import sys
import tempfile
import time
import traceback
from types import SimpleNamespace
from unittest import mock

FOLDER, GAME_PICTURES = sys.argv[1], "--game" in sys.argv
sys.argv = sys.argv[:1]  # Archipelago and Kivy read it too

import ModuleUpdate  # noqa: E402
ModuleUpdate.update_ran = True
import CommonClient  # noqa: E402
import Utils  # noqa: E402
from NetUtils import NetworkItem, NetworkSlot, SlotType  # noqa: E402

from ..client import client as cl  # noqa: E402
from ..client import pictures  # noqa: E402
from ..data.gamedata import load_gamedata, load_pictures  # noqa: E402
from ..items import bundle_item, reserve_item  # noqa: E402
from ..locations import location_table  # noqa: E402
from .test_pictures import GOOD, archive  # noqa: E402

DATA = load_gamedata()
IDS = {n: i for i, n in cl.ITEM_NAMES.items()}


def widgets(root, name):
    return [w for w in root.walk() if type(w).__name__ == name]


async def script(ctx):
    """Plays the server, then the player."""
    guns, scopes = [bundle_item(DATA, k) for k in DATA.weapons], [s.name for s in DATA.scopes.values()]
    got = [reserve_item(DATA, k) for k in list(DATA.reserves)[::2]] + guns[::2] + scopes[::3]
    ctx.server_seed_name = ctx.seed_name = "777"
    ctx.auth = "Hunter"
    await CommonClient.process_server_cmd(ctx, {
        "cmd": "Connected", "team": 0, "slot": 1, "players": [], "missing_locations": [], "checked_locations": [],
        "slot_info": {"1": NetworkSlot("Hunter", cl.GAME, SlotType.player)},
        "slot_data": {"goal": "unique_species", "goal_amount": 60, "reserves": sorted(DATA.reserves),
                      "location_ids": sorted(location_table(DATA).values()),
                      "item_hash": {n: [1] for n in [*guns, *scopes]}, "start_kit": got[:1]}})
    ctx.items_received = [NetworkItem(IDS[n], -2, 1, 0) for n in got]
    ctx.run.clean_kills = [[k, 3] for k in list(DATA.species)[::3]]
    ctx.run.weapon_kills = list(DATA.weapons)[::4]
    ctx.server = SimpleNamespace(socket=SimpleNamespace(open=True, closed=False))

    from kivy.core.window import Window

    from ..client import board_tab
    board_tab.RETRY = 1
    ui, out = ctx.ui, {}
    Window.size = (1000, 700)
    await asyncio.sleep(2.5)

    def top(name):
        next(t for t in ui.tabs.children if getattr(t, "text", "") == name).dispatch("on_release")

    def page(name):
        next(b for b in ui.tracker.tabs if b.text == name).dispatch("on_release")

    def second_row():  # the page tabs that are on screen now
        return [b.text for b in ui.tracker.tabs if b.get_root_window()]

    out["tabs"] = [t.text for t in reversed(ui.tabs.children) if hasattr(t, "text")]
    top("Hints")
    await asyncio.sleep(.5)
    out["pages_on_hints"] = second_row()
    top("Tracker")
    await asyncio.sleep(1.5)
    out["pages"] = second_row()
    out["rows_drawn"] = len(widgets(ui.tracker, "TilesRow"))
    out["no_pictures"] = ui.tracker.page.message
    if not GAME_PICTURES:  # Steam finishes its update
        archive(FOLDER, "game0", {h: GOOD for table in load_pictures().values() for h in table.values()})
        await asyncio.sleep(3)
    shown = widgets(ui.tracker, "TileView") + widgets(ui.tracker, "BandRow")
    out["pictures_shown"] = bool(shown) and all(w.texture for w in shown) and not ui.tracker.page.message
    ui.root.export_to_png(os.path.join(FOLDER, "reserves.png"))

    view = ui.tracker.page.view
    start = time.perf_counter()
    for i in range(60):
        view.scroll_y = 1 - i / 59
        await asyncio.sleep(0)
    out["scroll_seconds"] = round(time.perf_counter() - start, 2)

    view.scroll_y = .5
    await asyncio.sleep(.3)
    before = [w.row for w in widgets(ui.tracker, "TilesRow")]
    done = {s for s, _ in ctx.run.clean_kills}
    hidden = next(t.pic[1] for r in before for t in r.tiles if t.pic[1] not in done)
    ctx.run.clean_kills.append([hidden, 3])
    await asyncio.sleep(1.5)
    after = [w.row for w in widgets(ui.tracker, "TilesRow")]
    out["scroll_kept"] = abs(view.scroll_y - .5) < .001
    out["new_kill_shown"] = any(t.pic[1] == hidden and t.done for r in after for t in r.tiles)

    page("Equipment")
    await asyncio.sleep(.5)

    async def click(widget, button="left"):  # goes through Kivy's own mouse input
        x, y = widget.to_window(*widget.center)
        w, h = Window.system_size
        at = x * w / Window.width, h - y * h / Window.height
        Window.dispatch("on_mouse_down", *at, button, [])
        await asyncio.sleep(.1)
        Window.dispatch("on_mouse_up", *at, button, [])
        await asyncio.sleep(.3)

    def ask():  # the Ask hint buttons on screen
        return [w for w in Window.children if type(w).__name__ == "HintButton"]

    sent = []

    async def send(messages):
        sent.extend(messages)

    ctx.send_msgs = send
    page("Reserves")
    view.scroll_y = 1
    await asyncio.sleep(.3)
    await click(next(t for t in widgets(ui.tracker, "TileView") if not t.bright), "right")
    out["ask_for_animal"] = len(ask())
    for i in range(60):  # down to a locked reserve
        view.scroll_y = 1 - i / 59
        await asyncio.sleep(.02)
        low, high = (view.to_window(0, y)[1] for y in (view.y, view.top))
        locked = [b for b in widgets(ui.tracker, "BandRow") if not b.bright and low < b.to_window(*b.center)[1] < high]
        if locked:
            await click(locked[0], "right")
            break
    out["ask_for_reserve"] = len(ask())
    page("Equipment")
    await asyncio.sleep(.3)
    guns = widgets(ui.tracker, "TileView")
    await click(next(t for t in guns if t.bright), "right")
    out["ask_for_owned"] = len(ask())
    missing = next(t for t in guns if not t.bright)
    await click(missing, "right")
    out["ask_for_missing"] = [b.text for b in ask()]
    for _ in range(2):  # the screenshot shows the frame before the last
        Window.canvas.ask_update()
        await asyncio.sleep(.1)
    Window.screenshot(os.path.join(FOLDER, "hint.png"))
    await click(next(b for b in widgets(ui.tracker, "FlatButton") if b.text == "All"))
    out["ask_after_other_click"] = len(ask())
    await click(missing, "right")
    if ask():
        await click(ask()[0])
    await asyncio.sleep(.5)
    out["hint_sent"] = sent == [{"cmd": "Say", "text": f"!hint {missing.name} + Ammo"}]
    out["after_hint"] = [ui.screens.current, [t.text for t in ui.tabs.children if getattr(t, "active", False)], len(ask())]
    top("Tracker")
    await asyncio.sleep(.5)
    ui.root.export_to_png(os.path.join(FOLDER, "equipment.png"))
    top("Hints")
    await asyncio.sleep(.5)
    top("Tracker")
    await asyncio.sleep(.5)
    out["after_click"] = [ui.screens.current, next(b.text for b in ui.tracker.tabs if b.active)]

    Window.size = (500, 600)
    await asyncio.sleep(1)
    tiles = widgets(ui.tracker, "TileView")
    out["narrow_ok"] = bool(tiles) and all(0 <= t.x and t.right <= ui.tracker.width + 1 for t in tiles)
    ui.root.export_to_png(os.path.join(FOLDER, "narrow.png"))

    page("Reserves")
    next(b for b in widgets(ui.tracker, "FlatButton") if b.text == "Done").dispatch("on_release")
    ctx.server, ctx.items_received = None, []  # the connection drops
    await asyncio.sleep(1.5)
    shown = [t for w in widgets(ui.tracker, "TilesRow") for t in w.row.tiles]
    out["offline_ok"] = ui.tracker.page.message.startswith("Not connected.") and bool(shown) and all(t.done for t in shown)
    ui.root.export_to_png(os.path.join(FOLDER, "offline.png"))
    print("\nRESULT " + json.dumps(out), flush=True)


async def server(ctx):
    try:
        await asyncio.sleep(1)  # the window is built after this task starts
        await asyncio.wait_for(script(ctx), 40)
    except Exception:
        traceback.print_exc(file=sys.__stderr__)  # Kivy swallows sys.stderr
    finally:
        ctx.server = None
        ctx.ui.stop()
        ctx.exit_event.set()


def main():
    with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"LOCALAPPDATA": d}), \
            mock.patch.object(CommonClient, "server_loop", server), \
            mock.patch.object(CommonClient.CommonContext, "run_cli", lambda ctx: None), \
            mock.patch.object(Utils, "persistent_store"), mock.patch.object(Utils, "init_logging"), \
            mock.patch.object(cl.commands, "save_dirs", return_value=[]), \
            mock.patch.object(cl, "find_pid", return_value=None), \
            mock.patch.object(pictures, "archives_folder", pictures.archives_folder if GAME_PICTURES else lambda: FOLDER):
        cl.launch("--connect", "localhost")


if __name__ == "__main__":
    main()
