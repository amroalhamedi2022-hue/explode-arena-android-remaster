"""Export a private inventory from an authorized archive and decoder evidence."""

import argparse
from collections import defaultdict
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import tempfile

from PIL import Image, ImageDraw

from hd_texture_pack import ASSET_ID, integers, unique_keys

CATEGORIES = ("characters", "objects", "bombs", "explosions", "power-ups", "terrain",
              "menus", "fonts", "hud", "backgrounds", "unclassified")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def archive_entries(pak, evidence):
    entries = {}
    for record in evidence:
        filename = record["filename"]
        offset, size = integers([record["offset"], record["size"]], 2)
        if offset < 0 or size < 0 or offset + size > len(pak):
            raise ValueError(f"Entry outside archive: {filename}")
        if not isinstance(filename, str) or not filename:
            raise ValueError("Expected an entry filename")
        if not all(isinstance(record.get(field), str) and record[field]
                   for field in ("format", "compression")):
            raise ValueError(f"Expected format and compression labels: {filename}")
        key = record.get("id", "pak:" + digest(filename.encode("utf-8")))
        if not isinstance(key, str) or not ASSET_ID.fullmatch(key):
            raise ValueError(f"Invalid archive entry ID: {key}")
        if key in entries:
            raise ValueError(f"Ambiguous duplicate archive filename: {filename}")
        entries[key] = {**record, "id": key, "sha256": digest(pak[offset:offset + size])}
    return entries


def export(pak_path, evidence_path, output):
    evidence = json.loads(evidence_path.read_text(), object_pairs_hook=unique_keys)
    pak = pak_path.read_bytes()
    archive_hash = digest(pak)
    if evidence["archive_sha256"] != archive_hash:
        raise ValueError("Archive does not match decoder evidence")
    entries = archive_entries(pak, evidence["entries"])
    entry_ids = {record["filename"]: key for key, record in entries.items()}
    if len(entry_ids) != len(entries):
        raise ValueError("Duplicate archive filenames")
    root = evidence_path.resolve().parent
    assets = {}
    unique = {}
    groups = defaultdict(list)
    categories = defaultdict(set)
    templates = {"sprites": {}}

    if output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Private export must be outside the repository")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".hd-inventory-") as temporary:
        private = Path(temporary) / "export"
        private.mkdir(mode=0o700)
        (private / "visuals").mkdir()
        (private / "contact-sheets").mkdir()
        for record in evidence["assets"]:
            key = record["id"]
            entry = entry_ids.get(record["entry_filename"])
            category = record["category"]
            if (not ASSET_ID.fullmatch(key) or key in assets or entry not in entries
                    or category not in CATEGORIES):
                raise ValueError(f"Invalid visual reference: {key}")
            png = (root / record["png"]).resolve()
            if not png.is_relative_to(root):
                raise ValueError(f"Image outside evidence directory: {key}")
            with Image.open(png, formats=["PNG"]) as source:
                if source.is_animated or max(source.size) > 4096:
                    raise ValueError(f"Invalid visual dimensions or animated PNG: {key}")
                pixels = source.convert("RGBA")
            width, height = pixels.size
            visual = digest(struct.pack(">II", width, height) + pixels.tobytes())
            image_path = f"visuals/{visual}.png"
            if visual not in unique:
                pixels.save(private / image_path)
                unique[visual] = {"png": image_path, "asset_ids": []}
            unique[visual]["asset_ids"].append(key)
            pivot = record.get("pivot")
            if pivot is not None:
                integers(pivot, 2)
                templates["sprites"][key] = {"png": "", "scale": 4}
            alpha = pixels.getchannel("A").getextrema()
            asset = {field: value for field, value in record.items()
                     if field not in ("png", "entry_filename")}
            asset.update(entry_id=entry, logical_size=[width, height], rgba_sha256=visual,
                         pivot=pivot, transparency=alpha[0] < 255,
                         palette=record.get("palette"),
                         rendering_references=record.get("rendering_references"),
                         animation_group=record.get("animation_group"),
                         frame_index=record.get("frame_index"),
                         duration_ms=record.get("duration_ms"))
            assets[key] = asset
            categories[category].add(visual)
            if asset["animation_group"] is not None:
                if type(asset["frame_index"]) is not int or asset["frame_index"] < 0:
                    raise ValueError(f"Expected a documented frame index: {key}")
                groups[asset["animation_group"]].append(
                    {"asset_id": key, "frame_index": asset["frame_index"],
                     "duration_ms": asset["duration_ms"]})

        for frames in groups.values():
            frames.sort(key=lambda frame: frame["frame_index"])
            if len({frame["frame_index"] for frame in frames}) != len(frames):
                raise ValueError("Duplicate frame index in animation group")
        for category, hashes in sorted(categories.items()):
            hashes = sorted(hashes)
            for start in range(0, len(hashes), 64):
                page = hashes[start:start + 64]
                sheet = Image.new("RGBA", (768, ((len(page) + 7) // 8) * 106), "#34343a")
                labels = ImageDraw.Draw(sheet)
                for index, visual in enumerate(page):
                    with Image.open(private / unique[visual]["png"]) as image:
                        image.thumbnail((88, 84), Image.Resampling.NEAREST)
                        x, y = index % 8 * 96, index // 8 * 106
                        sheet.alpha_composite(image, (x + 4, y + 4))
                    labels.text((x + 4, y + 88), visual[:12], fill="white")
                sheet.save(private / "contact-sheets" / f"{category}-{start // 64 + 1}.png")

        rows = sorted(assets.values(), key=lambda row: row["id"])
        for visual in unique.values():
            visual["asset_ids"].sort()
        write_json(private / "manifest.json", {
            "archive_sha256": archive_hash, "entries": list(entries.values()),
            "assets": rows, "unique_visuals": unique,
        })
        fields = ["id", "entry_id", "filename", "compression", "entry_sha256",
                  "category", "format", "logical_size", "rgba_sha256",
                  "palette", "transparency", "pivot", "animation_group", "frame_index",
                  "duration_ms", "rendering_references"]
        with (private / "catalog.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
            for row in rows:
                entry = entries[row["entry_id"]]
                values = {**row, "filename": entry["filename"], "compression": entry["compression"],
                          "entry_sha256": entry["sha256"]}
                writer.writerow({
                    field: json.dumps(values[field], ensure_ascii=False)
                    if isinstance(values.get(field), (dict, list, bool)) else values.get(field)
                    for field in fields
                })
        write_json(private / "animations.json", groups)
        write_json(private / "replacement-template.json", templates)
        write_json(private / "validation.json", {
            "archive_sha256_verified": True,
            "evidence_entries": len(entries),
            "entries_without_visual_references": sorted(set(entries) - {
                row["entry_id"] for row in rows}),
            "archive_entry_coverage_independently_verified": False,
            "visual_assets": len(rows),
            "unique_rgba_images": len(unique),
            "unknown_pivots": sum(row["pivot"] is None for row in rows),
            "unknown_palette": sum(row["palette"] is None for row in rows),
            "unknown_rendering_references": sum(row["rendering_references"] is None for row in rows),
            "unknown_animation_frame_durations": sum(
                frame["duration_ms"] is None for frames in groups.values() for frame in frames),
        })
        shutil.copyfile(Path(__file__).resolve().parents[1] / "docs/HD_TEXTURE_PACK.md",
                        private / "HD_TEXTURE_PACK.md")
        os.rename(private, output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data_pak", type=Path)
    parser.add_argument("decoder_evidence", type=Path)
    parser.add_argument("private_output", type=Path)
    args = parser.parse_args()
    try:
        export(args.data_pak, args.decoder_evidence, args.private_output)
    except (ValueError, OSError, LookupError, TypeError, Image.DecompressionBombError) as error:
        parser.exit(1, f"Inventory export failed: {error}\n")
