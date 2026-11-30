"""Validate and compose version 2 texture packs without touching simulation state."""

import argparse
from dataclasses import dataclass
import hashlib
import io
import json
from pathlib import Path
import re
from types import MappingProxyType
from zipfile import ZipFile, BadZipFile

from PIL import Image

MAX_PIXELS = 4096 ** 2
MAX_PNG = 32 * 1024 ** 2
MAX_MANIFEST = 1024 ** 2
ASSET_ID = re.compile(r"[a-z0-9][a-z0-9_./:-]{0,159}")


def unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def integers(value, count):
    if not isinstance(value, list) or len(value) != count or any(
        type(number) is not int for number in value
    ):
        raise ValueError(f"Expected {count} integer fields")
    return tuple(value)


@dataclass(frozen=True)
class Original:
    size: tuple[int, int]
    pivot: tuple[int, int]


@dataclass(frozen=True)
class Region:
    box: tuple[int, int, int, int]
    scale: int


@dataclass(frozen=True)
class TexturePack:
    _atlas: Image.Image
    regions: MappingProxyType

    @classmethod
    def load(cls, path, originals):
        with ZipFile(path) as archive:
            sizes = {item.filename: item.file_size for item in archive.infolist()}
            if len(archive.infolist()) != 2 or sizes.keys() != {"atlas.json", "atlas.png"}:
                raise ValueError("Expected exactly atlas.json and atlas.png")
            if sizes["atlas.json"] > MAX_MANIFEST or sizes["atlas.png"] > MAX_PNG:
                raise ValueError("Pack exceeds size limit")
            manifest = json.loads(archive.read("atlas.json"), object_pairs_hook=unique_keys)
            png = archive.read("atlas.png")

        if not isinstance(manifest, dict) or type(manifest.get("version")) is not int or manifest["version"] != 2:
            raise ValueError("Unsupported pack version")
        if manifest.get("atlas_sha256") != hashlib.sha256(png).hexdigest():
            raise ValueError("Atlas SHA-256 mismatch")
        with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
            width, height = image.size
            if max(width, height) > 4096 or width * height > MAX_PIXELS or image.is_animated:
                raise ValueError("Invalid atlas dimensions or animated PNG")
            image.verify()
        with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
            atlas = image.convert("RGBA")

        sprites = manifest.get("sprites")
        if not isinstance(sprites, dict) or not sprites:
            raise ValueError("Expected a nonempty sprites object")
        regions = {}
        for key, fields in sprites.items():
            if not ASSET_ID.fullmatch(key) or key not in originals or not isinstance(fields, dict):
                raise ValueError(f"Unknown or invalid sprite ID: {key}")
            scale = fields.get("scale")
            if type(scale) is not int or scale not in (2, 4, 8):
                raise ValueError(f"{key}: expected scale 2, 4 or 8")
            logical = integers(fields.get("logical_size"), 2)
            pivot = integers(fields.get("pivot"), 2)
            x, y, w, h = integers(fields.get("rect"), 4)
            if originals[key] != Original(logical, pivot):
                raise ValueError(f"{key}: original dimensions or pivot mismatch")
            if w <= 0 or h <= 0 or (w, h) != tuple(n * scale for n in logical):
                raise ValueError(f"{key}: inconsistent scaled dimensions")
            if x < 0 or y < 0 or x + w > width or y + h > height:
                raise ValueError(f"{key}: rectangle outside atlas")
            regions[key] = Region((x, y, x + w, y + h), scale)
        return cls(atlas, MappingProxyType(regions))

    def replacement(self, key):
        region = self.regions.get(key)
        return self._atlas.crop(region.box) if region else None


@dataclass(frozen=True)
class Draw:
    asset_id: str
    anchor: tuple[int, int]


def compose(size, draws, originals, pack=None, *, density=1, filtered=False):
    """Replay a complete ordered draw list at the chosen output density."""
    if type(density) is not int or not 1 <= density <= 8:
        raise ValueError("Invalid output density")
    target = Image.new("RGBA", tuple(length * density for length in size))
    sampling = Image.Resampling.BILINEAR if filtered else Image.Resampling.NEAREST
    for draw in draws:
        original, metadata = originals[draw.asset_id]
        source = pack.replacement(draw.asset_id) if pack else None
        if source is None:
            source = original
        extent = tuple(length * density for length in metadata.size)
        if source.size != extent:
            source = source.resize(extent, sampling)
        origin = tuple((anchor - pivot) * density for anchor, pivot in zip(draw.anchor, metadata.pivot))
        target.alpha_composite(source, origin)
    return target


def read_originals(path):
    manifest = json.loads(Path(path).read_text(), object_pairs_hook=unique_keys)
    return {
        row["id"]: Original(integers(row["logical_size"], 2), integers(row["pivot"], 2))
        for row in manifest["assets"] if row["pivot"] is not None
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("original_manifest", type=Path)
    args = parser.parse_args()
    try:
        pack = TexturePack.load(args.pack, read_originals(args.original_manifest))
    except (ValueError, OSError, BadZipFile, KeyError, RuntimeError, SyntaxError,
            Image.DecompressionBombError) as error:
        parser.exit(1, f"Invalid texture pack: {error}\n")
    print(f"Validated {len(pack.regions)} replacement regions")


if __name__ == "__main__":
    main()
