from test.bases import WorldTestBase


class COTWTestBase(WorldTestBase):
    game = "theHunter Call of the Wild"

    def location_names(self):
        return [loc.name for loc in self.multiworld.get_locations(self.player)]


class TestDefault(COTWTestBase):
    def test_guns_come_with_their_ammo(self):
        self.assertTrue(self.world.options.bundle_ammo_with_weapon)  # by default, not only when the seed is too small
        items = [i.name for i in self.multiworld.itempool]
        self.assertTrue([n for n in items if n.endswith(" + Ammo")])


class TestBaseGameNoBundle(COTWTestBase):
    options = {"bundle_ammo_with_weapon": False}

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


class TestTowersOff(COTWTestBase):
    options = {"lookout_towers": False}

    def test_no_towers(self):
        self.assertFalse([n for n in self.location_names() if n.startswith("Tower:")])


class TestAllDlc(COTWTestBase):
    options = {"owned_dlc": ["Emerald Coast Australia", "Revontuli Coast", "Te Awaroa National Park"],
               "starting_reserve": "australia"}

    def test_start_reserve_precollected(self):
        names = [i.name for i in self.multiworld.precollected_items[self.player]]
        self.assertIn("Reserve: Emerald Coast Australia", names)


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
    options = {"owned_weapon_packs": ["Hunter Power Pack", "Scopes & Crosshairs Pack"]}

    def test_pack_gear_in(self):
        dlcs = set(self.gear().values())
        self.assertIn("Hunter Power Pack", dlcs)
        self.assertIn("Scopes & Crosshairs Pack", dlcs)
        self.assertLessEqual(dlcs, {"base", "Hunter Power Pack", "Scopes & Crosshairs Pack"})


class TestReserveGun(DlcBase):
    options = {"owned_dlc": ["Emerald Coast Australia"], "bundle_ammo_with_weapon": True}

    def test_reserve_gun_in(self):
        self.assertIn("Zagan Varminter .22-250 + Ammo", self.gear())
        self.assertLessEqual(set(self.gear().values()), {"base", "reserve:australia"})

    def test_bundle_hashes_skip_unowned_ammo(self):
        from ..data.gamedata import load_gamedata
        d = load_gamedata()
        tracer = {a.hash for a in d.ammo.values() if a.dlc != "base"}
        hashes = self.world.fill_slot_data()["item_hash"]
        self.assertFalse([n for n, hs in hashes.items() if tracer & set(hs)])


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
    options = {"start_with_tent": True, "owned_weapon_packs": ["Tents & Ground Blinds"]}

    def test_tent(self):
        self.assertTrue(self.has_tent())
        self.assertEqual(self.world.fill_slot_data()["item_hash"]["Tent"], [1536931832])


class TestTentWithoutDlc(TentCase):
    __test__ = True
    options = {"start_with_tent": True}

    def test_no_tent(self):
        self.assertFalse(self.has_tent())


class TestTentOff(TentCase):
    __test__ = True
    options = {"owned_weapon_packs": ["Tents & Ground Blinds"]}

    def test_no_tent(self):
        self.assertFalse(self.has_tent())
