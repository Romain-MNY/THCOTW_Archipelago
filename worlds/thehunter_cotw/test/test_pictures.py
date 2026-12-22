"""Pictures come from the player's own game. The ones here are made up."""
import os
import struct
import tempfile
import unittest
from unittest import mock

from ..client import pictures
from ..client.pictures import Picture, archives_folder, library_folders, parse_picture, read_pictures

GAME = os.path.join("steamapps", "common", "theHunterCotW", "archives_win64")


def avtx(w, h, fmt, pixels):
    d = bytearray(128)
    struct.pack_into("<4s", d, 0, b"AVTX")
    struct.pack_into("<I2H", d, 8, fmt, w, h)
    struct.pack_into("<2I", d, 32, 128, len(pixels))
    return bytes(d) + pixels


def archive(folder, name, files):
    tab, arc = b"TAB\0" + bytes(8), b""
    for h, d in files.items():
        tab += struct.pack("<3I", h, len(arc), len(d))
        arc += d
    for ext, d in ((".tab", tab), (".arc", arc)):
        with open(os.path.join(folder, name + ext), "wb") as f:
            f.write(d)


GOOD = avtx(8, 4, 71, b"a" * 16)
PICTURE = Picture(8, 4, "s3tc_dxt1", b"a" * 16)


class TestParse(unittest.TestCase):
    def test_both_formats(self):
        self.assertEqual(parse_picture(GOOD), PICTURE)
        self.assertEqual(parse_picture(avtx(8, 4, 77, b"b" * 32)), Picture(8, 4, "s3tc_dxt5", b"b" * 32))

    def test_sizes_that_are_not_whole_blocks(self):
        self.assertEqual(parse_picture(avtx(5, 3, 71, b"a" * 99)).data, b"a" * 16)

    def test_unusable_pictures_are_left_out(self):
        for bad in (b"", b"AVTX", GOOD[:-1], b"XXXX" + GOOD[4:], avtx(8, 4, 98, b"a" * 32), avtx(0, 4, 71, b""),
                    avtx(5000, 4, 71, b"a" * 10000)):
            self.assertIsNone(parse_picture(bad), bad[:16])


class TestFindTheGame(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.steam, self.other = os.path.join(tmp.name, "Steam"), os.path.join(tmp.name, "Games")
        os.makedirs(os.path.join(self.steam, "steamapps"))
        os.makedirs(self.other)

    def find(self, steam):
        with mock.patch.object(pictures, "_registry", return_value=steam):
            return archives_folder()

    def install(self, library):
        folder = os.path.join(library, GAME)
        os.makedirs(folder)
        archive(folder, "game0", {})
        return folder

    def write_list(self):
        lines = "".join('\t"%d"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n' % (i, p.replace("\\", "\\\\"))
                        for i, p in enumerate((self.steam, self.other)))
        with open(os.path.join(self.steam, "steamapps", "libraryfolders.vdf"), "w", encoding="utf-8") as f:
            f.write('"libraryfolders"\n{\n' + lines + "}\n")

    def test_steam_libraries(self):
        vdf = ('"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"C:\\\\Steam"\n\t}\n'
               '\t"1"\n\t{\n\t\t"path"\t\t"D:\\\\Games"\n\t}\n}')
        self.assertEqual(library_folders(vdf), ["C:\\Steam", "D:\\Games"])

    def test_game_in_the_second_library(self):
        self.write_list()
        folder = self.install(self.other)
        self.assertEqual(self.find(self.steam), folder)

    def test_empty_folder_left_by_a_moved_game(self):
        self.write_list()
        os.makedirs(os.path.join(self.steam, GAME))
        self.assertEqual(self.find(self.steam), "")
        folder = self.install(self.other)
        self.assertEqual(self.find(self.steam), folder)

    def test_game_next_to_steam_without_a_list(self):
        folder = self.install(self.steam)
        self.assertEqual(self.find(self.steam), folder)

    def test_game_not_found(self):
        self.assertEqual(self.find(None), "")  # no Steam
        self.assertEqual(self.find(self.steam), "")  # no list
        self.write_list()
        self.assertEqual(self.find(self.steam), "")  # no game


class TestRead(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def path(self, name):
        return os.path.join(self.dir, name)

    def test_only_the_wanted_pictures(self):
        archive(self.dir, "game0", {1: GOOD, 2: GOOD})
        archive(self.dir, "game1", {3: avtx(8, 4, 77, b"b" * 32)})
        got = read_pictures(self.dir, {1, 3, 9})
        self.assertEqual(got, {1: PICTURE, 3: Picture(8, 4, "s3tc_dxt5", b"b" * 32)})

    def test_damaged_archives_do_not_stop_the_others(self):
        archive(self.dir, "a", {1: GOOD})
        os.remove(self.path("a.arc"))
        archive(self.dir, "b", {2: GOOD})
        with open(self.path("b.tab"), "ab") as f:
            f.write(b"cut")
        archive(self.dir, "c", {3: GOOD})
        with open(self.path("c.arc"), "wb"):
            pass
        with open(self.path("d.tab"), "wb"):
            pass
        archive(self.dir, "e", {4: GOOD})
        self.assertEqual(read_pictures(self.dir, {1, 2, 3, 4}), {2: PICTURE, 4: PICTURE})

    def test_missing_folder(self):
        self.assertEqual(read_pictures("", {1}), {})
        self.assertEqual(read_pictures(self.path("none"), {1}), {})
