"""The real launch(): window, connection and typed commands. Only the network and the game are faked."""
import os
import sys
import tempfile
import unittest
from unittest import mock

import CommonClient
import Utils
from NetUtils import NetworkSlot, SlotType

from ..client import client as cl
from ..client import state


class TestLaunch(unittest.TestCase):
    def launch(self, *args, typed=(), slot_data=None, items=(), pid=None):
        """Run the client until the fake server has sent Connected and the commands were typed."""
        shown = []

        async def server(ctx):
            self.ctx, self.login = ctx, (ctx.server_address, ctx.auth, ctx.password)
            ctx.auth = ctx.auth or "Hunter"
            ctx.server_seed_name = ctx.seed_name = "777"
            await CommonClient.process_server_cmd(ctx, {
                "cmd": "Connected", "team": 0, "slot": 1, "players": [], "missing_locations": [],
                "checked_locations": [], "slot_info": {"1": NetworkSlot("Hunter", cl.GAME, SlotType.player)},
                "slot_data": slot_data or {}})
            ctx.items_received = list(items)
            console = ctx.command_processor(ctx)
            console.output = shown.append
            for line in typed:
                console(line)
            ctx.exit_event.set()

        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(os.environ, {"LOCALAPPDATA": d}), \
                mock.patch.object(CommonClient, "server_loop", server), \
                mock.patch.object(CommonClient, "gui_enabled", False), \
                mock.patch.object(CommonClient.CommonContext, "run_cli", lambda ctx: None), \
                mock.patch.object(Utils, "persistent_store"), \
                mock.patch.object(Utils, "init_logging") as self.logging, \
                mock.patch.object(cl.commands, "save_dirs", return_value=[]), \
                mock.patch.object(cl, "find_pid", return_value=pid):
            cl.launch(*args)
            self.active_folder = os.listdir(os.path.join(d, "COTW_AP"))
        return shown

    def test_no_window_loads_no_tab_code(self):
        self.launch()
        self.assertFalse([m for m in sys.modules if m.endswith(".board_tab")])

    def test_connected_loads_the_run_of_this_seed_and_slot(self):
        self.launch(slot_data={"goal_amount": 7})
        self.assertEqual((self.ctx.run.seed, self.ctx.run.slot), ("777", "Hunter"))
        self.assertEqual(self.ctx.slot_data, {"goal_amount": 7})
        self.assertIn("777_Hunter", self.active_folder)

    def test_typed_commands_reach_the_run(self):
        status, start, end = self.launch(typed=["/status", "/startrun", "/endrun"])
        self.assertIn("Clean kills: 0", status)
        self.assertIn("save folder not found", start)
        self.assertIn("No run to end", end)

    def test_sp_confirms_this_game_and_its_ports(self):
        with mock.patch.object(cl, "udp_ports", return_value=frozenset({7777, 5000})):
            said, = self.launch(typed=["/sp"], pid=4242)
        self.assertIn("Single-player confirmed", said)
        self.assertEqual((self.ctx.run.sp_confirmed_pid, self.ctx.run.sp_ports), (4242, [5000, 7777]))

    def test_sp_without_the_game_confirms_nothing(self):
        said, = self.launch(typed=["/sp"])
        self.assertIn("Game not running", said)
        self.assertIsNone(self.ctx.run.sp_confirmed_pid)

    def test_connecting_names_the_starting_reserve_and_gear(self):
        kit = ["Reserve: Emerald Coast Australia", "Zagan Varminter .22-250 + Ammo", "Tent"]
        with self.assertLogs("Client", "INFO") as logs:
            self.launch(slot_data={"start_kit": kit})
        self.assertIn("Starting reserve: Emerald Coast Australia. Starting gear: Zagan Varminter .22-250 + Ammo, Tent.",
                      logs.output[-1])

    def test_status_lists_the_reserves_received(self):
        from NetUtils import NetworkItem
        from ..items import item_table
        ids = item_table(cl.DATA)
        received = [NetworkItem(ids[n], -2, 1, 0) for n in
                    ("Reserve: Layton Lake District", "Cash", "Reserve: Emerald Coast Australia")]
        status, = self.launch(typed=["/status"], items=received)
        self.assertIn("Reserves: Emerald Coast Australia, Layton Lake District.", status)

    def test_link_from_the_website_fills_in_the_login(self):
        self.launch("archipelago://Layton%20Fan:secret@example.test:38281")
        address, name, password = self.login
        self.assertTrue(address.endswith("example.test:38281"), address)
        self.assertEqual((name, password), ("Layton Fan", "secret"))

    def test_the_app_opens_this_client_for_website_links(self):
        from worlds.LauncherComponents import components
        mine = [c for c in components if c.supports_uri and c.game_name == cl.GAME]
        self.assertEqual([c.display_name for c in mine], ["theHunter COTW Client"])

    def test_messages_are_also_written_to_a_log_file(self):
        self.launch()
        self.logging.assert_called_once_with("COTWClient", exception_logger="Client")

    def test_second_window_does_not_start(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {"LOCALAPPDATA": d}), \
                mock.patch.object(Utils, "messagebox") as box, mock.patch.object(Utils, "init_logging") as log, \
                mock.patch.object(cl.asyncio, "run") as run:
            held = state.lock_client()
            try:
                cl.launch()
            finally:
                held.close()
        self.assertTrue(box.called)
        self.assertFalse(run.called or log.called)
