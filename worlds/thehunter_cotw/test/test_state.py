import os
import tempfile
import unittest

from ..client.state import RunState, load
from ..game.judge import Granted


class TestRunState(unittest.TestCase):
    def test_roundtrip(self):
        s = RunState("seed1", "Hunter", 1797800000, 5, [6, 7], {101, 102}, {"pt300"},
                     Granted({"arzyna"}, {"pt300"}, set(), {"emerald_coast"}), 1234, "C:/backup")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "state.json")
            s.save(p)
            self.assertEqual(load(p), s)

    def test_applied_index_survives_restart(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "state.json")
            s = RunState.new("seed1", "Hunter", run_start=10, backup_dir="b")
            s.applied_index = 5
            s.save(p)
            items = list(range(8))
            self.assertEqual(items[load(p).applied_index:], [5, 6, 7])
