"""Dev-only: compare our ADF reader with deca on save files.

usage: python compare_with_deca.py <deca/python/deca dir> <save file>...
Needs a venv with deca's deps (numpy, numba, mmh3, zstandard).
"""
import io
import os
import sys

deca_dir = sys.argv[1]
sys.path.insert(0, deca_dir)
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "worlds", "thehunter_cotw", "savegame"))

import numpy as np  # noqa: E402
from deca.ff_adf import Adf  # noqa: E402
from deca.file import ArchiveFile  # noqa: E402
from adf import parse_adf  # noqa: E402
from savefile import read_save  # noqa: E402


def plain(v):
    if isinstance(v, dict):
        return {k: plain(x) for k, x in v.items()}
    if isinstance(v, tuple) and len(v) == 2 and isinstance(v[1], str) and v[1].startswith("NOTE"):
        return v[0]  # deca pointer
    if isinstance(v, (list, tuple, np.ndarray)):
        return [plain(x) for x in v]
    if isinstance(v, bytes):
        return list(v)
    if isinstance(v, np.generic):
        return v.item()
    return v


def diff(a, b, path=""):
    out = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in set(a) | set(b):
            out += diff(a.get(k), b.get(k), f"{path}.{k}")
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return [f"{path}: len {len(a)} != {len(b)}"]
        for i, (x, y) in enumerate(zip(a, b)):
            out += diff(x, y, f"{path}[{i}]")
    elif a != b and not (isinstance(a, float) and isinstance(b, float) and abs(a - b) < 1e-6):
        out.append(f"{path}: {a!r} != {b!r}")
    return out


bad = 0
for p in sys.argv[2:]:
    data = read_save(p)
    ours = parse_adf(data).root
    a = Adf()
    a.deserialize(ArchiveFile(io.BytesIO(data)))
    theirs = plain(a.table_instance_values[0])
    d = diff(ours, theirs)
    bad += len(d)
    print(os.path.basename(p), "differences:", len(d))
    for line in d[:10]:
        print("  ", line)
sys.exit(1 if bad else 0)
