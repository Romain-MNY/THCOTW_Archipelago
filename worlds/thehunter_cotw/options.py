import os
from dataclasses import dataclass

from typing import Dict

from Options import Choice, DefaultOnToggle, OptionError, OptionSet, PerGameCommonOptions, Range, Toggle

from .data.dlc import PACK_IDS, RESERVE_GUNS, RESERVE_IDS, TENT_PACK, WEAPON_PACKS, _hit
from .data.gamedata import load_gamedata

_DATA = load_gamedata()
DLC_RESERVES = sorted(r.name for r in _DATA.reserves.values() if r.dlc != "base")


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
    lines = ["DLC reserves you own. The two base reserves (Hirschfelden, Layton Lake) are always in.",
             "Owning a reserve also unlocks the gun it comes with. List the numbers, for example: [2, 12]"]
    for n, key in RESERVE_IDS.items():
        gun = _family(RESERVE_GUNS.get(key, []))
        lines.append(f"  {n}: {_DATA.reserves[key].name}" + (f" (gun: {gun})" if gun else ""))
    return "\n".join(lines)


def _pack_doc():
    lines = ["Weapon and equipment packs you own. Guns, scopes and ammo from packs you do not list",
             "are never given to you. Base game guns are always in. List the numbers, for example: [12, 20]"]
    for n, pack in PACK_IDS.items():
        lines.append(f"  {n}: {pack} ({_family(WEAPON_PACKS[pack]) if pack in WEAPON_PACKS else 'needed for start_with_tent'})")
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
    """How many for the goal. Lowered automatically if your reserves cannot reach it."""
    display_name = "Goal Amount"
    range_start = 1
    range_end = 60
    default = 15


class BundleAmmo(DefaultOnToggle):
    """One item gives a gun together with all its ammo. Off: guns and ammo are separate items, so you can
    get a gun you cannot fire yet."""
    display_name = "Bundle Ammo With Weapon"


class OwnedDlc(_NumberedSet):
    display_name = "Owned DLC Reserves"
    valid_keys = DLC_RESERVES
    ids = {n: _DATA.reserves[key].name for n, key in RESERVE_IDS.items()}


OwnedDlc.__doc__ = _reserve_doc()


class OwnedWeaponPacks(_NumberedSet):
    display_name = "Owned Weapon Packs"
    valid_keys = [*WEAPON_PACKS, TENT_PACK]
    ids = PACK_IDS


OwnedWeaponPacks.__doc__ = _pack_doc()


class StartWithTent(Toggle):
    """Start with a tent in your backpack, so you can fast travel to a spot of your choice.
    Only works if you own the DLC and add 20 (Tents & Ground Blinds) to owned_weapon_packs."""
    display_name = "Start With Tent"


_attrs = {"__module__": __name__, "__doc__": "Reserve you start with. random_owned picks one you own.",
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
    owned_dlc: OwnedDlc
    owned_weapon_packs: OwnedWeaponPacks
    starting_reserve: StartingReserve
    start_with_tent: StartWithTent
    medal_milestones: MedalMilestones
    lookout_towers: LookoutTowers
    weapon_kills: WeaponKills
    cash_filler_amount: CashFiller
