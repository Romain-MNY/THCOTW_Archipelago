"""COTW save file container: 32-byte header + zlib stream.

Header: b"SAVE" + 4 version bytes, u32 size @8, b"COMP" @16, u32 size @24.
Decompressed data = 5-byte prefix + ADF document.
"""
import struct
import time
import zlib

HEADER_LEN = 32
PREFIX_LEN = 5


class SaveBusy(Exception):
    """Save file could not be read cleanly (being written, locked or truncated)."""


def _decode(raw: bytes) -> bytes:
    if len(raw) < HEADER_LEN or raw[:4] != b"SAVE" or raw[16:20] != b"COMP":
        raise ValueError("not a COTW save")
    size = struct.unpack_from("<I", raw, 8)[0]
    data = zlib.decompress(raw[HEADER_LEN:])
    if len(data) != size:
        raise ValueError("size mismatch")
    return data[PREFIX_LEN:]


def read_save(path: str, retries: int = 3, delay: float = 0.2) -> bytes:
    """Return the ADF bytes of a save file. Retries, then raises SaveBusy."""
    last = None
    for attempt in range(max(1, retries)):
        try:
            with open(path, "rb") as f:
                return _decode(f.read())
        except (OSError, zlib.error, ValueError) as e:
            last = e
            if attempt + 1 < retries and delay:
                time.sleep(delay)
    raise SaveBusy(f"{path}: {last}")
