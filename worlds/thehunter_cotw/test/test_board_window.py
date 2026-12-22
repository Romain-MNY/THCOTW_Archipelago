"""The Tracker tab in the client window. The real window opens only with COTW_WINDOW=1: it pops up on the screen."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from ..client import client as cl

TAB = cl.__name__.rsplit(".", 1)[0] + ".board_tab"


class TestWindow(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("COTW_WINDOW"), "opens a real window")
    def test_real_window(self):
        with tempfile.TemporaryDirectory() as d:
            p = subprocess.run([sys.executable, "-m", __name__.rsplit(".", 1)[0] + ".board_window", d], timeout=60,
                               stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", errors="replace")
        lines = [line[7:] for line in p.stdout.splitlines() if line.startswith("RESULT ")]
        self.assertTrue(lines, p.stderr[-3000:])
        r = json.loads(lines[0])
        self.assertEqual(r["tabs"], ["Archipelago", "Hints", "Tracker"])
        self.assertEqual((r["pages"], r["pages_on_hints"]), (["Reserves", "Equipment"], []))
        self.assertEqual(r["after_click"], ["Tracker", "Equipment"])
        self.assertEqual((r["ask_for_animal"], r["ask_for_reserve"]), (0, 1))
        self.assertEqual((r["ask_for_owned"], r["ask_for_missing"], r["ask_after_other_click"]), (0, ["Ask hint"], 0))
        self.assertEqual((r["hint_sent"], r["after_hint"]), (True, ["Archipelago", ["Archipelago"], 0]))
        self.assertGreater(r["rows_drawn"], 0)
        self.assertEqual((r["no_pictures"], r["pictures_shown"]), ("Game pictures not found. Names only.", True))
        self.assertLess(r["scroll_seconds"], 3)
        self.assertTrue(r["new_kill_shown"] and r["scroll_kept"] and r["narrow_ok"] and r["offline_ok"], r)
        self.assertNotIn("Tracker", "".join(line for line in p.stderr.splitlines() if "ERROR" in line))

    def test_client_still_opens_when_the_tracker_cannot(self):
        with mock.patch.dict(sys.modules, {TAB: None}), self.assertLogs("Client", "ERROR") as logs:
            self.assertIs(cl.tracker_window(str), str)
        self.assertEqual(len(logs.records), 1)
