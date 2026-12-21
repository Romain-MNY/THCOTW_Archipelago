import os
from dataclasses import dataclass

from typing import Dict

from Options import Choice, DefaultOnToggle, OptionError, OptionSet, PerGameCommonOptions, Range, Toggle, Visibility

from .data.dlc import PACK_IDS, RESERVE_GUNS, RESERVE_IDS, WEAPON_PACKS, _hit
from .data.gamedata import load_gamedata

_DATA = load_gamedata()


def _family(pats):
    """Short display names for the items a pack's patterns match (skins folded together)."""
    out = []
    for p in pats:
        if p.startswith("~"):
            out.append(p[1:].title() + " ammo")
            continue
        names = sorted(e.name for t in (_DATA.weapons, _DATA.scopes) for e in t.values() if _hit(e.name.lower(), [p]))
        if len(names) == 1:
            out.append(names[0])
        elif names:
            pre = os.path.commonprefix(names)
            if not all(n == pre or n[len(pre):].startswith(" ") for n in names):
                pre = pre.rsplit(" ", 1)[0] if " " in pre else ""
            out.append(pre.strip() or ", ".join(sorted({n.rsplit(" ", 1)[0] for n in names})))
    return ", ".join(out)


def _reserve_doc():
    lines = ["Reserves in your seed: only these are played. Pick at least one; DLC reserves only if you own them.",
             "A DLC reserve also brings the gun it comes with. List the numbers, for example: [1, 2, 14]"]
    for n, key in RESERVE_IDS.items():
        gun = _family(RESERVE_GUNS.get(key, []))
        lines.append(f"  {n}: {_DATA.reserves[key].name}" + (f" (gun: {gun})" if gun else ""))
    return "\n".join(lines)


def _pack_doc():
    lines = ["Weapon and equipment packs you own. Guns, scopes and ammo from packs you do not list",
             "are never given to you. Base game guns are always in. List the numbers, for example: [12, 15]"]
    for n, pack in PACK_IDS.items():
        lines.append(f"  {n}: {pack} ({_family(WEAPON_PACKS[pack])})")
    return "\n".join(lines)


class _NumberedSet(OptionSet):
    """A list of DLC by number. Names still work: older YAMLs and the options web page use them."""
    ids: Dict[int, str] = {}

    def __init__(self, value, random_str=None):
        super().__init__([self.ids.get(int(v), str(v)) if str(v).strip().isdigit() else v for v in value], random_str)

    def verify_keys(self) -> None:
        bad = sorted(str(v) for v in self.value if v not in self._valid_keys)
        if bad:
            raise OptionError(f"Unknown {self.display_name}: {', '.join(bad)}. Use these numbers:\n" +
                              "\n".join(f"  {n}: {name}" for n, name in self.ids.items()))


class Goal(Choice):
    """What wins the game.
    unique_species: a clean kill on this many different species.
    gold_trophies / diamond_trophies: this many clean kills at gold-or-better / diamond."""
    display_name = "Goal"
    option_unique_species = 0
    option_gold_trophies = 1
    option_diamond_trophies = 2
    default = 0


class GoalAmount(Range):
    """How many for the goal. Lowered automatically to what your selected reserves can reach:
    set it very high (up to 10000) for every species of your selected reserves."""
    display_name = "Goal Amount"
    range_start = 1
    range_end = 10000
    default = 15


class BundleAmmo(DefaultOnToggle):
    """One item gives a gun together with all its ammo. Off: guns and ammo are separate items, so you can
    get a gun you cannot fire yet."""
    display_name = "Bundle Ammo With Weapon"


class SelectedReserve(_NumberedSet):
    display_name = "Selected Reserves"
    ids = {n: _DATA.reserves[key].name for n, key in RESERVE_IDS.items()}
    valid_keys = sorted(ids.values())
    default = frozenset({1, 2})  # the base game

    def verify_keys(self) -> None:
        super().verify_keys()
        if not self.value:
            raise OptionError("selected_reserve is empty: list at least one reserve.")


SelectedReserve.__doc__ = _reserve_doc()


class OldOwnedDlc(OptionSet):
    """Replaced by selected_reserve (new numbers, base reserves included). Kept only to stop old YAMLs."""
    display_name = "Owned DLC Reserves (old)"
    visibility = Visibility.none

    def verify_keys(self) -> None:
        if self.value:
            raise OptionError("owned_dlc was replaced by selected_reserve, with new numbers that include the base "
                              "reserves. Move your list to selected_reserve (see the default YAML) and empty owned_dlc.")


class OldOwnedWeaponPacks(OptionSet):
    """Renamed to own_dlc (same numbers). Kept only to stop old YAMLs."""
    display_name = "Owned Weapon Packs (old)"
    visibility = Visibility.none

    def verify_keys(self) -> None:
        if self.value:
            raise OptionError("owned_weapon_packs was renamed to own_dlc (same numbers; the tent is now "
                              "start_with_tent). Move your list to own_dlc and empty owned_weapon_packs.")


class OwnDlc(_NumberedSet):
    display_name = "Own DLC"
    valid_keys = list(WEAPON_PACKS)
    ids = PACK_IDS


OwnDlc.__doc__ = _pack_doc()


class StartWithTent(Toggle):
    """Start with a tent in your backpack, so you can fast travel to a spot of your choice.
    true means you own the Tents & Ground Blinds DLC."""
    display_name = "Start With Tent"


_attrs = {"__module__": __name__, "__doc__": "Reserve you start with. random_owned picks one from selected_reserve.",
          "display_name": "Starting Reserve", "option_random_owned": 0, "default": 0}
for _i, _k in enumerate(sorted(_DATA.reserves)):
    _attrs[f"option_{_k}"] = _i + 1
StartingReserve = type("StartingReserve", (Choice,), _attrs)


class MedalMilestones(DefaultOnToggle):
    """Checks for 1/5/10/20 bronze, silver and gold trophies and 1/2/5 diamonds (clean kills, all species)."""
    display_name = "Medal Milestones"


class LookoutTowers(DefaultOnToggle):
    """A check for each lookout tower claimed."""
    display_name = "Lookout Towers"


class WeaponKills(DefaultOnToggle):
    """A check for the first clean kill with each gun in your seed. A kill that used two guns counts for neither."""
    display_name = "Weapon Kills"


class HarvestCheck(DefaultOnToggle):
    """true: a kill counts only if the harvest check is all green (a clean kill).
    false: any harvested kill counts for species, trophies, guns and the goal. Way easier when set to false.
    Either way, harvest the animal: the game only records the gun and trophy when you do."""
    display_name = "Harvest Check"


class CashFiller(Range):
    """Cash given by one Cash filler item."""
    display_name = "Cash Filler Amount"
    range_start = 1000
    range_end = 20000
    default = 5000


@dataclass
class COTWOptions(PerGameCommonOptions):
    goal: Goal
    goal_amount: GoalAmount
    bundle_ammo_with_weapon: BundleAmmo
    selected_reserve: SelectedReserve
    own_dlc: OwnDlc
    starting_reserve: StartingReserve
    start_with_tent: StartWithTent
    medal_milestones: MedalMilestones
    lookout_towers: LookoutTowers
    weapon_kills: WeaponKills
    harvest_check: HarvestCheck
    cash_filler_amount: CashFiller
    owned_dlc: OldOwnedDlc
    owned_weapon_packs: OldOwnedWeaponPacks
