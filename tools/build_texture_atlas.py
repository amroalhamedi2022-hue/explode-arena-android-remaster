#!/usr/bin/env python3
"""Package high-resolution RGBA PNGs as a texture atlas and JSON metrics.

Input filenames become sprite IDs. All images share one integer pixels-per-unit
scale. The output ZIP contains atlas.png and atlas.json. Sprite rectangles are
in atlas pixels with a top-left origin. Logical sizes are source pixels divided
by the scale. A one-pixel extruded border protects linear sampling when the
renderer uses clamp-to-edge without mipmaps.
"""

import argparse
import io
import json
import os
import tempfile
from pathlib import Path
from zipfile import ZipFile, ZipInfo

from PIL import Image


def place_sprites(source: Path, scale: int, limit: int):
    paths = sorted(source.glob("*.png"))
    if not paths:
        raise ValueError("Input directory must contain at least one PNG")

    x = y = row_height = width = 0
    sprites = {}
    for path in paths:
        with Image.open(path, formats=["PNG"]) as image:
            w, h = image.size
            if image.is_animated:
                raise ValueError(f"{path.name}: use one PNG per animation frame")
            if w % scale or h % scale:
                raise ValueError(f"{path.name}: dimensions must divide evenly by scale {scale}")
            padded_width, padded_height = w + 2, h + 2
            if padded_width > limit or padded_height > limit:
                raise ValueError(f"{path.name}: padded dimensions exceed atlas limit {limit}")
            if x + padded_width > limit:
                x = 0
                y += row_height
                row_height = 0
            if y + padded_height > limit:
                raise ValueError(f"{path.name}: sprites exceed the {limit}×{limit} atlas limit")
            pixels = image.convert("RGBA")

        sprites[path.stem] = (x + 1, y + 1, pixels)
        x += padded_width
        width = max(width, x)
        row_height = max(row_height, padded_height)

    return sprites, width, y + row_height


def paste_with_border(atlas: Image.Image, image: Image.Image, x: int, y: int) -> None:
    w, h = image.size
    # Build borders from actual edge pixels, including alpha and all four corners.
    atlas.paste(image, (x, y))
    atlas.paste(image.crop((0, 0, 1, h)), (x - 1, y))
    atlas.paste(image.crop((w - 1, 0, w, h)), (x + w, y))
    # Top and bottom rows copy the side padding already present in the atlas.
    atlas.paste(atlas.crop((x - 1, y, x + w + 1, y + 1)), (x - 1, y - 1))
    atlas.paste(atlas.crop((x - 1, y + h - 1, x + w + 1, y + h)), (x - 1, y + h))


def build_atlas(source: Path, output: Path, scale: int, limit: int) -> int:
    sprites, width, height = place_sprites(source, scale, limit)
    atlas = Image.new("RGBA", (width, height))
    manifest = {"version": 1, "width": width, "height": height, "scale": scale, "sprites": {}}
    for key, (x, y, pixels) in sprites.items():
        paste_with_border(atlas, pixels, x, y)
        w, h = pixels.size
        manifest["sprites"][key] = {
            "x": x, "y": y, "width": w, "height": h,
            "logical_width": w // scale, "logical_height": h // scale,
        }

    png = io.BytesIO()
    atlas.save(png, format="PNG")
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix=".atlas-", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with ZipFile(temporary, "w") as archive:
            # Explicit ZIP entries remove build timestamps from the output.
            for name, data in (
                ("atlas.png", png.getvalue()),
                ("atlas.json", json.dumps(manifest, indent=2) + "\n"),
            ):
                archive.writestr(ZipInfo(name), data)
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    return len(sprites)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Directory of user-supplied PNG sprites")
    parser.add_argument("output", type=Path, help="Output .zip containing atlas.png and atlas.json")
    parser.add_argument("--scale", type=int, required=True, help="High-resolution pixels per logical pixel")
    parser.add_argument("--max-size", type=int, default=2048, help="Maximum atlas width and height")
    args = parser.parse_args()
    if args.scale < 1:
        parser.error("--scale must be positive")
    if not 3 <= args.max_size <= 4096:
        parser.error("--max-size must be between 3 and 4096")
    if args.output.suffix.lower() != ".zip":
        parser.error("output path must end in .zip")
    try:
        count = build_atlas(args.source, args.output, args.scale, args.max_size)
    except (ValueError, OSError, Image.DecompressionBombError) as error:
        parser.exit(1, f"Atlas creation failed: {error}\n")
    print(f"Packed {count} sprites into {args.output}")


if __name__ == "__main__":
    main()
