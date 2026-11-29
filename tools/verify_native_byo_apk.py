#!/usr/bin/env python3
"""Verify a signed, asset-free Android JNI APK before release."""

import argparse
import hashlib
import re
import struct
import subprocess
import sys
from pathlib import Path
from zipfile import BadZipFile, ZipFile

# Android ABI: (ELF class, ELF machine).
NATIVE_ABIS = {"arm64-v8a": (2, 183), "armeabi-v7a": (1, 40)}
SIGNER_DIGEST = re.compile(
    r"^Signer #\d+ certificate SHA-256 digest: ([0-9a-fA-F]{64})\s*$",
    re.MULTILINE,
)


def verify_contents(path: Path, library_name: str) -> None:
    with ZipFile(path) as apk:
        names = apk.namelist()
        entries = set(names)
        if len(entries) != len(names):
            raise ValueError("APK contains duplicate ZIP entries")

        embedded = sorted(
            name for name in names
            if name != "assets/" and name.startswith("assets/")
        )
        if embedded:
            raise ValueError(f"BYO APK must have an empty assets directory: {embedded}")

        required = {"AndroidManifest.xml", "classes.dex"}
        for abi in NATIVE_ABIS:
            required.add(f"lib/{abi}/{library_name}")
        missing = sorted(required - entries)
        if missing:
            raise ValueError(f"Missing APK entries: {missing}")

        with apk.open("AndroidManifest.xml") as manifest:
            if manifest.read(4) != b"\x03\x00\x08\x00":
                raise ValueError("AndroidManifest.xml is not binary Android XML")
        with apk.open("classes.dex") as dex:
            if not re.fullmatch(rb"dex\n[0-9]{3}\x00", dex.read(8)):
                raise ValueError("classes.dex has an invalid DEX header")

        for abi, (elf_class, machine) in NATIVE_ABIS.items():
            with apk.open(f"lib/{abi}/{library_name}") as library:
                header = library.read(64 if elf_class == 2 else 52)
            expected_size = 64 if elf_class == 2 else 52
            if (
                len(header) != expected_size
                or header[:7] != b"\x7fELF" + bytes((elf_class, 1, 1))
                or struct.unpack_from("<HHI", header, 16) != (3, machine, 1)
            ):
                raise ValueError(f"Invalid shared-library ELF header for {abi}")

        corrupt_entry = apk.testzip()
        if corrupt_entry is not None:
            raise ValueError(f"APK ZIP checksum mismatch: {corrupt_entry}")


def verify_signature(path: Path, apksigner: str, expected_digest: str) -> None:
    result = subprocess.run(
        [apksigner, "verify", "--print-certs", str(path.resolve())],
        capture_output=True, text=True, check=False,
    )
    if result.returncode:
        raise ValueError(f"apksigner failed: {(result.stderr or result.stdout).strip()}")
    digests = [digest.lower() for digest in SIGNER_DIGEST.findall(result.stdout)]
    if digests != [expected_digest]:
        raise ValueError(f"Expected one signer with the pinned certificate, found {digests}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--library", default="libexplodevm.so")
    parser.add_argument("--apksigner", default="apksigner", help="Android SDK apksigner path")
    parser.add_argument("--cert-sha256", required=True, help="Pinned release certificate fingerprint")
    args = parser.parse_args()
    digest = args.cert_sha256.replace(":", "").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        parser.error("--cert-sha256 must be a SHA-256 fingerprint")
    if not re.fullmatch(r"lib[A-Za-z0-9_.-]+\.so", args.library):
        parser.error("--library must be a native shared-library filename")

    try:
        verify_signature(args.apk, args.apksigner, digest)
        verify_contents(args.apk, args.library)
        with args.apk.open("rb") as apk:
            apk_digest = hashlib.sha256()
            for chunk in iter(lambda: apk.read(1024 * 1024), b""):
                apk_digest.update(chunk)
    except (OSError, ValueError, BadZipFile) as error:
        print(f"APK validation failed: {error}", file=sys.stderr)
        return 1

    print(f"Verified signed BYO APK with {', '.join(NATIVE_ABIS)} and an empty assets directory")
    print(f"APK SHA-256: {apk_digest.hexdigest()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
