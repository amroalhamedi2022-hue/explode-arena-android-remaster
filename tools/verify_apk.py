#!/usr/bin/env python3
"""Validate a REAL generated Android debug APK, never a mock ZIP."""
import argparse
import hashlib
import sys
import zipfile
from pathlib import Path


def verify(path: Path, *, legacy: bool = False) -> str:
    if not path.is_file() or path.stat().st_size < 100_000:
        raise ValueError(f"APK missing or unexpectedly small: {path}")
    with zipfile.ZipFile(path) as apk:
        corruption = apk.testzip()
        if corruption is not None:
            raise ValueError(f"APK ZIP checksum mismatch: {corruption}")
        paths = set(apk.namelist())
        essentials = {"AndroidManifest.xml", "classes.dex"}
        if legacy:
            essentials.update({"assets/index.html", "assets/core.js",
                               "assets/world.js", "assets/game.js"})
            essentials.update(f"assets/assets/maps/map_{i:03d}.png" for i in range(41))
        else:
            essentials.add("lib/arm64-v8a/libgdx.so")
        missing = sorted(essentials - paths)
        if missing:
            raise ValueError(f"Required APK entries absent: {missing}")
        if legacy:
            if not apk.read("assets/index.html").strip():
                raise ValueError("Packaged HTML empty")
        elif any(name.startswith("assets/") and not name.endswith("/") for name in paths):
            raise ValueError("Native engine APK contains unexpected bundled assets")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    content = "legacy WebView assets" if legacy else "ARM64 native engine, no bundled assets"
    print(f"PASS real APK ZIP structure: {path.stat().st_size} bytes, {content}")
    print(f"SHA-256: {digest}")
    print("NOTE: an APK must additionally pass apksigner and device testing.")
    return digest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--legacy", action="store_true", help="expect the historical WebView package")
    args = parser.parse_args()
    try:
        verify(args.apk, legacy=args.legacy)
    except (ValueError, zipfile.BadZipFile) as exc:
        sys.exit(str(exc))
