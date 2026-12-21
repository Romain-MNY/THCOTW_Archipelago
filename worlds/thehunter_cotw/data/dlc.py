"""Which DLC each gun, scope and ammo comes from.

Hand-kept from the wiki (thehuntercotw.fandom.com: "DLC (List)" and "DLC-weapon chart"),
because the game files carry no DLC tag we can read. Match is on the lower-case
item name: a plain pattern is a prefix, a pattern starting with "~" is a substring.
"""
from typing import Dict, List

# Weapon/equipment packs, in release order. Keys are the names players put in their YAML.
WEAPON_PACKS: Dict[str, List[str]] = {
    "Bearclaw Lite Compound Bow": ["bearclaw lite"],  # free
    "Weapon Pack 1": ["virant", "crosspoint", "houyi", "hawken 1-5x30"],
    "Wild Goose Chase Gear": ["strecker", "marksman exakt"],
    "Duck and Cover Pack": ["nordin"],
    "Weapon Pack 2": ["grelck", "solokhin", "mangiafico", "falcon 3-9x44"],
    "Weapon Pack 3": ["eckers", "vasquez", "andersson", "~(model ar45)", "~(model h22)", "~(model r3006)",
                      "marksman exakt"],
    "High-Tech Hunting Pack": ["koter", "genzero 1-4x20", "brightsight", "~tracer"],
    "Smoking Barrels": ["hudzik", "m1 iwaniec", "miller model 1891", "galileo 4-8x32"],
    "Modern Rifle Pack": ["zarza"],
    "Assorted Sidearms Pack": [".243 r.cuomo", ".45 rolleston", "10mm davani", "marksman davani"],
    "Multi-Class Weapon Pack": ["richardsson", "alis precision", "joneros", "cassidy"],
    "Hunter Power Pack": ["tsurugi", "malmer", "olsson", "~(model lrr338)", "~(model 7mm)", "~(model r308)"],
    "Ambusher Pack": ["moradi", "stenberg", "marksman exakt"],
    "High Caliber Weapon Pack": ["arzyna", ".45-70 jernberg", "strandberg"],
    "Scopes & Crosshairs Pack": ["angler 4-8x100", "odin 4-12x33", "hermes 3-7x33"],
    "Hunters' Choice: Bolt-Action Rifle Pack": ["vallgarda", "johansson", "fors elite"],
    "Rapid Hunt Rifle Pack": ["perry", "hansson", "quist reaper"],
    "Pump, Flip and Fire Pack": ["anantha", "frost .257", "giddings"],
    "Old West Weapon Pack": ["hween", "humphrey", "maijo"],  # maijo: unconfirmed on the wiki
}

TENT_PACK = "Tents & Ground Blinds"  # no guns or scopes; only used by start_with_tent

# YAML numbers. Fixed for good: a new DLC gets the next free number, never an old one.
RESERVE_IDS: Dict[int, str] = {  # reserve keys from reserves.json, in release order
    1: "siberia", 2: "africa", 3: "patagonia", 4: "yukon", 5: "iberia", 6: "rockies", 7: "nz", 8: "mexico",
    9: "delta", 10: "finland", 11: "nh", 12: "australia", 13: "nepal", 14: "sh", 15: "alberta", 16: "scotland",
    17: "peru", 18: "texas",
}
PACK_IDS: Dict[int, str] = {i: name for i, name in enumerate([*WEAPON_PACKS, TENT_PACK], 1)}  # pinned by a test

# The gun each reserve DLC comes with (reserve keys from reserves.json).
RESERVE_GUNS: Dict[str, List[str]] = {
    "africa": ["king 470db", "marksman exakt"],
    "yukon": [".300 canning"],
    "iberia": ["mårtensson", "~(model r65)"],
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

# Gear we cannot give: test items, and guns the game keeps hidden until their mission or
# challenge is done (equipment.json "hidden"). Model r250: no known gun uses it.
UNAVAILABLE: List[str] = ["placeholder", ".44 gaucho", "grankin's", "rangemaster 338 championship",
                          "~(model r250)"]


def _hit(name: str, pats: List[str]) -> bool:
    return any(p[1:] in name if p.startswith("~") else name.startswith(p) for p in pats)


def dlc_of(name: str) -> str:
    """'base', 'unavailable', or the DLCs that unlock it, joined with '|': WEAPON_PACKS keys
    and 'reserve:<key>'. Owning any one of them is enough."""
    n = name.lower()
    if _hit(n, UNAVAILABLE):
        return "unavailable"
    tags = [pack for pack, pats in WEAPON_PACKS.items() if _hit(n, pats)]
    tags += [f"reserve:{res}" for res, pats in RESERVE_GUNS.items() if _hit(n, pats)]
    return "|".join(tags) or "base"
