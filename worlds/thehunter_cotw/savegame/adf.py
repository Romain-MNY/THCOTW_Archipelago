"""Minimal reader for Avalanche ADF documents (as found in COTW saves).

Written from the file format; kk49/deca (GPL-3.0) was used only as a format
reference. Supports what COTW save files use: primitives, structs, arrays,
inline arrays, strings, pointers (raw), bitfields, enums and string hashes.
Every value's byte offset is recorded so callers can patch values in place.
"""
import struct
from dataclasses import dataclass, field

MAGIC = b" FDA"

_PRIM = {
    0x580D0A62: "<b", 0x0CA2821D: "<B", 0xD13FCF93: "<h", 0x86D152BD: "<H",
    0x192FE633: "<i", 0x075E4E4F: "<I", 0xAF41354F: "<q", 0xA139E01F: "<Q",
    0x7515A207: "<f", 0xC609F663: "<d",
}
_STRING = 0x8955583E
_DEFERRED = 0xDEFE88ED
_ELEM_SIZE = {_STRING: 8, _DEFERRED: 16}  # sizes of built-in non-primitive types

STRUCT, POINTER, ARRAY, INLINE_ARRAY, BITFIELD, ENUM, STRING_HASH = 1, 2, 3, 4, 7, 8, 9


@dataclass
class _Member:
    name: str
    type_hash: int
    offset: int
    bit: int


@dataclass
class _Type:
    meta: int
    size: int
    type_hash: int
    name: str
    elem_hash: int
    elem_len: int
    members: list = field(default_factory=list)


@dataclass
class AdfDoc:
    root: dict
    instances: dict
    _offsets: dict

    def offset_of(self, path: tuple) -> int:
        """Byte offset (in the ADF bytes) of a scalar or array element under root."""
        return self._offsets[tuple(path)]


class _Reader:
    def __init__(self, data: bytes):
        self.d = data

    def u32(self, pos):
        return struct.unpack_from("<I", self.d, pos)[0]

    def u64(self, pos):
        return struct.unpack_from("<Q", self.d, pos)[0]

    def strz(self, pos):
        end = self.d.index(b"\0", pos)
        return self.d[pos:end].decode("utf-8", "replace")


def _names(r: _Reader, count: int, off: int) -> list:
    lengths = r.d[off:off + count]
    pos = off + count
    out = []
    for n in lengths:
        out.append(r.d[pos:pos + n].decode("utf-8", "replace"))
        pos += n + 1
    return out


def _types(r: _Reader, count: int, off: int, names: list) -> dict:
    types = {}
    pos = off
    for _ in range(count):
        meta, size, _align, th = struct.unpack_from("<4I", r.d, pos)
        name = names[r.u64(pos + 16)]
        _flags, elem_hash, elem_len = struct.unpack_from("<3I", r.d, pos + 24)
        pos += 36
        t = _Type(meta, size, th, name, elem_hash, elem_len)
        n = r.u32(pos)
        pos += 4
        if meta == STRUCT:
            for _ in range(n):
                mname = names[r.u64(pos)]
                mth, _msize, moff = struct.unpack_from("<3I", r.d, pos + 8)
                t.members.append(_Member(mname, mth, moff & 0xFFFFFF, moff >> 24))
                pos += 32
        elif meta == ENUM:
            pos += 12 * n
        elif meta not in (0, POINTER, ARRAY, INLINE_ARRAY, BITFIELD, STRING_HASH):
            raise ValueError(f"unknown ADF metatype {meta}")
        types[th] = t
    return types


class _Walker:
    def __init__(self, r: _Reader, types: dict, base: int, offsets: dict):
        self.r, self.types, self.base, self.offsets = r, types, base, offsets

    def read(self, th: int, pos: int, path: tuple, bit: int = 0):
        d = self.r.d
        if th in _PRIM:
            fmt = _PRIM[th]
            self.offsets[path] = pos
            return struct.unpack_from(fmt, d, pos)[0]
        if th == _STRING:
            self.offsets[path] = pos
            return self.r.strz(self.base + self.r.u32(pos))
        if th == _DEFERRED:
            return None
        t = self.types.get(th)
        if t is None:
            raise KeyError(f"missing ADF type {th:08x}")
        if t.meta == STRUCT:
            return {m.name: self.read(m.type_hash, pos + m.offset, path + (m.name,), m.bit) for m in t.members}
        if t.meta == POINTER:
            return self.r.u64(pos)
        if t.meta in (ARRAY, INLINE_ARRAY):
            if t.meta == ARRAY:
                start, length = self.base + self.r.u32(pos), self.r.u32(pos + 8)
            else:
                start, length = pos, t.elem_len
            self.offsets[path] = start
            et = t.elem_hash
            if et in _PRIM:
                fmt = _PRIM[et]
                step = struct.calcsize(fmt)
                vals = list(struct.unpack_from(f"<{length}{fmt[1]}", d, start))
                for i in range(length):
                    self.offsets[path + (i,)] = start + i * step
                return vals
            step = _ELEM_SIZE.get(et) or self.types[et].size
            return [self.read(et, start + i * step, path + (i,)) for i in range(length)]
        if t.meta == BITFIELD:
            self.offsets[path] = pos
            v = int.from_bytes(d[pos:pos + t.size], "little")
            return (v >> bit) & 1
        if t.meta == ENUM:
            self.offsets[path] = pos
            return self.r.u32(pos)
        if t.meta == STRING_HASH:
            self.offsets[path] = pos
            return int.from_bytes(d[pos:pos + t.size], "little")
        raise ValueError(f"unhandled ADF metatype {t.meta}")


def parse_adf(data: bytes) -> AdfDoc:
    if data[:4] != MAGIC:
        raise ValueError("not an ADF document")
    r = _Reader(data)
    (_ver, inst_n, inst_off, td_n, td_off, _sh_n, _sh_off, nt_n, nt_off) = struct.unpack_from("<9I", data, 4)
    names = _names(r, nt_n, nt_off)
    types = _types(r, td_n, td_off, names)
    instances = {}
    root_offsets = None
    root = None
    pos = inst_off
    for i in range(inst_n):
        _nh, th, off, _size = struct.unpack_from("<4I", data, pos)
        name = names[r.u64(pos + 16)]
        pos += 24
        offsets = {}
        value = _Walker(r, types, off, offsets).read(th, off, ())
        instances[name] = value
        if i == 0:
            root, root_offsets = value, offsets
    return AdfDoc(root=root, instances=instances, _offsets=root_offsets)
