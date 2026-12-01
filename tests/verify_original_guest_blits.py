"""Opt-in verifier for the user's installed E32 game and private 4x checkpoint.

Usage: python tests/verify_original_guest_blits.py GAME.app CHECKPOINT.zip REFERENCES.zip
Requires Unicorn and Pillow. Original executable and resource bytes stay local.
"""

import hashlib
import io
import json
from pathlib import Path
import struct
from random import Random
import sys
from zipfile import ZipFile

from PIL import Image
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
from unicorn.arm_const import (
    UC_ARM_REG_LR,
    UC_ARM_REG_PC,
    UC_ARM_REG_R0,
    UC_ARM_REG_R1,
    UC_ARM_REG_R2,
    UC_ARM_REG_R3,
    UC_ARM_REG_SP,
)

GAME_SHA256 = "0f08f8580b76cadd21cb70a5fac72f62465f263cfed29c9481911ab2ade1a6a3"
STRIDE = 384
DEST, SOURCE, PALETTE, STACK, RETURN = 0x20000000, 0x30000000, 0x30010000, 0x40000000, 0x50000000
OPAQUE_TILE = 0x1002C0C0
KEYED_TILES = (0x1002C58C, 0x1002C614)
KEYED_SPRITES = (0x1002CB30, 0x1002D050)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def guest(app):
    if sha(app) != GAME_SHA256:
        raise ValueError("Unexpected original game revision")
    size, = struct.unpack_from("<I", app, 0x30)
    base, = struct.unpack_from("<I", app, 0x4C)
    offset, = struct.unpack_from("<I", app, 0x64)
    vm = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    vm.mem_map(base, (size + 4095) & ~4095)
    vm.mem_write(base, app[offset:offset + size])
    for address, length in ((DEST, 0x20000), (SOURCE, 0x10000), (PALETTE, 0x1000),
                            (STACK, 0x10000), (RETURN, 0x1000)):
        vm.mem_map(address, length)
    return vm


def execute(vm, address, pixels, palette, width, height, base_color, skip=0):
    vm.mem_write(DEST, struct.pack("<H", base_color) * (STRIDE // 2 * height))
    vm.mem_write(SOURCE, pixels)
    vm.mem_write(PALETTE, palette)
    sp = STACK + 0x8000
    vm.mem_write(sp, struct.pack("<II", width // 8, skip))
    for register, value in ((UC_ARM_REG_R0, DEST), (UC_ARM_REG_R1, SOURCE),
                            (UC_ARM_REG_R2, PALETTE), (UC_ARM_REG_R3, height),
                            (UC_ARM_REG_SP, sp), (UC_ARM_REG_LR, RETURN)):
        vm.reg_write(register, value)
    vm.emu_start(address, RETURN, count=300000)
    if vm.reg_read(UC_ARM_REG_PC) != RETURN:
        raise RuntimeError("Original routine did not return")
    return [
        color for y in range(height)
        for color in struct.unpack(f"<{width}H", vm.mem_read(DEST + y * STRIDE, 2 * width))
    ]


def rgb(color):
    return ((color >> 11) * 255 // 31, ((color >> 5) & 63) * 255 // 63,
            (color & 31) * 255 // 31)


def check_stride_and_key(vm):
    # Palette zero is green, and magenta appears at a visible nonzero index.
    colors = [0x07E0, 0xFFFF, 0x1234, 0xF81F, *range(4, 256)]
    clear = 0x6142
    pixels = bytes((0x10, 0x32, 0x54, 0x76)) * 8
    assert execute(vm, OPAQUE_TILE, pixels, struct.pack("<16H", *colors[:16]), 8, 8,
                   clear) == colors[:8] * 8
    for address in KEYED_TILES:
        assert execute(vm, address, pixels, struct.pack("<16H", *colors[:16]), 8, 8,
                       clear) == [clear, *colors[1:8]] * 8
    for address in KEYED_SPRITES:
        padded = bytes(range(8)) + bytes(8) + bytes(range(8, 16)) + bytes(8)
        assert execute(vm, address, padded, struct.pack("<256H", *colors), 8, 2,
                       clear, skip=8) == [clear, *colors[1:16]]


def check_blending(vm):
    rng = Random(2026)
    mixes = (
        (0x1002C69C, lambda s, d: (3 * s + d) // 4),
        (0x1002C790, lambda s, d: (s + d) // 2),
        (0x1002C86C, lambda s, d: (s + 3 * d) // 4),
        (0x1002C960, lambda s, d: min(31, s + d)),
        (0x1002CA54, lambda s, d: max(0, d - s)),
    )
    sprite_mixes = tuple(
        (address, mixes[index][1])
        for address, index in ((0x1002D100, 2), (0x1002D1C4, 1), (0x1002D27C, 0),
                               (0x1002D340, 3), (0x1002D404, 4))
    ) + ((0x1002D4C8, lambda s, d: 3 * d // 4),)
    cases = 0
    for _ in range(64):
        colors = [rng.randrange(65536) for _ in range(16)]
        background = rng.randrange(65536)
        indices = [rng.randrange(16) for _ in range(64)]
        packed = bytes(indices[i] | indices[i + 1] << 4 for i in range(0, 64, 2))
        palette = struct.pack("<16H", *colors)
        for address, mix in mixes:
            expected = [
                sum(mix((colors[index] >> shift) & 31, (background >> shift) & 31) << shift
                    for shift in (0, 6, 11)) if index else background
                for index in indices
            ]
            assert execute(vm, address, packed, palette, 8, 8, background) == expected
            cases += 1
        colors = [rng.randrange(65536) for _ in range(256)]
        pixels = bytes([0, *[rng.randrange(256) for _ in range(63)]])
        palette = struct.pack("<256H", *colors)
        for address, mix in sprite_mixes:
            expected = [
                sum(mix((colors[index] >> shift) & 31, (background >> shift) & 31) << shift
                    for shift in (0, 6, 11)) if index else background
                for index in pixels
            ]
            assert execute(vm, address, pixels, palette, 8, 8, background) == expected
            cases += 1
    print(f"PASS {cases} original ARM blend cases across 11 keyed tile/sprite modes")


def verify(app_path, checkpoint_path, references_path):
    vm = guest(app_path.read_bytes())
    check_stride_and_key(vm)
    check_blending(vm)
    with ZipFile(checkpoint_path) as checkpoint, ZipFile(references_path) as references:
        mapping = json.loads(checkpoint.read("draw_mapping.json"))
        manifest = json.loads(references.read("manifest.json"))
        assert mapping["archive_sha256"] == manifest["archive_sha256"]
        assets = {asset["id"]: asset for asset in manifest["assets"]}
        sources = {}

        def source(filename):
            if filename not in sources:
                sources[filename] = references.read(f"indexed-sources/{filename}")
            return sources[filename]

        with ZipFile(io.BytesIO(checkpoint.read("tiles_4x_reference.zip"))) as pack:
            regions = json.loads(pack.read("atlas.json"))["sprites"]
            atlas = Image.open(io.BytesIO(pack.read("atlas.png"))).convert("RGBA")

        cases = 0
        for sample in mapping["samples"]:
            if sample["status"] != "source_and_palette_match":
                continue
            asset_id, bpp = sample["asset_id"], sample["bpp"]
            width, height = sample["size"]
            offset = sample["source_offset"]
            raw = source(sample["filename"])[offset:offset + width * height * bpp // 8]
            if bpp == 4:
                binding = assets[asset_id]["palette"]
                palette_file, palette_offset = binding["source"], binding["first_color"] * 2
            else:
                palette_file = sample["palette_source"]
                palette_offset = sample["palette_source_offset"]
            palette = source(palette_file)[palette_offset:palette_offset + 2 * (1 << bpp)]
            assert sha(raw) == sample["indexed_sha256"]
            assert sha(palette) == sample["palette_sha256"]
            used_colors = {color for color, in struct.iter_unpack("<H", palette)}
            clear = next(color for color in range(65536) if color not in used_colors)
            x, y, _, _ = regions[asset_id]["rect"]
            addresses = (OPAQUE_TILE, *KEYED_TILES) if bpp == 4 else KEYED_SPRITES
            for address in addresses:
                result = execute(vm, address, raw, palette, width, height, clear)
                for position, color in enumerate(result):
                    px, py = x + (position % width) * 4, y + (position // width) * 4
                    block = atlas.crop((px, py, px + 4, py + 4))
                    if color == clear:
                        if bpp == 8:
                            assert block.getchannel("A").getextrema() == (0, 0), asset_id
                    else:
                        assert block.tobytes() == bytes((*rgb(color), 255)) * 16, asset_id
                cases += 1
    print(f"PASS original ARM raster and nearest atlas correspondence for {cases} draw cases")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    verify(*(Path(argument) for argument in sys.argv[1:]))
