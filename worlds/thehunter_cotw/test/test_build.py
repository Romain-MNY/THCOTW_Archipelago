import json
import os
import tempfile
import unittest
import zipfile

import worlds.thehunter_cotw as world

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(world.__file__))))
SCRIPT = os.path.join(ROOT, "tools", "build_apworld.py")


@unittest.skipUnless(os.path.exists(SCRIPT), "only in the source repository")
class TestBuild(unittest.TestCase):
    def test_apworld_is_portable_and_has_a_manifest(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("build_apworld", SCRIPT)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as d:
            out = mod.build(os.path.join(d, "thehunter_cotw.apworld"))
            with open(out, "rb") as f:
                self.assertNotIn(b"thehunter_cotw\\", f.read())  # zipfile hides backslashes when reading
            with zipfile.ZipFile(out) as z:
                names = z.namelist()
                manifest = json.loads(z.read("thehunter_cotw/archipelago.json"))
            from worlds.Files import APWorldContainer
            c = APWorldContainer(out)
            c.read()
        self.assertIn("thehunter_cotw/__init__.py", names)
        self.assertIn("thehunter_cotw/data/species.json", names)
        self.assertIn("thehunter_cotw/data/pictures.json", names)
        self.assertEqual({os.path.splitext(n)[1] for n in names} - {".py", ".json", ".md"}, set())  # no game art
        self.assertFalse([n for n in names if "/test/" in n or "__pycache__" in n])
        self.assertEqual(manifest["game"], world.COTWWorld.game)
        self.assertEqual(c.game, world.COTWWorld.game)
