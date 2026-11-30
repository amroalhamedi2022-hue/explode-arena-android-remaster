import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from zipfile import ZipFile

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from export_hd_inventory import export
from hd_texture_pack import Draw, TexturePack, compose, read_originals
from pack_hd_textures import build


def fixture(root):
    pak = b"synthetic tile" + b"synthetic sprite frames"
    (root / "data.pak").write_bytes(pak)
    Image.new("RGBA", (2, 2), "blue").save(root / "tile.png")
    Image.new("RGBA", (1, 1), "yellow").save(root / "actor.png")
    sheet = Image.new("P", (6, 4), 0)
    sheet.putpalette([0, 0, 0, 255, 0, 0, 0, 255, 0] + [0] * (256 * 3 - 9))
    sheet.putpixel((0, 0), 1)
    sheet.putpixel((2, 0), 2)
    sheet.save(root / "sheet.png", transparency=0)
    Image.new("RGBA", (16, 16), "blue").save(root / "tile-hd.png")
    evidence = {
        "archive_sha256": hashlib.sha256(pak).hexdigest(),
        "entries": [
            {"filename": "tile", "offset": 0, "size": 14, "format": "fixture", "compression": "stored"},
            {"filename": "actor", "offset": 14, "size": len(pak) - 14,
             "format": "fixture", "compression": "stored"},
        ],
        "assets": [
            {"id": "terrain/tile", "entry_filename": "tile", "png": "tile.png",
             "category": "terrain", "pivot": [0, 0]},
            *[
                {"id": f"actor/{index}", "entry_filename": "actor", "png": "actor.png",
                 "category": "characters", "pivot": [1, 1],
                 "animation_group": "actor", "frame_index": index, "duration_ms": 50}
                for index in (1, 0, 2)
            ],
        ],
    }
    evidence_path = root / "evidence.json"
    evidence_path.write_text(json.dumps(evidence))
    output = root / "export"
    export(root / "data.pak", evidence_path, output)
    recipe = root / "recipe.json"
    recipe.write_text(json.dumps({"sprites": {
        "actor/0": {"png": "sheet.png", "scale": 2, "rect": [0, 0, 2, 2]},
        "actor/1": {"png": "sheet.png", "scale": 4, "rect": [2, 0, 4, 4]},
        "terrain/tile": {"png": "tile-hd.png", "scale": 8},
    }}))
    pack = root / "pack.zip"
    build(recipe, output / "manifest.json", pack)
    return output, recipe, pack


class PipelineTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.output, self.recipe, self.path = fixture(self.root)
        self.metrics = read_originals(self.output / "manifest.json")
        self.pack = TexturePack.load(self.path, self.metrics)

    def test_inventory_and_reproducible_pack(self):
        manifest = json.loads((self.output / "manifest.json").read_text())
        self.assertEqual(len(manifest["entries"]), 2)
        self.assertEqual(len(manifest["assets"]), 4)
        self.assertEqual(len(manifest["unique_visuals"]), 2)
        self.assertIn(["actor/0", "actor/1", "actor/2"],
                      [row["asset_ids"] for row in manifest["unique_visuals"].values()])
        frames = json.loads((self.output / "animations.json").read_text())["actor"]
        self.assertEqual([frame["asset_id"] for frame in frames], ["actor/0", "actor/1", "actor/2"])
        self.assertTrue((self.output / "contact-sheets/characters-1.png").is_file())
        other = self.root / "other.zip"
        build(self.recipe, self.output / "manifest.json", other)
        self.assertEqual(self.path.read_bytes(), other.read_bytes())

    def test_composition_pivot_alpha_order_fallback_and_filter(self):
        originals = {
            key: (Image.new("RGBA", metric.size, "blue" if key.startswith("terrain") else "yellow"),
                  metric)
            for key, metric in self.metrics.items()
        }
        draws = (Draw("terrain/tile", (0, 0)), Draw("actor/0", (1, 1)),
                 Draw("actor/1", (2, 1)), Draw("actor/2", (2, 2)))
        before = compose((2, 2), draws, originals, density=4)
        hd = compose((2, 2), draws, originals, self.pack, density=4)
        self.assertEqual(hd.getpixel((0, 0)), (255, 0, 0, 255))
        self.assertEqual(hd.getpixel((2, 0)), (0, 0, 255, 255))
        self.assertEqual(hd.getpixel((4, 0)), (0, 255, 0, 255))
        self.assertEqual(hd.getpixel((4, 4)), (255, 255, 0, 255))
        filtered = compose((2, 2), draws, originals, self.pack, density=4, filtered=True)
        self.assertNotEqual(filtered.tobytes(), hd.tobytes())
        self.assertEqual(compose((2, 2), draws, originals, density=4).tobytes(), before.tobytes())
        covered = compose((2, 2), (draws[1], draws[0]), originals, self.pack, density=4)
        self.assertEqual(covered.getpixel((0, 0)), (0, 0, 255, 255))
        self.assertEqual(originals["actor/0"][0].getpixel((0, 0)), (255, 255, 0, 255))

    def test_reject_bad_pivot_scale_hash_and_unknown_id(self):
        with ZipFile(self.path) as archive:
            png = archive.read("atlas.png")
            original = archive.read("atlas.json")
        for field, value in [("pivot", [0, 0]), ("scale", 3), ("rect", [-1, 0, 2, 2]),
                             ("logical_size", [2, 1]), ("key", "unknown"), ("hash", "0" * 64)]:
            with self.subTest(field=field):
                metadata = json.loads(original)
                if field == "hash":
                    metadata["atlas_sha256"] = value
                elif field == "key":
                    metadata["sprites"][value] = metadata["sprites"].pop("actor/0")
                else:
                    metadata["sprites"]["actor/0"][field] = value
                broken = self.root / "broken.zip"
                with ZipFile(broken, "w") as archive:
                    archive.writestr("atlas.json", json.dumps(metadata))
                    archive.writestr("atlas.png", png)
                with self.assertRaises(ValueError):
                    TexturePack.load(broken, self.metrics)
                self.assertIn("actor/0", self.pack.regions)

    def test_archive_sha_mismatch_has_no_export(self):
        bad = self.root / "bad.pak"
        bad.write_bytes(b"wrong archive")
        output = self.root / "failed-export"
        with self.assertRaisesRegex(ValueError, "does not match"):
            export(bad, self.root / "evidence.json", output)
        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
