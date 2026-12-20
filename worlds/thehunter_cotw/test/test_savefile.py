import os
import tempfile
import unittest

from ..savegame.savefile import SaveBusy, read_save, write_save
from .fixtures import fixture


class TestSaveFile(unittest.TestCase):
    def test_reads_profile(self):
        self.assertEqual(read_save(fixture("profile_lvl37_adf"))[:4], b" FDA")

    def test_roundtrip(self):
        src = fixture("profile_lvl37_adf")
        adf = read_save(src)
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "p_adf")
            write_save(out, adf, src)
            self.assertEqual(read_save(out), adf)

    def test_truncated_raises_busy(self):
        src = fixture("profile_lvl37_adf")
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "p_adf")
            with open(src, "rb") as f, open(out, "wb") as g:
                g.write(f.read()[:100])
            with self.assertRaises(SaveBusy):
                read_save(out, retries=2, delay=0)
