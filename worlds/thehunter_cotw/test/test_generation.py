import unittest

from BaseClasses import CollectionState
from test.bases import WorldTestBase

from ..data.gamedata import load_gamedata
from ..items import bundle_item, item_hashes

DATA = load_gamedata()


class COTWTestBase(WorldTestBase):
    game = "theHunter Call of the Wild"

    def location_names(self):
        return [loc.name for loc in self.multiworld.get_locations(self.player)]


class TestDefault(COTWTestBase):
    def test_guns_always_come_with_their_ammo(self):
        self.assertFalse(hasattr(self.world.options, "bundle_ammo_with_weapon"))
        names = {i.name for i in self.multiworld.itempool + self.multiworld.precollected_items[self.player]}
        self.assertTrue([n for n in names if n.endswith(" + Ammo")])
        self.assertFalse(names & {e.name for t in (DATA.weapons, DATA.ammo) for e in t.values()})

    def test_pool_fits(self):
        items = [i for i in self.multiworld.itempool if i.player == self.player]
        self.assertEqual(len(items), len(self.location_names()))


class TestStartKit(COTWTestBase):
    def test_some_kill_with_start_kit(self):
        kills = [n for n in self.location_names() if n.startswith("Clean Kill: ")]
        self.assertTrue(any(self.can_reach_location(n) for n in kills))


class TestGoalClamp(COTWTestBase):
    options = {"goal_amount": 60}

    def test_clamped(self):
        self.assertLessEqual(self.world.options.goal_amount.value, 18)


class TestScotlandOnly(COTWTestBase):
    options = {"selected_reserve": [18], "goal_amount": 10000}

    def test_no_haggis_check_and_goal_counts_real_animals(self):
        self.assertNotIn("Clean Kill: Wild Haggis", self.location_names())
        self.assertLessEqual(self.world.options.goal_amount.value, 17)


class TestHarvestCheck(COTWTestBase):
    def test_on_by_default(self):
        self.assertIs(self.world.fill_slot_data()["harvest_check"], True)


class TestHarvestCheckOff(COTWTestBase):
    options = {"harvest_check": False}

    def test_sent_to_the_client(self):
        self.assertIs(self.world.fill_slot_data()["harvest_check"], False)


class TestGoalAllSpecies(COTWTestBase):
    """A huge goal means every species the selected reserves hold."""
    options = {"goal_amount": 10000, "selected_reserve": [14]}

    def test_clamped_to_the_species_of_the_seed(self):
        species = [n for n in self.location_names() if n.startswith("Clean Kill: ")]
        self.assertEqual(self.world.options.goal_amount.value, len(species))
        self.assertEqual(self.world.fill_slot_data()["goal_amount"], len(species))


class TestTowersOff(COTWTestBase):
    options = {"lookout_towers": False}

    def test_no_towers(self):
        self.assertFalse([n for n in self.location_names() if n.startswith("Tower:")])


class TestAllDlc(COTWTestBase):
    options = {"selected_reserve": ["Emerald Coast Australia", "Revontuli Coast", "Te Awaroa National Park"],
               "starting_reserve": "australia"}

    def test_start_reserve_precollected(self):
        names = [i.name for i in self.multiworld.precollected_items[self.player]]
        self.assertIn("Reserve: Emerald Coast Australia", names)

    def test_client_is_told_every_reserve_of_the_run(self):
        self.assertEqual(self.world.fill_slot_data()["reserves"], ["australia", "finland", "nz"])


def _dlc_of_item(name):
    from ..data.gamedata import load_gamedata
    d = load_gamedata()
    name = name.removesuffix(" + Ammo")
    for t in (d.weapons, d.ammo, d.scopes):
        for e in t.values():
            if e.name == name:
                return e.dlc
    return None


class DlcBase(COTWTestBase):
    def gear(self):
        names = [i.name for i in self.multiworld.itempool if i.player == self.player]
        names += [i.name for i in self.multiworld.precollected_items[self.player]]
        return {n: _dlc_of_item(n) for n in names if _dlc_of_item(n)}


class TestNoPacks(DlcBase):
    def test_only_base_gear(self):
        bad = {n: d for n, d in self.gear().items() if d != "base"}
        self.assertFalse(bad)


class TestWithPack(DlcBase):
    options = {"own_dlc": ["Hunter Power Pack", "Scopes & Crosshairs Pack"]}

    def test_pack_gear_in(self):
        dlcs = set(self.gear().values())
        self.assertIn("Hunter Power Pack", dlcs)
        self.assertIn("Scopes & Crosshairs Pack", dlcs)
        self.assertLessEqual(dlcs, {"base", "Hunter Power Pack", "Scopes & Crosshairs Pack"})


class TestReserveGun(DlcBase):
    options = {"selected_reserve": [1, 2, "Emerald Coast Australia"]}

    def test_reserve_gun_in(self):
        self.assertIn("Zagan Varminter .22-250 + Ammo", self.gear())
        self.assertLessEqual(set(self.gear().values()), {"base", "reserve:australia"})

    def test_bundle_hashes_skip_unowned_ammo(self):
        from ..data.gamedata import load_gamedata
        d = load_gamedata()
        tracer = {a.hash for a in d.ammo.values() if a.dlc != "base"}
        hashes = self.world.fill_slot_data()["item_hash"]
        self.assertFalse([n for n, hs in hashes.items() if tracer & set(hs)])


class TestOwnedAmmo(unittest.TestCase):
    def test_a_gun_brings_only_ammo_the_player_owns(self):
        """Some base game guns also fit ammo from a pack."""
        gun, extra = next((g, k) for k, a in DATA.ammo.items() if a.dlc != "base" for g in sorted(a.weapons)
                          if any(b.dlc == "base" and g in b.weapons for b in DATA.ammo.values()))
        owned = {k for k, a in DATA.ammo.items() if a.dlc == "base"}
        hashes = item_hashes(DATA, owned)[bundle_item(DATA, gun)]
        self.assertEqual(set(hashes), {DATA.weapons[gun].hash} | {a.hash for k, a in DATA.ammo.items()
                                                                  if k in owned and gun in a.weapons})
        self.assertNotIn(DATA.ammo[extra].hash, hashes)


class TentCase(COTWTestBase):
    __test__ = False

    def has_tent(self):
        names = [i.name for i in self.multiworld.precollected_items[self.player]]
        slot = self.world.fill_slot_data()
        self.assertEqual("Tent" in names, "Tent" in slot["start_kit"])
        self.assertNotIn("Tent", [i.name for i in self.multiworld.itempool])
        return "Tent" in names


class TestTent(TentCase):
    __test__ = True
    options = {"start_with_tent": True}  # true = the player owns Tents & Ground Blinds

    def test_tent(self):
        self.assertTrue(self.has_tent())
        self.assertEqual(self.world.fill_slot_data()["item_hash"]["Tent"], [1536931832])


class TestTentOff(TentCase):
    __test__ = True

    def test_no_tent(self):
        self.assertFalse(self.has_tent())


class WeaponKillCase(COTWTestBase):
    __test__ = False

    def guns(self):
        """Guns in this seed: received at the start or placed in the pool."""
        names = [i.name for i in self.multiworld.itempool if i.player == self.player]
        names += [i.name for i in self.multiworld.precollected_items[self.player]]
        return sorted({e.name for n in names for e in DATA.weapons.values() if n in (e.name, f"{e.name} + Ammo")})

    def weapon_checks(self):
        return sorted(n.removeprefix("Weapon Kill: ") for n in self.location_names() if n.startswith("Weapon Kill: "))

    def test_pool_fits(self):
        items = [i for i in self.multiworld.itempool if i.player == self.player]
        self.assertEqual(len(items), len(self.location_names()))


class TestWeaponKills(WeaponKillCase):
    __test__ = True

    def test_one_check_per_gun_in_the_seed(self):
        self.assertTrue(self.world.options.weapon_kills)  # on by default
        self.assertEqual(self.weapon_checks(), self.guns())

    def test_needs_its_own_gun(self):
        start = [i.name for i in self.multiworld.precollected_items[self.player]]
        gun = next(g for g in self.guns() if f"{g} + Ammo" not in start)
        loc = self.multiworld.get_location(f"Weapon Kill: {gun}", self.player)
        others = [i for i in self.multiworld.itempool if i.player == self.player and i.name != f"{gun} + Ammo"]
        state = self.multiworld.get_all_state(False)
        for item in others:
            state.collect(item, True)
        reserves = [i for i in self.multiworld.itempool if i.name.startswith("Reserve: ")]
        empty = CollectionState(self.multiworld)
        for item in reserves + [i for i in others if i.name in start]:
            empty.collect(item, True)
        self.assertFalse(loc.can_reach(empty))
        empty.collect(self.world.create_item(f"{gun} + Ammo"), True)
        self.assertTrue(loc.can_reach(empty))


class TestWeaponKillsOff(WeaponKillCase):
    __test__ = True
    options = {"weapon_kills": False}

    def test_no_weapon_checks(self):
        self.assertEqual(self.weapon_checks(), [])
