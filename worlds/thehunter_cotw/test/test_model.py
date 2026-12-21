import os
import shutil
import tempfile
import unittest

from ..savegame.model import Harvest, LogEntry, Shot, read_harvests, read_hunting_log, read_profile
from .fixtures import fixture


def save_dir(trophy="trophy_two_crocs_adf"):
    d = tempfile.mkdtemp()
    shutil.copy(fixture(trophy), os.path.join(d, "trophy_lodges_adf"))
    shutil.copy(fixture("hunting_log_two_crocs_adf"), os.path.join(d, "hunting_log_adf"))
    shutil.copy(fixture("profile_lvl37_adf"), os.path.join(d, "thp_player_profile_adf"))
    return d


class TestModel(unittest.TestCase):
    def setUp(self):
        self.dir = save_dir()

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_harvests(self):
        last, saved = read_harvests(self.dir)
        self.assertIsInstance(last, Harvest)
        self.assertEqual((last.harvested_at, last.integrity, len(last.shots)), (1797800882, 1, 4))
        self.assertEqual((last.species_hash, last.reserve_id), (1443188410, 16))
        self.assertIsInstance(last.shots[0], Shot)
        self.assertEqual(last.shots[0].weapon, 1114073058)
        s = saved[-1]
        self.assertEqual((s.harvested_at, s.score_rank, s.reserve_id, s.integrity), (1797801019, 3, 16, 0))

    def test_noscope(self):
        d = save_dir("trophy_noscope_adf")
        try:
            last, _ = read_harvests(d)
            self.assertEqual(last.shots, (Shot(1114073058, 1763087831, 0, last.shots[0].distance),))
        finally:
            shutil.rmtree(d)

    def test_hunting_log_newest_first(self):
        log = read_hunting_log(self.dir)
        self.assertIsInstance(log[0], LogEntry)
        self.assertEqual((log[0].species_hash, log[0].region_hash, log[0].timestamp, log[0].medal_rank),
                         (2731264150, 2947824762, 1797801030, 3))
        self.assertEqual(log[1].timestamp, 1797800897)

    def test_profile(self):
        p = read_profile(self.dir)
        self.assertEqual((p.level, p.xp, p.skill_points, p.perk_points, p.cash), (37, 133948, 0, 1, 129940))
        self.assertEqual(len(p.owned), 1024)
        self.assertEqual(len(p.amounts), 1024)
        self.assertEqual(len(p.spent_fingerprint), 128)
        self.assertEqual(len(p.owned_fingerprint), 64)


class TestTowerReaders(unittest.TestCase):
    def test_stat_and_icons(self):
        from ..savegame.model import TOWER_STAT, count_claimed_icons, read_stat
        for stats, icons, n_stat, n_icons in (("stats_towers2_adf", "found_icons0_before_adf", 2, 8),
                                              ("stats_towers3_adf", "found_icons0_after_adf", 3, 9)):
            with tempfile.TemporaryDirectory() as d:
                shutil.copy(fixture(stats), os.path.join(d, "statistics_adf"))
                shutil.copy(fixture(icons), os.path.join(d, "found_icons_0"))
                self.assertEqual(read_stat(d, TOWER_STAT), n_stat)
                self.assertEqual(count_claimed_icons(d, 0), n_icons)
                self.assertEqual(count_claimed_icons(d, 5), 0)
