"""Dev-only: list where the game keeps the picture of each species, gun, scope and reserve.

Writes data/pictures.json: table -> game key -> hash of the picture's path in the game archives. No picture is copied.
usage: python tools/extract_pictures.py

Sources (see docs/findings.md):
  guns, scopes        settings/hp_settings/equipment_data.bin (RTPC): property 0x31E9A4E0 of the item's node
  species             settings/hp_settings/codex_data.bin: textures/ui/wildlife/codex_<name>.ddsc
  reserves            settings/hp_settings/reserve_<id>.bin: textures/ui/select_reserve_image/...
"""
import json
import os
import re
import struct

import arc

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "worlds", "thehunter_cotw", "data")
SETTINGS = "settings/hp_settings/"
P_ICON = 0x31E9A4E0
# picture names that are neither the species key nor its display name
SPECIES_PICTURES = {
    "blacktail_deer": "blacktail", "blue_wildebeest": "wildebeest", "cape_buffalo": "buffalo", "lesser_kudu": "kudu",
    "siberian_musk_deer": "muskdeer", "sidestriped_jackal": "jackal", "whitetail_deer": "whitetail",
}


def hash32(text: str) -> int:
    """Jenkins lookup3 (hashlittle), the game's hash for paths and keys."""
    k = text.encode()
    m = 0xFFFFFFFF
    a = b = c = (0xDEADBEEF + len(k)) & m

    def rot(x, n):
        return (x << n | x >> 32 - n) & m

    while len(k) > 12:
        x, y, z = struct.unpack_from("<3I", k)
        a, b, c = a + x & m, b + y & m, c + z & m
        a = (a - c & m) ^ rot(c, 4); c = c + b & m
        b = (b - a & m) ^ rot(a, 6); a = a + c & m
        c = (c - b & m) ^ rot(b, 8); b = b + a & m
        a = (a - c & m) ^ rot(c, 16); c = c + b & m
        b = (b - a & m) ^ rot(a, 19); a = a + c & m
        c = (c - b & m) ^ rot(b, 4); b = b + a & m
        k = k[12:]
    if not k:
        return c
    x, y, z = struct.unpack("<3I", k.ljust(12, b"\0"))
    a, b, c = a + x & m, b + y & m, c + z & m
    c = (c ^ b) - rot(b, 14) & m
    a = (a ^ c) - rot(c, 11) & m
    b = (b ^ a) - rot(a, 25) & m
    c = (c ^ b) - rot(b, 16) & m
    a = (a ^ c) - rot(c, 4) & m
    b = (b ^ a) - rot(a, 14) & m
    return (c ^ b) - rot(b, 24) & m


def nodes(d: bytes, off: int = 8):
    """Every node of an RTPC file, as {property hash: int or str} (other property types are left out)."""
    _, data, n_props, n_children = struct.unpack_from("<IIHH", d, off)
    props = {}
    for i in range(n_props):
        name, raw, kind = struct.unpack_from("<IIB", d, data + i * 9)
        if kind == 1:
            props[name] = raw
        elif kind == 3:
            props[name] = d[raw:d.index(b"\0", raw)].decode("latin1")
    yield props
    first = data + n_props * 9 + 3 & ~3
    for i in range(n_children):
        yield from nodes(d, first + i * 12)


def norm(path: str) -> str:
    return path.replace("\\", "/").lower()


def letters(text: str) -> str:
    return re.sub("[^a-z]", "", text.lower())


def main() -> None:
    idx = arc.index()

    def table(name):
        with open(os.path.join(DATA, name + ".json"), encoding="utf-8") as f:
            return json.load(f)

    def read(name):
        return arc.read(idx, hash32(SETTINGS + name))

    out = {}
    equipment, items = table("equipment"), list(nodes(read("equipment_data.bin")))
    del equipment["ammo"]  # comes with its gun: never shown
    for group, entries in equipment.items():
        keys = {**{k: k for k in entries}, **{hash32(k): k for k in entries}}
        out[group] = {keys[v]: norm(p[P_ICON]) for p in items if p.get(P_ICON) for v in p.values() if v in keys}

    codex = {letters(m[1].decode()): m[0].decode()
             for m in re.finditer(rb"textures/ui/wildlife/codex_([a-z_]+)\.ddsc", norm(read("codex_data.bin").decode("latin1"))
                                  .encode("latin1"))}
    species = table("species")["species"]
    out["species"] = {k: next((codex[n] for n in (SPECIES_PICTURES.get(k), letters(k), letters(v["name"])) if n in codex), None)
                      for k, v in species.items()}

    reserves = table("reserves")["reserves"]
    out["reserves"] = {}
    for k, v in reserves.items():
        m = re.search(r"textures/ui/select_reserve_image/\w+\.ddsc", norm(read(f"reserve_{v['reserve_id']}.bin").decode("latin1")))
        out["reserves"][k] = m and m[0]

    for name, want in {**equipment, "species": species, "reserves": reserves}.items():
        for k in want:
            if not out[name].get(k) or hash32(out[name][k]) not in idx:
                raise SystemExit(f"no picture for {name} {k}: {out[name].get(k)}")
    with open(os.path.join(DATA, "pictures.json"), "w", encoding="utf-8") as f:
        json.dump({n: {k: hash32(p) for k, p in t.items()} for n, t in out.items()}, f, indent=1, sort_keys=True)
    print(", ".join(f"{len(out[n])} {n}" for n in ("species", "weapons", "scopes", "reserves")))


if __name__ == "__main__":
    main()
