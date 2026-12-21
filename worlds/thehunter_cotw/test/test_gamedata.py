import unittest

from ..data.gamedata import load_gamedata


class TestGameData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.d = load_gamedata()

    def test_arzyna_weapon(self):
        k = self.d.by_hash(1114073058)
        self.assertIn(k, self.d.weapons)
        self.assertIn("Arzyna", self.d.weapons[k].name)

    def test_300_pt_ammo(self):
        a = self.d.ammo[self.d.by_hash(1763087831)]
        self.assertEqual((a.class_min, a.class_max), (7, 9))
        self.assertIn(self.d.by_hash(1114073058), a.weapons)

    def test_7mm_sp_is_ammo(self):
        self.assertIn(self.d.by_hash(2851750641), self.d.ammo)

    def test_scope(self):
        self.assertIn(self.d.by_hash(3772279743), self.d.scopes)

    def test_emerald_coast(self):
        k = self.d.reserve_by_id(16)
        self.assertEqual(self.d.reserves[k].name, "Emerald Coast Australia")
        self.assertEqual(self.d.reserve_by_region_hash(2947824762), k)

    def test_croc(self):
        k = self.d.species_by_harvest_hash(1443188410)
        self.assertEqual(self.d.species_by_log_hash(2731264150), k)
        self.assertEqual(self.d.species[k].animal_class, 8)
        self.assertIn(self.d.reserve_by_id(16), self.d.species[k].reserves)

    def test_trophy_lodges_excluded(self):
        self.assertNotIn(5, {r.reserve_id for r in self.d.reserves.values()})

    def test_hirschfelden_towers(self):
        self.assertEqual(self.d.reserves[self.d.reserve_by_id(0)].towers, 18)
        self.assertEqual(sum(1 for t in self.d.towers.values() if t.reserve == self.d.reserve_by_id(0)), 18)
