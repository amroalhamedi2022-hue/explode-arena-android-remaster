"""Decode the existing private Explode Arena PAK inventory and export visual references."""

import argparse
import io
import json
from pathlib import Path
import re
import struct
import subprocess
import tempfile
import wave
from zipfile import ZIP_DEFLATED, ZipFile

from PIL import Image

from ea_lzari import decode as decode_lzari
from export_hd_inventory import digest, export, write_json

UNMASK = bytes(value ^ 0xAA for value in range(256))
FRAME = struct.Struct("<HHIHHHBBI")
MAX_RESOURCE = 16 * 1024 ** 2


def filename_key(name):
    return (0x12345678 + sum(
        (position * byte) << (8 * (position % 4))
        for position, byte in enumerate(name.encode("ascii"))
    )) & 0xFFFFFFFF


def filename_lookup():
    names = """
    loading.pic waiting.pic mask1.raw soundtrack.mod menu_move.wav menu_select.wav
    menu_abort.wav bomb_explode1.wav bomb_explode2.wav bomb_place.wav bonus.wav
    hero_respawn.wav girl_death.wav fatman_death.wav skater_death.wav worker_death.wav
    key_collect.wav door_open.wav alien_death.wav
    """.split()
    names += ["explode.nps", *("explode.nps.an" + suffix + ".dat" for suffix in "dhs"),
              "explodearena.lvltypes.dat", "explodearena.npp", "menu.npp", "menu.nps",
              *("menu.nps.an" + suffix + ".dat" for suffix in "dhs")]
    for root, count in (("explodearena", 41), ("menu", 21)):
        names.extend(root + suffix for suffix in (".pals.dat", ".brk.dat", ".brk.pals.dat"))
        names.extend(f"{root}.lvl{index:03d}.dat" for index in range(count))
    keys = {f"pak:key-{filename_key(name):08x}": name for name in names}
    if len(keys) != len(names):
        raise ValueError("Filename key collision")
    return keys


def decode_imp(stream, expected, unimp, directory):
    if len(stream) < 42 or stream[:4] != b"IMP\n" or struct.unpack_from("<I", stream, 8)[0] != 1:
        raise ValueError("Expected single-member IMP archive")
    with tempfile.TemporaryDirectory(dir=directory) as work:
        root = Path(work)
        archive = root / "payload.imp"
        archive.write_bytes(stream)
        result = subprocess.run([unimp, "-j", archive.name], cwd=root, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=15, check=True)
        log = (result.stdout + result.stderr).lower()
        if b"crc error" in log or b"crc mismatch" in log or b"failed" in log:
            raise ValueError("UnIMP reported an extraction error")
        members = [member for member in root.iterdir() if member != archive]
        if (len(members) != 1 or members[0].is_symlink() or not members[0].is_file()
                or members[0].name != "data1.tmp" or members[0].stat().st_size != expected):
            raise ValueError("Unexpected IMP output member or length")
        return members[0].read_bytes()


def identify(name, data):
    if name.endswith(".wav"):
        with wave.open(io.BytesIO(data)) as audio:
            frames = audio.getnframes()
            if len(audio.readframes(frames)) != frames * audio.getsampwidth() * audio.getnchannels():
                raise ValueError("Truncated PCM data")
        if struct.unpack_from("<I", data, 4)[0] + 8 != len(data):
            raise ValueError("RIFF length mismatch")
        return "RIFF/WAVE PCM", "PCM header and sample length checked"
    if name.endswith(".mod"):
        if data[1080:1084] != b"6CHN":
            raise ValueError("Unexpected ProTracker signature")
        return "ProTracker MOD (6 channels)", "signature checked"
    suffixes = {
        ".pic": "PIC indexed picture", ".raw": "RAW transition mask",
        ".and.dat": "NPS indexed frame data", ".anh.dat": "NPS frame headers",
        ".ans.dat": "NPS sequence data", ".pals.dat": "RGB565 palette data",
        ".brk.pals.dat": "BRK tile palette selectors", ".brk.dat": "BRK packed indexed tiles",
        ".npp": "NPP tables", ".nps": "NPS tables", ".lvltypes.dat": "LVL type table",
    }
    if re.search(r"\.lvl\d{3}\.dat$", name):
        start = 0x80 if name.startswith("explodearena.") else 0x18
        count, = struct.unpack_from("<I", data, start)
        offsets = checked_offsets(data, start + 4, count, len(data))
        if offsets[0] < start + 4 + 4 * count:
            raise ValueError("LVL section overlaps its table")
        return "LVL scene data", "section table bounds and order checked"
    if name.endswith(".nps"):
        extent, count = struct.unpack_from("<II", data)
        offsets = checked_offsets(data, 8, count, extent)
        if offsets[0] != 0 or extent + 8 + count * 4 > len(data):
            raise ValueError("NPS table outside resource")
        return "NPS tables", "group table bounds and order checked"
    for suffix in sorted(suffixes, key=len, reverse=True):
        if name.endswith(suffix):
            return suffixes[suffix], "decompressed length checked"
    raise ValueError("Unknown resource format")


def checked_offsets(data, start, count, limit):
    if not 0 < count <= (len(data) - start) // 4:
        raise ValueError("Invalid offset table length")
    offsets = struct.unpack_from(f"<{count}I", data, start)
    if tuple(sorted(set(offsets))) != offsets or offsets[-1] >= limit:
        raise ValueError("Invalid offset table values")
    return offsets


def rgb565(data):
    return tuple(
        (red * 255 // 31, green * 255 // 63, blue * 255 // 31,
         0 if value == 0xF81F else 255)
        for value, in struct.iter_unpack("<H", data)
        for red, green, blue in [(value >> 11, (value >> 5) & 63, value & 31)]
    )


def indexed(data, size, colors):
    if len(data) != size[0] * size[1] or max(data, default=0) >= len(colors):
        raise ValueError("Indexed image has invalid dimensions or palette index")
    lookup = tuple(bytes(color) for color in colors)
    return Image.frombytes("RGBA", size, b"".join(lookup[pixel] for pixel in data))


def sprite_category(root, group):
    if root == "menu":
        return "menus"
    if group in {*range(0, 3), *range(5, 27), 53, 61, 62, *range(70, 74)}:
        return "characters"
    if group in {3, 4, 30, 34, *range(46, 53)}:
        return "explosions"
    if group in {39, 63}:
        return "bombs"
    if group in {28, 33, 35, 36, 37, 40, 41, 42, 44, 45}:
        return "power-ups"
    if group in {54, 55, 56, 57, 58, 60, 64, 65}:
        return "hud"
    if group in {66, 67}:
        return "fonts"
    return "objects"


def export_visuals(resources, root):
    rows = []
    palette_data = {}

    def add(name, suffix, image, category, palette, pivot=None,
            pixel_format="indexed RGB565", **metadata):
        key = f"{name}/{suffix}"
        relative = "png/" + key.replace("/", "-") + ".png"
        image.save(root / relative)
        rows.append({"id": key, "entry_filename": name, "png": relative,
                     "format": pixel_format, "palette": palette, "pivot": pivot,
                     "category": category, **metadata})

    for name in ("loading.pic", "waiting.pic"):
        data = resources[name]
        palette_data[name] = list(rgb565(data[:512]))
        size = struct.unpack_from("<HH", data, 512)
        add(name, "image", indexed(data[516:], size, palette_data[name]), "menus", name, [0, 0])

    mask = resources["mask1.raw"]
    if len(mask) != 192 * 224:
        raise ValueError("RAW mask does not match guarded frame dimensions")
    add("mask1.raw", "guarded-mask", Image.frombytes("L", (192, 224), mask).convert("RGBA"),
        "backgrounds", None, pixel_format="8-bit grayscale mask", source_offset=0,
        sample_range=[min(mask), max(mask)], interpretation="stride inferred from guarded frame "
        "dimensions and confirmed by an aligned image preview")

    for root_name in ("explodearena", "menu"):
        name = root_name + ".pals.dat"
        data = resources[name]
        if not data or len(data) % 512:
            raise ValueError(f"{name}: expected complete 256-color banks")
        palette_data[name] = list(rgb565(data))
        tile_name = root_name + ".brk.dat"
        selector_name = root_name + ".brk.pals.dat"
        raw = resources[tile_name]
        selectors = resources[selector_name]
        count, trailing = divmod(len(raw), 32)
        if trailing or len(selectors) not in (count, count + 2) or any(selectors[count:]):
            raise ValueError(f"{tile_name}: invalid tile/selector count")
        for slot, selector in enumerate(selectors[:count]):
            bank = selector & 0x7F
            tile = raw[slot * 32:(slot + 1) * 32]
            pixels = bytes(nibble for pair in tile for nibble in (pair >> 4, pair & 15))
            colors = palette_data[name][bank * 16:(bank + 1) * 16]
            add(tile_name, f"tile-{slot:04d}", indexed(pixels, (8, 8), colors),
                "terrain" if root_name == "explodearena" else "menus",
                {"source": name, "first_color": bank * 16, "color_count": 16}, [0, 0],
                source_offset=slot * 32, palette_selector=selector, tile_index=slot,
                palette_selector_source=selector_name)

    for sprite_root, palette_root in (("explode", "explodearena"), ("menu", "menu")):
        stem = sprite_root + ".nps"
        name = stem + ".and.dat"
        header_name = stem + ".anh.dat"
        headers = resources[header_name]
        pixels = resources[name]
        palette_name = palette_root + ".pals.dat"
        if len(headers) % FRAME.size:
            raise ValueError(f"{header_name}: truncated frame group")
        offset = 0
        for group, record in enumerate(FRAME.iter_unpack(headers)):
            stride, count, header_word, mode, x, y, width, height, reserved = record
            if not count or not stride or stride != width * height or offset + count * stride > len(pixels):
                raise ValueError(f"{header_name}: invalid group {group}")
            for frame in range(count):
                frame_id = f"group-{group:03d}/frame-{frame:03d}"
                raw = pixels[offset:offset + stride]
                add(name, frame_id, indexed(raw, (width, height), palette_data[palette_name][:256]),
                    sprite_category(sprite_root, group),
                    {"source": palette_name, "first_color": 0, "color_count": 256,
                     "binding": "bank-zero reference"},
                    [x, y], animation_group=f"{stem}/group-{group:03d}", frame_index=frame,
                    duration_ms=None, source_offset=offset, header_source=header_name,
                    header_offset=group * FRAME.size, header_mode=mode, header_word=header_word,
                    header_reserved=reserved)
                offset += stride
        if offset != len(pixels):
            raise ValueError(f"{name}: unused frame payload")
    return rows, palette_data


def run(inventory, work, unimp):
    if work.exists() or work.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Private output must be a new directory outside the repository")
    index = json.loads(inventory.read_text(encoding="utf-8"))
    pak_path = inventory.with_name("data.pak")
    archive = pak_path.read_bytes()
    if digest(archive) != index["archive_sha256"]:
        raise ValueError("Archive hash differs from prior inventory")
    unimp = unimp.resolve(strict=True)
    names = filename_lookup()
    if {row["id"] for row in index["entries"]} != set(names):
        raise ValueError("Archive keys differ from recovered filename set")
    work.mkdir(mode=0o700)
    (work / "decoded").mkdir()
    (work / "png").mkdir()
    resources, records, failures = {}, [], []
    for original in index["entries"]:
        name = names[original["id"]]
        offset, size = original["offset"], original["size"]
        raw = archive[offset:offset + size]
        expected = original["declared_decoded_bytes"]
        codec = {2: "LZARI", 3: "IMP"}[original["compression_tag"]]
        record = {**original, "filename": name, "compression": codec,
                  "format": "unverified"}
        records.append(record)
        try:
            if len(raw) != size or digest(raw) != original["sha256"] or not 0 < expected <= MAX_RESOURCE:
                raise ValueError("Invalid stored hash, offset or length")
            stream = raw.translate(UNMASK)
            data = (decode_lzari(stream, expected) if codec == "LZARI"
                    else decode_imp(stream, expected, unimp, work))
            if len(data) != expected:
                raise ValueError("Decoded length differs from prior inventory")
            resources[name] = data
            (work / "decoded" / name).write_bytes(data)
            record["decoded_sha256"] = digest(data)
            record["format"], record["validation"] = identify(name, data)
        except (ValueError, OSError, EOFError, struct.error, wave.Error, subprocess.SubprocessError) as error:
            failures.append({"filename": name, "reason": str(error)})
    write_json(work / "resources.json", {"entries": records, "failures": failures})
    if failures:
        raise ValueError(f"{len(failures)} resource failures, see private resources.json")
    assets, palettes = export_visuals(resources, work)
    evidence = work / "evidence.json"
    write_json(evidence, {"entries": records, "assets": assets, "archive_sha256": digest(archive)})
    handoff = work / "handoff"
    export(pak_path, evidence, handoff)
    write_json(handoff / "palettes.json", palettes)
    source_directory = handoff / "indexed-sources"
    source_directory.mkdir()
    for name, data in resources.items():
        if not name.endswith((".wav", ".mod")):
            (source_directory / name).write_bytes(data)
    validation_path = handoff / "validation.json"
    validation = json.loads(validation_path.read_text())
    validation.update(archive_entry_coverage_independently_verified=True,
                      resource_failures=failures, decoded_resources=len(resources),
                      limitations=[
                          "NPS reference PNGs use bank zero. Runtime palette routing is unverified.",
                          "NPS scripts and LVL scene data are retained as decoded resources. "
                          "Their render ordering, timing and composite layouts are unverified.",
                          "NPP table semantics and the runtime mask sampling path are unverified.",
                          "BRK palette selector high-bit semantics are unverified.",
                      ])
    write_json(validation_path, validation)
    with ZipFile(work / "explode-arena-visual-references.zip", "w", compression=ZIP_DEFLATED) as bundle:
        for path in sorted(handoff.rglob("*")):
            if path.is_file():
                bundle.write(path, path.relative_to(handoff))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_inventory", type=Path)
    parser.add_argument("private_output", type=Path)
    parser.add_argument("--unimp", type=Path, required=True)
    args = parser.parse_args()
    try:
        run(args.private_inventory, args.private_output, args.unimp)
    except (ValueError, OSError, LookupError, struct.error) as error:
        parser.exit(1, f"Asset decoding failed: {error}\n")
