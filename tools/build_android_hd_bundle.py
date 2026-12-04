"""Compile a validated private checkpoint into the Android host's guarded atlas bundle."""

import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import tempfile
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile, ZipInfo

from PIL import Image

from hd_texture_pack import Original, TexturePack, integers, unique_keys

HEX = re.compile(r"[0-9a-f]{64}")
FILENAME = re.compile(r"[a-z0-9][a-z0-9_.-]{0,79}")


def digest(data):
    return hashlib.sha256(data).digest()


def read_bounded(archive, name, limit):
    members = [item for item in archive.infolist() if item.filename == name]
    if len(members) != 1 or members[0].file_size > limit:
        raise ValueError(f"Invalid member {name}")
    return archive.read(members[0])


def read_json(archive, name, limit):
    return json.loads(read_bounded(archive, name, limit), object_pairs_hook=unique_keys)


def sample_identity(sample):
    file = sample.get("filename")
    offset = sample.get("source_offset")
    bpp = sample.get("bpp")
    size = sample.get("size")
    source_hash = sample.get("indexed_sha256")
    palette_hash = sample.get("palette_sha256")
    if (not isinstance(file, str) or not FILENAME.fullmatch(file)
            or type(offset) is not int or not 0 <= offset <= 2**31 - 1
            or type(bpp) is not int or bpp not in (4, 8)
            or not isinstance(size, list) or len(size) != 2
            or any(type(n) is not int or not 0 < n <= 512 for n in size)
            or (bpp == 4 and size != [8, 8])
            or not all(isinstance(s, str) and HEX.fullmatch(s)
                       for s in (source_hash, palette_hash))):
        return None
    return file, offset, bpp, *size, bytes.fromhex(source_hash), bytes.fromhex(palette_hash)


def apply_artwork(png, regions, verified_artwork, artwork):
    changes = sorted(artwork.regions)
    if not changes:
        raise ValueError("Artwork pack is empty")
    with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
        atlas = image.convert("RGBA")
    for asset_id in changes:
        if asset_id not in verified_artwork:
            raise ValueError(f"No verified runtime binding for artwork: {asset_id}")
        scale = artwork.regions[asset_id].scale
        if scale not in (4, 8):
            raise ValueError(f"Android guarded artwork must use 4× or 8× resolution: {asset_id}")
        x, y, right, bottom = regions[asset_id].box
        texture = artwork.replacement(asset_id)
        if scale == 8:
            texture = texture.resize((right - x, bottom - y), Image.Resampling.LANCZOS)
        atlas.paste(texture, (x, y))
    encoded = io.BytesIO()
    atlas.save(encoded, "PNG")
    png = encoded.getvalue()
    if len(png) > 32 * 1024**2:
        raise ValueError("Artwork makes the guarded atlas exceed the Android size limit")
    return png


def build_bundle(checkpoint_path, references_path, output_path, variant, artwork_path=None):
    if variant not in ("edge_filtered", "reference"):
        raise ValueError(f"Unsupported checkpoint variant {variant}")
    with ZipFile(checkpoint_path) as checkpoint, ZipFile(references_path) as references:
        mapping = read_json(checkpoint, "draw_mapping.json", 8 * 1024**2)
        if mapping.get("blit_contract") != "ea-arm-indexed-v1":
            raise ValueError("Checkpoint lacks the verified original ARM indexed layout")
        manifest = read_json(references, "manifest.json", 12 * 1024**2)
        if (not HEX.fullmatch(mapping["archive_sha256"])
                or mapping["archive_sha256"] != manifest["archive_sha256"]):
            raise ValueError("Archive identity mismatch")
        assets = {asset["id"]: asset for asset in manifest["assets"]}
        entries = {entry["id"]: entry for entry in manifest["entries"]}
        files = {entry["filename"]: entry for entry in entries.values()}
        if len(assets) != len(manifest["assets"]) or len(files) != len(manifest["entries"]):
            raise ValueError("Ambiguous original catalog")
        originals = {
            key: Original(integers(asset["logical_size"], 2), integers(asset["pivot"], 2))
            for key, asset in assets.items() if asset["pivot"] is not None
        }
        packed = read_bounded(checkpoint, f"tiles_4x_{variant}.zip", 36 * 1024**2)
        pack = TexturePack.load(io.BytesIO(packed), originals)
        with ZipFile(io.BytesIO(packed)) as archive:
            png = archive.read("atlas.png")
        with Image.open(io.BytesIO(png), formats=["PNG"]) as image:
            width, height = image.size

        decoded = {}

        def source(file):
            if file not in decoded:
                data = read_bounded(references, f"indexed-sources/{file}", 2 * 1024**2)
                if digest(data).hex() != files[file]["decoded_sha256"]:
                    raise ValueError(f"Decoded source SHA-256 mismatch for {file}")
                decoded[file] = data
            return decoded[file]

        accepted = {}
        rejected = set()
        palettes_for_asset = {}
        for sample in mapping["samples"]:
            identity = sample_identity(sample)
            if identity is None:
                if sample.get("status") == "source_and_palette_match":
                    raise ValueError("Malformed exact-match sample")
                continue
            if sample.get("status") != "source_and_palette_match":
                rejected.add(identity)
                continue
            file, offset, bpp, logical_width, logical_height, source_hash, palette_hash = identity
            asset_id = sample["asset_id"]
            asset = assets[asset_id]
            region = pack.regions.get(asset_id)
            original = originals[asset_id]
            if (region is None or region.scale != 4
                    or original.size != (logical_width, logical_height)
                    or entries[asset["entry_id"]]["filename"] != file
                    or offset != asset["source_offset"]
                    or (bpp == 4 and (original.pivot != (0, 0) or not file.endswith(".brk.dat")))
                    or (bpp == 8 and not file.endswith(".nps.and.dat"))):
                raise ValueError(f"Original identity or atlas region mismatch for {asset_id}")
            if bpp == 4:
                palette = asset["palette"]
                palette_file = palette["source"]
                first = palette["first_color"] * 2
                if palette["color_count"] != 16:
                    raise ValueError(f"Palette geometry mismatch for {asset_id}")
            else:
                palette_file = sample["palette_source"]
                first = sample["palette_source_offset"]
            if type(first) is not int or first < 0:
                raise ValueError(f"Invalid palette offset for {asset_id}")
            indexed_size = (logical_width * logical_height * bpp + 7) // 8
            palette_size = 2 * (1 << bpp)
            source_bytes = source(file)[offset:offset + indexed_size]
            palette_bytes = source(palette_file)[first:first + palette_size]
            if (len(source_bytes) != indexed_size or len(palette_bytes) != palette_size
                    or digest(source_bytes) != source_hash or digest(palette_bytes) != palette_hash):
                raise ValueError(f"Observed source or palette SHA-256 mismatch for {asset_id}")
            if identity in accepted and accepted[identity] != asset_id:
                rejected.add(identity)
            accepted[identity] = asset_id
            palettes_for_asset.setdefault(asset_id, set()).add(palette_hash)

        verified_ids = {
            identity: asset_id for identity, asset_id in accepted.items()
            if identity not in rejected and len(palettes_for_asset[asset_id]) == 1
        }
        bindings = {identity: pack.regions[asset_id] for identity, asset_id in verified_ids.items()}
        if artwork_path is not None:
            artwork = TexturePack.load(artwork_path, originals)
            png = apply_artwork(png, pack.regions, set(verified_ids.values()), artwork)
        if not 0 < len(bindings) <= 16384:
            raise ValueError("Unsupported number of verified bindings")
        catalog = io.BytesIO()
        catalog.write(b"EAH2" + bytes.fromhex(mapping["archive_sha256"]) + digest(png))
        catalog.write(struct.pack(">HHI", width, height, len(bindings)))
        for (file, offset, bpp, logical_width, logical_height, source_hash, palette_hash), region in sorted(bindings.items()):
            encoded = file.encode("ascii")  # ASCII is identical to Java modified UTF-8 here.
            catalog.write(struct.pack(">H", len(encoded)) + encoded)
            catalog.write(struct.pack(">IBHH", offset, bpp, logical_width, logical_height))
            catalog.write(source_hash + palette_hash)
            catalog.write(struct.pack(">HH", *region.box[:2]))

    output_path = Path(output_path)
    with tempfile.NamedTemporaryFile(dir=output_path.parent, delete=False) as temporary:
        temporary_path = Path(temporary.name)
    try:
        with ZipFile(temporary_path, "w", compression=ZIP_DEFLATED) as bundle:
            bundle.writestr(ZipInfo("catalog.eah2"), catalog.getvalue(), compress_type=ZIP_DEFLATED)
            bundle.writestr(ZipInfo("atlas.png"), png)
        os.replace(temporary_path, output_path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return len(bindings)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("references", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--variant", choices=["edge_filtered", "reference"], default="edge_filtered")
    parser.add_argument("--artwork", type=Path, help="Optional v2 ZIP of individual 4× or 8× replacements")
    args = parser.parse_args()
    try:
        if args.output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
            raise ValueError("Guarded bundles must stay outside the public repository")
        count = build_bundle(args.checkpoint, args.references, args.output, args.variant, args.artwork)
    except (OSError, ValueError, KeyError, TypeError, BadZipFile) as error:
        parser.exit(1, f"Cannot build verified HD bundle: {error}\n")
    print(f"Verified {count} exact indexed bindings for the Android host.")


if __name__ == "__main__":
    main()
