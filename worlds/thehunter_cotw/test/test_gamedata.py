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


class TestDlcTags(unittest.TestCase):
    def setUp(self):
        from ..data.dlc import WEAPON_PACKS
        self.packs = WEAPON_PACKS
        self.d = load_gamedata()

    def by_name(self, name):
        for t in (self.d.weapons, self.d.ammo, self.d.scopes):
            for e in t.values():
                if e.name == name:
                    return e
        raise KeyError(name)

    def test_known_tags(self):
        self.assertEqual(self.by_name("Arzyna .300 Mag Tactical").dlc, "High Caliber Weapon Pack")
        self.assertEqual(self.by_name("Zagan Varminter .22-250").dlc, "reserve:australia")
        self.assertEqual(self.by_name("Odin 4-12X33 Rifle Scope").dlc, "Scopes & Crosshairs Pack")
        self.assertEqual(self.by_name("420 GR. Broadhead Tracer Arrow").dlc, "High-Tech Hunting Pack")
        self.assertEqual(self.by_name("Johansson .450").dlc, "Hunters' Choice: Bolt-Action Rifle Pack")
        self.assertEqual(self.by_name("Hansson .30-06").dlc, "Rapid Hunt Rifle Pack")
        for base in (".270 Huntsman", "Sundberg 454", "Gamekeeper 12G", "Rhino 454"):
            self.assertEqual(self.by_name(base).dlc, "base", base)

    def test_event_placeholders_unavailable(self):
        for w in self.d.weapons.values():
            if w.name.startswith("PLACEHOLDER"):
                self.assertEqual(w.dlc, "unavailable")

    def test_every_tag_valid_and_every_pack_used(self):
        used = set()
        for t in (self.d.weapons, self.d.ammo, self.d.scopes):
            for e in t.values():
                if e.dlc.startswith("reserve:"):
                    self.assertIn(e.dlc[8:], self.d.reserves, e.name)
                elif e.dlc not in ("base", "unavailable"):
                    self.assertIn(e.dlc, self.packs, e.name)
                    used.add(e.dlc)
        self.assertEqual(used, set(self.packs))

    def test_fourteen_base_gun_families(self):
        base = {w.name.split()[0].lower() for w in self.d.weapons.values() if w.dlc == "base"}
        self.assertEqual(len(base), 17, sorted(base))  # 14 base + Sundberg + Grankin, Gamekeeper (Caversham skins)
