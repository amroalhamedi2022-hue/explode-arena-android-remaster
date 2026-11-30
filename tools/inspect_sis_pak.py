"""Extract and index the Explode Arena EPOC6 SIS payload in private local storage."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import zlib

MAX_BYTES = 64 * 1024 ** 2
MASK = 0xAAAAAAAA


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def extract_pak(sis):
    if len(sis) < 0x64 or struct.unpack_from("<II", sis) != (0x10015B92, 0x10003A12):
        raise ValueError("Expected an EPOC6 Unicode SIS")
    languages, files = struct.unpack_from("<HH", sis, 0x12)
    table = struct.unpack_from("<I", sis, 0x30)[0] + 2 * languages
    if languages != 1 or table < 0x66 or table + files * 48 > len(sis):
        raise ValueError("Unsupported or truncated SIS file table")
    matches = []
    for index in range(files):
        fields = struct.unpack_from("<12I", sis, table + index * 48)
        kind = fields[0]
        if kind != 0:
            raise ValueError("Unexpected SIS file record type")
        name_size, name_offset, size, offset, decoded_size = fields[5:10]
        if name_size % 2 or name_offset + name_size > len(sis) or offset + size > len(sis):
            raise ValueError("Invalid SIS filename or payload range")
        name = sis[name_offset:name_offset + name_size].decode("utf-16le")
        if name.casefold().split("\\")[-1] == "data.pak":
            matches.append((offset, size, decoded_size))
    if len(matches) != 1:
        raise ValueError("Expected exactly one data.pak")
    offset, size, decoded_size = matches[0]
    if not 0 < decoded_size <= MAX_BYTES:
        raise ValueError("Invalid decoded SIS payload size")
    decoder = zlib.decompressobj()
    pak = decoder.decompress(sis[offset:offset + size], decoded_size + 1)
    if len(pak) != decoded_size or not decoder.eof or decoder.unused_data:
        raise ValueError("SIS payload length or compressed stream mismatch")
    return pak


def index_pak(pak):
    if len(pak) < 20 or any(pak[:16]):
        raise ValueError("Unsupported or truncated PAK header")
    count, = struct.unpack_from("<I", pak, 16)
    cursor = 20 + count * 16
    if not count or cursor > len(pak):
        raise ValueError("Invalid PAK index count")
    records = []
    keys = set()
    for index in range(count):
        key, offset, decoded_size, size_type = (
            value ^ MASK for value in struct.unpack_from("<4I", pak, 20 + index * 16)
        )
        compression, size = size_type >> 24, size_type & 0xFFFFFF
        if key in keys or offset != cursor or size < 4 or offset + size > len(pak):
            raise ValueError(f"Invalid PAK record {index}")
        raw = pak[offset:offset + size]
        imp = raw[:4] == b"\xe3\xe7\xfa\xa0"
        if compression not in (2, 3) or (compression == 3) != imp:
            raise ValueError(f"Unexpected PAK compression at record {index}")
        keys.add(key)
        records.append({
            "id": f"pak:key-{key:08x}",
            "filename": None,
            "index": index,
            "offset": offset,
            "size": size,
            "declared_decoded_bytes": decoded_size,
            "format": None,
            "compression": "IMP" if imp else "type 2",
            "compression_tag": compression,
            "sha256": sha256(raw),
        })
        cursor += size
    if cursor != len(pak):
        raise ValueError("Unindexed bytes at end of PAK")
    return records


def write_inventory(sis_path, output):
    if output.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("Private output must be outside the repository")
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    if sis_path.stat().st_size > MAX_BYTES:
        raise ValueError("SIS exceeds input limit")
    sis = sis_path.read_bytes()
    pak = extract_pak(sis)
    records = index_pak(pak)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        private = Path(work) / "inventory"
        private.mkdir(mode=0o700)
        (private / "data.pak").write_bytes(pak)
        (private / "manifest.json").write_text(json.dumps({
            "sis_sha256": sha256(sis),
            "archive_sha256": sha256(pak),
            "archive_bytes": len(pak),
            "entries": records,
            "assets": [],
        }, indent=2) + "\n", encoding="utf-8")
        with (private / "entries.csv").open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
        (private / "validation.json").write_text(json.dumps({
            "entry_count": len(records),
            "compression_counts": dict(Counter(row["compression"] for row in records)),
            "payload_coverage_contiguous": True,
            "unique_entry_keys": True,
            "hashed_payloads": len(records),
            "verified_filenames": 0,
            "decoded_visual_assets": 0,
        }, indent=2) + "\n", encoding="utf-8")
        private.rename(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sis", type=Path)
    parser.add_argument("private_output", type=Path)
    args = parser.parse_args()
    try:
        write_inventory(args.sis, args.private_output)
    except (ValueError, OSError, struct.error, zlib.error) as error:
        parser.exit(1, f"SIS inspection failed: {error}\n")
