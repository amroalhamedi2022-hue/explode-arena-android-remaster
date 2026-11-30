from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from decode_ea_assets import checked_offsets, filename_key, filename_lookup, indexed, rgb565
from ea_lzari import decode


class AssetDecodeTest(unittest.TestCase):
    def test_lzari_single_literal_and_size(self):
        # Select initial rank 66 (ASCII A) in the uniform 314-symbol model.
        value = (314 - 66) * 131072 // 314 + 100
        encoded = struct.pack("<I", 1) + (value << 7).to_bytes(3, "big")
        self.assertEqual(decode(encoded, 1), b"A")
        with self.assertRaises(ValueError):
            decode(encoded, 2)
        with self.assertRaises(ValueError):
            decode(encoded[:6], 1)

    def test_filename_mapping(self):
        self.assertEqual(filename_key("soundtrack.mod"), 0xB7A1EA54)
        self.assertEqual(len(filename_lookup()), 98)

    def test_palette_chroma_key_and_bounds(self):
        palette = rgb565(struct.pack("<HH", 0xF81F, 0x07E0))
        image = indexed(b"\x01\x00", (2, 1), palette)
        self.assertEqual(image.getpixel((0, 0)), (0, 255, 0, 255))
        self.assertEqual(image.getpixel((1, 0)), (255, 0, 255, 0))
        with self.assertRaises(ValueError):
            indexed(b"\x02", (1, 1), palette)

    def test_offset_table_order_and_bounds(self):
        self.assertEqual(checked_offsets(struct.pack("<II", 0, 7), 0, 2, 8), (0, 7))
        with self.assertRaises(ValueError):
            checked_offsets(struct.pack("<II", 0, 8), 0, 2, 8)
        with self.assertRaises(ValueError):
            checked_offsets(struct.pack("<II", 0, 0), 0, 2, 8)


if __name__ == "__main__":
    unittest.main()
