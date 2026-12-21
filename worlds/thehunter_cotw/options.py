from dataclasses import dataclass

from Options import Choice, DefaultOnToggle, OptionSet, PerGameCommonOptions, Range, Toggle

from .data.gamedata import load_gamedata

_DATA = load_gamedata()
DLC_RESERVES = sorted(r.name for r in _DATA.reserves.values() if r.dlc != "base")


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


class BundleAmmo(Toggle):
    """One item gives a gun together with all its ammo, instead of separate gun and ammo items."""
    display_name = "Bundle Ammo With Weapon"


class OwnedDlc(OptionSet):
    """DLC reserves you own. The base reserves are always in."""
    display_name = "Owned DLC Reserves"
    valid_keys = DLC_RESERVES


_attrs = {"__module__": __name__, "__doc__": "Reserve you start with. random_owned picks one you own.",
          "display_name": "Starting Reserve", "option_random_owned": 0, "default": 0}
for _i, _k in enumerate(sorted(_DATA.reserves)):
    _attrs[f"option_{_k}"] = _i + 1
StartingReserve = type("StartingReserve", (Choice,), _attrs)


class MedalMilestones(DefaultOnToggle):
    """Checks for 1/5/10/20 bronze, silver and gold trophies and 1/2/5 diamonds (clean kills, all species)."""
    display_name = "Medal Milestones"


class LookoutTowers(DefaultOnToggle):
    """A check for each lookout tower claimed (only reserves whose tower count is known)."""
    display_name = "Lookout Towers"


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
    starting_reserve: StartingReserve
    medal_milestones: MedalMilestones
    lookout_towers: LookoutTowers
    cash_filler_amount: CashFiller
