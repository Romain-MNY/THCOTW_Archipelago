"""Which DLC each gun, scope and ammo comes from.

Hand-kept from the wiki (thehuntercotw.fandom.com: "DLC (List)" and "DLC-weapon chart"),
because the game files carry no DLC tag we can read. Match is on the lower-case
item name: a plain pattern is a prefix, a pattern starting with "~" is a substring.
"""
from typing import Dict, List

# Weapon/equipment packs, in release order. Keys are the names players put in their YAML.
WEAPON_PACKS: Dict[str, List[str]] = {
    "Bearclaw Lite Compound Bow": ["bearclaw lite"],  # free
    "Weapon Pack 1": ["virant", "crosspoint", "houyi"],
    "Wild Goose Chase Gear": ["strecker"],
    "Duck and Cover Pack": ["nordin"],
    "Weapon Pack 2": ["grelck", "solokhin", "mangiafico"],
    "Weapon Pack 3": ["eckers", "vasquez", "andersson"],
    "High-Tech Hunting Pack": ["koter", "genzero 1-4x20", "brightsight", "~tracer"],
    "Smoking Barrels": ["hudzik", "m1 iwaniec", "miller model 1891"],
    "Modern Rifle Pack": ["zarza"],
    "Assorted Sidearms Pack": [".243 r.cuomo", ".45 rolleston", "10mm davani"],
    "Multi-Class Weapon Pack": ["richardsson", "alis precision", "joneros", "cassidy"],
    "Hunter Power Pack": ["tsurugi", "malmer", "olsson"],
    "Ambusher Pack": ["moradi", "stenberg"],
    "High Caliber Weapon Pack": ["arzyna", ".45-70 jernberg", "strandberg"],
    "Scopes & Crosshairs Pack": ["angler 4-8x100", "odin 4-12x33", "hermes 3-7x33"],
    "Hunters' Choice: Bolt-Action Rifle Pack": ["vallgarda", "johansson", "fors elite"],
    "Rapid Hunt Rifle Pack": ["perry", "hansson", "quist reaper"],
    "Pump, Flip and Fire Pack": ["anantha", "frost .257", "giddings"],
    "Old West Weapon Pack": ["hween", "humphrey", "maijo"],  # maijo: unconfirmed on the wiki
}

# The gun each reserve DLC comes with (reserve keys from reserves.json).
RESERVE_GUNS: Dict[str, List[str]] = {
    "africa": ["king 470db"],
    "yukon": [".300 canning"],
    "iberia": ["mårtensson"],
    "rockies": ["alexander longbow"],
    "nz": ["f.l. sporter"],
    "mexico": ["couso"],
    "delta": ["kullman"],
    "nh": ["curman"],
    "australia": ["zagan"],
    "nepal": ["gandhare"],
    "sh": ["gopi"],
    "alberta": ["laperriere"],
    "scotland": ["benelhag"],
    "peru": ["dahler"],
}

# Event or test items nobody can own for real.
UNAVAILABLE: List[str] = ["placeholder"]


def _hit(name: str, pats: List[str]) -> bool:
    return any(p[1:] in name if p.startswith("~") else name.startswith(p) for p in pats)


def dlc_of(name: str) -> str:
    """'base', 'unavailable', a WEAPON_PACKS key, or 'reserve:<key>'."""
    n = name.lower()
    if _hit(n, UNAVAILABLE):
        return "unavailable"
    for pack, pats in WEAPON_PACKS.items():
        if _hit(n, pats):
            return pack
    for res, pats in RESERVE_GUNS.items():
        if _hit(n, pats):
            return f"reserve:{res}"
    return "base"
