import struct
import unittest

from ..savegame.adf import parse_adf
from ..savegame.savefile import read_save
from .fixtures import fixture


def load(name):
    return parse_adf(read_save(fixture(name)))


class TestProfile(unittest.TestCase):
    def setUp(self):
        self.data = read_save(fixture("profile_lvl37_adf"))
        self.doc = parse_adf(self.data)
        self.root = self.doc.root

    def test_scalars(self):
        r = self.root
        self.assertEqual((r["Level"], r["Xp"], r["SkillPoints"], r["PerkPoints"], r["Cash"]),
                         (37, 133948, 0, 1, 129940))

    def test_owned_list(self):
        owned = self.root["EquipmentOwned"]
        self.assertEqual(len(owned), 1024)
        self.assertEqual(sum(1 for h in owned if h), 130)

    def test_offset_of_cash(self):
        off = self.doc.offset_of(("Cash",))
        self.assertEqual(off, 265 - 5)
        self.assertEqual(struct.unpack_from("<I", self.data, off)[0], 129940)

    def test_offset_of_array_element(self):
        off = self.doc.offset_of(("EquipmentOwned", 3))
        self.assertEqual(struct.unpack_from("<I", self.data, off)[0], self.root["EquipmentOwned"][3])


class TestTrophies(unittest.TestCase):
    def test_noscope_last_harvest(self):
        h = _find(load("trophy_noscope_adf").root, "LastHarvest")
        self.assertEqual(h["HarvestedAt"], 1797802590)
        self.assertEqual(h["IntegrityCheckResult"], 0)
        self.assertEqual(len(h["ProjectileHitInfo"]), 1)
        shot = h["ProjectileHitInfo"][0]
        self.assertEqual((shot["ScopeHash"], shot["WeaponHash"], shot["AmmoHash"]), (0, 1114073058, 1763087831))

    def test_two_crocs(self):
        root = load("trophy_two_crocs_adf").root
        last = _find(root, "LastHarvest")
        self.assertEqual(last["HarvestedAt"], 1797800882)
        self.assertEqual(last["IntegrityCheckResult"], 1)
        self.assertEqual(len(last["ProjectileHitInfo"]), 4)
        saved = _find(root, "SavedHarvests")[-1]
        self.assertEqual((saved["HarvestedAt"], saved["ScoreRank"], saved["HarvestReserve"]), (1797801019, 3, 16))


class TestHuntingLog(unittest.TestCase):
    def test_first_entry(self):
        e = _find(load("hunting_log_two_crocs_adf").root, "HarvestHistory")[0]
        self.assertEqual((e["SpeciesName"], e["TrophyScore"], e["Timestamp"], e["RegionName"]),
                         (2731264150, 3, 1797801030, 2947824762))


def _find(node, key):
    if isinstance(node, dict):
        if key in node:
            return node[key]
        for v in node.values():
            r = _find(v, key)
            if r is not None:
                return r
    elif isinstance(node, list):
        for v in node:
            r = _find(v, key)
            if r is not None:
                return r
    return None


class TestStringArray(unittest.TestCase):
    def test_string_array_elements_differ(self):
        with open(fixture("game_codex_data_adf"), "rb") as f:
            root = parse_adf(f.read()).root
        strings = root["StringData"]
        self.assertEqual(strings[0], "id")
        self.assertGreater(len(set(strings[:50])), 10)
