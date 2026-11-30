import hashlib
from pathlib import Path
import struct
import sys
import unittest
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from inspect_sis_pak import extract_pak, index_pak, MASK


def pak_fixture():
    index_end = 52
    payloads = (b"test", b"\xe3\xe7\xfa\xa0abc")
    records = [(1, index_end, 8, (2 << 24) | 4),
               (2, index_end + 4, 10, (3 << 24) | 7)]
    return bytes(16) + struct.pack("<I", len(records)) + b"".join(
        struct.pack("<4I", *(field ^ MASK for field in record)) for record in records
    ) + b"".join(payloads)


def sis_fixture(pak):
    header = bytearray(0x66)
    struct.pack_into("<II", header, 0, 0x10015B92, 0x10003A12)
    struct.pack_into("<HH", header, 0x12, 1, 1)
    struct.pack_into("<I", header, 0x30, 0x64)
    name = "!:\\system\\apps\\ExplodeArena\\data.pak".encode("utf-16le")
    name_at = len(header) + 48
    compressed = zlib.compress(pak)
    record = struct.pack("<12I", 0, 0, 0, 0, 0, len(name), name_at,
                         len(compressed), name_at + len(name), len(pak), 0, 0)
    return bytes(header) + record + name + compressed


class SisPakTest(unittest.TestCase):
    def test_extract_index_and_hash(self):
        pak = pak_fixture()
        self.assertEqual(extract_pak(sis_fixture(pak)), pak)
        rows = index_pak(pak)
        self.assertEqual([row["compression"] for row in rows], ["type 2", "IMP"])
        self.assertEqual(rows[0]["id"], "pak:key-00000001")
        self.assertIsNone(rows[0]["filename"])
        self.assertEqual(rows[0]["sha256"], hashlib.sha256(b"test").hexdigest())

    def test_invalid_ranges_and_codec_marker(self):
        pak = pak_fixture()
        for bad in (pak + b"extra", pak[:-1], pak[:56] + b"bad!" + pak[60:]):
            with self.assertRaises(ValueError):
                index_pak(bad)
        with self.assertRaises(ValueError):
            extract_pak(sis_fixture(pak)[:-1])


if __name__ == "__main__":
    unittest.main()
