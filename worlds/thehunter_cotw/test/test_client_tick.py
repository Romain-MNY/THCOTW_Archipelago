import asyncio
import os
import shutil
import struct
import tempfile
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest import mock

from NetUtils import ClientStatus, NetworkItem

from ..client import client as cl
from ..client.state import RunState, load
from ..game.ram import ProfileRam
from ..items import bundle_item, item_hashes, item_table
from ..locations import location_table
from ..savegame.savefile import SaveBusy
from .fixtures import fixture
from .test_ram import BASE, OA, PA, FakeMemory, fake, profile

DATA = cl.DATA
IDS = item_table(DATA)
LOCS = location_table(DATA)
CROC_KILL = LOCS["Clean Kill: Saltwater Crocodile"]
ARZYNA_KILL = LOCS["Weapon Kill: Arzyna .300 Mag Tactical"]
WEAPON_KILLS = {i for n, i in LOCS.items() if n.startswith("Weapon Kill: ")}


def gear():
    return [f"Reserve: {DATA.reserves[DATA.reserve_by_id(16)].name}",
            bundle_item(DATA, "equipment_weapon_sa_rifle_ar15_300_01"),
            DATA.scopes["equipment_sight_rifle_scope_8-16x_50mm_01"].name]


class FakeCtx:
    def __init__(self, tmp, items=(), run=None):
        self.state_path = os.path.join(tmp, "state", "state.json")
        self.run = run or RunState.new("seed", "slot", run_start=1797800000, backup_dir="backup")
        self.run.fresh_seen = True
        self.server, self.slot = SimpleNamespace(socket=SimpleNamespace(open=True, closed=False)), 1
        self.checked_locations = set()
        self.slot_data = {"location_ids": sorted(LOCS.values()), "cash_filler_amount": 5000,
                          "goal": "unique_species", "goal_amount": 15, "item_hash": item_hashes(DATA)}
        self.items_received = [NetworkItem(IDS[n], -2, 1, 0) for n in items]
        self.sent, self.logs, self.finished_game = [], [], False

    async def send_msgs(self, msgs):
        self.sent.extend(msgs)
        for m in msgs:
            self.checked_locations |= set(m.get("locations", ()))

    def log(self, msg):
        self.logs.append(msg)


class TickTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.save = os.path.join(self.tmp.name, "save")
        os.makedirs(self.save)
        shutil.copy(fixture("trophy_two_crocs_adf"), os.path.join(self.save, "trophy_lodges_adf"))
        shutil.copy(fixture("hunting_log_two_crocs_adf"), os.path.join(self.save, "hunting_log_adf"))
        shutil.copy(fixture("profile_lvl37_adf"), os.path.join(self.save, "thp_player_profile_adf"))
        self.mem = fake()
        # the fixture log is a real profile's; a New Game log holds only kills made in the run
        real = cl.read_hunting_log
        p = mock.patch.object(cl, "read_hunting_log",
                              lambda d: [e for e in real(d) if e.timestamp >= 1797800000])
        p.start()
        self.addCleanup(p.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def tick(self, ctx, sp=True, pid=4242):
        asyncio.run(cl.tick(ctx, self.save, game_pid=lambda: pid,
                            ports=lambda pid: frozenset() if sp else frozenset({7777}),
                            ram_factory=lambda pid, save: ProfileRam(self.mem, profile)))

    def checks(self, ctx):
        return [loc for m in ctx.sent if m["cmd"] == "LocationChecks" for loc in m["locations"]]

    def cash(self):
        return struct.unpack_from("<I", self.mem.buf, PA + 128 - 0x10000)[0]


class TestKills(TickTest):
    def test_clean_croc_sent_once(self):
        ctx = FakeCtx(self.tmp.name, gear())
        self.tick(ctx, sp=False)
        self.assertEqual(len([m for m in ctx.sent if m["cmd"] == "LocationChecks"]), 1)
        self.assertIn(CROC_KILL, self.checks(ctx))
        ctx.sent.clear()
        self.tick(ctx, sp=False)
        self.assertEqual(self.checks(ctx), [])

    def test_no_gear_no_check(self):
        ctx = FakeCtx(self.tmp.name, gear()[:1])
        self.tick(ctx, sp=False)
        self.assertNotIn(CROC_KILL, self.checks(ctx))
        self.assertTrue(any("not received" in m for m in ctx.logs))

    def test_clean_kill_also_counts_for_its_gun(self):
        ctx = FakeCtx(self.tmp.name, gear())
        self.tick(ctx, sp=False)
        self.assertIn(ARZYNA_KILL, self.checks(ctx))
        self.assertEqual(load(ctx.state_path).weapon_kills, ["equipment_weapon_sa_rifle_ar15_300_01"])

    def test_second_kill_with_the_same_gun_is_counted_once(self):
        ctx = FakeCtx(self.tmp.name, gear())
        last, saved = cl.read_harvests(self.save)
        log = cl.read_hunting_log(self.save)
        again = replace(saved[-1], harvested_at=saved[-1].harvested_at + 500)
        later = [replace(log[0], timestamp=log[0].timestamp + 500)] + log
        with mock.patch.object(cl, "read_harvests", return_value=(last, saved + [again])), \
                mock.patch.object(cl, "read_hunting_log", return_value=later):
            self.tick(ctx, sp=False)
        self.assertEqual(len(ctx.run.clean_kills), 2)
        self.assertEqual(ctx.run.weapon_kills, ["equipment_weapon_sa_rifle_ar15_300_01"])

    def test_kill_with_two_guns_counts_for_no_gun(self):
        other = DATA.weapons["equipment_weapon_ba_rifle_243_01"]
        ctx = FakeCtx(self.tmp.name, gear() + [other.name])
        last, saved = cl.read_harvests(self.save)
        mixed = replace(saved[-1], shots=(saved[-1].shots[0], replace(saved[-1].shots[0], weapon=other.hash)))
        with mock.patch.object(cl, "read_harvests", return_value=(last, saved[:-1] + [mixed])):
            self.tick(ctx, sp=False)
        self.assertIn(CROC_KILL, self.checks(ctx))
        self.assertFalse([i for i in self.checks(ctx) if i in WEAPON_KILLS])

    def test_harvest_check_off_counts_the_failed_croc(self):
        on, off = FakeCtx(self.tmp.name, gear()), FakeCtx(os.path.join(self.tmp.name, "off"), gear())
        off.slot_data["harvest_check"] = False
        self.tick(on, sp=False)
        self.tick(off, sp=False)
        self.assertEqual((len(on.run.clean_kills), len(off.run.clean_kills)), (1, 2))

    def test_failed_kill_counts_for_no_gun(self):
        ctx = FakeCtx(self.tmp.name, gear()[:1])
        self.tick(ctx, sp=False)
        self.assertNotIn(ARZYNA_KILL, self.checks(ctx))

    def test_save_busy(self):
        ctx = FakeCtx(self.tmp.name, gear())
        with mock.patch.object(cl, "read_hunting_log", side_effect=SaveBusy()):
            self.tick(ctx, sp=False)
        self.assertEqual(ctx.sent, [])


class TestGoal(TickTest):
    WON = {"cmd": "StatusUpdate", "status": ClientStatus.CLIENT_GOAL}

    def play(self, amount):
        """One clean bronze croc, seen in two ticks."""
        ctx = FakeCtx(self.tmp.name, gear())
        ctx.slot_data["goal_amount"] = amount
        self.tick(ctx, sp=False)
        self.tick(ctx, sp=False)
        return ctx

    def test_reaching_the_goal_wins_once(self):
        self.assertEqual(self.play(1).sent.count(self.WON), 1)

    def test_one_short_is_no_win(self):
        self.assertNotIn(self.WON, self.play(2).sent)

    def test_trophy_checks_count_that_medal_or_better(self):
        sent = self.checks(self.play(15))
        self.assertEqual([n for n, i in LOCS.items() if " Trophies: " in n and i in sent], ["Bronze Trophies: 1"])

    def test_milestones(self):
        run = RunState.new("seed", "slot", 1, "")
        run.clean_kills = [["a", 1]] * 4 + [["b", 0]]  # four golds and a diamond
        names, won = cl.medal_and_goal(run, {"goal": "gold_trophies", "goal_amount": 5})
        self.assertEqual(names, [f"{m} Trophies: {n}" for m in ("Bronze", "Silver", "Gold") for n in (1, 5)]
                         + ["Diamond Trophies: 1"])
        self.assertTrue(won)
        self.assertFalse(cl.medal_and_goal(run, {"goal": "gold_trophies", "goal_amount": 6})[1])


class TestItems(TickTest):
    ITEMS = ["Cash", "Skill Point", "Cash"]

    def test_points(self):
        skill, perk = PA - 12, PA - 8
        before = self.mem.u32(skill), self.mem.u32(perk)
        self.tick(FakeCtx(self.tmp.name, ["Skill Point", "Perk Point", "Perk Point"]))
        self.assertEqual((self.mem.u32(skill), self.mem.u32(perk)), (before[0] + 1, before[1] + 2))

    def test_client_killed_between_two_items(self):
        """Each given item is on disk before the next one, or a restart would give it twice."""
        ctx, real, given = FakeCtx(self.tmp.name, self.ITEMS), cl.apply_one, []

        def dies(ram, name, slot):
            if given:
                raise KeyboardInterrupt
            given.append(name)
            return real(ram, name, slot)
        granted = cl.granted_from([])
        with mock.patch.object(cl, "apply_one", dies), self.assertRaises(KeyboardInterrupt):
            tk = SimpleNamespace(run=ctx.run, path=ctx.state_path, slot=ctx.slot_data, names=self.ITEMS,
                                 core=SimpleNamespace(ram=ProfileRam(self.mem, profile), last_owned=None,
                                                      wipe_warned=True))
            cl._apply_items(ctx, tk, granted, 37)
        self.assertEqual(load(ctx.state_path).applied_index, 1)

    def test_applied_once_across_restart(self):
        ctx = FakeCtx(self.tmp.name, self.ITEMS)
        before = self.cash()
        self.tick(ctx)
        self.assertEqual(self.cash(), before + 10000)
        self.assertEqual(ctx.run.applied_index, 3)
        self.tick(ctx)
        self.assertEqual(self.cash(), before + 10000)
        ctx2 = FakeCtx(self.tmp.name, self.ITEMS, run=load(ctx.state_path))
        self.tick(ctx2)
        self.assertEqual(self.cash(), before + 10000)

    def test_no_sp_no_writes(self):
        ctx = FakeCtx(self.tmp.name, self.ITEMS)
        before = self.cash()
        self.tick(ctx, sp=False)
        self.assertEqual(self.cash(), before)
        self.assertEqual(ctx.run.applied_index, 0)

    def test_old_profile_holds_writes(self):
        ctx = FakeCtx(self.tmp.name, self.ITEMS)
        ctx.run.old_profile = [37, 133948]  # the lvl37 fixture = the backed-up real profile
        before = self.cash()
        self.tick(ctx)
        self.assertEqual(self.cash(), before)
        self.assertTrue(any("Steam Cloud" in m for m in ctx.logs))


class TestSplitSeeds(unittest.TestCase):
    def test_gun_and_ammo_apart_still_work(self):  # seeds up to v0.1.3 could be made that way
        gun, ammo = next((g, k) for k, a in cl.DATA.ammo.items() for g in sorted(a.weapons))
        got = cl.granted_from([cl.DATA.weapons[gun].name, cl.DATA.ammo[ammo].name])
        self.assertEqual((got.weapons, got.ammo), ({gun}, {ammo}))


class TestOffLoop(TickTest):
    def test_ram_work_runs_off_the_event_loop(self):
        """A slow memory scan must not freeze the client window (live, 2026-12-21)."""
        import threading
        threads = []

        def factory(pid, save):
            threads.append(threading.current_thread())
            return ProfileRam(self.mem, profile)
        ctx = FakeCtx(self.tmp.name, ["Cash"])
        asyncio.run(cl.tick(ctx, self.save, game_pid=lambda: 4242, ports=lambda pid: frozenset(), ram_factory=factory))
        self.assertTrue(threads)
        self.assertIsNot(threads[0], threading.main_thread())


class TestProfileNotInMemoryYet(TickTest):
    def test_the_game_is_opened_once_however_often_it_is_searched(self):
        """Each opening takes a Windows handle that nobody gives back."""
        opened, mem = [], FakeMemory()

        def factory(pid, save):
            opened.append(pid)
            return ProfileRam(mem, profile)
        ctx = FakeCtx(self.tmp.name, ["Cash"])

        def tick():
            asyncio.run(cl.tick(ctx, self.save, game_pid=lambda: 4242, ports=lambda pid: frozenset(), ram_factory=factory))
        for _ in range(3):
            tick()
        self.assertEqual((opened, ctx.run.applied_index), ([4242], 0))
        mem.buf[:] = self.mem.buf  # the profile is loaded now
        tick()
        self.assertEqual((opened, ctx.run.applied_index), ([4242], 1))
        self.assertEqual(mem.u32(PA + 128), 129940 + 5000)


class TestLookingForTheGame(TickTest):
    """Asking Windows for the game takes about 100 ms: the window must stay alive meanwhile."""

    def tick_with(self, ctx, game_pid):
        asyncio.run(cl.tick(ctx, self.save, game_pid=game_pid, ports=lambda pid: frozenset({7777})))

    def test_runs_off_the_event_loop(self):
        import threading
        threads = []

        def game_pid():
            threads.append(threading.current_thread())
        self.tick_with(FakeCtx(self.tmp.name), game_pid)
        self.assertIsNot(threads[0], threading.main_thread())

    def test_room_changed_meanwhile_sends_nothing(self):
        ctx = FakeCtx(self.tmp.name, gear())

        def game_pid():
            ctx.run = RunState.new("other", "slot", 1, "")
            return 4242
        self.tick_with(ctx, game_pid)
        self.assertEqual(ctx.sent, [])

    def test_disconnected_meanwhile_judges_nothing(self):
        ctx = FakeCtx(self.tmp.name, gear())

        def game_pid():
            ctx.server = None
            return 4242
        self.tick_with(ctx, game_pid)
        self.assertEqual((ctx.sent, ctx.run.seen_kills), ([], set()))


class TestOnlyDuringRun(TickTest):
    def test_no_run_started_touches_nothing(self):
        """Before /startrun and after /endrun the loaded profile is the player's real one."""
        ctx = FakeCtx(self.tmp.name, ["Cash"])
        ctx.run.backup_dir = ""
        before = bytes(self.mem.buf)
        self.tick(ctx)
        self.assertEqual(bytes(self.mem.buf), before)
        self.assertEqual((ctx.run.applied_index, ctx.sent), (0, []))
        self.assertTrue(any("/startrun" in m for m in ctx.logs))


class TestTowers(unittest.TestCase):
    """Towers are read from their own map icons; the tower statistic is a lifetime total."""

    def check(self, icons):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(fixture(icons), os.path.join(d, "found_icons_0"))
            shutil.copy(fixture("stats_towers3_adf"), os.path.join(d, "statistics_adf"))
            return cl.check_towers(d, {"hirschfelden"})

    def test_only_tower_icons_count(self):
        h = DATA.reserves["hirschfelden"].name  # 8 and 9 claimed icons, but 2 and 3 towers
        self.assertEqual(self.check("found_icons0_before_adf"), [f"Tower: {h} #1", f"Tower: {h} #2"])
        self.assertEqual(self.check("found_icons0_after_adf"), [f"Tower: {h} #{n}" for n in (1, 2, 3)])

    def test_lifetime_statistic_alone_gives_nothing(self):
        """Live, 2026-12-21: a New Game's counter jumped 0 -> 3 from the real profile's towers."""
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(fixture("stats_towers3_adf"), os.path.join(d, "statistics_adf"))
            self.assertEqual(cl.check_towers(d, set(DATA.reserves)), [])


STARTER = ("equipment_weapon_ba_rifle_243_01", "equipment_ammo_243_sp_01",
           "equipment_sight_rifle_scope_1-4x_24mm_01")
OTHER = 43097430  # not a gun, ammo or scope: must stay


class TestStarterGear(TickTest):
    def setUp(self):
        super().setUp()
        self.gear = [next(t[k].hash for t in (DATA.weapons, DATA.ammo, DATA.scopes) if k in t) for k in STARTER]
        self.level = 1
        self.start([OTHER] + self.gear)

    def start(self, hashes):
        self.hashes = hashes + [0] * (1024 - len(hashes))
        self.mem = FakeMemory()
        self.mem.put_points(PA)
        self.mem.put_inventory(OA, self.hashes, [1 if h else 0 for h in self.hashes])

    def tick(self, ctx, sp=True):
        real = cl.read_profile(self.save)
        with mock.patch.object(cl, "read_profile", lambda d: replace(real, level=self.level, xp=0)):
            asyncio.run(cl.tick(ctx, self.save, game_pid=lambda: 4242,
                                ports=lambda pid: frozenset(),
                                ram_factory=lambda pid, save: ProfileRam(self.mem, lambda: profile(self.hashes))))

    def owned(self):
        return dict(ProfileRam(self.mem, lambda: profile(self.now())).owned())

    def now(self):
        return struct.unpack_from("<1024I", self.mem.buf, OA - BASE)

    def test_new_game_gear_is_wiped_without_refund(self):
        ctx = FakeCtx(self.tmp.name)
        before = self.cash()
        self.tick(ctx)
        self.assertEqual(self.owned(), {OTHER: 1})
        self.assertEqual(self.cash(), before)
        self.assertTrue(load(ctx.state_path).starter_wiped)

    def test_the_wipe_is_on_disk_before_the_first_item(self):
        """Else a restart would wipe the run's own guns."""
        ctx, seen = FakeCtx(self.tmp.name, ["Cash"]), []
        with mock.patch.object(cl, "apply_one", lambda *a: seen.append(load(ctx.state_path).starter_wiped)):
            self.tick(ctx)
        self.assertEqual(seen, [True])

    def test_start_gun_comes_with_two_boxes(self):
        gun, ammo = DATA.weapons[STARTER[0]], DATA.ammo[STARTER[1]]
        ctx = FakeCtx(self.tmp.name, [gun.name, ammo.name])
        ctx.slot_data["start_kit"] = [gun.name, ammo.name]
        self.tick(ctx)
        self.assertEqual(self.owned(), {OTHER: 1, gun.hash: 1, ammo.hash: 2 * ammo.box_size})

    def backpack(self):
        return [h for h in struct.unpack_from("<1024I", self.mem.buf, OA + 8192 - BASE) if h]

    def test_start_gun_and_ammo_are_in_the_backpack(self):
        gun, ammo, later = DATA.weapons[STARTER[0]], DATA.ammo[STARTER[1]], DATA.scopes[STARTER[2]]
        self.mem.write(OA + 8192, struct.pack("<2I", OTHER, self.gear[0]))
        ctx = FakeCtx(self.tmp.name, [gun.name, ammo.name, later.name])
        ctx.slot_data["start_kit"] = [gun.name, ammo.name, later.name]  # leftover scopes are in the kit too
        self.tick(ctx)
        self.assertEqual(self.backpack(), [OTHER, gun.hash, ammo.hash])
        self.assertIn(f"Put in your backpack: {gun.name}", ctx.logs)
        self.assertIn(f"Put in storage: {later.name}", ctx.logs)

    def test_tent_goes_in_the_backpack_once(self):
        """New Game already puts one in storage for owners; a placed tent leaves the inventory."""
        tent = 1536931832
        self.start([OTHER, *range(5000, 5020), tent])  # a real profile owns 40+ things
        self.mem.write(OA + 8192, struct.pack("<I", OTHER))
        ctx = FakeCtx(self.tmp.name, ["Tent"])
        ctx.slot_data["start_kit"] = ["Tent"]
        self.tick(ctx)
        self.assertEqual((self.owned()[tent], self.backpack()), (1, [OTHER, tent]))
        self.assertIn("Put in your backpack: Tent", ctx.logs)
        ProfileRam(self.mem, lambda: profile(self.now())).remove_item(tent)  # placed on the map
        self.tick(ctx)
        self.assertNotIn(tent, self.owned())

    def stored(self):
        """What is in storage, also after the points changed (owned() finds only a fresh profile)."""
        amounts = struct.unpack_from("<1024I", self.mem.buf, OA + 4096 - BASE)
        return {h: n for h, n in zip(self.now(), amounts) if h}

    def new_game_again(self):
        """The player picks New Game a second time: same game window, storage back to the starter gear."""
        old = self.mem
        self.start([OTHER] + self.gear)
        old.buf[:] = self.mem.buf  # the client still reads the same process
        self.mem = old

    def test_new_game_picked_again_gives_everything_again(self):
        gun = DATA.weapons[STARTER[0]]  # one New Game hands out itself: having it proves nothing
        items = [bundle_item(DATA, STARTER[0]), "Cash", "Skill Point"]
        ctx = FakeCtx(self.tmp.name, items)
        ctx.slot_data["start_kit"] = items[:1]
        self.tick(ctx)
        first, points = self.stored(), bytes(self.mem.buf[PA - 20 - BASE:PA + 132 - BASE])
        self.assertIn(gun.hash, first)
        self.new_game_again()
        for _ in range(2):  # and only once
            self.tick(ctx)
            self.assertEqual(self.stored(), first)
            self.assertEqual(bytes(self.mem.buf[PA - 20 - BASE:PA + 132 - BASE]), points)
        self.assertEqual([m for m in ctx.logs if "refunded" in m], [])
        self.assertTrue(any("New Game was picked again" in m for m in ctx.logs))

    def test_buying_one_starter_gun_is_not_a_new_game(self):
        ctx = FakeCtx(self.tmp.name, ["Cash"])
        self.tick(ctx)
        before = self.cash()
        ctx._cotw.ram.add_item(self.gear[0], 1)
        self.tick(ctx)
        self.assertEqual(self.cash(), before + DATA.weapons[STARTER[0]].price)
        self.assertEqual(self.stored(), {OTHER: 1})

    def test_later_ammo_is_one_box(self):
        ammo = DATA.ammo[STARTER[1]]
        ctx = FakeCtx(self.tmp.name, [ammo.name])
        ctx.slot_data["start_kit"] = []
        self.tick(ctx)
        self.assertEqual(self.owned()[ammo.hash], ammo.box_size)

    def test_only_once(self):
        names = [next(t[k].name for t in (DATA.weapons, DATA.ammo, DATA.scopes) if k in t) for k in STARTER]
        ctx = FakeCtx(self.tmp.name, names)  # received again as items, so not locked
        ctx.run.starter_wiped = True
        self.tick(ctx)
        self.assertEqual(set(self.owned()), {OTHER, *self.gear})

    def test_run_already_under_way_is_not_wiped(self):
        """State from an older client: items were given, but it has no wipe mark."""
        ctx = FakeCtx(self.tmp.name)
        ctx.run.applied_index = 3
        self.tick(ctx)
        self.assertEqual(set(self.owned()), {OTHER, *self.gear})

    def test_a_profile_that_is_no_new_game_is_never_wiped(self):
        ctx = FakeCtx(self.tmp.name)
        self.level = 37
        self.tick(ctx)
        self.assertEqual(set(self.owned()), {OTHER, *self.gear})

    def test_locked_gear_bought_while_the_client_was_closed(self):
        bow = DATA.weapons["equipment_weapon_compound_bow_60lb_02"]
        self.start([5000 + i for i in range(20)] + [bow.hash])
        ctx = FakeCtx(self.tmp.name)  # just started: it never saw the storage before
        ctx.run.starter_wiped = True
        before = self.cash()
        self.tick(ctx)
        self.assertNotIn(bow.hash, self.now())
        self.assertEqual(self.cash(), before + bow.price)

    def test_refund_message_uses_the_real_name(self):
        ctx = FakeCtx(self.tmp.name)
        self.start([5000 + i for i in range(20)])  # a real profile owns 40+ things
        ctx.run.starter_wiped = True
        self.tick(ctx)
        bow = DATA.weapons["equipment_weapon_compound_bow_60lb_02"]
        ProfileRam(self.mem, lambda: profile(self.now())).add_item(bow.hash, 1)
        self.tick(ctx)
        self.assertIn(f"Locked item taken back and refunded ${bow.price}: {bow.name}", ctx.logs)
