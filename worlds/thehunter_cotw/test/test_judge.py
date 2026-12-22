import unittest
from dataclasses import replace

from ..data.gamedata import Ammo, Equip, GameData, Reserve, Species
from ..game.judge import Granted, judge
from ..game.tracker import Kill, KillTracker
from ..savegame.model import Harvest, LogEntry, Shot

ARZYNA, PT300, SCOPE, RIFLE22 = 1114073058, 1763087831, 3772279743, 432602678
CROC_H, CROC_LOG, EMERALD_REGION = 1443188410, 2731264150, 2947824762


def data():
    return GameData(
        species={"saltwater_crocodile": Species("saltwater_crocodile", "Saltwater Crocodile", CROC_H, CROC_LOG, 8,
                                                frozenset({"emerald_coast"}))},
        reserves={"emerald_coast": Reserve("emerald_coast", "Emerald Coast", 16, frozenset({EMERALD_REGION}), "australia")},
        weapons={"arzyna": Equip("arzyna", "Arzyna .300 Mag Tactical", ARZYNA, "base", 0),
                 "rifle22": Equip("rifle22", ".22 Rifle", RIFLE22, "base", 0)},
        ammo={"pt300": Ammo("pt300", ".300 Magnum Polymer-Tip Bullet", PT300, "base", 950, frozenset({"arzyna"}))},
        scopes={"scope": Equip("scope", "Scope", SCOPE, "base", 0)},
    )


def shot(w=ARZYNA, a=PT300, s=SCOPE):
    return Shot(w, a, s)


def croc(at, integrity=0, shots=None, rank=3):
    return Harvest(CROC_H, 16, at, rank, integrity, tuple(shots or [shot()]))


def log(ts):
    return LogEntry(CROC_LOG, EMERALD_REGION, ts)


ALL = Granted({"arzyna"}, {"pt300"}, {"scope"}, {"emerald_coast"})


class TestTracker(unittest.TestCase):
    def test_pairs_log_with_closest_earlier_harvest(self):
        t = KillTracker(run_start=0)
        h1, h2 = croc(1797800882, integrity=1), croc(1797801019)
        kills = t.update([log(1797801030), log(1797800897)], h1, [h2])
        pairs = {k.log.timestamp: k.harvest.harvested_at for k in kills}
        self.assertEqual(pairs, {1797800897: 1797800882, 1797801030: 1797801019})

    def test_remembers_overwritten_last_harvest(self):
        t = KillTracker(run_start=0)
        t.update([], croc(100), [])
        kills = t.update([log(110), log(210)], croc(200), [])
        self.assertEqual({k.log.timestamp: k.harvest.harvested_at for k in kills}, {110: 100, 210: 200})

    def test_kill_without_a_record_waits_a_moment_for_it(self):
        now = [0.0]
        t = KillTracker(run_start=0, clock=lambda: now[0])
        self.assertEqual(t.update([log(2000)], croc(1000), []), [])
        now[0] = 4
        kills = t.update([log(2000)], croc(1995), [])  # the record reached the disk a little later
        self.assertEqual(kills[0].harvest.harvested_at, 1995)

    def test_record_that_never_comes(self):
        now = [0.0]
        t = KillTracker(run_start=0, clock=lambda: now[0])
        t.update([log(2000)], croc(1000), [])
        self.assertEqual(t.seen, set())  # a client restart now must not lose the kill
        now[0] = 11
        self.assertIsNone(t.update([log(2000)], croc(1000), [])[0].harvest)
        self.assertEqual(t.update([log(2000)], croc(1000), []), [])

    def test_one_record_belongs_to_one_kill(self):
        now = [0.0]
        t = KillTracker(run_start=0, clock=lambda: now[0])
        self.assertEqual(len(t.update([log(110), log(115)], croc(100), [])), 1)
        now[0] = 11
        self.assertIsNone(t.update([log(110), log(115)], croc(100), [])[0].harvest)

    def test_before_run_start_ignored(self):
        self.assertEqual(KillTracker(run_start=500).update([log(400)], croc(390), []), [])

    def test_same_input_twice(self):
        t = KillTracker(run_start=0)
        t.update([log(110)], croc(100), [])
        self.assertEqual(t.update([log(110)], croc(100), []), [])


class TestJudge(unittest.TestCase):
    def test_clean_kill_ok(self):
        v = judge(Kill(log(1797801030), croc(1797801019)), ALL, data())
        self.assertEqual((v.ok, v.species), (True, "saltwater_crocodile"))

    def test_failed_harvest_check(self):
        v = judge(Kill(log(1797800897), croc(1797800882, integrity=1)), ALL, data())
        self.assertFalse(v.ok)
        self.assertIn("harvest check failed", v.reasons)

    def test_harvest_check_can_be_off(self):
        v = judge(Kill(log(1797800897), croc(1797800882, integrity=1)), ALL, data(), harvest_check=False)
        self.assertTrue(v.ok, v.reasons)

    def test_harvest_check_off_still_needs_the_harvest_record(self):
        v = judge(Kill(log(1797800897), None), ALL, data(), harvest_check=False)
        self.assertFalse(v.ok)

    def test_unknown_animal_or_reserve(self):
        """A game update can add one: it cannot be a check, so it must not count."""
        new_animal = Kill(LogEntry(999, EMERALD_REGION, 10), replace(croc(5), species_hash=999))
        self.assertEqual(judge(new_animal, ALL, data()).reasons, ["unknown species"])
        new_map = Kill(LogEntry(CROC_LOG, 999, 10), replace(croc(5), reserve_id=99))
        self.assertEqual(judge(new_map, ALL, data()).reasons, ["unknown reserve"])
        new_region = Kill(LogEntry(CROC_LOG, 999, 10), croc(5))  # the harvest record still names the reserve
        self.assertTrue(judge(new_region, ALL, data()).ok)

    def test_ammo_not_received(self):
        g = Granted({"arzyna"}, set(), {"scope"}, {"emerald_coast"})
        v = judge(Kill(log(10), croc(5)), g, data())
        self.assertFalse(v.ok)
        self.assertIn("ammo not received: .300 Magnum Polymer-Tip Bullet", v.reasons)

    def test_mixed_shots_fail(self):
        k = Kill(log(10), croc(5, shots=[shot(), shot(w=RIFLE22), shot()]))
        self.assertFalse(judge(k, ALL, data()).ok)

    def test_no_scope_always_ok(self):
        g = Granted({"arzyna"}, {"pt300"}, set(), {"emerald_coast"})
        self.assertTrue(judge(Kill(log(10), croc(5, shots=[shot(s=0)])), g, data()).ok)

    def test_lost_details_reserve_still_checked(self):
        g = Granted(set(), set(), set(), set())
        v = judge(Kill(log(10), None), g, data())
        self.assertFalse(v.ok)
        self.assertTrue(any("reserve" in r for r in v.reasons))

    def test_lost_details_do_not_count(self):
        """No record = no way to tell the gun or the harvest check, so a locked gun could slip through."""
        v = judge(Kill(log(10), None), ALL, data())
        self.assertEqual((v.ok, v.species), (False, "saltwater_crocodile"))
        self.assertTrue(any("could not be checked" in r for r in v.reasons))
