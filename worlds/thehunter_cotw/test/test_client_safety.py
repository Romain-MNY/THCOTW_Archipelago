"""Failures found by the final review: disconnects, wrong profile, lost saves, multiplayer."""
import asyncio
import os
import shutil
import tempfile
import time
import unittest
from dataclasses import replace
from unittest import mock

from NetUtils import NetworkItem

from ..client import client as cl
from ..client import commands, runctl, state
from ..client.state import RunState, load
from ..game.ram import ProfileRam
from ..savegame.model import LogEntry
from .fixtures import fixture
from .test_client_tick import CROC_KILL, DATA, IDS, FakeCtx, TickTest, gear
from .test_ram import profile


class TestDisconnected(TickTest):
    def test_check_is_sent_after_reconnecting(self):
        ctx = FakeCtx(self.tmp.name, gear())
        send = ctx.send_msgs

        async def dropped(msgs):  # what CommonContext.send_msgs does on a closed socket
            return None
        ctx.send_msgs = dropped
        self.tick(ctx, sp=False)
        ctx.send_msgs = send
        self.tick(ctx, sp=False)
        self.assertIn(CROC_KILL, self.checks(ctx))

    def test_nothing_is_judged_while_offline(self):
        ctx = FakeCtx(self.tmp.name, gear())
        server, items = ctx.server, ctx.items_received
        ctx.server, ctx.slot, ctx.items_received = None, None, []
        self.tick(ctx, sp=False)
        self.assertEqual((ctx.logs, ctx.run.seen_kills), ([], set()))
        ctx.server, ctx.slot = server, 1
        ctx.slot_data["start_kit"] = gear()
        self.tick(ctx, sp=False)  # connected, item list not here yet
        self.assertEqual(ctx.run.seen_kills, set())
        ctx.items_received = items
        self.tick(ctx, sp=False)
        self.assertIn(CROC_KILL, self.checks(ctx))


class TestTwoKillsWhileOffline(TickTest):
    def test_both_keep_their_harvest_record(self):
        _, saved = cl.read_harvests(self.save)
        first = replace(cl.read_harvests(self.save)[0], harvested_at=1797900000)
        second = replace(first, harvested_at=1797900100)
        real = cl.read_hunting_log(self.save)[0]
        log = [replace(real, timestamp=t) for t in (1797900005, 1797900105)]
        ctx = FakeCtx(self.tmp.name, gear())
        server, ctx.server = ctx.server, None
        with mock.patch.object(cl, "read_harvests", return_value=(first, saved)):
            self.tick(ctx, sp=False)
        ctx.server = server
        with mock.patch.object(cl, "read_harvests", return_value=(second, saved)), \
                mock.patch.object(cl, "read_hunting_log", return_value=log):
            self.tick(ctx, sp=False)
        self.assertEqual(ctx.run.seen_kills, {1797900005, 1797900105})
        self.assertFalse([m for m in ctx.logs if "could not be checked" in m])


class TestSnapshots(TickTest):
    def test_item_arriving_mid_tick_waits_for_the_next(self):
        gun = DATA.weapons["equipment_weapon_ba_rifle_243_01"]
        ctx = FakeCtx(self.tmp.name, gear())
        send = ctx.send_msgs

        async def late(msgs):
            await send(msgs)
            if len(ctx.items_received) == len(gear()):
                ctx.items_received.append(NetworkItem(IDS[gun.name], -2, 1, 0))
        ctx.send_msgs = late
        for _ in range(3):
            self.tick(ctx)
        self.assertFalse([m for m in ctx.logs if "Locked item" in m])
        ram = ProfileRam(self.mem, lambda: profile(self.owned_now()))
        self.assertIn(gun.hash, dict(ram.owned()))

    def owned_now(self):
        import struct
        from .test_ram import BASE, OA
        return struct.unpack_from("<1024I", self.mem.buf, OA - BASE)

    def test_switching_seed_mid_tick_keeps_states_apart(self):
        ctx = FakeCtx(self.tmp.name, ["Cash"])
        first, path_a = ctx.run, ctx.state_path
        other = RunState.new("other", "slot", 1, "")
        path_b = os.path.join(self.tmp.name, "b", "state.json")

        def factory(pid, save):
            ctx.run, ctx.state_path = other, path_b
            return ProfileRam(self.mem, profile)
        asyncio.run(cl.tick(ctx, self.save, game_pid=lambda: 4242, ports=lambda p: frozenset(), ram_factory=factory))
        self.assertEqual((load(path_a).seed, load(path_a).applied_index), (first.seed, 1))
        self.assertFalse(os.path.exists(path_b))
        self.assertEqual(other.applied_index, 0)

    def test_reconnecting_to_the_same_seed_keeps_the_run(self):
        with mock.patch.dict(os.environ, {"LOCALAPPDATA": self.tmp.name}):
            ctx = FakeCtx(self.tmp.name)
            ctx.run, ctx.state_path = None, ""
            cl.connect_run(ctx, "111", "Hunter")
            run = ctx.run
            cl.connect_run(ctx, "111", "Hunter")
            self.assertIs(ctx.run, run)
            cl.connect_run(ctx, "222", "Hunter")
            self.assertIsNot(ctx.run, run)


def entry(ts):
    return LogEntry(1, 1, ts)


class TestWhichProfile(unittest.TestCase):
    def setUp(self):
        self.run = RunState.new("s", "h", 1000, "backup")
        self.run.old_profile = [4, 900]
        self.p = profile()

    def ok(self, level, xp, log=(), cash=10):
        return cl.is_run_profile(self.run, replace(self.p, level=level, xp=xp, cash=cash), list(log))

    def test_real_profile_is_held_even_after_a_kill(self):
        self.assertFalse(self.ok(4, 900))
        self.assertFalse(self.ok(4, 950))
        self.assertFalse(self.ok(5, 1500, [entry(1200)]))

    def test_new_game_is_accepted_and_remembered(self):
        self.assertTrue(self.ok(1, 0, cash=0))
        self.assertTrue(self.run.fresh_seen)
        self.assertTrue(self.ok(9, 5000, [entry(1200)]))

    def test_new_game_played_before_the_client_connected(self):
        self.assertTrue(self.ok(2, 300, [entry(1200)]))

    def test_real_profile_put_back_by_steam_is_held(self):
        self.ok(1, 0, cash=0)
        self.assertFalse(self.ok(4, 980, [entry(500), entry(1200)]))  # log older than the run
        self.assertFalse(self.ok(3, 100, [entry(500)]))

    def test_run_on_a_brand_new_account(self):
        self.run.old_profile = [1, 0]
        self.assertTrue(self.ok(1, 0, cash=0))


class TestHold(TickTest):
    def test_kills_seen_while_holding_count_later(self):
        ctx = FakeCtx(self.tmp.name, gear())
        with mock.patch.object(cl, "is_run_profile", return_value=False):
            self.tick(ctx, sp=False)
        self.assertEqual(self.checks(ctx), [])
        self.tick(ctx, sp=False)
        self.assertIn(CROC_KILL, self.checks(ctx))


class TestLostWithTheGame(TickTest):
    def test_items_the_game_never_saved_are_given_again(self):
        ctx = FakeCtx(self.tmp.name, ["Cash"])
        before = self.cash()
        fresh = bytes(self.mem.buf)
        self.tick(ctx)
        self.assertEqual(self.cash(), before + 5000)
        self.mem.buf[:] = fresh  # crash: RAM gone, the save file was not written since
        self.tick(ctx, pid=5555)
        self.assertEqual(self.cash(), before + 5000)

    def test_saved_items_are_not_given_twice(self):
        ctx = FakeCtx(self.tmp.name, ["Cash"])
        before = self.cash()
        self.tick(ctx)
        later = time.time() + 5
        os.utime(os.path.join(self.save, "thp_player_profile_adf"), (later, later))  # the game saved
        self.tick(ctx, pid=5555)
        self.assertEqual(self.cash(), before + 5000)

    def test_missing_granted_gun_comes_back(self):
        gun = DATA.weapons["equipment_weapon_ba_rifle_243_01"]
        ctx = FakeCtx(self.tmp.name, [gun.name])
        fresh = bytes(self.mem.buf)
        self.tick(ctx)
        self.mem.buf[:] = fresh
        self.tick(ctx)
        self.assertIn(gun.hash, dict(ProfileRam(self.mem, profile).owned()))

    def test_client_restart_alone_gives_nothing_twice(self):
        ctx = FakeCtx(self.tmp.name, ["Cash"])
        before = self.cash()
        self.tick(ctx)
        self.tick(FakeCtx(self.tmp.name, ["Cash"], run=load(ctx.state_path)))
        self.assertEqual(self.cash(), before + 5000)


class TestMultiplayer(TickTest):
    def run_ports(self, ctx, ports):
        asyncio.run(cl.tick(ctx, self.save, game_pid=lambda: 4242, ports=lambda pid: ports,
                            ram_factory=lambda pid, save: ProfileRam(self.mem, profile)))

    def test_sp_confirmation_ends_when_the_network_changes(self):
        ctx = FakeCtx(self.tmp.name, ["Cash"])
        before = self.cash()
        cl.confirm_sp(ctx.run, 4242, frozenset({5000}))
        self.run_ports(ctx, frozenset({5000, 7777}))
        self.assertEqual(self.cash(), before)
        self.run_ports(ctx, frozenset({5000}))
        self.assertEqual(self.cash(), before)  # has to be confirmed again

    def test_sp_confirmation_allows_writes(self):
        ctx = FakeCtx(self.tmp.name, ["Cash"])
        before = self.cash()
        cl.confirm_sp(ctx.run, 4242, frozenset({5000}))
        self.run_ports(ctx, frozenset({5000}))
        self.assertEqual(self.cash(), before + 5000)

    def test_unknown_network_state_writes_nothing(self):
        ctx = FakeCtx(self.tmp.name, ["Cash"])
        before = self.cash()
        self.run_ports(ctx, None)
        self.assertEqual(self.cash(), before)


class TestTowersNeedTheirReserve(unittest.TestCase):
    def test_no_reserve_no_check(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(fixture("found_icons0_after_adf"), os.path.join(d, "found_icons_0"))
            self.assertEqual(cl.check_towers(d, {"australia"}), [])
            self.assertEqual(len(cl.check_towers(d, {"hirschfelden"})), 3)


class TestLogger(unittest.TestCase):
    def test_messages_reach_the_client_window(self):
        self.assertEqual(cl.logger.name, "Client")  # the only logger the window shows


@mock.patch.object(runctl, "is_game_running", return_value=False)
class TestCommands(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = os.path.join(self.tmp.name, "Saves")
        self.a, self.b = self.account("76561190000001111"), self.account("76561190000002222")
        for p in (mock.patch.dict(os.environ, {"LOCALAPPDATA": self.tmp.name}),
                  mock.patch.object(commands, "save_dirs", lambda: self.dirs),
                  mock.patch.object(commands, "steam_accounts", lambda: self.names),
                  mock.patch.object(commands, "_registry", lambda key, name: self.reg.get(name))):
            p.start()
            self.addCleanup(p.stop)
        self.dirs = [self.a, self.b]
        self.names, self.reg = {}, {}
        self.ctx = FakeCtx(self.tmp.name)
        self.ctx.run, self.ctx.state_path = None, ""
        cl.connect_run(self.ctx, "111", "Hunter")

    def account(self, name):
        d = os.path.join(self.root, name)
        os.makedirs(d)
        shutil.copy(fixture("profile_lvl37_adf"), os.path.join(d, "thp_player_profile_adf"))
        with open(os.path.join(d, "who"), "w") as f:
            f.write(name)
        return d

    def play(self, d):
        shutil.copy(fixture("profile_newgame_adf"), os.path.join(d, "thp_player_profile_adf"))

    def level(self, d):
        return runctl.read_profile(d).level

    def test_two_accounts_must_be_chosen(self, _):
        msg = commands.start(self.ctx)
        self.assertIn("76561190000001111", msg)
        self.assertIn("76561190000002222", msg)
        self.assertEqual(self.ctx.run.backup_dir, "")
        msg = commands.start(self.ctx, "1111")
        self.assertIn("level 37", msg)
        self.assertEqual(self.ctx.run.save_dir, self.a)

    def test_the_account_logged_in_to_steam_is_picked(self, _):
        self.reg["ActiveUser"] = 76561190000002222 - commands.STEAM_ID_BASE
        self.names = {"76561190000002222": "Romain"}
        msg = commands.start(self.ctx)
        self.assertIn("Romain", msg)
        self.assertEqual(self.ctx.run.save_dir, self.b)

    def test_steam_closed_asks_by_steam_name(self, _):
        self.reg["ActiveUser"] = 0  # Steam writes 0 when nobody is logged in
        self.names = {"76561190000001111": "Romain", "76561190000002222": "Other Guy"}
        msg = commands.start(self.ctx)
        self.assertEqual(self.ctx.run.backup_dir, "")
        self.assertIn("Romain (76561190000001111): level 37", msg)
        self.assertIn("/startrun Romain", msg)

    def test_steam_name_picks_the_account(self, _):
        self.names = {"76561190000001111": "Romain", "76561190000002222": "Other Guy"}
        commands.start(self.ctx, "other", "GUY")
        self.assertEqual(self.ctx.run.save_dir, self.b)

    def test_unknown_logged_in_account_still_asks(self, _):
        self.reg["ActiveUser"] = 42  # logged in on an account that never played COTW here
        self.assertIn("Which Steam account", commands.start(self.ctx))
        self.assertEqual(self.ctx.run.backup_dir, "")

    def test_steam_names_come_from_loginusers(self, _):
        vdf = os.path.join(self.tmp.name, "loginusers.vdf")
        with open(vdf, "w", encoding="utf-8") as f:
            f.write('"users"\n{\n\t"76561190000001111"\n\t{\n\t\t"AccountName"\t\t"login1"\n'
                    '\t\t"PersonaName"\t\t"Romain \\"R\\" M"\n\t}\n\t"76561190000002222"\n\t{\n'
                    '\t\t"PersonaName"\t\t"Élise"\n\t}\n}\n')
        self.assertEqual(commands.read_loginusers(vdf),
                         {"76561190000001111": 'Romain "R" M', "76561190000002222": "Élise"})
        self.assertEqual(commands.read_loginusers(vdf + "_missing"), {})

    def test_force_backs_up_a_new_game_profile(self, _):
        self.play(self.a)
        self.assertIn("add the word force", commands.start(self.ctx, "1111"))
        self.assertEqual(self.ctx.run.backup_dir, "")
        self.assertIn("Backed up", commands.start(self.ctx, "1111", "force"))
        self.assertEqual(self.level(self.ctx.run.backup_dir), 1)

    def test_end_restores_the_account_that_was_backed_up(self, _):
        commands.start(self.ctx, "1111")
        self.play(self.a)
        os.utime(self.b, (time.time() + 99,) * 2)  # the other account is now the newest
        again = FakeCtx(self.tmp.name)
        again.run, again.state_path = None, ""
        cl.connect_run(again, "111", "Hunter")
        commands.end(again)
        self.assertEqual(self.level(self.a), 37)
        with open(os.path.join(self.b, "who")) as f:
            self.assertEqual(f.read(), "76561190000002222")

    def test_end_works_without_the_room(self, _):
        commands.start(self.ctx, "1111")
        self.play(self.a)
        offline = FakeCtx(self.tmp.name)
        offline.run, offline.state_path = None, ""
        self.assertIn("restored", commands.end(offline))
        self.assertEqual(self.level(self.a), 37)
        self.assertIsNone(state.active_run())

    def test_end_can_be_repeated(self, _):
        commands.start(self.ctx, "1111")
        self.play(self.a)
        msg = commands.end(self.ctx)
        self.assertIn(self.ctx.run.last_backup_dir, msg)
        self.play(self.a)  # Steam Cloud put the run's save back
        self.assertIn("again", commands.end(self.ctx))
        self.assertEqual(self.level(self.a), 1)
        commands.end(self.ctx, "again")
        self.assertEqual(self.level(self.a), 37)
        self.assertIn("Nothing changed", commands.end(self.ctx, "again"))  # the real save is not rolled back

    def test_failed_restore_says_so_and_can_be_retried(self, _):
        commands.start(self.ctx, "1111")
        self.play(self.a)
        with mock.patch.object(runctl, "end_run", side_effect=PermissionError("locked")):
            msg = commands.end(self.ctx)
        self.assertIn("/endrun again", msg.replace("/endrun once more", "/endrun again"))
        self.assertTrue(self.ctx.run.backup_dir)
        commands.end(self.ctx)
        self.assertEqual(self.level(self.a), 37)

    def test_commands_wait_for_a_running_tick(self, _):
        self.ctx.ticking = True
        self.assertIn("Busy", commands.start(self.ctx, "1111"))
        self.assertIn("Busy", commands.end(self.ctx))

    def damaged(self):
        d = os.path.join(state.state_root(), "000_Old")
        os.makedirs(os.path.join(d, "backup_1"))
        open(os.path.join(d, "state.json"), "w").close()
        return d

    def test_start_refuses_when_a_damaged_run_may_hold_the_real_save(self, _):
        d = self.damaged()
        self.assertIn(d, commands.start(self.ctx, "1111"))
        self.assertEqual(self.ctx.run.backup_dir, "")

    def test_end_works_next_to_a_damaged_run(self, _):
        commands.start(self.ctx, "1111")
        self.play(self.a)
        d = self.damaged()
        commands.end(self.ctx)
        self.assertEqual(self.level(self.a), 37)
        self.assertIn(d, commands.end(self.ctx))  # nothing else to end: say where the backup is

    def test_connecting_to_a_run_with_a_damaged_state(self, _):
        with open(self.ctx.state_path, "w") as f:
            f.write("{")
        again = FakeCtx(self.tmp.name)
        again.run, again.state_path = None, ""
        cl.connect_run(again, "111", "Hunter")
        self.assertIsNone(again.run)  # never a fresh state: that would forget the backup
        self.assertTrue(any("damaged" in m for m in again.logs))


class TestHelpText(unittest.TestCase):
    def test_no_real_steam_id_digits(self):
        import inspect
        self.assertNotIn("3652", inspect.getsource(cl))
