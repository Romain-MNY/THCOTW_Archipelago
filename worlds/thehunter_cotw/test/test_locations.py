"""Item and check IDs. A seed holds IDs only: one that moves gives players of older seeds the wrong thing."""
import dataclasses
import hashlib
import json
import unittest

from ..data.gamedata import load_gamedata
from ..items import item_table
from ..locations import location_table

# How many entries data/ids.json had at v0.1.4, and their fingerprint. New entries go after them.
SHIPPED = {"reserve": 20, "weapon": 137, "ammo": 116, "scope": 44, "species": 131, "tower": 236}
FINGERPRINT = "54a8a5382a7c84c235db028097c7f25117d4eaa74a7fd1f842b991a14e1829ab"


class TestIds(unittest.TestCase):
    def setUp(self):
        self.d = load_gamedata()

    def test_shipped_ids_never_move(self):
        shipped = {kind: self.d.ids[kind][:n] for kind, n in SHIPPED.items()}
        self.assertEqual(hashlib.sha256(json.dumps(shipped).encode()).hexdigest(), FINGERPRINT)

    def test_every_entry_has_one_id(self):
        for kind, table in (("reserve", self.d.reserves), ("weapon", self.d.weapons), ("ammo", self.d.ammo),
                            ("scope", self.d.scopes), ("species", self.d.species), ("tower", self.d.towers)):
            self.assertEqual(sorted(self.d.ids[kind]), sorted(table), kind)
        for table in (item_table(self.d), location_table(self.d)):
            self.assertEqual(len(set(table.values())), len(table))

    def test_a_new_gun_moves_nothing(self):
        gun = dataclasses.replace(next(iter(self.d.weapons.values())), key="aaa_new", name="New Gun", hash=1)
        new = dataclasses.replace(self.d, weapons={"aaa_new": gun, **self.d.weapons},
                                  ids={**self.d.ids, "weapon": [*self.d.ids["weapon"], "aaa_new"]})
        for table in (item_table, location_table):
            old = table(self.d)
            self.assertEqual({n: table(new)[n] for n in old}, old)
        self.assertIn("New Gun + Ammo", item_table(new))

    def test_one_weapon_check_per_gun(self):
        self.assertEqual(sum(n.startswith("Weapon Kill: ") for n in location_table(self.d)), len(self.d.weapons))
