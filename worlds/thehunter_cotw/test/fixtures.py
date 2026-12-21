"""Save files for the tests. They are made up here, in the game's own format, so the tests run on any PC.

To check the reader against real saves too, set COTW_FIXTURES to a folder with files of these names.
Real saves are private: keep that folder out of the repository.
"""
import atexit
import os
import shutil
import struct
import tempfile
import zlib

from ..data.gamedata import load_gamedata
from ..savegame.adf import _PRIM, _STRING, ARRAY, BITFIELD, INLINE_ARRAY, MAGIC, POINTER, STRUCT

_HASH = {fmt: th for th, fmt in _PRIM.items()}


class Pointer(int):
    """A raw 64-bit pointer."""


class _Adf:
    """Writes one value as an ADF document: dict = struct, list = array, tuple = inline array, bool = bit.
    A list takes its element type from its first element."""

    def __init__(self, root: dict):
        self.names, self.types, self.body = [], {}, bytearray()
        th, size = self.type_of(root, "Root")
        self.body = bytearray(size)
        self.put(th, root, 0)
        self.root, self.size = th, size

    def name(self, text: str) -> int:
        if text not in self.names:
            self.names.append(text)
        return self.names.index(text)

    def add(self, name, meta, size, elem=0, length=0, members=()):
        th = zlib.crc32(name.encode())
        self.types[th] = (meta, size, self.name(name), elem, length, members)
        return th, size

    def type_of(self, v, path):
        if isinstance(v, bool):
            return self.add("Bit", BITFIELD, 1)
        if isinstance(v, Pointer):
            return self.add("Pointer", POINTER, 8)
        if isinstance(v, int):
            return (_HASH["<Q"], 8) if v >> 32 else (_HASH["<I"], 4)
        if isinstance(v, float):
            return _HASH["<f"], 4
        if isinstance(v, str):
            return _STRING, 8
        if isinstance(v, dict):
            members, off = [], 0
            for k, x in v.items():
                th, size = self.type_of(x, f"{path}.{k}")
                members.append((k, th, size, off))
                off += size
            return self.add(path, STRUCT, off, members=members)
        th, size = self.type_of(v[0] if v else 0, path + "[]")
        if isinstance(v, tuple):
            return self.add("IA " + path, INLINE_ARRAY, size * len(v), th, len(v))
        return self.add("A " + path, ARRAY, 16, th)

    def put(self, th, v, pos):
        if th in _PRIM:
            struct.pack_into(_PRIM[th], self.body, pos, v)
        elif th == _STRING:
            struct.pack_into("<Q", self.body, pos, len(self.body))
            self.body += v.encode() + b"\0"
        else:
            meta, size, _, elem, _, members = self.types[th]
            if meta == STRUCT:
                for k, mth, _, off in members:
                    self.put(mth, v[k], pos + off)
            elif meta == BITFIELD:
                self.body[pos] = v << 3
            elif meta == POINTER:
                struct.pack_into("<Q", self.body, pos, v)
            else:
                step = 8 if elem == _STRING else struct.calcsize(_PRIM[elem]) if elem in _PRIM else self.types[elem][1]
                if meta == ARRAY:
                    struct.pack_into("<QQ", self.body, pos, len(self.body), len(v))
                    pos = len(self.body)
                    self.body += bytes(step * len(v))
                for i, x in enumerate(v):
                    self.put(elem, x, pos + i * step)

    def to_bytes(self) -> bytes:
        types = b""
        instance_name = self.name("instance")
        for th, (meta, size, name, elem, length, members) in self.types.items():
            types += struct.pack("<4IQ3II", meta, size, 8, th, name, 0, elem, length, len(members))
            for k, mth, msize, off in members:
                bit = 3 if self.types.get(mth, (0,))[0] == BITFIELD else 0
                types += struct.pack("<Q3I12x", self.name(k), mth, msize, off | bit << 24)
        head = 40
        inst_off = head + len(self.body)
        types_off = inst_off + 24
        names_off = types_off + len(types)
        texts = [n.encode() for n in self.names]
        return (MAGIC + struct.pack("<9I", 4, 1, inst_off, len(self.types), types_off, 0, 0, len(texts), names_off) +
                self.body + struct.pack("<4IQ", 0, self.root, head, self.size, instance_name) + types +
                bytes(map(len, texts)) + b"".join(t + b"\0" for t in texts))


def save_bytes(root: dict) -> bytes:
    """A whole save file: 32-byte header, then the packed document."""
    data = bytes(5) + _Adf(root).to_bytes()
    return struct.pack("<4sIII4sIII", b"SAVE", 1, len(data), 0, b"COMP", 1, len(data), 0) + zlib.compress(data)


ARZYNA, PT300, SCOPE = 1114073058, 1763087831, 3772279743
CROC, CROC_LOG, DEER, DEER_LOG = 1443188410, 2731264150, 0x11111111, 0x22222222
EMERALD_COAST = 2947824762


def _harvest(at, integrity=0, rank=3, shots=1, species=CROC, scope=SCOPE):
    return {"Type": species, "Weight": 165.5, "ScoreRank": rank, "HarvestedAt": at, "IntegrityCheckResult": integrity,
            "UsesAnimalScoring2": True, "TrophyScore": 331.0, "HarvestReserve": 16,
            "ProjectileHitInfo": [{"OrgansHit": [1, 2], "ShotDistance": 140.5 + i, "WeaponHash": ARZYNA,
                                   "AmmoHash": PT300, "ScopeHash": scope} for i in range(shots)]}


def _trophies(last, saved):
    return {"AlreadyConverted": 1, "TrophyAnimals": {"SavedHarvests": saved, "LastHarvest": last},
            "TrophyLodgesData": {"HashTable": Pointer(1 << 35), "Dirty": True}}


def _log(*entries):
    return {"AlreadyConverted": 1, "HarvestHistory": [
        {"SpeciesName": sp, "Score": 335.5, "TrophyScore": rank, "Timestamp": at, "RegionName": EMERALD_COAST}
        for sp, rank, at in entries]}


def _profile(level, xp, perk, cash, owned, spent):
    def pad(values, n):
        return tuple(values) + (0,) * (n - len(values))
    return {"AlreadyConverted": 1, "Level": level, "Xp": xp, "SkillPoints": 0, "PerkPoints": perk,
            "SkillPointsSpent": pad(spent, 16), "PerkPointsSpent": pad(spent, 16), "Cash": cash,
            "EquipmentOwned": pad(range(5000, 5000 + owned), 1024), "EquipmentAmount": pad([1] * owned, 1024)}


def _icons(towers):
    """8 or 9 claimed icons, of which 2 or 3 are lookout towers; the rest are other places on the map."""
    new = 7390077638695452672
    claimed = sorted(load_gamedata().tower_icons["hirschfelden"] - {new})[:2] + [new] * (towers - 2)
    others = [(1 << 60) + i for i in range(10)]
    return {"AlreadyConverted": 1, "IconData": [{"Id": i, "State": 2} for i in claimed + others[:6]] +
            [{"Id": i, "State": 1} for i in others[6:]]}


OLD = _harvest(1765786028, integrity=8, rank=2, species=DEER)
SAVES = {
    "profile_lvl37_adf": lambda: _profile(37, 133948, 1, 129940, 130, (12, 6)),
    "profile_newgame_adf": lambda: _profile(1, 0, 0, 0, 12, ()),
    "trophy_two_crocs_adf": lambda: _trophies(_harvest(1797800882, integrity=1, rank=4, shots=4),
                                              [OLD, _harvest(1797801019)]),
    "trophy_noscope_adf": lambda: _trophies(_harvest(1797802590, scope=0), [OLD]),
    "hunting_log_two_crocs_adf": lambda: _log((CROC_LOG, 3, 1797801030), (CROC_LOG, 4, 1797800897),
                                              (DEER_LOG, 2, 1765786030)),
    "found_icons0_before_adf": lambda: _icons(2),
    "found_icons0_after_adf": lambda: _icons(3),
    "stats_towers3_adf": lambda: {"AlreadyConverted": 1, "TowersClaimed": 3},
}
_made = None


def fixture(name: str) -> str:
    """Path of a test save: a real one if COTW_FIXTURES is set, else a made-up one."""
    global _made
    if os.environ.get("COTW_FIXTURES"):
        return os.path.join(os.environ["COTW_FIXTURES"], name)
    if _made is None:
        _made = tempfile.mkdtemp(prefix="cotw_test_")
        atexit.register(shutil.rmtree, _made, ignore_errors=True)
    path = os.path.join(_made, name)
    if not os.path.exists(path):
        with open(path, "wb") as f:
            f.write(_Adf({"StringData": ["id", *(f"text {i}" for i in range(60))]}).to_bytes()
                    if name == "game_codex_data_adf" else save_bytes(SAVES[name]()))
    return path
