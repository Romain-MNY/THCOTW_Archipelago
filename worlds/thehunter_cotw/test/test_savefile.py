import os
import tempfile
import unittest

from ..savegame.savefile import SaveBusy, read_save
from .fixtures import fixture


class TestSaveFile(unittest.TestCase):
    def test_reads_profile(self):
        self.assertEqual(read_save(fixture("profile_lvl37_adf"))[:4], b" FDA")

    def test_truncated_raises_busy(self):
        src = fixture("profile_lvl37_adf")
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "p_adf")
            with open(src, "rb") as f, open(out, "wb") as g:
                g.write(f.read()[:100])
            with self.assertRaises(SaveBusy):
                read_save(out, retries=2, delay=0)

    def test_wrong_size_raises_busy(self):
        with open(fixture("profile_lvl37_adf"), "rb") as f:
            raw = bytearray(f.read())
        raw[8] ^= 1  # the header now promises another size than what is in the file
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "p_adf")
            with open(out, "wb") as f:
                f.write(raw)
            with self.assertRaisesRegex(SaveBusy, "size mismatch"):
                read_save(out, retries=1)
