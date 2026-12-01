import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from extend_hd_checkpoint import arm_indexed, extend_atlas, resolve_draws, sprite_texture


def digest(data):
    return hashlib.sha256(data).hexdigest()


class SpriteCheckpointTest(unittest.TestCase):
    def test_embedded_palette_verifies_exact_sprite_but_not_clipped_draw(self):
        palette = b"\x1f\xf8\xe0\x07" + bytes(508)
        payload = b"\x00\x01\x01\x00"
        row = {"status": "source_match_palette_unverified", "bpp": 8,
               "size": [2, 2], "asset_id": "sprites/frame-0", "filename": "sprites.dat",
               "source_offset": 1, "indexed_sha256": digest(payload),
               "palette_sha256": digest(palette)}
        unresolved = {**row, "status": "no_exact_manifest_geometry", "size": [2, 1]}
        asset = {"entry_id": "sprite-entry", "source_offset": 1, "logical_size": [2, 2],
                 "pivot": [1, 1]}
        resources = {"sprites.dat": b"\x05" + payload, "table.npp": b"\x05\x06\x07" + palette}
        result, images, hits = resolve_draws(
            [row, unresolved], {"sprites/frame-0": asset}, {"sprite-entry": "sprites.dat"},
            resources)
        self.assertEqual(list(result), ["sprites/frame-0"])
        self.assertEqual(result["sprites/frame-0"]["palette_source_offset"], 3)
        self.assertEqual(hits[digest(palette)], [("table.npp", 3)])
        self.assertEqual(images["sprites/frame-0"].getpixel((0, 0)), (255, 0, 255, 0))
        self.assertEqual(images["sprites/frame-0"].getpixel((1, 0)), (0, 255, 0, 255))
        invalid = {**row, "indexed_sha256": "0" * 64}
        with self.assertRaisesRegex(ValueError, "bytes mismatch"):
            resolve_draws([invalid], {"sprites/frame-0": asset}, {"sprite-entry": "sprites.dat"},
                          resources)

    def test_original_arm_low_nibble_and_index_zero_key(self):
        palette = b"\xe0\x07\x1f\xf8" + bytes(28)
        image = arm_indexed(b"\x10", (2, 1), palette, 4)
        self.assertEqual(image.getpixel((0, 0)), (0, 255, 0, 0))
        self.assertEqual(image.getpixel((1, 0)), (255, 0, 255, 255))

    def test_combined_atlas_preserves_existing_tile_and_sprite_alpha(self):
        old = Image.new("RGBA", (34, 34), (5, 6, 7, 255))
        png = io.BytesIO()
        old.save(png, "PNG")
        raw = png.getvalue()
        tile = {"rect": [1, 1, 32, 32], "scale": 4, "logical_size": [8, 8], "pivot": [0, 0]}
        pack = io.BytesIO()
        with ZipFile(pack, "w") as archive:
            archive.writestr("atlas.json", json.dumps(
                {"version": 2, "atlas_sha256": digest(raw), "sprites": {"tile": tile}}))
            archive.writestr("atlas.png", raw)
        sprite = Image.new("RGBA", (4, 4), (255, 0, 255, 0))
        sprite.putpixel((1, 1), (0, 255, 0, 255))
        key = "sprite"
        updated, _ = extend_atlas(pack.getvalue(), {key: sprite}, {
            key: {"logical_size": [4, 4], "pivot": [2, 2]},
        }, True)
        with ZipFile(io.BytesIO(updated)) as archive:
            manifest = json.loads(archive.read("atlas.json"))
            self.assertEqual(manifest["sprites"]["tile"], tile)
            left, top, width, height = manifest["sprites"][key]["rect"]
            with Image.open(io.BytesIO(archive.read("atlas.png"))) as result:
                self.assertEqual(result.crop((0, 0, 34, 34)).tobytes(), old.tobytes())
                cropped = result.crop((left, top, left + width, top + height))
                expected = sprite_texture(sprite, False)
                self.assertEqual(cropped.getchannel("A").tobytes(),
                                 expected.getchannel("A").tobytes())
                self.assertEqual(cropped.crop((0, 0, width, 4)).tobytes(),
                                 expected.crop((0, 0, width, 4)).tobytes())


if __name__ == "__main__":
    unittest.main()
