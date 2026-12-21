from test.bases import WorldTestBase


class COTWTestBase(WorldTestBase):
    game = "theHunter Call of the Wild"

    def location_names(self):
        return [loc.name for loc in self.multiworld.get_locations(self.player)]


class TestDefault(COTWTestBase):
    pass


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
