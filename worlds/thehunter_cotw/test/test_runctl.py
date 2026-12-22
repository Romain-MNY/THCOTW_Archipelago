import filecmp
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from ..client import runctl
from ..game.memory import find_pid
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

    def new_game(self):
        shutil.copy(fixture("profile_newgame_adf"), os.path.join(self.save, "thp_player_profile_adf"))

    def test_start_refuses_a_new_game_profile(self, _):
        """Live, 2026-12-21: New Game was picked before /startrun, so the level 1 profile
        was backed up as the real one and /endrun put that back."""
        self.new_game()
        with self.assertRaises(runctl.NotRealSave):
            runctl.start_run(self.save, self.state)
        self.assertFalse(os.path.exists(self.state))

    def test_start_refuses_when_an_older_slot_is_further_along(self, _):
        shutil.copy(fixture("profile_lvl37_adf"), os.path.join(self.save, "slots", "0", "thp_player_profile_adf"))
        low = mock.Mock(level=2, xp=529, cash=6326)
        real = runctl.read_profile
        with mock.patch.object(runctl, "read_profile", lambda d: low if d == self.save else real(d)):
            with self.assertRaises(runctl.NotRealSave):
                runctl.start_run(self.save, self.state)

    def test_start_accepts_an_older_slot_that_is_behind(self, _):
        shutil.copy(fixture("profile_newgame_adf"), os.path.join(self.save, "slots", "0", "thp_player_profile_adf"))
        self.assertTrue(os.path.isdir(runctl.start_run(self.save, self.state)))

    def test_start_ignores_a_damaged_older_slot(self, _):
        with open(os.path.join(self.save, "slots", "0", "thp_player_profile_adf"), "wb") as f:
            f.write(b"broken")
        self.assertTrue(os.path.isdir(runctl.start_run(self.save, self.state)))

    def test_start_can_be_forced(self, _):
        self.new_game()
        self.assertTrue(os.path.isdir(runctl.start_run(self.save, self.state, force=True)))

    def test_end_restores_and_keeps_ap_copy(self, _):
        b = runctl.start_run(self.save, self.state)
        shutil.copy(fixture("profile_newgame_adf"), os.path.join(self.save, "thp_player_profile_adf"))
        with open(os.path.join(self.save, "found_icons_22"), "wb") as f:
            f.write(b"new")
        ap = runctl.end_run(self.save, b)
        self.assertTrue(same_tree(self.save, self.orig))
        self.assertTrue(os.path.exists(os.path.join(ap, "found_icons_22")))
        self.assertTrue(filecmp.cmp(os.path.join(ap, "thp_player_profile_adf"), fixture("profile_newgame_adf"), shallow=False))

    def test_end_removes_what_the_run_added_inside_a_slot(self, _):
        """A game update can add a map during a run: its files also land in the slots."""
        b = runctl.start_run(self.save, self.state)
        for new in (os.path.join("slots", "0", "found_icons_99"), os.path.join("slots", "1", "x")):
            os.makedirs(os.path.dirname(os.path.join(self.save, new)), exist_ok=True)
            with open(os.path.join(self.save, new), "wb") as f:
                f.write(b"new")
        ap = runctl.end_run(self.save, b)
        self.assertTrue(same_tree(self.save, self.orig))
        self.assertTrue(os.path.exists(os.path.join(ap, "slots", "0", "found_icons_99")))

    @unittest.skipUnless(sys.platform == "win32", "read-only folders are a Windows thing")
    def test_end_works_with_a_read_only_slot_folder(self, _):
        """Windows refuses to delete such a folder; files inside it can still be replaced."""
        b = runctl.start_run(self.save, self.state)
        self.new_game()
        slot = os.path.join(self.save, "slots", "0")
        with open(os.path.join(slot, "found_icons_99"), "wb") as f:
            f.write(b"new")
        for folder in (slot, os.path.dirname(slot)):
            subprocess.run(["attrib", "+R", folder], check=True)
        try:
            runctl.end_run(self.save, b)
        finally:
            for folder in (slot, os.path.dirname(slot)):  # or the temp folder cannot be deleted
                subprocess.run(["attrib", "-R", folder])
        self.assertTrue(same_tree(self.save, self.orig))

    def test_game_running_blocks(self, running):
        running.return_value = True
        with self.assertRaises(runctl.GameRunning):
            runctl.start_run(self.save, self.state)
        with self.assertRaises(runctl.GameRunning):
            runctl.end_run(self.save, self.orig)
        self.assertTrue(same_tree(self.save, self.orig))

    def test_retry_after_a_failed_restore_keeps_the_ap_save(self, _):
        b = runctl.start_run(self.save, self.state)
        self.new_game()
        real, calls = shutil.copytree, []

        def flaky(src, dst, *a, **kw):
            if dst == self.save and not calls:  # the restore itself, after the AP copy
                calls.append(src)
                shutil.copy(os.path.join(src, "thp_player_profile_adf"), dst)
                raise PermissionError("locked")
            return real(src, dst, *a, **kw)
        with mock.patch.object(runctl.shutil, "copytree", flaky):
            with self.assertRaises(OSError):
                runctl.end_run(self.save, b)
        runctl.end_run(self.save, b)
        self.assertTrue(same_tree(self.save, self.orig))
        copies = [os.path.join(self.state, n) for n in os.listdir(self.state) if n.startswith("ap_save")]
        self.assertEqual(len(copies), 2)
        self.assertTrue(any(runctl.is_fresh(c) for c in copies))  # the run's own save survived

    def bad_copy_to(self, prefix):
        """Every copy into a folder that starts with `prefix` ends up with one changed file."""
        real = shutil.copytree

        def copy(src, dst, *a, **kw):
            out = real(src, dst, *a, **kw)
            if dst.startswith(prefix) and os.path.exists(os.path.join(dst, "hunting_log_adf")):
                with open(os.path.join(dst, "hunting_log_adf"), "r+b") as f:
                    f.write(b"BAD!")
            return out
        return mock.patch.object(runctl.shutil, "copytree", copy)

    def test_a_bad_backup_starts_no_run(self, _):
        with self.bad_copy_to(self.state), self.assertRaisesRegex(OSError, "backup does not match"):
            runctl.start_run(self.save, self.state)

    def test_a_bad_copy_of_the_ap_save_changes_nothing(self, _):
        b = runctl.start_run(self.save, self.state)
        self.new_game()
        with self.bad_copy_to(self.state), self.assertRaisesRegex(OSError, "nothing was changed"):
            runctl.end_run(self.save, b)
        self.assertTrue(runctl.is_fresh(self.save))

    def test_a_bad_restore_is_reported(self, _):
        b = runctl.start_run(self.save, self.state)
        with self.bad_copy_to(self.save), self.assertRaisesRegex(OSError, "restore does not match"):
            runctl.end_run(self.save, b)

    def test_a_damaged_backup_deletes_nothing(self, _):
        b = runctl.start_run(self.save, self.state)
        os.remove(os.path.join(b, "thp_player_profile_adf"))
        with self.assertRaises(OSError):
            runctl.end_run(self.save, b)
        self.assertTrue(same_tree(self.save, self.orig))


class TestGameCheck(unittest.TestCase):
    def test_unknown_is_not_the_same_as_closed(self):
        """tasklist failed: never treat that as 'game not running' before touching files."""
        with mock.patch("subprocess.run", return_value=mock.Mock(stdout="", returncode=1)):
            with self.assertRaises(OSError):
                runctl.is_game_running()

    def tasklist(self, out: bytes):
        with mock.patch("subprocess.run", return_value=mock.Mock(stdout=out, returncode=0)):
            return find_pid()

    def test_windows_in_another_language(self):
        """A French PC, 2026-12-21: tasklist answers in the old OEM code page (cp850), which
        crashed the client when read as text."""
        self.assertIsNone(self.tasklist("INFO\u00a0: Aucune tâche en service ne correspond aux critères "
                                        "spécifiés.\r\n".encode("cp850")))
        running = '"theHunterCotW_F.exe","13140","Console","1","4\u00a0512\u00a0340 Ko"\r\n'.encode("cp850")
        self.assertEqual(self.tasklist(running), 13140)

