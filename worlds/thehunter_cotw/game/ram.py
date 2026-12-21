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
MAX_COPIES = 8      # more matches than this = fingerprint too weak; never write
WINDOW = 0x10000    # the points block sits within this many bytes before an inventory copy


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
        """Inventory first (66+ distinct hashes: a strong fingerprint), then the points
        block only in a small window before each inventory copy. A New Game profile has
        nothing spent, so the spent block alone is all zeros and would match everywhere."""
        p = self.profile_source()
        self._spent, self._owned_fp = p.spent_fingerprint, p.owned_fingerprint
        self.points, self.inventory = [], []
        if not any(self._owned_fp):
            raise NotFound("inventory fingerprint is blank")
        inventory = self._find(self._owned_fp)
        if not inventory:
            raise NotFound("inventory not found in game memory")
        if len(inventory) > MAX_COPIES:
            raise NotFound(f"inventory fingerprint matches {len(inventory)} places; refusing to write")
        head = struct.pack("<4I", p.level, p.xp, p.skill_points, p.perk_points)
        cash = struct.pack("<I", p.cash)
        points, nearest = set(), {}
        for o in inventory:
            lo = max(o - WINDOW, self._region_start(o))
            for start, data in self._runs(lo, o - lo):
                i = data.find(head)
                while i != -1:
                    cand = start + i - LEVEL
                    if cand % 8 == 0 and not any(a - AMOUNT <= cand < a + 3 * AMOUNT for a in inventory) \
                            and self.mem.read(cand, len(self._spent)) == self._spent \
                            and self.mem.read(cand + CASH, 4) == cash:
                        points.add(cand)
                        nearest[o] = max(cand, nearest.get(o, 0))
                    i = data.find(head, i + 1)
        if not points:
            raise NotFound("points block not found next to the inventory")
        if not any(self._spent):  # nearly all zeros: only trust the block right before each inventory
            gap = min(o - c for o, c in nearest.items())
            points = {c for o, c in nearest.items() if o - c == gap}
        if len(points) > MAX_COPIES:
            raise NotFound(f"points block matches {len(points)} places; refusing to write")
        self.points, self.inventory = sorted(points), inventory

    def _region_start(self, addr: int) -> int:
        for base, size in self.mem.regions():
            if base <= addr < base + size:
                return base
        return addr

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

    def carry(self, h: int) -> bool:
        """Also list an owned item as carried (backpack). False if the list was not recognised."""
        self._ensure()
        done = False
        for a in self.inventory:
            owned = set(struct.unpack(f"<{SLOTS}I", self.mem.read(a, SLOTS * 4)))
            pack = self._backpack(a, owned)
            if h not in owned or not any(pack):
                continue
            if h not in pack:
                if 0 not in pack:
                    continue
                self._put(a + 2 * AMOUNT + pack.index(0) * 4, h)
            done = True
        return done

    def _backpack(self, a: int, owned: set) -> Tuple[int, ...]:
        """The carried-gear list follows Amount[]. Empty unless it really is that list:
        every hash in it must be gear the player owns."""
        data = self.mem.read(a + 2 * AMOUNT, SLOTS * 4)
        if len(data) != SLOTS * 4:
            return ()
        pack = struct.unpack(f"<{SLOTS}I", data)
        return pack if set(pack) <= owned | {0} else ()

    def _drop_from_backpack(self, a: int, h: int, owned: set) -> None:
        pack = self._backpack(a, owned)
        if h in pack:
            kept = [x for x in pack if x != h]
            self.mem.write(a + 2 * AMOUNT, struct.pack(f"<{SLOTS}I", *kept, *[0] * (SLOTS - len(kept))))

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
            self._drop_from_backpack(a, h, set(hashes) | {h})
        self._owned_fp = self.mem.read(self.inventory[0], 64)
        return removed
