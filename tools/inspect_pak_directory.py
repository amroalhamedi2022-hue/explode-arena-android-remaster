#!/usr/bin/env python3
"""Read directory metadata from a local data.pak without exporting its contents."""

import argparse
import csv
import struct
import sys
from pathlib import Path


HEADER = struct.Struct("<I")
ENTRY = struct.Struct("<IIII")
COUNT_OFFSET = 0x10
DIRECTORY_MASK = bytes(byte ^ 0xAA for byte in range(256))


def inspect_directory(path: Path, expected_count: int | None):
    with path.open("rb") as archive:
        archive.seek(0, 2)
        archive_size = archive.tell()
        archive.seek(COUNT_OFFSET)
        count_bytes = archive.read(HEADER.size)
        if len(count_bytes) != HEADER.size:
            raise ValueError("Archive header is truncated.")
        (count,) = HEADER.unpack(count_bytes)
        if expected_count is not None and count != expected_count:
            raise ValueError(f"Expected {expected_count} entries, found {count}.")
        directory_end = COUNT_OFFSET + HEADER.size + count * ENTRY.size
        if directory_end > archive_size:
            raise ValueError("Archive directory extends past the end of the file.")

        rows = []
        for index in range(count):
            encoded = archive.read(ENTRY.size)
            if len(encoded) != ENTRY.size:
                raise ValueError(f"Directory record {index} is truncated.")
            name_hash, offset, unpacked_size, flags = ENTRY.unpack(
                encoded.translate(DIRECTORY_MASK)
            )
            packed_size = flags & 0xFFFFFF
            compression_type = flags >> 24
            if offset > archive_size or packed_size > archive_size - offset:
                raise ValueError(f"Entry {index} extends past the end of the file.")
            if packed_size and offset < directory_end:
                raise ValueError(f"Entry {index} overlaps the archive directory.")
            rows.append(
                (index, f"0x{name_hash:08x}", offset, compression_type, packed_size, unpacked_size)
            )
        return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Path to a local data.pak")
    parser.add_argument("--expect-count", type=int, help="Require this many directory records")
    args = parser.parse_args()
    if args.expect_count is not None and args.expect_count < 0:
        parser.error("--expect-count must be nonnegative.")
    try:
        rows = inspect_directory(args.archive, args.expect_count)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("index", "hash", "offset", "compression_type", "packed_size", "unpacked_size"))
    writer.writerows(rows)


if __name__ == "__main__":
    main()
