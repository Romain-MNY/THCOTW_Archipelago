"""Players list reserves and packs by number in their YAML. Numbers never change meaning."""
import unittest

from Options import OptionError

from ..data.dlc import WEAPON_PACKS
from ..options import OwnedDlc, OwnedWeaponPacks, Reserves
from .test_generation import DATA, COTWTestBase

HIRSCHFELDEN, LAYTON = DATA.reserves["hirschfelden"].name, DATA.reserves["layton_lake_district"].name


class TestIds(unittest.TestCase):
    def test_reserve_ids_are_fixed(self):
        self.assertEqual(Reserves.ids[1], HIRSCHFELDEN)
        self.assertEqual(Reserves.ids[2], LAYTON)
        self.assertEqual(Reserves.ids[3], "Medved-Taiga National Park")
        self.assertEqual(Reserves.ids[14], "Emerald Coast Australia")
        self.assertEqual(Reserves.ids[20], "Goodnight Ranch")
        self.assertEqual(sorted(Reserves.ids), list(range(1, 21)))
        self.assertEqual(sorted(Reserves.ids.values()), sorted(r.name for r in DATA.reserves.values()))

    def test_pack_ids_are_fixed(self):
        self.assertEqual(OwnedWeaponPacks.ids[1], "Bearclaw Lite Compound Bow")
        self.assertEqual(OwnedWeaponPacks.ids[12], "Hunter Power Pack")
        self.assertEqual(sorted(OwnedWeaponPacks.ids), list(range(1, 20)))
        self.assertEqual(sorted(OwnedWeaponPacks.ids.values()), sorted(WEAPON_PACKS))

    def test_tent_is_no_longer_a_pack(self):
        for old in ([20], ["Tents & Ground Blinds"]):
            with self.assertRaises(OptionError):
                OwnedWeaponPacks.from_any(old).verify_keys()

    def test_numbers_and_names_both_work(self):
        self.assertEqual(Reserves.from_any([14, "1", "Revontuli Coast"]).value,
                         {"Emerald Coast Australia", HIRSCHFELDEN, "Revontuli Coast"})
        self.assertEqual(OwnedWeaponPacks.from_any("12, 15").value, {"Hunter Power Pack", "Scopes & Crosshairs Pack"})

    def test_base_game_by_default(self):
        self.assertEqual(Reserves.from_any(Reserves.default).value, {HIRSCHFELDEN, LAYTON})

    def test_at_least_one_reserve(self):
        with self.assertRaises(OptionError):
            Reserves.from_any([]).verify_keys()

    def test_unknown_number_names_the_valid_ones(self):
        with self.assertRaises(OptionError) as e:
            Reserves.from_any([14, 99]).verify_keys()
        self.assertIn("99", str(e.exception))
        self.assertIn("14: Emerald Coast Australia", str(e.exception))

    def test_old_owned_dlc_stops_generation(self):
        """Its numbers meant other reserves: never read them as the new ones."""
        OwnedDlc.from_any([]).verify_keys()  # left empty in old YAMLs: fine
        with self.assertRaises(OptionError) as e:
            OwnedDlc.from_any([2, 12]).verify_keys()
        self.assertIn("reserves", str(e.exception))

    def test_default_yaml_lists_the_numbers(self):
        self.assertIn("14: Emerald Coast Australia", Reserves.__doc__)
        self.assertIn(f"1: {HIRSCHFELDEN}", Reserves.__doc__)
        self.assertIn("12: Hunter Power Pack", OwnedWeaponPacks.__doc__)
        self.assertNotIn("Tents", OwnedWeaponPacks.__doc__)


class TestSeedFromNumbers(COTWTestBase):
    options = {"reserves": [14, 9], "owned_weapon_packs": [12]}

    def test_only_the_listed_reserves(self):
        self.assertEqual(self.world.reserves, {"australia", "nz"})
        every = [i.name for i in self.multiworld.precollected_items[self.player]] + \
                [i.name for i in self.multiworld.itempool]
        self.assertFalse([n for n in every if n.startswith("Reserve: ")
                          and n not in ("Reserve: Emerald Coast Australia", "Reserve: Te Awaroa National Park")])
