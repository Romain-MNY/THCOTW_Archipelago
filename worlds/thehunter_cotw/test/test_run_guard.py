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

    def test_player_names_windows_cannot_use(self):
        paths = set()
        for name in ("Bob?", "a:b", "a/b", "a\\b", "Hunter.", "..", "Zoë", "Hunter"):
            path, run, _ = state.open_run("111", name)
            run.begin("C:/save", "b", [37, 1], 5)
            run.save(path)
            self.assertEqual(os.path.realpath(state.active_run()), os.path.realpath(path), name)
            self.assertEqual(state.load(path).slot, name)
            run.end()
            run.save(path)
            paths.add(os.path.realpath(path))
        self.assertEqual(len(paths), 8)

    def test_seed_names_stay_inside_the_client_folder(self):
        """The seed name comes from the server."""
        for seed in ("..\\..\\out", "../../out", "a/b", "x:y?", "C:\\out", ".."):
            path, run, _ = state.open_run(seed, "Hunter")
            run.begin("C:/save", "b", [37, 1], 5)
            run.save(path)
            self.assertEqual(os.path.dirname(os.path.dirname(os.path.realpath(path))),
                             os.path.realpath(state.state_root()), seed)
            self.assertEqual(state.active_run(), path, seed)
            self.assertEqual(state.load(path).seed, seed)
            run.end()
            run.save(path)

    def test_normal_names_keep_their_folder(self):
        self.assertEqual(os.path.basename(os.path.dirname(state.state_path("111", "Hunter_2 b"))), "111_Hunter_2 b")

    def damage(self, seed, backup):
        d = os.path.dirname(state.state_path(seed, "Old"))
        os.makedirs(os.path.join(d, "backup_1") if backup else d)
        open(os.path.join(d, "state.json"), "w").close()
        return d

    def test_a_damaged_old_state_does_not_hide_the_active_run(self):
        path, run, _ = state.open_run("111", "Hunter")
        run.begin("C:/save", "b", [37, 1], 5)
        run.save(path)
        self.damage("000", False)
        self.assertEqual(state.active_run(), path)
        run.end()
        run.save(path)
        self.assertEqual(state.last_ended(), path)

    def test_damaged_state_with_a_backup_is_reported(self):
        self.damage("000", False)
        d = self.damage("222", True)
        self.assertEqual(state.damaged_runs(), [d])

    def test_only_one_client_at_a_time(self):
        first = state.lock_client()
        self.assertIsNotNone(first)
        self.assertIsNone(state.lock_client())
        first.close()
        again = state.lock_client()
        self.assertIsNotNone(again)
        again.close()
