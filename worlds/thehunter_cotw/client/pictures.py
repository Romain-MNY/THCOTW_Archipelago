"""Pictures for the tracker, read from the player's own game. Nothing is copied and nothing is written."""
import glob
import os
import struct
from typing import Dict, List, NamedTuple, Optional, Set

from .commands import _VDF_LINE, _registry

_FORMATS = {71: ("s3tc_dxt1", 8), 77: ("s3tc_dxt5", 16)}  # the game's number -> graphics card format, bytes per 4x4 block

MAX_BYTES = 1 << 25  # the largest usable picture is 16 MB; a damaged list can claim gigabytes


class Picture(NamedTuple):
    width: int
    height: int
    fmt: str
    data: bytes


def parse_picture(d: bytes) -> Optional[Picture]:
    """One picture of the game (.ddsc), or None if it cannot be used."""
    if len(d) < 40 or d[:4] != b"AVTX":
        return None
    fmt, w, h = struct.unpack_from("<I2H", d, 8)
    start, = struct.unpack_from("<I", d, 32)
    if fmt not in _FORMATS or not 0 < w <= 4096 or not 0 < h <= 4096:
        return None
    name, block = _FORMATS[fmt]
    size = (w + 3) // 4 * ((h + 3) // 4) * block
    data = d[start:start + size]
    return Picture(w, h, name, data) if len(data) == size else None


def library_folders(vdf: str) -> List[str]:
    """The game folders in Steam's libraryfolders.vdf."""
    found = (_VDF_LINE.fullmatch(line) for line in vdf.splitlines())
    return [m[2].replace("\\\\", "\\") for m in found if m and m[1] == "path" and m[2]]


def archives_folder() -> str:
    """The game's archives, in any Steam library. Empty if the game is not found."""
    steam = _registry(r"Software\Valve\Steam", "SteamPath")
    if not isinstance(steam, str):
        return ""
    libraries = [steam]
    try:
        with open(os.path.join(steam, "steamapps", "libraryfolders.vdf"), encoding="utf-8", errors="replace") as f:
            libraries += library_folders(f.read())
    except OSError:
        pass
    for library in libraries:
        folder = os.path.join(library, "steamapps", "common", "theHunterCotW", "archives_win64")
        if glob.glob(os.path.join(glob.escape(folder), "*.tab")):  # a moved game can leave an empty folder
            return folder
    return ""


def read_pictures(folder: str, hashes: Set[int]) -> Dict[int, Picture]:
    """The wanted pictures that can be used. Each .tab lists (hash, offset, size) of the files in its .arc."""
    out: Dict[int, Picture] = {}
    for tab in sorted(glob.glob(os.path.join(glob.escape(folder), "*.tab"))) if folder else ():
        try:
            with open(tab, "rb") as f:
                d = f.read()
            end = len(d) - len(d) % 12  # 12 bytes of header, then 12 bytes per file
            wanted = [e for e in struct.iter_unpack("<3I", d[12:end]) if e[0] in hashes and e[0] not in out]
            if not wanted or d[:4] != b"TAB\0":
                continue
            with open(tab[:-4] + ".arc", "rb") as f:
                for h, offset, size in wanted:
                    f.seek(offset)
                    picture = parse_picture(f.read(min(size, MAX_BYTES)))
                    if picture:
                        out[h] = picture
        except OSError:  # one unreadable archive: the others still count
            continue
    return out
