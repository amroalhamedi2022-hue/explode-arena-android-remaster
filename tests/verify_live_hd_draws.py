"""Validate private EKA2L1 draw samples against Checkpoint 04 and its v2 atlas."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import io
import json
from pathlib import Path
from zipfile import ZipFile


def digest(hex_data):
    return sha256(bytes.fromhex(hex_data)).hexdigest()


def verify(log, checkpoint):
    with ZipFile(checkpoint) as bundle:
        mapping = json.loads(bundle.read("draw_mapping.json"))
        if mapping["blit_contract"] != "ea-arm-indexed-v1":
            raise ValueError("Expected original ARM checkpoint")
        with ZipFile(io.BytesIO(bundle.read("tiles_4x_reference.zip"))) as textures:
            assets = json.loads(textures.read("atlas.json"))["sprites"]
    bindings = defaultdict(set)
    for row in mapping["samples"]:
        if row["status"] == "source_and_palette_match" and row["asset_id"] in assets:
            key = (row["bpp"], *row["size"], row["indexed_sha256"], row["palette_sha256"])
            bindings[key].add(row["asset_id"])
    counts = Counter()
    matches = Counter()
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines():
        if "EA_DRAW " not in line:
            continue
        _, mode, _, width, height, _, pixels, colors = line.split("EA_DRAW ", 1)[1].split()
        width, height = int(width), int(height)
        bpp = 4 if mode.startswith("tile-") else 8
        if len(pixels) != 2 * ((width * height * bpp + 7) // 8) or len(colors) != 4 * (1 << bpp):
            raise ValueError(f"Unexpected source size for {mode}")
        candidates = bindings[bpp, width, height, digest(pixels), digest(colors)]
        counts[mode] += 1
        if len(candidates) == 1:
            matches[mode] += 1
    if not matches:
        raise ValueError("No uniquely identified live HD draws")
    return {mode: {"captured": count, "unique_atlas_match": matches[mode]}
            for mode, count in sorted(counts.items())}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("checkpoint", type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(args.log, args.checkpoint), indent=2))
