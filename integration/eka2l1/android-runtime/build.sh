#!/usr/bin/env bash
set -euo pipefail

source_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
revision=c1d921acc0f290ec66619485efa32bed46980e9f
if [[ $# != 1 ]]; then
    printf 'Usage: %s <new EKA2L1 build checkout>\n' "$0" >&2
    exit 2
fi
if [[ -e $1 ]]; then
    printf 'Use a new directory for the pinned source checkout.\n' >&2
    exit 2
fi
mkdir -p -- "$1"
checkout="$(cd -- "$1" && pwd)"
git -C "$checkout" init
git -C "$checkout" remote add origin https://github.com/EKA2L1/EKA2L1.git
git -C "$checkout" fetch --depth 1 origin "$revision"
git -C "$checkout" checkout --detach FETCH_HEAD
git -C "$checkout" apply --check "$source_dir/arena-runtime.patch"
git -C "$checkout" apply "$source_dir/arena-runtime.patch"
git -C "$checkout" submodule update --init --recursive --depth 1 --jobs 8

cd "$checkout/src/emu/android"
tasks=(:app:assembleRelease)
if [[ ${ARENA_VALIDATE_RELEASE:-0} == 1 ]]; then
    tasks+=(:app:testReleaseUnitTest :app:lintRelease)
fi
./gradlew --no-daemon "${tasks[@]}" -PciArg=-DCI=ON "-ParenaAbis=${ARENA_ABIS:-arm64-v8a,armeabi-v7a}"
printf 'Unsigned APK: %s\n' "$checkout/src/emu/android/app/build/outputs/apk/release/app-release-unsigned.apk"
