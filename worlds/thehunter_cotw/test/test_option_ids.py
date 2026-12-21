"""Players list DLC by number in their YAML. Numbers never change meaning."""
import unittest

from Options import OptionError

from ..data.dlc import TENT_PACK, WEAPON_PACKS
from ..options import DLC_RESERVES, OwnedDlc, OwnedWeaponPacks
from .test_generation import COTWTestBase


class TestIds(unittest.TestCase):
    def test_reserve_ids_are_fixed(self):
        self.assertEqual(OwnedDlc.ids[1], "Medved-Taiga National Park")
        self.assertEqual(OwnedDlc.ids[12], "Emerald Coast Australia")
        self.assertEqual(OwnedDlc.ids[18], "Goodnight Ranch")
        self.assertEqual(sorted(OwnedDlc.ids), list(range(1, 19)))
        self.assertEqual(sorted(OwnedDlc.ids.values()), DLC_RESERVES)

    def test_pack_ids_are_fixed(self):
        self.assertEqual(OwnedWeaponPacks.ids[1], "Bearclaw Lite Compound Bow")
        self.assertEqual(OwnedWeaponPacks.ids[12], "Hunter Power Pack")
        self.assertEqual(OwnedWeaponPacks.ids[20], TENT_PACK)
        self.assertEqual(sorted(OwnedWeaponPacks.ids), list(range(1, 21)))
        self.assertEqual(sorted(OwnedWeaponPacks.ids.values()), sorted([*WEAPON_PACKS, TENT_PACK]))

    def test_numbers_and_old_names_both_work(self):
        self.assertEqual(OwnedDlc.from_any([12, "1", "Revontuli Coast"]).value,
                         {"Emerald Coast Australia", "Medved-Taiga National Park", "Revontuli Coast"})
        self.assertEqual(OwnedWeaponPacks.from_any("12, 20").value, {"Hunter Power Pack", TENT_PACK})

    def test_unknown_number_names_the_valid_ones(self):
        with self.assertRaises(OptionError) as e:
            OwnedDlc.from_any([12, 99]).verify_keys()
        self.assertIn("99", str(e.exception))
        self.assertIn("12: Emerald Coast Australia", str(e.exception))

    def test_default_yaml_lists_the_numbers(self):
        self.assertIn("12: Emerald Coast Australia", OwnedDlc.__doc__)
        self.assertIn("12: Hunter Power Pack", OwnedWeaponPacks.__doc__)
        self.assertIn(f"20: {TENT_PACK}", OwnedWeaponPacks.__doc__)


class TestSeedFromNumbers(COTWTestBase):
    options = {"owned_dlc": [12, 7], "owned_weapon_packs": [12, 20], "start_with_tent": True,
               "starting_reserve": "australia"}

    def test_owned_reserves_and_packs_are_used(self):
        names = [i.name for i in self.multiworld.precollected_items[self.player]]
        self.assertIn("Reserve: Emerald Coast Australia", names)
        self.assertIn("Tent", names)
        self.assertIn("Reserve: Te Awaroa National Park", [i.name for i in self.multiworld.itempool])
