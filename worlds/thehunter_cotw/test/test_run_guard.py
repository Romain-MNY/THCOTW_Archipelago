import os
import tempfile
import unittest
from unittest import mock

from ..client import state


class TestRunGuard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.dict(os.environ, {"LOCALAPPDATA": self.tmp.name})
        p.start()
        self.addCleanup(p.stop)

    def test_each_seed_has_its_own_run(self):
        path, run, new = state.open_run("111", "Hunter")
        self.assertTrue(new)
        run.applied_index = 2
        run.save(path)
        path2, run2, new2 = state.open_run("222", "Hunter")
        self.assertTrue(new2)
        self.assertNotEqual(path, path2)
        self.assertEqual(run2.applied_index, 0)
        _, again, new3 = state.open_run("111", "Hunter")
        self.assertFalse(new3)
        self.assertEqual(again.applied_index, 2)

    def test_active_run_seen_from_any_seed(self):
        path, run, _ = state.open_run("111", "Hunter")
        self.assertIsNone(state.active_run())
        run.begin("C:/save", "somewhere", [37, 1], 5)
        run.save(path)
        self.assertEqual(state.active_run(), path)
        run.end()
        run.save(path)
        self.assertIsNone(state.active_run())

    def test_begin_gives_items_again(self):
        """New Game wipes storage, so a restarted run must get every item again."""
        _, run, _ = state.open_run("111", "Hunter")
        run.applied_index = 7
        run.begin("C:/save", "b", [37, 1], 5)
        self.assertEqual((run.backup_dir, run.old_profile, run.run_start), ("b", [37, 1], 5))
        self.assertEqual(run.applied_index, 0)

    def test_state_from_an_older_client_still_loads(self):
        import json
        path, _, _ = state.open_run("111", "Hunter")
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        d.update(tower_stat=3, icon_counts={}, towers_done={}, applied_index=2)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(d, f)
        self.assertEqual(state.load(path).applied_index, 2)

    def test_a_new_run_wipes_starter_gear_again(self):
        run = state.RunState.new("111", "Hunter", 1, "")
        run.starter_wiped = True
        run.begin("C:/save", "b", [1, 0], 5)
        self.assertFalse(run.starter_wiped)
