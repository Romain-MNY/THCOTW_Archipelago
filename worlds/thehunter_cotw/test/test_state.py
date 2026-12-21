import json
import os
import tempfile
import unittest

from ..client.state import RunState, load


class TestRunState(unittest.TestCase):
    def test_roundtrip(self):
        s = RunState("seed1", "Hunter", 1797800000, 5, 1234, "C:/backup", seen_kills={7, 8})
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

    def test_run_started_with_an_older_client_still_loads(self):
        """Older clients also wrote what was received; that comes from the server."""
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "state.json")
            s = RunState.new("seed1", "Hunter", run_start=10, backup_dir="b")
            s.save(p)
            with open(p) as f:
                old = json.load(f)
            old.update(unlocked_ammo=["pt300"], granted={"weapons": ["arzyna"], "ammo": [], "scopes": [], "reserves": []})
            with open(p, "w") as f:
                json.dump(old, f)
            self.assertEqual(load(p), s)
