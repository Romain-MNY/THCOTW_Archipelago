import unittest

from ..data.gamedata import load_gamedata, load_pictures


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

    def test_haggis_is_a_joke_entry_and_lives_nowhere(self):
        self.assertEqual(self.d.species["wild_haggis"].reserves, frozenset())
        self.assertEqual(sum("scotland" in s.reserves for s in self.d.species.values()), 17)

    def test_haggis_keeps_its_slot_so_old_seeds_keep_their_check_ids(self):
        from ..locations import location_table
        t = location_table(self.d)
        self.assertEqual(t["Clean Kill: Wild Hog"] - t["Clean Kill: Wild Boar"], 2)

    def test_trophy_lodges_excluded(self):
        self.assertNotIn(5, {r.reserve_id for r in self.d.reserves.values()})

    def test_hirschfelden_towers(self):
        self.assertEqual(self.d.reserves[self.d.reserve_by_id(0)].towers, 18)
        self.assertEqual(sum(1 for t in self.d.towers.values() if t.reserve == self.d.reserve_by_id(0)), 18)


class TestTowerData(unittest.TestCase):
    def test_one_check_per_real_tower_in_every_reserve(self):
        d = load_gamedata()
        for k, r in d.reserves.items():
            n = sum(t.reserve == k for t in d.towers.values())
            self.assertEqual((n, r.towers), (len(d.tower_icons[k]),) * 2, k)
            self.assertGreater(n, 0, k)
        self.assertEqual(d.reserves["layton_lake_district"].towers, 16)


class TestPictures(unittest.TestCase):
    def test_every_entry_has_a_picture(self):
        d, p = load_gamedata(), load_pictures()
        self.assertEqual(set(p), {"species", "weapons", "ammo", "scopes", "reserves"})
        for table in p:
            self.assertEqual(set(p[table]), set(getattr(d, table)), table)
            self.assertTrue(all(0 < h < 2 ** 32 for h in p[table].values()), table)

    def test_known_pictures(self):
        p = load_pictures()
        self.assertEqual(p["species"]["american_mink"], 2325765027)
        self.assertEqual(p["species"]["blacktail_deer"], 2770781046)  # the game's file names differ from the keys here
        self.assertEqual(p["weapons"]["equipment_weapon_ba_airrifle_45_01"], 653462129)
        self.assertEqual(p["reserves"]["finland"], 772008564)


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

    def test_gear_the_game_hides_is_never_base(self):
        """equipment_data flags gear that is hidden until unlocked. Live, 2026-12-21: the
        .44 Gaucho was put in storage and saved, but the game never showed it."""
        from ..data.gamedata import _load
        eq = _load("equipment.json")
        for kind, table in (("weapons", self.d.weapons), ("scopes", self.d.scopes)):
            hidden = [k for k, v in eq[kind].items() if v["hidden"]]
            self.assertTrue(hidden)
            self.assertEqual([table[k].name for k in hidden if table[k].dlc == "base"], [])

    def test_reward_guns_unavailable(self):
        for n in (".44 Gaucho Magnum", "GRANKIN'S Shotgun", "Rangemaster 338 Championship"):
            self.assertEqual(self.by_name(n).dlc, "unavailable", n)
        for n in ("Rangemaster 338", ".44 Panther Magnum", ".44 Wildcat Magnum"):
            self.assertEqual(self.by_name(n).dlc, "base", n)

    def test_pack_scopes(self):
        self.assertEqual(self.by_name("Falcon 3-9X44 Drilling Scope").dlc, "Weapon Pack 2")
        self.assertEqual(self.by_name("Marksman Exakt Reflex Sight").dlc.split("|"),
                         ["Wild Goose Chase Gear", "Weapon Pack 3", "Ambusher Pack", "reserve:africa"])

    def test_event_placeholders_unavailable(self):
        for w in self.d.weapons.values():
            if w.name.startswith("PLACEHOLDER"):
                self.assertEqual(w.dlc, "unavailable")

    def test_every_tag_valid_and_every_pack_used(self):
        used = set()
        for t in (self.d.weapons, self.d.ammo, self.d.scopes):
            for e in t.values():
                for d in e.dlc.split("|"):
                    if d.startswith("reserve:"):
                        self.assertIn(d[8:], self.d.reserves, e.name)
                    elif d not in ("base", "unavailable"):
                        self.assertIn(d, self.packs, e.name)
                        used.add(d)
        self.assertEqual(used, set(self.packs))

    def test_fourteen_base_gun_families(self):
        base = {w.name.split()[0].lower() for w in self.d.weapons.values() if w.dlc == "base"}
        self.assertEqual(len(base), 16, sorted(base))  # 14 base + Sundberg + Gamekeeper (a Caversham skin)
