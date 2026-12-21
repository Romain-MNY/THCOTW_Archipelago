import hashlib
import json
import unittest

from ..data.gamedata import load_gamedata
from ..items import BASE_ID
from ..locations import LOC_BLOCK, location_table


class TestLocationIds(unittest.TestCase):
    def setUp(self):
        self.table = location_table(load_gamedata())

    def test_older_checks_keep_their_ids(self):
        """Seeds made before weapon checks must still match the client."""
        old = sorted((n, i) for n, i in self.table.items() if not n.startswith("Weapon Kill: "))
        self.assertEqual(hashlib.sha256(json.dumps(old).encode()).hexdigest(),
                         "1c2471af18676bfd87319a4cfcae943058ee563590e0d48dd4fb51a480aed5ab")

    def test_one_weapon_check_per_gun(self):
        d = load_gamedata()
        ids = {i for n, i in self.table.items() if n.startswith("Weapon Kill: ")}
        self.assertEqual(len(ids), len(d.weapons))
        start = BASE_ID + LOC_BLOCK["weapon"]
        self.assertEqual(ids, set(range(start, start + len(d.weapons))))
