#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 3 ]]; then
  printf 'Usage: %s ANDROID_SDK PRIVATE_KEYSTORE PRIVATE_OUTPUT.apk\n' "$0" >&2
  exit 2
fi
sdk=$(realpath "$1")
keystore=$(realpath "$2")
output=$(realpath -m "$3")
src=$(cd "$(dirname "$0")" && pwd)
repo=$(cd "$src/../../.." && pwd)
case "$output" in
  "$repo"/*) echo 'Use a private output directory outside the repository' >&2; exit 2 ;;
esac

tools="$sdk/build-tools/35.0.0"
android="$sdk/platforms/android-35/android.jar"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir "$work/classes" "$work/dex"
javac --release 8 -cp "$android" -d "$work/classes" "$src/src/com/explodearena/launcher/LaunchActivity.java"
"$tools/d8" --min-api 28 --lib "$android" --output "$work/dex" \
  "$work/classes/com/explodearena/launcher/LaunchActivity.class"
"$tools/aapt2" link -I "$android" --manifest "$src/AndroidManifest.xml" -o "$work/base.apk"
python3 - "$work" <<'PY'
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
root = Path(sys.argv[1])
with ZipFile(root / "base.apk", "a", ZIP_DEFLATED) as apk:
    apk.write(root / "dex/classes.dex", "classes.dex")
PY
"$tools/zipalign" -p 4 "$work/base.apk" "$work/aligned.apk"
password=()
if [[ -n ${EA_LAUNCHER_KS_PASS_FILE:-} ]]; then
  password=(--ks-pass "file:$EA_LAUNCHER_KS_PASS_FILE")
fi
"$tools/apksigner" sign --ks "$keystore" --ks-key-alias ea-launcher "${password[@]}" --out "$output" "$work/aligned.apk"
"$tools/apksigner" verify --verbose --print-certs "$output"
sha256sum "$output"
