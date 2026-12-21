"""Players list reserves and packs by number in their YAML. Numbers never change meaning."""
import unittest

from Options import OptionError

from ..data.dlc import WEAPON_PACKS
from ..options import OldOwnedDlc, OldOwnedWeaponPacks, OwnDlc, SelectedReserve
from .test_generation import DATA, COTWTestBase

HIRSCHFELDEN, LAYTON = DATA.reserves["hirschfelden"].name, DATA.reserves["layton_lake_district"].name


class TestIds(unittest.TestCase):
    def test_reserve_ids_are_fixed(self):
        self.assertEqual(SelectedReserve.ids[1], HIRSCHFELDEN)
        self.assertEqual(SelectedReserve.ids[2], LAYTON)
        self.assertEqual(SelectedReserve.ids[3], "Medved-Taiga National Park")
        self.assertEqual(SelectedReserve.ids[14], "Emerald Coast Australia")
        self.assertEqual(SelectedReserve.ids[20], "Goodnight Ranch")
        self.assertEqual(sorted(SelectedReserve.ids), list(range(1, 21)))
        self.assertEqual(sorted(SelectedReserve.ids.values()), sorted(r.name for r in DATA.reserves.values()))

    def test_pack_ids_are_fixed(self):
        self.assertEqual(OwnDlc.ids[1], "Bearclaw Lite Compound Bow")
        self.assertEqual(OwnDlc.ids[12], "Hunter Power Pack")
        self.assertEqual(sorted(OwnDlc.ids), list(range(1, 20)))
        self.assertEqual(sorted(OwnDlc.ids.values()), sorted(WEAPON_PACKS))

    def test_tent_is_no_longer_a_pack(self):
        for old in ([20], ["Tents & Ground Blinds"]):
            with self.assertRaises(OptionError):
                OwnDlc.from_any(old).verify_keys()

    def test_numbers_and_names_both_work(self):
        self.assertEqual(SelectedReserve.from_any([14, "1", "Revontuli Coast"]).value,
                         {"Emerald Coast Australia", HIRSCHFELDEN, "Revontuli Coast"})
        self.assertEqual(OwnDlc.from_any("12, 15").value, {"Hunter Power Pack", "Scopes & Crosshairs Pack"})

    def test_base_game_by_default(self):
        self.assertEqual(SelectedReserve.from_any(SelectedReserve.default).value, {HIRSCHFELDEN, LAYTON})

    def test_at_least_one_reserve(self):
        with self.assertRaises(OptionError):
            SelectedReserve.from_any([]).verify_keys()

    def test_unknown_number_names_the_valid_ones(self):
        with self.assertRaises(OptionError) as e:
            SelectedReserve.from_any([14, 99]).verify_keys()
        self.assertIn("99", str(e.exception))
        self.assertIn("14: Emerald Coast Australia", str(e.exception))

    def test_old_owned_dlc_stops_generation(self):
        """Its numbers meant other reserves: never read them as the new ones."""
        OldOwnedDlc.from_any([]).verify_keys()  # left empty in old YAMLs: fine
        with self.assertRaises(OptionError) as e:
            OldOwnedDlc.from_any([2, 12]).verify_keys()
        self.assertIn("selected_reserve", str(e.exception))

    def test_old_pack_list_stops_generation(self):
        """Renamed to own_dlc: left where it was, its guns would quietly drop out of the seed."""
        OldOwnedWeaponPacks.from_any([]).verify_keys()
        with self.assertRaises(OptionError) as e:
            OldOwnedWeaponPacks.from_any([12]).verify_keys()
        self.assertIn("own_dlc", str(e.exception))

    def test_default_yaml_lists_the_numbers(self):
        self.assertIn("14: Emerald Coast Australia", SelectedReserve.__doc__)
        self.assertIn(f"1: {HIRSCHFELDEN}", SelectedReserve.__doc__)
        self.assertIn("12: Hunter Power Pack", OwnDlc.__doc__)
        self.assertNotIn("Tents", OwnDlc.__doc__)


class TestSeedFromNumbers(COTWTestBase):
    options = {"selected_reserve": [14, 9], "own_dlc": [12]}

    def test_only_the_listed_reserves(self):
        self.assertEqual(self.world.reserves, {"australia", "nz"})
        every = [i.name for i in self.multiworld.precollected_items[self.player]] + \
                [i.name for i in self.multiworld.itempool]
        self.assertFalse([n for n in every if n.startswith("Reserve: ")
                          and n not in ("Reserve: Emerald Coast Australia", "Reserve: Te Awaroa National Park")])
