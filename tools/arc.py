"""Dev-only: read COTW tab/arc archives (TAB v2.1, 12-byte entries, uncompressed).

Paths are hashed with Jenkins lookup3 (deca's hash32_func).
"""
import glob
import os
import struct
import sys

GAME = r"D:/SteamLibrary/steamapps/common/theHunterCotW/archives_win64"


def entries(tab_path):
    d = open(tab_path, "rb").read()
    assert d[:4] == b"TAB\0"
    for pos in range(12, len(d) - 11, 12):
        yield struct.unpack_from("<3I", d, pos)


def index(game=GAME):
    idx = {}
    for tab in glob.glob(os.path.join(game, "*.tab")):
        arc = tab[:-4] + ".arc"
        for h, off, size in entries(tab):
            idx.setdefault(h, (arc, off, size))
    return idx


def read(idx, h):
    arc, off, size = idx[h]
    with open(arc, "rb") as f:
        f.seek(off)
        return f.read(size)
