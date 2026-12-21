"""Live edits of the COTW player profile in game RAM.

The profile lives in RAM with the same layout as the save (spec §3), in two
8-aligned copies. Blocks are found by fingerprints taken from the save, and
checked again before every write; stale blocks are located again.
"""
import struct
from typing import Callable, List, Tuple

from ..savegame.model import Profile

SLOTS = 1024
CHUNK = 64 << 20
PAGE = 4096
# offsets relative to the spent-points fingerprint P
LEVEL, XP, SKILL, PERK, CASH = -20, -16, -12, -8, 128
AMOUNT = SLOTS * 4  # Amount[] follows Owned[] in RAM


class NotFound(Exception):
    pass


class InventoryFull(Exception):
    pass


class ProfileRam:
    def __init__(self, mem, profile_source: Callable[[], Profile]):
        self.mem = mem
        self.profile_source = profile_source
        self.points: List[int] = []
        self.inventory: List[int] = []
        self._spent = b""
        self._owned_fp = b""

    # --- locating -------------------------------------------------------
    def _runs(self, addr: int, n: int):
        """Readable (addr, bytes) runs in [addr, addr+n); a short read falls back to page reads."""
        data = self.mem.read(addr, n)
        if len(data) == n:
            yield addr, data
            return
        run_start, buf = addr, bytearray()
        for page in range(addr, addr + n, PAGE):
            chunk = self.mem.read(page, min(PAGE, addr + n - page))
            if chunk:
                if not buf:
                    run_start = page
                buf += chunk
            if len(chunk) < min(PAGE, addr + n - page):
                if buf:
                    yield run_start, bytes(buf)
                buf = bytearray()
        if buf:
            yield run_start, bytes(buf)

    def _find(self, pattern: bytes) -> List[int]:
        hits = []
        for base, size in self.mem.regions():
            for off in range(0, size, CHUNK):
                for start, data in self._runs(base + off, min(CHUNK + len(pattern), size - off)):
                    i = data.find(pattern)
                    while i != -1:
                        if (start + i) % 8 == 0:
                            hits.append(start + i)
                        i = data.find(pattern, i + 1)
        return sorted(set(hits))

    def locate(self) -> None:
        p = self.profile_source()
        self._spent, self._owned_fp = p.spent_fingerprint, p.owned_fingerprint
        self.points = self._find(self._spent)
        self.inventory = self._find(self._owned_fp)
        if not self.points or not self.inventory:
            raise NotFound("profile blocks not found in game memory")

    def _valid(self) -> bool:
        return bool(self.points and self.inventory) and \
            all(self.mem.read(a, len(self._spent)) == self._spent for a in self.points) and \
            all(self.mem.read(a, len(self._owned_fp)) == self._owned_fp for a in self.inventory)

    def _ensure(self) -> None:
        if not self._valid():
            self.locate()

    # --- helpers --------------------------------------------------------
    def _u32(self, addr: int) -> int:
        return struct.unpack("<I", self.mem.read(addr, 4))[0]

    def _put(self, addr: int, value: int) -> None:
        self.mem.write(addr, struct.pack("<I", value))

    def _add_point_field(self, off: int, n: int) -> None:
        self._ensure()
        for a in self.points:
            self._put(a + off, self._u32(a + off) + n)

    # --- public ---------------------------------------------------------
    def add_cash(self, n: int) -> None:
        self._add_point_field(CASH, n)

    def add_skill_points(self, n: int) -> None:
        self._add_point_field(SKILL, n)

    def add_perk_points(self, n: int) -> None:
        self._add_point_field(PERK, n)

    def owned(self) -> List[Tuple[int, int]]:
        self._ensure()
        a = self.inventory[0]
        hashes = struct.unpack(f"<{SLOTS}I", self.mem.read(a, SLOTS * 4))
        amounts = struct.unpack(f"<{SLOTS}I", self.mem.read(a + AMOUNT, SLOTS * 4))
        return [(h, n) for h, n in zip(hashes, amounts) if h]

    def add_item(self, h: int, amount: int) -> None:
        self._ensure()
        for a in self.inventory:
            hashes = struct.unpack(f"<{SLOTS}I", self.mem.read(a, SLOTS * 4))
            if h in hashes:
                i = hashes.index(h)
                if amount > 1 or self._u32(a + AMOUNT + i * 4) == 0:
                    self._put(a + AMOUNT + i * 4, self._u32(a + AMOUNT + i * 4) + amount)
                continue
            if 0 not in hashes:
                raise InventoryFull()
            i = hashes.index(0)
            self._put(a + AMOUNT + i * 4, amount)
            self._put(a + i * 4, h)
        self._owned_fp = self.mem.read(self.inventory[0], 64)

    def remove_item(self, h: int) -> int:
        self._ensure()
        removed = 0
        for a in self.inventory:
            hashes = list(struct.unpack(f"<{SLOTS}I", self.mem.read(a, SLOTS * 4)))
            amounts = list(struct.unpack(f"<{SLOTS}I", self.mem.read(a + AMOUNT, SLOTS * 4)))
            if h not in hashes:
                continue
            i = hashes.index(h)
            removed = amounts[i]
            hashes = hashes[:i] + hashes[i + 1:] + [0]
            amounts = amounts[:i] + amounts[i + 1:] + [0]
            self.mem.write(a + AMOUNT, struct.pack(f"<{SLOTS}I", *amounts))
            self.mem.write(a, struct.pack(f"<{SLOTS}I", *hashes))
        self._owned_fp = self.mem.read(self.inventory[0], 64)
        return removed
