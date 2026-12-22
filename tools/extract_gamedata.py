"""Dev-only: build the world's data JSON tables from the game archives.

Needs deca (kk49, GPL-3.0) on sys.path; deca is never shipped.
usage: COTW_SCRATCH=<dir with ammotunec.json> python tools/extract_gamedata.py <deca_python_dir>

Sources (see docs/findings.md):
  species classes   global/global_animal_types.bl (AAF > SARC > .blo RTPC), props name 0xD31AB684, class 0x27808D4A, id 0x19B8918C
  reserves          settings/hp_settings/reserve_<n>.bin (RTPC): name loc 0xbee1461f, dlc 0x10509d4e, species ids 0x19B8918C
  regions, towers   settings/hp_settings/codex_data.bin (XLSBook) sheet Regions; settings/lookout_linked_pois.linked_pois
  equipment         settings/hp_settings/equipment_data.bin (RTPC) groups ammo 0x1f3f2b00, weapons 0xc04b7961, scopes 0x71b61a34
  ammo classes      editor/entities/hp_weapons/ammunition/**/<key>.ammotunec (ADF, ammunition_class[].level), inside AAF bundles
Hashes: item hash = hash32(key); species harvest hash = hash32(species key);
log species hash = hash32(codex animal_name key); log region hash = hash32(codex region name key).
"""
import collections
import importlib
import io
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "worlds", "thehunter_cotw", "data")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "worlds"))

TROPHY_LODGES = {5, 7, 15}
EQUIP_GROUPS = {"ammo": 0x1F3F2B00, "weapons": 0xC04B7961, "scopes": 0x71B61A34}
P_HIDDEN = 0xCFF03E33  # nonzero: the game hides the item until a DLC or reward unlocks it
P_KEY, P_NAME, P_PRICE, P_BOX = 0xD31AB684, 0x2314C9EA, 0x33DF3B2F, 0xB19E6900
P_CLASS, P_SPECIES_ID = 0x27808D4A, 0x19B8918C
P_RES_LOC, P_RES_DLC = 0xBEE1461F, 0x10509D4E
AMMO_WEAPONS_NODE, AMMO_WEAPON_KEY = 0x77C2B3BA, 0x36642277
BASE_DLC = "1413277686"
STRING_TABLE = 0xB8D20A3C  # path unknown; found by content scan (docs/findings.md)
P_NAME_LOC = 0x94142E13
# Joke entries (the haggis is a plate of food): no reserve, so no check. Kept in the table: check ids go by position.
NOT_HUNTABLE = {"wild_haggis"}
# codex animal_name keys that do not follow animal_<key without underscores>_name
LOG_KEY_OVERRIDES = {
    "eu_bison": "animal_europeanbison_name", "eu_hare": "animal_europeanhare_name",
    "eu_rabbit": "animal_europeanrabbit_name", "eurasian_brown_bear": "animal_brownbear_name",
    "siberian_musk_deer": "animal_muskdeer_name", "wild_haggis": "animal_wild_haggis_name",
}


def dec(v):
    return v.decode("utf-8") if isinstance(v, (bytes, bytearray)) else v


def reserve_key(loc):
    k = loc[len("reserve_"):] if loc.startswith("reserve_") else loc
    for suffix in ("_name_uppercase", "_name"):
        if k.endswith(suffix):
            k = k[: -len(suffix)]
    return k


def walk(node, fn, depth=0):
    fn(node, depth)
    for c in node.child_table:
        walk(c, fn, depth + 1)


def adf_parser():
    """The world's ADF parser, without its package __init__ (that one needs Archipelago)."""
    pkg = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "worlds", "thehunter_cotw")
    for name, path in (("cotw", pkg), ("cotw.savegame", os.path.join(pkg, "savegame"))):
        mod = types.ModuleType(name)
        mod.__path__ = [path]
        sys.modules[name] = mod
    return importlib.import_module("cotw.savegame.adf").parse_adf


def main(deca_dir):
    sys.path.insert(0, deca_dir)
    from deca.ff_aaf import extract_aaf
    from deca.ff_rtpc import rtpc_from_binary
    from deca.ff_sarc import FileSarc
    from deca.file import ArchiveFile
    from deca.hashes import hash32_func as h
    import arc
    import xlsbook

    idx = arc.index()
    parse_adf = adf_parser()

    # English string table (ADF; Languages[].SortedPairs {Hash=hash32(key), TextOffset} into Text)
    import array
    st = parse_adf(arc.read(idx, STRING_TABLE)).root
    text = array.array("b", st["Text"]).tobytes()
    langs = [{p["Hash"]: p["TextOffset"] for p in L["SortedPairs"]} for L in st["Languages"]]

    def lookup(lang, key):
        o = lang.get(h(key))
        return None if o is None else text[o:text.index(b"\0", o)].decode("utf-8", "replace").strip()
    eng_lang = next(L for L in langs if (lookup(L, "reserve_australia_name_uppercase") or "").upper().startswith("EMERALD"))

    class _Names(dict):
        def get(self, key, default=None):
            v = lookup(eng_lang, key)
            if key.endswith("_uppercase"):
                v = lookup(eng_lang, key[: -len("_uppercase")]) or v
            if not v:
                return default
            return " ".join("-".join(x.capitalize() if x.isalpha() else x for x in w.split("-")) for w in v.split(" ")) if v.isupper() else v
    names = _Names()

    def rtpc(data):
        return rtpc_from_binary(io.BytesIO(data))

    def sarc_file(bundle_path, suffix):
        d = extract_aaf(ArchiveFile(io.BytesIO(arc.read(idx, h(bundle_path)))))
        d = d if isinstance(d, (bytes, bytearray)) else d.read()
        sa = FileSarc()
        sa.header_deserialize(ArchiveFile(io.BytesIO(d)))
        e = next(x for x in sa.entries if x.v_path and x.v_path.endswith(suffix.encode()))
        return d[e.offset:e.offset + e.length]

    # --- species classes -------------------------------------------------
    by_id = {}
    classes = {}

    def sp(node, _):
        pm = {p.name_hash: p.data for p in node.prop_table}
        if P_KEY in pm and P_CLASS in pm:
            key = dec(pm[P_KEY])
            classes[key] = pm[P_CLASS]
            if P_SPECIES_ID in pm:
                by_id[pm[P_SPECIES_ID]] = key
    walk(rtpc(sarc_file("global/global_animal_types.bl", "global_animal_types.blo")).root_node, sp)

    # --- codex: wildlife names, regions -----------------------------------
    book = xlsbook.sheets(arc.read(idx, h("settings/hp_settings/codex_data.bin")))
    codex_names = {r[1] for r in book["Wildlife"][1:] if isinstance(r[1], str)}
    region_rows = book["Regions"][1:]

    # --- lookout towers: map icon ids per reserve id ------------------------
    pois = parse_adf(arc.read(idx, h("settings/lookout_linked_pois.linked_pois"))).root
    lookouts = {t["Id"] for t in pois["List"]}
    tower_icons = collections.defaultdict(list)
    for p in pois["POIList"]:  # test towers are parked at the map edge
        if p["Id"] in lookouts and max(abs(p["Position"]["x"]), abs(p["Position"]["z"])) < 15900:
            tower_icons[p["ReserveId"]].append(p["Id"])

    # --- reserves ---------------------------------------------------------
    reserves, species_res = {}, collections.defaultdict(set)
    for n in range(64):
        p = f"settings/hp_settings/reserve_{n}.bin"
        if n in TROPHY_LODGES or h(p) not in idx:
            continue
        root = rtpc(arc.read(idx, h(p))).root_node
        rp = {q.name_hash: q.data for q in root.prop_table}
        loc = dec(rp[P_RES_LOC])
        key = reserve_key(loc)
        ids = set()
        walk(root, lambda nd, d: ids.update(q.data for q in nd.prop_table if q.name_hash == P_SPECIES_ID and d <= 2))
        rows = [r for r in region_rows if r[9] == loc]
        reserves[key] = {
            "name": names.get(loc, dec(rp[P_KEY]).title()),
            "reserve_id": n,
            "region_hashes": sorted(h(r[1]) for r in rows if isinstance(r[1], str)),
            "dlc": "base" if dec(rp[P_RES_DLC]) == BASE_DLC else key,
            "towers": len(tower_icons.get(n, ())),
        }
        for i in ids:
            if i in by_id:
                species_res[by_id[i]].add(key)

    # --- species ----------------------------------------------------------
    species = {}
    for key, res in sorted(species_res.items()):
        log_key = LOG_KEY_OVERRIDES.get(key, "animal_" + key.replace("_", "") + "_name")
        species[key] = {
            "name": names.get(log_key, key.replace("_", " ").title()),
            "harvest_hash": h(key),
            "log_hash": h(log_key) if log_key in codex_names else None,
            "class": classes[key],
            "reserves": [] if key in NOT_HUNTABLE else sorted(res),
        }

    # --- equipment --------------------------------------------------------
    eroot = rtpc(arc.read(idx, h("settings/hp_settings/equipment_data.bin"))).root_node
    equipment = {k: {} for k in EQUIP_GROUPS}
    ammotune = json.load(open(os.path.join(os.environ["COTW_SCRATCH"], "ammotunec.json"))) \
        if os.environ.get("COTW_SCRATCH") else {}

    def ammo_classes(key):
        raw = ammotune.get(key)
        if not raw:
            return None
        doc = parse_adf(bytes.fromhex(raw))
        lv = [c["level"] for c in doc.root.get("ammunition_class", [])]
        return (min(lv), max(lv)) if lv else None

    for group, gh in EQUIP_GROUPS.items():
        gnode = next(c for c in eroot.child_table if c.name_hash == gh)
        for item in gnode.child_table:
            pm = {p.name_hash: p.data for p in item.prop_table}
            if P_KEY not in pm:
                continue
            key = dec(pm[P_KEY])
            e = {"name": names.get(dec(pm.get(P_NAME_LOC, "")) or key, dec(pm.get(P_NAME, key))), "hash": h(key), "dlc": "base", "price": pm.get(P_PRICE, 0),
                 "hidden": bool(pm.get(P_HIDDEN, 0))}
            if group == "ammo":
                wl = next((c for c in item.child_table if c.name_hash == AMMO_WEAPONS_NODE), None)
                e["weapons"] = sorted(dec(p.data) for c in (wl.child_table if wl else [])
                                      for p in c.prop_table if p.name_hash == AMMO_WEAPON_KEY)
                cr = ammo_classes(key)
                if not cr or not e["weapons"]:
                    continue  # placeholder ammo: not in game
                e["class_min"], e["class_max"] = cr
                e["box_size"] = pm.get(P_BOX, 10)
            equipment[group][key] = e

    used = {w for a in equipment["ammo"].values() for w in a["weapons"]}
    equipment["weapons"] = {k: v for k, v in equipment["weapons"].items() if k in used}

    def dump(name, obj):
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=1, sort_keys=True)

    dump("species.json", {"species": species})
    dump("reserves.json", {"reserves": reserves})
    dump("equipment.json", equipment)
    dump("tower_icons.json", {"tower_icons": {rk: sorted(tower_icons[rv["reserve_id"]])
                                              for rk, rv in reserves.items()}})
    print(len(species), "species", len(reserves), "reserves",
          {k: len(v) for k, v in equipment.items()}, sum(rv["towers"] for rv in reserves.values()), "towers")


if __name__ == "__main__":
    main(sys.argv[1])
