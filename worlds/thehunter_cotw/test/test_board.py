"""What the tracker shows, without a window."""
import unittest
from types import SimpleNamespace
from unittest import mock

from NetUtils import NetworkItem

from ..client import board
from ..client.board import Board, Feed, Mark, Section, Tile, build, rows
from ..client.client import DATA, ITEM_NAMES, LOC_IDS
from ..client.state import RunState
from ..items import ammo_for, bundle_item, reserve_item
from ..locations import kill_location, tower_location, weapon_location

IDS = {n: i for i, n in ITEM_NAMES.items()}
GUN, OTHER_GUN = "equipment_weapon_ba_rifle_243_01", "equipment_weapon_ba_rifle_300_01"
AMMO, OTHER_AMMO = ammo_for(DATA, GUN)[0], ammo_for(DATA, OTHER_GUN)[0]
SCOPE, OTHER_SCOPE = sorted(DATA.scopes)[:2]


def name(key):
    return next(t[key].name for t in (DATA.weapons, DATA.ammo, DATA.scopes, DATA.species) if key in t)


def kill_id(species):
    return LOC_IDS[kill_location(DATA, species)]


def gun_id(gun):
    return LOC_IDS[weapon_location(DATA, gun)]


def make_slot(reserves=("hirschfelden", "australia"), items=(), kit=(), weapon_checks=True, **more):
    species = [k for k, s in DATA.species.items() if s.reserves & set(reserves)]
    ids = [kill_id(k) for k in species] + ([gun_id(g) for g in (GUN, OTHER_GUN)] if weapon_checks else [])
    return {"goal": "unique_species", "goal_amount": 20, "location_ids": ids, "reserves": sorted(reserves),
            "item_hash": {n: [1] for n in (*items, *kit)}, "start_kit": list(kit), **more}


def make_run(clean_kills=(), weapon_kills=()):
    run = RunState.new("seed", "slot", 0, "")
    run.clean_kills, run.weapon_kills = [list(k) for k in clean_kills], list(weapon_kills)
    return run


def show(slot, names=(), checked=(), run=None):
    return build(slot, list(names), set(checked), run or make_run())


def tile(sections, key):
    return next(t for s in sections for t in s.tiles if t.pic[1] == key)


HIRSCH, AUSTRALIA = (reserve_item(DATA, k) for k in ("hirschfelden", "australia"))
BUNDLES = [bundle_item(DATA, GUN), bundle_item(DATA, OTHER_GUN)]
SEPARATE = [name(k) for k in (GUN, OTHER_GUN, AMMO, OTHER_AMMO, SCOPE)]


class TestReserves(unittest.TestCase):
    def test_only_this_run(self):
        b = show(make_slot(["hirschfelden"], items=[BUNDLES[0]]), [HIRSCH])
        self.assertEqual([s.title for s in b.reserves], ["Hirschfelden Hunting Reserve"])
        self.assertEqual({t.pic[1] for t in b.reserves[0].tiles},
                         {k for k, s in DATA.species.items() if "hirschfelden" in s.reserves})
        self.assertEqual([[t.pic for t in s.tiles] for s in b.equipment], [[("weapons", GUN)]])

    def test_animal_without_a_check_is_not_shown(self):
        slot = make_slot(["hirschfelden"])
        slot["location_ids"].remove(kill_id("red_deer"))
        self.assertNotIn("Red Deer", [t.name for t in show(slot).reserves[0].tiles])

    def test_animals_sit_under_each_reserve_they_live_in(self):
        b = show(make_slot(["hirschfelden", "nz"]), run=make_run([("red_deer", 3)]))
        for s in b.reserves:
            self.assertIn(Tile(("species", "red_deer"), "Red Deer", True, True), s.tiles)

    def test_animal_done_by_kill_or_by_check(self):
        slot = make_slot()
        self.assertEqual((tile(show(slot).reserves, "red_fox").done, tile(show(slot).reserves, "red_fox").bright),
                         (False, False))
        for b in (show(slot, run=make_run([("red_fox", 4)])), show(slot, checked=[kill_id("red_fox")])):
            t = tile(b.reserves, "red_fox")
            self.assertEqual((t.done, t.bright), (True, True))

    def test_unlocked_reserves_first_then_by_name(self):
        slot = make_slot(["australia", "hirschfelden", "layton_lake_district"])
        b = show(slot, [reserve_item(DATA, "layton_lake_district"), HIRSCH],
                 run=make_run([("red_fox", 4), ("roe_deer", 4), ("roe_deer", 2)]))
        self.assertEqual([(s.title, s.bright) for s in b.reserves],
                         [("Hirschfelden Hunting Reserve", True), ("Layton Lake District", True),
                          ("Emerald Coast Australia", False)])
        self.assertEqual(b.reserves[0].note, "Unlocked · 2 / 9 animals done")
        self.assertTrue(b.reserves[2].note.startswith("Locked · "), b.reserves[2].note)
        self.assertEqual(b.reserves[0].pic, ("reserves", "hirschfelden"))

    def test_animals_by_name(self):
        names = [t.name for t in show(make_slot()).reserves[0].tiles]
        self.assertEqual(names, sorted(names))

    def test_old_seed_uses_towers_and_received_reserves(self):
        slot = make_slot(["hirschfelden", "australia", "nz"])
        del slot["reserves"]
        tower = next(k for k, t in DATA.towers.items() if t.reserve == "australia")
        slot["location_ids"].append(LOC_IDS[tower_location(DATA, tower)])
        self.assertEqual([s.title for s in show(slot, [HIRSCH]).reserves],
                         ["Hirschfelden Hunting Reserve", "Emerald Coast Australia"])

    def test_old_haggis_check_is_not_shown(self):
        slot = make_slot(["scotland"])
        slot["location_ids"].append(kill_id("wild_haggis"))
        self.assertNotIn("Wild Haggis", [t.name for s in show(slot).reserves for t in s.tiles])


class TestHint(unittest.TestCase):
    """What the server is asked for a tile. Nothing for what the player already has."""

    def test_animals_have_no_hint(self):  # an animal is never received
        self.assertEqual({t.hint for s in show(make_slot()).reserves for t in s.tiles}, {""})

    def test_reserve_asks_where_it_is(self):
        self.assertEqual({s.title: s.hint for s in show(make_slot(), [HIRSCH]).reserves},
                         {"Hirschfelden Hunting Reserve": "", "Emerald Coast Australia": f"!hint {AUSTRALIA}"})

    def test_equipment_asks_for_the_item_of_this_seed(self):
        b = show(make_slot(items=SEPARATE), [name(OTHER_GUN)])
        self.assertEqual([tile(b.equipment, k).hint for k in (GUN, AMMO, SCOPE, OTHER_GUN)],
                         [*(f"!hint {name(k)}" for k in (GUN, AMMO, SCOPE)), ""])
        b = show(make_slot(items=BUNDLES), BUNDLES[1:])
        self.assertEqual([tile(b.equipment, k).hint for k in (GUN, OTHER_GUN)], [f"!hint {BUNDLES[0]}", ""])


class TestEquipment(unittest.TestCase):
    def test_gun_marks(self):
        slot = make_slot(items=BUNDLES)
        got, hunted = BUNDLES[:1], make_run(weapon_kills=[GUN])
        for names, run, checked, want in (
                ([], None, [], (False, False, [False, False])),
                (got, None, [], (True, False, [True, False])),
                (got, hunted, [], (True, True, [True, True])),
                (got, None, [gun_id(GUN)], (True, True, [True, True])),
                ([], None, [gun_id(GUN)], (False, False, [False, True]))):  # released by the room, gun never came
            t = tile(show(slot, names, checked, run).equipment, GUN)
            self.assertEqual((t.bright, t.done, [m.on for m in t.marks]), want)
            self.assertEqual([m.text for m in t.marks], ["Obtained", "Hunted"])
        b = show(slot, got, run=hunted)
        self.assertEqual((b.equipment[0].title, b.equipment[0].note),
                         ("Guns", "1 / 2 obtained, 1 / 2 hunted with"))

    def test_hunted_mark_without_weapon_checks(self):
        slot = make_slot(items=BUNDLES, weapon_checks=False)
        t = tile(show(slot, BUNDLES, run=make_run(weapon_kills=[GUN])).equipment, GUN)
        self.assertEqual(t.marks[1], Mark("Hunted", True))

    def test_bundled_seed_has_no_ammo(self):
        b = show(make_slot(items=[*BUNDLES, name(SCOPE)]), BUNDLES)
        self.assertEqual([s.title for s in b.equipment], ["Guns", "Scopes"])
        self.assertFalse([m for t in b.equipment[0].tiles for m in t.marks if m.text.startswith("Compatible")])

    def test_separate_seed_has_ammo_last(self):
        b = show(make_slot(items=SEPARATE), [name(AMMO)])
        self.assertEqual([(s.title, s.note) for s in b.equipment],
                         [("Guns", "0 / 2 obtained, 0 / 2 hunted with"), ("Scopes", "0 / 1 obtained"),
                          ("Ammo", "1 / 2 obtained")])
        self.assertEqual(tile(b.equipment, AMMO),
                         Tile(("ammo", AMMO), name(AMMO), True, True, (Mark("Obtained", True),)))
        self.assertEqual(tile(b.equipment, OTHER_AMMO).bright, False)

    def test_compatible_ammo(self):
        slot = make_slot(items=SEPARATE)
        self.assertNotIn(AMMO, ammo_for(DATA, OTHER_GUN))
        b = show(slot, [name(GUN), name(OTHER_GUN), name(AMMO)])
        self.assertEqual(tile(b.equipment, GUN).marks[2], Mark("Compatible ammo: yes", True))
        self.assertEqual(tile(b.equipment, OTHER_GUN).marks[2], Mark("Compatible ammo: no", False, warn=True))
        self.assertEqual(tile(show(slot).equipment, GUN).marks[2], Mark("Compatible ammo: no", False, warn=False))

    def test_start_kit_counts_as_part_of_the_run(self):
        slot = make_slot(items=[BUNDLES[1]], kit=[HIRSCH, BUNDLES[0], name(SCOPE)])
        slot["item_hash"] = {BUNDLES[1]: [1]}
        b = show(slot, [HIRSCH, BUNDLES[0], name(SCOPE)])
        self.assertTrue(tile(b.equipment, GUN).bright and tile(b.equipment, SCOPE).done)
        self.assertEqual(len(b.equipment[0].tiles), 2)

    def test_items_by_name(self):
        slot = make_slot(items=[w.name for w in DATA.weapons.values()])
        names = [t.name for t in show(slot).equipment[0].tiles]
        self.assertEqual((len(names), names), (len(DATA.weapons), sorted(names)))

    def test_tent_and_cash_are_not_equipment(self):
        self.assertEqual(show(make_slot(items=["Tent", "Cash"]), ["Tent", "Cash"]).equipment, ())


class TestGoal(unittest.TestCase):
    def test_goal_text(self):
        kills = make_run([("red_fox", 0), ("red_fox", 1), ("roe_deer", 3)])
        for goal, amount, text, part in (("unique_species", 20, "2 / 20 species", 0.1),
                                         ("gold_trophies", 10, "2 / 10 gold trophies", 0.2),
                                         ("diamond_trophies", 5, "1 / 5 diamonds", 0.2),
                                         ("unique_species", 1, "2 / 1 species", 1.0)):
            b = show(make_slot(goal=goal, goal_amount=amount), run=kills)
            self.assertEqual((b.goal, b.goal_part), (text, part))

    def test_no_run_state(self):
        b = build(make_slot(), [HIRSCH], set(), None)  # the run's state file is damaged
        self.assertEqual((b.goal, b.reserves[0].bright), ("0 / 20 species", True))


class TestRows(unittest.TestCase):
    def setUp(self):
        self.tiles = tuple(Tile(("species", str(i)), str(i), i < 3, i < 3) for i in range(7))
        self.section = Section("Animals", "", self.tiles)

    def kinds(self, *args):
        return [(r.kind, len(r.tiles)) for r in rows((self.section,), *args)]

    def test_rows_wrap_and_filter(self):
        self.assertEqual(self.kinds("All", 3), [("title", 0), ("tiles", 3), ("tiles", 3), ("tiles", 1)])
        self.assertEqual(self.kinds("Done", 3), [("title", 0), ("tiles", 3)])
        self.assertEqual(self.kinds("Missing", 3), [("title", 0), ("tiles", 3), ("tiles", 1)])
        self.assertEqual(self.kinds("All", 0), [("title", 0)] + [("tiles", 1)] * 7)
        self.assertEqual([t for r in rows((self.section,), "All", 3) for t in r.tiles], list(self.tiles))

    def test_nothing_to_show_and_bands(self):
        band = Section("Reserve", "", self.tiles[:3], ("reserves", "x"))
        got = rows((band, self.section), "Missing", 9)
        self.assertEqual([r.kind for r in got], ["band", "empty", "title", "tiles"])
        self.assertEqual((got[0].section, got[2].section), (band, self.section))


def make_ctx(names=(HIRSCH,), online=True, seed="s1"):
    return SimpleNamespace(server=SimpleNamespace(socket=SimpleNamespace(open=online, closed=not online)),
                           slot=1 if online else None, server_seed_name=seed if online else None,
                           items_received=[NetworkItem(IDS[n], -2, 1, 0) for n in names] if online else [],
                           checked_locations=set(), slot_data=make_slot(), run=make_run())


NOT_YET = (None, "Connect to a room to see your run.")


class TestFeed(unittest.TestCase):
    def setUp(self):
        self.feed = Feed()

    def test_never_connected(self):
        self.assertEqual(self.feed.poll(make_ctx(online=False)), NOT_YET)

    def test_online(self):
        b, message = self.feed.poll(make_ctx())
        self.assertIsInstance(b, Board)
        self.assertEqual((message, b.reserves[0].bright), ("", True))

    def test_offline_keeps_the_last_board(self):
        b, _ = self.feed.poll(make_ctx())
        self.assertEqual(self.feed.poll(make_ctx(online=False)),
                         (b, "Not connected. Showing the last known state."))

    def test_items_not_here_yet(self):
        self.assertEqual(self.feed.poll(make_ctx(names=())), NOT_YET)
        b, _ = self.feed.poll(make_ctx())
        self.assertEqual(self.feed.poll(make_ctx(names=())), (b, ""))

    def test_another_seed_starts_fresh(self):
        self.feed.poll(make_ctx())
        self.assertEqual(self.feed.poll(make_ctx(names=(), seed="s2")), NOT_YET)

    def test_error_is_logged_once_and_keeps_the_board(self):
        b, _ = self.feed.poll(make_ctx())
        with mock.patch.object(board, "build", side_effect=ValueError("x")), self.assertLogs("Client", "ERROR") as logs:
            self.assertIs(self.feed.poll(make_ctx())[0], b)
            self.assertIs(self.feed.poll(make_ctx())[0], b)
        self.assertEqual(len(logs.records), 1)
