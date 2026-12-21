import filecmp
import os
import shutil
import tempfile
import unittest
from unittest import mock

from ..client import runctl
from .fixtures import fixture


def make_save(d, profile="profile_lvl37_adf"):
    os.makedirs(os.path.join(d, "slots", "0"))
    shutil.copy(fixture(profile), os.path.join(d, "thp_player_profile_adf"))
    shutil.copy(fixture("hunting_log_two_crocs_adf"), os.path.join(d, "hunting_log_adf"))
    with open(os.path.join(d, "slots", "0", "x"), "wb") as f:
        f.write(b"slot")


def same_tree(a, b):
    c = filecmp.dircmp(a, b)
    if c.left_only or c.right_only or c.diff_files or c.funny_files:
        return False
    for f in c.common_files:
        if not filecmp.cmp(os.path.join(a, f), os.path.join(b, f), shallow=False):
            return False
    return all(same_tree(os.path.join(a, s), os.path.join(b, s)) for s in c.common_dirs)


@mock.patch.object(runctl, "is_game_running", return_value=False)
class TestRunCtl(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.save = os.path.join(self.tmp.name, "save")
        self.state = os.path.join(self.tmp.name, "state")
        make_save(self.save)
        self.orig = os.path.join(self.tmp.name, "orig")
        shutil.copytree(self.save, self.orig)

    def tearDown(self):
        self.tmp.cleanup()

    def test_start_backs_up_exactly(self, _):
        b = runctl.start_run(self.save, self.state)
        self.assertTrue(same_tree(b, self.orig))
        self.assertTrue(same_tree(self.save, self.orig))  # start_run changes nothing

    def test_is_fresh(self, _):
        self.assertFalse(runctl.is_fresh(self.save))
        shutil.copy(fixture("profile_newgame_adf"), os.path.join(self.save, "thp_player_profile_adf"))
        self.assertTrue(runctl.is_fresh(self.save))

    def test_end_restores_and_keeps_ap_copy(self, _):
        b = runctl.start_run(self.save, self.state)
        shutil.copy(fixture("profile_newgame_adf"), os.path.join(self.save, "thp_player_profile_adf"))
        with open(os.path.join(self.save, "found_icons_22"), "wb") as f:
            f.write(b"new")
        ap = runctl.end_run(self.save, b)
        self.assertTrue(same_tree(self.save, self.orig))
        self.assertTrue(os.path.exists(os.path.join(ap, "found_icons_22")))
        self.assertTrue(filecmp.cmp(os.path.join(ap, "thp_player_profile_adf"), fixture("profile_newgame_adf"), shallow=False))

    def test_game_running_blocks(self, running):
        running.return_value = True
        with self.assertRaises(runctl.GameRunning):
            runctl.start_run(self.save, self.state)
        with self.assertRaises(runctl.GameRunning):
            runctl.end_run(self.save, self.orig)
        self.assertTrue(same_tree(self.save, self.orig))
