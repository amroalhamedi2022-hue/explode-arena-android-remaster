"""Resolve captured 8bpp palettes and extend a private HD checkpoint."""

import argparse
from collections import defaultdict
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image

from build_texture_atlas import paste_with_border
from decode_ea_assets import indexed, rgb565
from hd_texture_pack import unique_keys

RESOURCE_PREFIX = "indexed-sources/"
MATCH = "source_and_palette_match"
PENDING = "source_match_palette_unverified"
VARIANTS = ("tiles_4x_reference.zip", "tiles_4x_edge_filtered.zip")
BLIT_CONTRACT = "ea-arm-indexed-v1"


def digest(data):
    return sha256(data).hexdigest()


def json_member(archive, name):
    return json.loads(archive.read(name), object_pairs_hook=unique_keys)


def locate_palettes(resources, hashes):
    """Search byte-aligned windows, including palettes embedded inside tables."""
    matches = defaultdict(list)
    hashes = {bytes.fromhex(value) for value in hashes}
    if not hashes:
        return matches
    for filename, resource in sorted(resources.items()):
        view = memoryview(resource)
        for offset in range(len(view) - 511):
            signature = sha256(view[offset:offset + 512]).digest()
            if signature in hashes:
                matches[signature.hex()].append((filename, offset))
    return matches


def arm_indexed(payload, size, palette, bpp):
    if bpp == 4:
        payload = bytes(index for pair in payload for index in (pair & 15, pair >> 4))
    colors = [(red, green, blue, 0 if index == 0 else 255)
              for index, (red, green, blue, _) in enumerate(rgb565(palette))]
    return indexed(payload, size, colors)


def tile_images(rows, assets, resources):
    images = {}
    for row in rows:
        if row["status"] != MATCH or row["bpp"] != 4:
            continue
        key = row["asset_id"]
        asset = assets[key]
        file, offset = row["filename"], row["source_offset"]
        binding = asset["palette"]
        first = binding["first_color"] * 2
        source = resources[file][offset:offset + 32]
        palette = resources[binding["source"]][first:first + 32]
        if (row["size"] != [8, 8] or offset < 0 or first < 0 or len(source) != 32
                or len(palette) != 32 or digest(source) != row["indexed_sha256"]
                or digest(palette) != row["palette_sha256"]):
            raise ValueError(f"Invalid exact tile source: {key}")
        if key in images:
            raise ValueError(f"Multiple captured bindings for tile: {key}")
        images[key] = arm_indexed(source, (8, 8), palette, 4)
    return images


def resolve_draws(rows, assets, sources_by_id, resources):
    candidates = [
        row for row in rows
        if row["status"] == PENDING and row["bpp"] == 8 and row.get("asset_id") in assets
    ]
    palettes = locate_palettes(resources, {row["palette_sha256"] for row in candidates})
    promoted = {}
    images = {}
    for row in candidates:
        hits = palettes.get(row["palette_sha256"])
        if not hits:
            continue
        asset_id = row["asset_id"]
        asset = assets[asset_id]
        filename = row["filename"]
        offset = row["source_offset"]
        if (offset < 0 or sources_by_id[asset["entry_id"]] != filename
                or asset["source_offset"] != offset or asset["logical_size"] != row["size"]
                or asset["pivot"] is None):
            raise ValueError(f"Sprite reference geometry mismatch: {asset_id}")
        width, height = row["size"]
        payload = resources[filename][offset:offset + width * height]
        if len(payload) != width * height or digest(payload) != row["indexed_sha256"]:
            raise ValueError(f"Sprite reference bytes mismatch: {asset_id}")
        palette_name, palette_offset = hits[0]
        palette = resources[palette_name][palette_offset:palette_offset + 512]
        if asset_id in promoted:
            raise ValueError(f"Multiple captured bindings for sprite: {asset_id}")
        promoted[asset_id] = {**row, "status": MATCH, "palette_source": palette_name,
                              "palette_source_offset": palette_offset}
        images[asset_id] = arm_indexed(payload, (width, height), palette, 8)
    return promoted, images, palettes


def scale2x(image):
    width, height = image.size
    output = Image.new("RGBA", (2 * width, 2 * height))
    source = image.load()
    for y in range(height):
        for x in range(width):
            center = source[x, y]
            top, bottom = source[x, max(0, y - 1)], source[x, min(height - 1, y + 1)]
            left, right = source[max(0, x - 1), y], source[min(width - 1, x + 1), y]
            colors = (center,) * 4
            if top != bottom and left != right:
                colors = (left if left == top else center, right if right == top else center,
                          left if left == bottom else center, right if right == bottom else center)
            for slot, color in enumerate(colors):
                output.putpixel((2 * x + slot % 2, 2 * y + slot // 2), color)
    return output


def sprite_texture(original, filter_enabled):
    width, height = original.size
    nearest = original.resize((width * 4, height * 4), Image.Resampling.NEAREST)
    if not filter_enabled:
        return nearest
    output = scale2x(scale2x(original))
    for y in range(output.height):
        for x in range(output.width):
            baseline = nearest.getpixel((x, y))
            if (x < 4 or y < 4 or x >= output.width - 4 or y >= output.height - 4
                    or output.getpixel((x, y))[3] != baseline[3]):
                output.putpixel((x, y), baseline)
    return output


def extend_atlas(pack_bytes, images, assets, filter_enabled, tiles=None):
    with ZipFile(io.BytesIO(pack_bytes)) as pack:
        manifest = json_member(pack, "atlas.json")
        png = pack.read("atlas.png")
    if manifest["version"] != 2 or digest(png) != manifest["atlas_sha256"]:
        raise ValueError("Invalid input atlas identity")
    with Image.open(io.BytesIO(png), formats=["PNG"]) as source:
        if max(source.size) > 4096 or source.is_animated:
            raise ValueError("Invalid input atlas geometry")
        atlas = source.convert("RGBA")
    if tiles is not None:
        if set(tiles) != set(manifest["sprites"]):
            raise ValueError("Tile checkpoint does not match the verified source set")
        for key, original in tiles.items():
            left, top, width, height = manifest["sprites"][key]["rect"]
            tile = sprite_texture(original, filter_enabled)
            if tile.size != (width, height):
                raise ValueError(f"Unexpected tile dimensions for {key}")
            # Keep RGB for opaque draws. The live index mask controls keyed draws.
            tile.putalpha(255)
            paste_with_border(atlas, tile, left, top)
    x, y, row_height = 0, atlas.height, 0
    placements = []
    changed = 0
    for key, original in sorted(images.items()):
        if key in manifest["sprites"]:
            raise ValueError(f"Sprite already exists in tile atlas: {key}")
        texture = sprite_texture(original, filter_enabled)
        changed += texture.tobytes() != sprite_texture(original, False).tobytes()
        width, height = texture.size
        if width + 2 > atlas.width:
            raise ValueError("Sprite is wider than the input atlas")
        if x + width + 2 > atlas.width:
            x, y, row_height = 0, y + row_height, 0
        if y + height + 2 > 4096:
            raise ValueError("Combined atlas exceeds texture size limit")
        placements.append((texture, x + 1, y + 1))
        manifest["sprites"][key] = {
            "scale": 4, "logical_size": assets[key]["logical_size"],
            "pivot": assets[key]["pivot"], "rect": [x + 1, y + 1, width, height],
        }
        x += width + 2
        row_height = max(row_height, height + 2)
    output = Image.new("RGBA", (atlas.width, y + row_height))
    output.paste(atlas)
    for texture, left, top in placements:
        paste_with_border(output, texture, left, top)
    image_bytes = io.BytesIO()
    output.save(image_bytes, "PNG")
    png = image_bytes.getvalue()
    manifest["atlas_sha256"] = digest(png)
    packed = io.BytesIO()
    with ZipFile(packed, "w", compression=ZIP_DEFLATED) as pack:
        pack.writestr("atlas.json", json.dumps(manifest, separators=(",", ":")))
        pack.writestr("atlas.png", png)
    return packed.getvalue(), changed


def extend(checkpoint_path, references_path, output_path):
    repo = Path(__file__).resolve().parents[1]
    if output_path.resolve().is_relative_to(repo):
        raise ValueError("Private output must be outside the repository")
    with ZipFile(checkpoint_path) as checkpoint, ZipFile(references_path) as references:
        mapping = json_member(checkpoint, "draw_mapping.json")
        manifest = json_member(references, "manifest.json")
        if mapping["archive_sha256"] != manifest["archive_sha256"]:
            raise ValueError("Checkpoint references a different PAK")
        assets = {asset["id"]: asset for asset in manifest["assets"]}
        entries = {entry["filename"]: entry for entry in manifest["entries"]}
        sources_by_id = {entry["id"]: name for name, entry in entries.items()}
        resources = {}
        for member in references.namelist():
            if member.startswith(RESOURCE_PREFIX) and not member.endswith("/"):
                filename = member.removeprefix(RESOURCE_PREFIX)
                data = references.read(member)
                if digest(data) != entries[filename]["decoded_sha256"]:
                    raise ValueError(f"Resource hash mismatch for {filename}")
                resources[filename] = data
        tiles = tile_images(mapping["samples"], assets, resources)
        promoted, images, palettes = resolve_draws(mapping["samples"], assets, sources_by_id,
                                                    resources)
        mapping["blit_contract"] = BLIT_CONTRACT
        if not promoted:
            raise ValueError("No new sprite palette bindings verified")
        mapping["samples"] = [
            promoted[row["asset_id"]]
            if row.get("asset_id") in promoted
            and row["indexed_sha256"] == promoted[row["asset_id"]]["indexed_sha256"]
            and row["palette_sha256"] == promoted[row["asset_id"]]["palette_sha256"] else row
            for row in mapping["samples"]
        ]
        variants = {}
        archive_data = {}
        for variant in VARIANTS:
            data, changed = extend_atlas(checkpoint.read(variant), images, assets,
                                         variant.endswith("edge_filtered.zip"), tiles)
            archive_data[variant] = data
            variants[variant] = {"sha256": digest(data), "changed_sprites_vs_nearest": changed}

    report = {
        "archive_sha256": mapping["archive_sha256"],
        "verified_sprite_bindings": len(promoted),
        "verified_tile_bindings": len(tiles),
        "blit_contract": BLIT_CONTRACT,
        "palette_source_matches": palettes,
        "variants": variants,
        "unresolved_draws": sum(row["status"] != MATCH for row in mapping["samples"]),
    }
    with output_path.open("xb") as stream, ZipFile(stream, "w", compression=ZIP_DEFLATED) as archive:
        archive.writestr("draw_mapping.json", json.dumps(mapping, separators=(",", ":")))
        archive.writestr("report.json", json.dumps(report, indent=2) + "\n")
        for name, data in archive_data.items():
            archive.writestr(name, data)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("references", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(extend(args.checkpoint, args.references, args.output), indent=2))
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f"Checkpoint extension failed: {error}\n")
