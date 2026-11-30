"""Build a deterministic texture pack from PNG files or sheet regions."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import tempfile
from zipfile import ZipFile, ZipInfo

from PIL import Image

from build_texture_atlas import paste_with_border
from hd_texture_pack import TexturePack, integers, read_originals, unique_keys


def build(recipe, manifest, output):
    originals = read_originals(manifest)
    specs = json.loads(recipe.read_text(), object_pairs_hook=unique_keys)["sprites"]
    limit = 4096
    x = y = width = row_height = 0
    placements = []
    sprites = {}
    pixel_count = 0
    root = recipe.resolve().parent
    for key, spec in sorted(specs.items()):
        original = originals[key]
        scale = spec["scale"]
        if type(scale) is not int or scale not in (2, 4, 8):
            raise ValueError(f"{key}: invalid scale")
        path = (root / spec["png"]).resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"{key}: PNG must be inside the recipe directory")
        with Image.open(path, formats=["PNG"]) as image:
            if image.is_animated or max(image.size) > limit:
                raise ValueError(f"{key}: invalid PNG dimensions or animated PNG")
            if "rect" in spec:
                sx, sy, w, h = integers(spec["rect"], 4)
            else:
                sx, sy = 0, 0
                w, h = image.size
            if (w, h) != tuple(n * scale for n in original.size) or min(w, h) <= 0:
                raise ValueError(f"{key}: PNG region does not match original dimensions")
            if min(sx, sy) < 0 or sx + w > image.width or sy + h > image.height:
                raise ValueError(f"{key}: region outside source PNG")
            padded_width, padded_height = w + 2, h + 2
            if max(padded_width, padded_height) > limit:
                raise ValueError(f"{key}: sprite exceeds atlas limit")
            if x + padded_width > limit:
                x = 0
                y += row_height
                row_height = 0
            if y + padded_height > limit:
                raise ValueError("Sprites exceed atlas limit")
            pixel_count += w * h
            if pixel_count > limit ** 2:
                raise ValueError("Sprites exceed pixel budget")
            pixels = image.crop((sx, sy, sx + w, sy + h)).convert("RGBA")
        placements.append((pixels, x + 1, y + 1))
        sprites[key] = {"scale": scale, "logical_size": original.size, "pivot": original.pivot,
                        "rect": [x + 1, y + 1, w, h]}
        x += padded_width
        width = max(width, x)
        row_height = max(row_height, padded_height)
    if not sprites:
        raise ValueError("No replacements selected")
    atlas = Image.new("RGBA", (width, y + row_height))
    for pixels, x, y in placements:
        paste_with_border(atlas, pixels, x, y)
    buffer = io.BytesIO()
    atlas.save(buffer, "PNG")
    png = buffer.getvalue()
    metadata = {"version": 2, "atlas_sha256": hashlib.sha256(png).hexdigest(), "sprites": sprites}
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with ZipFile(temporary, "w") as archive:
            archive.writestr(ZipInfo("atlas.json"), json.dumps(metadata, indent=2) + "\n")
            archive.writestr(ZipInfo("atlas.png"), png)
        TexturePack.load(temporary, originals)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recipe", type=Path)
    parser.add_argument("original_manifest", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        build(args.recipe, args.original_manifest, args.output)
    except (ValueError, OSError, LookupError, TypeError) as error:
        parser.exit(1, f"Pack creation failed: {error}\n")
