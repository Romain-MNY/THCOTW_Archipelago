"""theHunter: Call of the Wild for Archipelago."""
import logging
from typing import Any, Dict, List, Set

from BaseClasses import Region, Tutorial
from worlds.AutoWorld import WebWorld, World
from worlds.LauncherComponents import Component, Type, components, launch as launch_component

from .data.dlc import TENT_PACK
from .data.gamedata import load_gamedata
from .items import (FILLER, FILLER_WEIGHTS, GAME, TENT, COTWItem, ammo_for, bundle_item, classification,
                    item_hashes, item_table, reserve_item)
from .locations import (MEDALS, SPECIES_PER_TROPHY, COTWLocation, kill_location, location_table,
                        medal_location, tower_location, weapon_location)
from .options import COTWOptions
from .rules import any_kill_rule, count_rule, kill_requirements, species_rule, weapon_requirements

DATA = load_gamedata()
log = logging.getLogger(__name__)


def launch_client(*args: str) -> None:
    from .client.client import launch
    launch_component(launch, name="COTWClient", args=args)


components.append(Component("theHunter COTW Client", func=launch_client, component_type=Type.CLIENT,
                            game_name=GAME, supports_uri=True))


class COTWWeb(WebWorld):
    theme = "grass"
    tutorials = [Tutorial("Multiworld Setup Guide", "How to set up theHunter: Call of the Wild for Archipelago.",
                          "English", "setup_en.md", "setup/en", ["COTW AP"])]


class COTWWorld(World):
    """theHunter: Call of the Wild. Clean kills, lookout towers and trophies are checks;
    guns, ammo, scopes and reserves are items, put straight into your storage."""
    game = GAME
    web = COTWWeb()
    options_dataclass = COTWOptions
    options: COTWOptions
    topology_present = False
    item_name_to_id = item_table(DATA)
    location_name_to_id = location_table(DATA)

    # ---- generation plan ---------------------------------------------------
    def _ok(self, e) -> bool:
        """Can this player own this gun/scope/ammo? (base, an owned pack, or an owned reserve's gun)"""
        return any(d == "base" or d in self.packs or (d.startswith("reserve:") and d[8:] in self.reserves)
                   for d in e.dlc.split("|"))

    def _fits(self, weapon: str, species_keys) -> bool:
        return any(weapon in a.weapons and a.class_min <= DATA.species[s].animal_class <= a.class_max
                   for k, a in DATA.ammo.items() if k in self.ammo_ok for s in species_keys)

    def generate_early(self) -> None:
        o = self.options
        owned_dlc = set(o.owned_dlc.value)
        self.reserves: Set[str] = {k for k, r in DATA.reserves.items() if r.dlc == "base" or r.name in owned_dlc}
        start = o.starting_reserve.current_key
        if start == "random_owned" or start not in self.reserves:
            if start != "random_owned":
                log.warning(f"{self.player_name}: starting reserve {start} not owned; picking one at random.")
            start = self.random.choice(sorted(self.reserves))
        self.packs: Set[str] = set(o.owned_weapon_packs.value)
        self.ammo_ok: Set[str] = {k for k, a in DATA.ammo.items() if self._ok(a)}
        species = {k for k, s in DATA.species.items() if s.reserves & self.reserves}
        start_species = {k for k in species if start in DATA.species[k].reserves}

        # start kit: a gun + ammo that can kill something in the start reserve
        all_w = sorted(w for w, e in DATA.weapons.items() if self._ok(e) and self._fits(w, species))
        start_w = self.random.choice([w for w in all_w if self._fits(w, start_species)])
        start_a = self.random.choice([a for a in ammo_for(DATA, start_w, self.ammo_ok) if any(
            DATA.ammo[a].class_min <= DATA.species[s].animal_class <= DATA.ammo[a].class_max for s in start_species)])

        # locations
        reqs_all = kill_requirements(DATA, self.reserves, set(all_w), True, self.ammo_ok)
        n_species = len(reqs_all)
        self.medals = [(m, n) for m, _, ns in MEDALS for n in ns
                       if o.medal_milestones and n * SPECIES_PER_TROPHY[m] <= n_species]
        self.towers = sorted(t for t, v in DATA.towers.items() if o.lookout_towers and v.reserve in self.reserves)
        base_locations = len(reqs_all) + len(self.medals) + len(self.towers)

        def n_locations_with(guns: int) -> int:  # with weapon_kills, every gun (and the start gun) is a check too
            return base_locations + (guns + 1 if o.weapon_kills else 0)

        # goal clamp
        per = 2 if o.goal.current_key == "diamond_trophies" else 1
        if o.goal_amount.value * per > n_species:
            new = max(1, n_species // per)
            log.warning(f"{self.player_name}: goal_amount {o.goal_amount.value} unreachable; lowered to {new}.")
            o.goal_amount.value = new

        # item pool, shrinking per spec §5.8 until it fits
        res_items = [reserve_item(DATA, r) for r in sorted(self.reserves - {start})]
        weapons = [w for w in all_w if w != start_w]
        n_locations = n_locations_with(len(weapons))
        scopes = sorted(s.name for s in DATA.scopes.values() if self._ok(s))
        self.bundle = bool(o.bundle_ammo_with_weapon)
        if not self.bundle:
            ammo = sorted({DATA.ammo[a].name for w in weapons for a in ammo_for(DATA, w, self.ammo_ok)}
                          - {DATA.ammo[start_a].name})
            if len(res_items) + len(weapons) + len(ammo) + len(scopes) > n_locations:
                log.warning(f"{self.player_name}: too many items for locations; bundling ammo with weapons.")
                self.bundle = True
        self.precollect: List[str] = [reserve_item(DATA, start)]
        if self.bundle:
            self.precollect.append(bundle_item(DATA, start_w))
            room = n_locations - len(res_items)
            if len(weapons) > room:  # only without weapon_kills: with it every gun brings its own check
                weapons = self._trim(weapons, room, start_w, species)
            keep_scopes = max(0, room - len(weapons))
            self.random.shuffle(scopes)
            self.precollect += scopes[keep_scopes:]
            scopes = scopes[:keep_scopes]
            self.pool = res_items + [bundle_item(DATA, w) for w in weapons] + scopes
        else:
            self.precollect += [DATA.weapons[start_w].name, DATA.ammo[start_a].name]
            self.pool = res_items + [DATA.weapons[w].name for w in weapons] + ammo + scopes
        if o.start_with_tent:
            if TENT_PACK in self.packs:
                self.precollect.append(TENT)
            else:
                log.warning(f"{self.player_name}: start_with_tent needs \"{TENT_PACK}\" in owned_weapon_packs; no tent.")
        self.weapons = set(weapons) | {start_w}
        self.reqs = kill_requirements(DATA, self.reserves, self.weapons, self.bundle, self.ammo_ok)
        self.weapon_reqs = weapon_requirements(DATA, self.reserves, self.weapons, self.bundle, self.ammo_ok) \
            if o.weapon_kills else {}
        self.n_locations = n_locations

    def _trim(self, weapons: List[str], room: int, start_w: str, species: Set[str]) -> List[str]:
        """Keep at most `room` guns: first one per uncovered animal class, then random extras."""
        order = weapons[:]
        self.random.shuffle(order)
        classes = sorted({DATA.species[s].animal_class for s in species})

        def covers(w, c):
            return any(w in a.weapons and a.class_min <= c <= a.class_max
                       for k, a in DATA.ammo.items() if k in self.ammo_ok)
        kept: List[str] = []
        for c in classes:
            if not any(covers(w, c) for w in kept + [start_w]):
                w = next((w for w in order if covers(w, c) and w not in kept), None)
                if w:
                    kept.append(w)
        kept += [w for w in order if w not in kept][:max(0, room - len(kept))]
        log.info(f"{self.player_name}: {len(weapons) - len(kept)} guns left out of the pool to fit locations.")
        return sorted(kept[:room])

    # ---- AP hooks ------------------------------------------------------------
    def create_item(self, name: str) -> COTWItem:
        return COTWItem(name, classification(name, DATA), self.item_name_to_id[name], self.player)

    def get_filler_item_name(self) -> str:
        return self.random.choices(FILLER, FILLER_WEIGHTS)[0]

    def create_regions(self) -> None:
        menu = Region("Menu", self.player, self.multiworld)
        self.multiworld.regions.append(menu)
        p = self.player
        for sk, req in self.reqs.items():
            name = kill_location(DATA, sk)
            loc = COTWLocation(p, name, self.location_name_to_id[name], menu)
            loc.access_rule = species_rule(p, req)
            menu.locations.append(loc)
        for t in self.towers:
            name = tower_location(DATA, t)
            loc = COTWLocation(p, name, self.location_name_to_id[name], menu)
            item = reserve_item(DATA, DATA.towers[t].reserve)
            loc.access_rule = lambda state, item=item: state.has(item, p)
            menu.locations.append(loc)
        for w, reqs in self.weapon_reqs.items():
            name = weapon_location(DATA, w)
            loc = COTWLocation(p, name, self.location_name_to_id[name], menu)
            loc.access_rule = any_kill_rule(p, reqs)
            menu.locations.append(loc)
        for m, n in self.medals:
            name = medal_location(m, n)
            loc = COTWLocation(p, name, self.location_name_to_id[name], menu)
            loc.access_rule = count_rule(p, self.reqs, n * SPECIES_PER_TROPHY[m])
            menu.locations.append(loc)

    def create_items(self) -> None:
        for name in self.precollect:
            self.multiworld.push_precollected(self.create_item(name))
        items = [self.create_item(n) for n in self.pool]
        items += [self.create_filler() for _ in range(self.n_locations - len(items))]
        self.multiworld.itempool += items

    def set_rules(self) -> None:
        per = 2 if self.options.goal.current_key == "diamond_trophies" else 1
        need = self.options.goal_amount.value * per
        self.multiworld.completion_condition[self.player] = count_rule(self.player, self.reqs, need)

    def fill_slot_data(self) -> Dict[str, Any]:
        hashes = item_hashes(DATA, self.ammo_ok)
        return {
            "goal": self.options.goal.current_key,
            "goal_amount": self.options.goal_amount.value,
            "cash_filler_amount": self.options.cash_filler_amount.value,
            "start_kit": self.precollect,
            "item_hash": {n: hashes[n] for n in set(self.pool) | set(self.precollect) if n in hashes},
            "location_ids": sorted(self.location_name_to_id[loc.name]
                                   for loc in self.multiworld.get_locations(self.player)),
        }
