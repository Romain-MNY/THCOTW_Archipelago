import unittest

from ..data.gamedata import Ammo, Equip, GameData
from ..game.judge import Granted
from ..game.shopguard import Action, check_owned

GUN, SCOPE, AMMO_A, AMMO_B, COSMETIC = 11, 22, 33, 44, 99


def data():
    return GameData(
        species={}, reserves={},
        weapons={"gun": Equip("gun", "Gun", GUN, "base", 2500)},
        ammo={"a": Ammo("a", "Ammo A", AMMO_A, "base", 600, frozenset({"gun"}), box_size=20),
              "b": Ammo("b", "Ammo B", AMMO_B, "base", 900, frozenset({"gun"}), box_size=20)},
        scopes={"scope": Equip("scope", "Scope", SCOPE, "base", 1200)},
    )


class TestShopGuard(unittest.TestCase):
    def test_ungranted_weapon_refunded(self):
        acts = check_owned({}, {GUN: 1}, Granted(), set(), data())
        self.assertEqual(acts, [Action("remove_refund", GUN, 2500)])

    def test_granted_weapon_kept(self):
        self.assertEqual(check_owned({}, {GUN: 1}, Granted(weapons={"gun"}), set(), data()), [])

    def test_unlocked_ammo_rebought_after_running_out(self):
        self.assertEqual(check_owned({}, {AMMO_A: 20}, Granted(), {"a"}, data()), [])

    def test_locked_ammo_refund_per_box(self):
        acts = check_owned({}, {AMMO_B: 40}, Granted(), {"a"}, data())
        self.assertEqual(acts, [Action("remove_refund", AMMO_B, 1800)])

    def test_unknown_hash_ignored(self):
        self.assertEqual(check_owned({}, {COSMETIC: 1}, Granted(), set(), data()), [])

    def test_ungranted_scope_refunded(self):
        self.assertEqual(check_owned({GUN: 1}, {GUN: 1, SCOPE: 1}, Granted(weapons={"gun"}), set(), data()),
                         [Action("remove_refund", SCOPE, 1200)])
