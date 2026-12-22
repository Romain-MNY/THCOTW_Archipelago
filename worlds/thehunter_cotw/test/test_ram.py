import struct
import unittest

from ..game.memory import Win32Memory
from ..game.ram import InventoryFull, ProfileRam
from ..savegame.model import Profile

BASE = 0x10000
SIZE = 0x20000
SPENT = bytes(range(1, 129))
OWNED = [1000 + i for i in range(20)] + [0] * 1004
AMOUNTS = [1] * 20 + [0] * 1004


class FakeMemory:
    def __init__(self):
        self.buf = bytearray(SIZE)

    def regions(self):
        yield BASE, SIZE

    def read(self, addr, n):
        o = addr - BASE
        return bytes(self.buf[o:o + n])

    def write(self, addr, data):
        o = addr - BASE
        self.buf[o:o + len(data)] = data

    def u32(self, addr):
        return struct.unpack_from("<I", self.buf, addr - BASE)[0]

    def put_points(self, p, level=37, xp=133948, skill=0, perk=1, cash=129940):
        self.write(p - 20, struct.pack("<4I", level, xp, skill, perk))
        self.write(p, SPENT)
        self.write(p + 128, struct.pack("<I", cash))

    def put_inventory(self, o, owned=OWNED, amounts=AMOUNTS):
        self.write(o, struct.pack("<1024I", *owned))
        self.write(o + 4096, struct.pack("<1024I", *amounts))


def profile(owned=OWNED):
    return Profile(37, 133948, 0, 1, 129940, tuple(owned), SPENT,
                   struct.pack("<16I", *owned[:16]))


# aligned copies A, B and an odd (file-buffer) copy C
PA, PB, PC = BASE + 0x100, BASE + 0x2000, BASE + 0x4001
OA, OB, OC = BASE + 0x6000, BASE + 0x9000, BASE + 0xC001


def fake():
    m = FakeMemory()
    for p in (PA, PB, PC):
        m.put_points(p)
    for o in (OA, OB, OC):
        m.put_inventory(o)
    return m


class TestProfileRam(unittest.TestCase):
    def setUp(self):
        self.m = fake()
        self.ram = ProfileRam(self.m, profile)
        self.ram.locate()

    def test_add_cash_aligned_only(self):
        self.ram.add_cash(1000)
        self.assertEqual([self.m.u32(p + 128) for p in (PA, PB, PC)], [130940, 130940, 129940])

    def test_add_points(self):
        self.ram.add_skill_points(1)
        self.ram.add_perk_points(2)
        for p in (PA, PB):
            self.assertEqual((self.m.u32(p - 12), self.m.u32(p - 8)), (1, 3))
        self.assertEqual(self.m.u32(PC - 12), 0)

    def test_add_new_item_first_zero_slot(self):
        self.ram.add_item(4242, 10)
        for o in (OA, OB):
            self.assertEqual((self.m.u32(o + 20 * 4), self.m.u32(o + 4096 + 20 * 4)), (4242, 10))
        self.assertEqual(self.m.u32(OC + 20 * 4), 0)

    def test_add_owned_item_adds_amount(self):
        self.ram.add_item(1005, 20)
        self.assertEqual(self.m.u32(OA + 4096 + 5 * 4), 21)
        self.assertEqual(self.m.u32(OA + 20 * 4), 0)

    def test_inventory_full(self):
        m = FakeMemory()
        full = [5000 + i for i in range(1024)]
        m.put_points(PA)
        m.put_inventory(OA, full, [1] * 1024)
        ram = ProfileRam(m, lambda: profile(full))
        ram.locate()
        with self.assertRaises(InventoryFull):
            ram.add_item(9999, 1)

    def test_remove_item_shifts_left(self):
        got = self.ram.remove_item(1003)
        self.assertEqual(got, 1)
        owned = struct.unpack_from("<20I", self.m.buf, OA - BASE)
        self.assertEqual(owned[3], 1004)
        self.assertEqual(owned[19], 0)
        self.assertEqual(self.ram.owned()[3], (1004, 1))

    def test_remove_item_keeps_every_other_amount(self):
        for o in (OA, OB):
            self.m.write(o + 4096, struct.pack("<20I", *range(100, 120)))
        self.ram.remove_item(1003)
        want = {1000 + i: 100 + i for i in range(20) if i != 3}
        for o in (OA, OB):
            hashes = struct.unpack_from("<20I", self.m.buf, o - BASE)
            amounts = struct.unpack_from("<20I", self.m.buf, o + 4096 - BASE)
            self.assertEqual(dict(zip(hashes, amounts)), {**want, 0: 0})

    def test_relocates_when_blocks_move(self):
        moved_p, moved_o = BASE + 0xE000, BASE + 0x10000
        for p in (PA, PB):
            self.m.write(p - 20, bytes(20 + 128 + 4))
        self.m.write(OA, bytes(8192))
        self.m.write(OB, bytes(8192))
        self.m.put_points(moved_p)
        self.m.put_inventory(moved_o)
        self.ram.add_cash(5)
        self.ram.add_item(4242, 1)
        self.assertEqual(self.m.u32(moved_p + 128), 129945)
        self.assertEqual(self.m.u32(moved_o + 20 * 4), 4242)
        self.assertEqual(self.m.u32(PA + 128), 0)
        self.assertEqual(self.m.u32(OA + 20 * 4), 0)


class TestWin32Memory(unittest.TestCase):
    def test_attach_missing_process(self):
        self.assertIsNone(Win32Memory.attach("no_such_game_process_xyz.exe"))

    def test_udp_ports_sees_own_socket(self):
        import os
        import socket
        from ..game.memory import udp_ports
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(("127.0.0.1", 0))
            self.assertIn(s.getsockname()[1], udp_ports(os.getpid()))


class ShortReadMemory(FakeMemory):
    """ReadProcessMemory stops at an unreadable page (between PB and the inventory copies)."""
    BAD = BASE + 0x3000

    def read(self, addr, n):
        if addr <= self.BAD < addr + n:
            n = self.BAD - addr
        if addr <= self.BAD < addr + 0x1000 and n <= 0:
            return b""
        return super().read(addr, max(n, 0))


class TestShortReads(unittest.TestCase):
    def test_blocks_after_bad_page_found(self):
        m = ShortReadMemory()
        m.buf = fake().buf
        ram = ProfileRam(m, profile)
        ram.locate()
        self.assertIn(PB, ram.points)  # its window from OB crosses the bad page
        self.assertEqual(ram.inventory[:2], [OA, OB])  # after the bad page


class TestFreshProfile(unittest.TestCase):
    """New Game: nothing spent, so the spent block is all zeros (live freeze, 2026-12-21)."""

    def setUp(self):
        self.m = FakeMemory()  # mostly zeros, like real memory
        self.fresh = Profile(1, 100, 0, 0, 0, tuple(OWNED), bytes(128),
                             struct.pack("<16I", *OWNED[:16]))
        self.oa, self.ob = BASE + 0x4000, BASE + 0xA000  # far enough apart not to overlap
        self.pa, self.pb = self.oa - 0x10A8, self.ob - 0x10A8
        for p in (self.pa, self.pb):
            self.m.write(p - 20, struct.pack("<4I", 1, 100, 0, 0))
        for o in (self.oa, self.ob):
            self.m.put_inventory(o)

    def test_points_found_next_to_inventory(self):
        ram = ProfileRam(self.m, lambda: self.fresh)
        ram.locate()
        self.assertEqual(ram.points, [self.pa, self.pb])

    def test_cash_written_only_to_real_copies(self):
        ram = ProfileRam(self.m, lambda: self.fresh)
        before = bytes(self.m.buf)
        ram.add_cash(5000)
        changed = [i for i in range(len(before)) if before[i] != self.m.buf[i]]
        self.assertEqual(sorted({BASE + i - (i % 4) for i in changed}), [self.pa + 128, self.pb + 128])


class TestJustStartedProfile(unittest.TestCase):
    """Level 1, no xp, no cash: the points pattern is nearly all zeros and turns up elsewhere too."""

    def test_look_alike_inside_an_amount_list_is_not_written(self):
        fresh = Profile(1, 0, 0, 0, 0, tuple(OWNED), bytes(128), struct.pack("<16I", *OWNED[:16]))
        m = FakeMemory()
        a, b = BASE + 0x3000, BASE + 0xA000  # within one window of each other
        for o in (a, b):
            m.write(o - 0x10A8 - 20, struct.pack("<4I", 1, 0, 0, 0))
            m.put_inventory(o)  # its last amount is a 1 followed by zeros
            m.write(o - 0x804, struct.pack("<I", 1))  # and one in the unlocked list just before it
        ram = ProfileRam(m, lambda: fresh)
        ram.add_cash(5000)
        self.assertEqual(ram.points, [a - 0x10A8, b - 0x10A8])


class TestRefusesWeakMatches(unittest.TestCase):
    def test_too_many_inventory_copies(self):
        from ..game.ram import MAX_COPIES, NotFound
        m = FakeMemory()
        copies = [BASE + 0x2000 * i for i in range(MAX_COPIES + 1)]
        for o in copies:
            m.put_inventory(o)
            m.put_points(o - 0x10A8) if o - 0x10A8 >= BASE else None
        ram = ProfileRam(m, profile)
        before = bytes(m.buf)
        with self.assertRaisesRegex(NotFound, "inventory fingerprint matches"):
            ram.add_cash(1)
        self.assertEqual(bytes(m.buf), before)

    def test_too_many_points_blocks(self):
        from ..game.ram import MAX_COPIES, NotFound
        m = FakeMemory()
        m.put_inventory(OA)
        for i in range(MAX_COPIES + 1):
            m.put_points(OA - 0x1000 - 0x100 * (i + 1))
        before = bytes(m.buf)
        with self.assertRaisesRegex(NotFound, "points block matches"):
            ProfileRam(m, profile).add_cash(1)
        self.assertEqual(bytes(m.buf), before)

    def test_blank_inventory_fingerprint(self):
        from ..game.ram import NotFound
        m = FakeMemory()
        blank = [0] * 1024
        ram = ProfileRam(m, lambda: profile(blank))
        with self.assertRaises(NotFound):
            ram.locate()

    def test_inventory_without_points_nearby(self):
        from ..game.ram import NotFound
        m = FakeMemory()
        m.put_inventory(OA)
        ram = ProfileRam(m, profile)
        with self.assertRaises(NotFound):
            ram.locate()


class TestRemoveEquipped(unittest.TestCase):
    """The backpack list (1024 hashes) follows Amount[]; it must not name gear we removed."""

    def test_removed_item_leaves_the_backpack(self):
        m = fake()
        ram = ProfileRam(m, profile)
        for o in (OA, OB):
            m.write(o + 8192, struct.pack("<1024I", 1002, 1003, 1004, *[0] * 1021))
        ram.remove_item(1003)
        for o in (OA, OB):
            self.assertEqual(struct.unpack_from("<4I", m.buf, o + 8192 - BASE), (1002, 1004, 0, 0))

    def test_block_that_is_not_a_backpack_is_left_alone(self):
        m = fake()
        ram = ProfileRam(m, profile)
        junk = struct.pack("<1024I", 1003, 77777, *[0] * 1022)
        m.write(OA + 8192, junk)
        ram.remove_item(1003)
        self.assertEqual(m.read(OA + 8192, 4096), junk)


class TestCarry(unittest.TestCase):
    """Put an owned item in the backpack (live saves: packed list, no doubles, only owned gear)."""

    def pack(self, m, o, *hashes):
        m.write(o + 8192, struct.pack("<1024I", *hashes, *[0] * (1024 - len(hashes))))

    def test_goes_to_the_first_free_place_in_every_copy(self):
        m = fake()
        for o in (OA, OB):
            self.pack(m, o, 1002, 1003)
        ram = ProfileRam(m, profile)
        ram.add_item(4242, 10)
        self.assertTrue(ram.carry(4242))
        self.assertTrue(ram.carry(4242))  # not twice in the list
        for o in (OA, OB):
            self.assertEqual(struct.unpack_from("<4I", m.buf, o + 8192 - BASE), (1002, 1003, 4242, 0))

    def test_unknown_block_is_left_alone(self):
        for hashes in ((1002, 77777), ()):  # not owned gear / empty: cannot tell that it is the list
            m = fake()
            for o in (OA, OB):
                self.pack(m, o, *hashes)
            ram = ProfileRam(m, profile)
            ram.add_item(4242, 10)
            before = bytes(m.buf)
            self.assertFalse(ram.carry(4242))
            self.assertEqual(bytes(m.buf), before)

    def test_only_owned_gear(self):
        m = fake()
        self.pack(m, OA, 1002)
        self.assertFalse(ProfileRam(m, profile).carry(4242))

