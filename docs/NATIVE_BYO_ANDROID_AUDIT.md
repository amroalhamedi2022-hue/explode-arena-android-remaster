# Android native runtime audit

The primary technical reference is [Agusibrahim main at 2cc54e2](https://github.com/agusibrahim/explode-arena-s60-web/tree/2cc54e26153eb53e4eec79abcdbbf79ec41bd557). The GitHub branch listing showed the same commit on `main` and `gh-pages`. Adoption into this repository is pending written reuse permission or an applicable license for the upstream runtime and builder. GitHub reports no license, the source tree has no license file, and the README describes preservation and BYO-SIS without granting a source-code license. Permissions for recreating or distributing game artwork are a separate question for the game rights holder.

## Paths reviewed

| Area | Finding |
| --- | --- |
| Runtime | [src/vm.c](https://github.com/agusibrahim/explode-arena-s60-web/blob/2cc54e26153eb53e4eec79abcdbbf79ec41bd557/src/vm.c) contains the ARMv4T interpreter, Symbian HLE and JNI exports. Native Java drives the VM with 33 ms steps. Device display refresh and VM timing need independent measurement. |
| Graphics | The [native builder](https://github.com/agusibrahim/explode-arena-s60-web/blob/2cc54e26153eb53e4eec79abcdbbf79ec41bd557/tools/build_native_jni_apk.py#L1061) generates a GLSurfaceView renderer that uploads a 176×208 RGBA texture. It includes an original sampling mode and shader-based edge filtering. All modes sample the same low-resolution frame. |
| Input and lifecycle | The generated Android Activity owns the touch surface and pointer handling, plus pause and resume of the GL view. Multi-touch cancellation, backgrounding, and layout on Pad 5 need physical-device verification. |
| Audio and storage | Android plays 16 kHz PCM through AudioTrack. The Activity caches a user-selected SIS in internal storage. The source includes preference and VM configuration handling. Check pause/resume, cache persistence, and configuration after an app update on device. |
| Multiplayer | The owner confirmed same-device browser windows. The web documentation describes BroadcastChannel, WebRTC and an optional WebSocket relay. The native path uses UDP discovery and unicast on port 18765. Android Wi-Fi and hotspot behavior still require a two-device test. |
| Android packaging | The builder targets SDK 34 with minimum API 24 and produces ARM64 and ARMv7 libraries. Omitting the SIS argument leaves the APK asset directory empty. Each build generates a new debug signing key. That prevents seamless updates between independently signed builds. |
| Prior work | The existing research branch contains the standalone Java framebuffer scaler. It offers nearest and edge-aware 2× modes. The scaler and test remain in this branch's history. The previous Protonsky Android reference describes bundled game files and a Bluetooth lobby without discovery, so its packaging is unsuitable for the BYO path. |

## Verification added

```sh
python3 tools/verify_native_byo_apk.py path/to/app.apk \
  --apksigner /path/to/android-sdk/build-tools/version/apksigner \
  --cert-sha256 RELEASE_CERTIFICATE_SHA256
```

The check uses Android's signer verification and requires one signer matching the pinned SHA-256 certificate fingerprint. It also checks the APK ZIP, binary manifest and DEX headers, both ARM ELF headers, and the empty `assets/` directory. It prints the package SHA-256. Keep the fingerprint from the release certificate in the release configuration before testing an APK. Package inspection covers named entries and basic headers. Device operation and provenance of the compiled binaries require their own evidence.

Python compilation and 12 synthetic CLI checks passed. Fixtures covered the expected package and certificate, a bundled SIS, a renamed payload under assets, missing and wrong-ABI ELF entries, invalid DEX and manifest headers, duplicate entries, a CRC mismatch, a wrong certificate, multiple signers and verifier failure. These fixtures used a signature-verifier stub. Android SDK signing and device installation were not run.

## Before Android release

1. Confirm code reuse permission and the rights scope for any remastered assets.
2. Validate an engine-only build with stable signing and confirm a second build installs as an update while retaining configuration.
3. On Xiaomi Pad 5 and a phone, exercise local import, cold and warm startup, touch cancellation, rotation, pause/resume and audio.
4. On two devices, test discovery, joining and a completed match over both Wi-Fi and hotspot. Record whether an interrupted match recovers.
5. For rendering changes, measure original-mode aspect ratio and visible frame cadence independently from VM steps. Judge genuine per-asset HD against a test scene rendered from higher-resolution art at draw time.
