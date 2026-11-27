# EARL standing operating rules — user directive 2026-11-27

1. One Notebook / One Cell: preserve the existing launcher path `research/earl/EARL_14_AUDIO_RUNTIME_RECOVERY.ipynb`; update only the master payload `research/earl/00_MASTER_CONTROLLER.ipynb`. Never issue new notebook links per batch. An already opened commit-pinned Colab copy cannot auto-update; replace its cell once with the launcher. The launcher retrieves current project-owned code at execution time and prints revision and SHA256.
2. Massive Batch Execution: combine independent tests, alternative hypotheses, checkpoints and evidence capture; continue after a trial failure. Never repeat completed extraction, builds, or decompilation without a material change. Report observed results distinctly from untested hypotheses. No APK builds for research-only changes.

EARL-14: actual v1.1 main menu confirmed visually (54 FPS in final screenshot), verified original APP/PAK, Cubeb errors absent, recorded stereo 48kHz PCM nonzero RMS. EARL-15: independent options/help and three single-player confirm/input experiments, per-step screenshot/hash/time, guest viewport video, static evidence inventory; runtime pending. ARM reference remains gated on exact authorized assets. 

# EARL-10 — permanent dual-track entrypoint

[Open the dual-track master in Colab](https://colab.research.google.com/github/amroalhamedi2022-hue/explode-arena-android-remaster/blob/research/earl-colab-lab-20261127/research/earl/00_MASTER_CONTROLLER.ipynb). Review and Run all after reopening the branch notebook. A running session does not live-sync. Both tracks checkpoint independently. This round uses existing ARM-09 and N70-07 evidence, rather than repeating extraction and static matching.

The N70 archive is not a ready-to-install ROM/RPKG pair. Its exact SHA-256 was checked locally; the raw ROM is 11 MiB, the Z-drive tree has 3334 regular files (54104769 bytes), and the generated RPK2 package has 54451459 bytes with device-info UID 0x10200F9A. Local structural reconstruction and parsing passed; actual EKA2L1 acceptance/boot is untested. The notebook reconstructs the pair privately and supplies it to the hash-pinned prior installation workflow. Original files remain unchanged. EARL-04 source is pinned at db9a8dbdb46535c59ca7e5bcb26e85139c078ac2. Its reference resource gate remains explicit; cross-version behavior is not original-target parity. No paid service, no firmware upload, no native game edits, no APK. Latest combined private pointer: latest_dual_run.json.

# Permanent Colab entrypoint — EARL-04

[Open EARL Master Controller in Colab](https://colab.research.google.com/github/amroalhamedi2022-hue/explode-arena-android-remaster/blob/research/earl-colab-lab-20261127/research/earl/00_MASTER_CONTROLLER.ipynb). Reopen/reload the branch version, review, then Run all; existing sessions do not live-sync. EARL-04 adds the pinned protonsky001 headless original-engine reference path. EARL-03 remains [in history](https://github.com/amroalhamedi2022-hue/explode-arena-android-remaster/blob/10f55470387fce0e3f5cd7b33f51bf91295f7dbe/research/earl/00_MASTER_CONTROLLER.ipynb). No gameplay edits or APK build.

The new notebook compiles optimized and EA_NOBLIT variants, requires all 100 exact version-matched inputs, runs independent boot/menu and key/audio scenarios, compares frame sequences, and saves private evidence under MyDrive/Explode_Arena_EARL/oracle_runs. Put an authorized decoded bundle in a subdirectory of the lab (outside skipped output/cache directories), or set ASSETS_DIR explicitly. By default upstream original resources are not downloaded; enable USE_UPSTREAM_REFERENCE_ASSETS only if authorized. Missing or incompatible inputs stop execution. The external project's version is not presumed equivalent to our target. No license found; do not redistribute it. Source-level implementation only, actual Colab results pending. Latest pointer: latest_oracle_run.json. Previous EKA2L1 research remains independent.

# EARL — Explode Arena Research Laboratory

Open [EARL 00 in Colab](https://colab.research.google.com/github/amroalhamedi2022-hue/explode-arena-android-remaster/blob/8a5b0140bba05e9c85350a98ad968353a270e952/research/earl/00_MASTER_CONTROLLER.ipynb). Use CPU and Run all; authorize Drive mount. Outputs are private, under MyDrive/Explode_Arena_EARL/runs; cache avoids repeated file hashing on unchanged path/size/mtime. Rehash if metadata is untrusted. The notebook scans bounded candidate filenames, inventories existing ZIP members without extraction, reports official EKA2L1 release candidates, automatically attempts to provision a unique official x86_64 AppImage when a SHA-256 digest is published, then probes the CLI; otherwise logs the blocker or uses a manually provisioned executable, self-tests a trace comparator, and writes experiment queue/checkpoints. No paid service, no APK, no automatic public upload. No claim of original execution.

Baseline Native N82: 556d50d929aa0620b82c5e73a0d6846e59e0c7a1. Existing SIS v1–v39 and gameplay v20–v37 are prior evidence, not a new extraction job. Windows Mobile observations are not definitive Symbian behavior. Preserve originals and do not add SIS, ROM, extracted copyrighted assets, private traces or Drive credentials to GitHub.

## Gates
- G0 notebook structure + private evidence inventory.
- G1 verified Linux emulator binary, compatible lawful device ROM/data, game SIS; successful original title screen and trace provenance. --help alone is not boot.
- G2 static analysis: validate E32 format/CPU, resolve loader/imports, use Ghidra headless and Capstone only on verified code sections. Not implemented in this bootstrap.
- G3 dynamic Lua/instrumentation: verified API for actual emulator version; identify memory layout, repeat controlled experiments, store raw traces. Not implemented.
- G4 native exporter and differential runs with scenario hash and common clock. Comparator accepts imported traces; exporter is pending.
- G5 reviewed gameplay/asset changes on native development branch. Never merge blindly.

Trace file naming: SCENARIO.original.json, SCENARIO.native.json and SCENARIO.comparison.json in private traces directory. Fields scenario, source (symbian_eka2l1 or native_kotlin), clock (common normalized unit/origin), input_sha256 (hash of identical canonical input sequence), events (ordered type, entity, t_ms, optional value). Comparison config: tolerance_ms; choose it from measurement uncertainty and document justification. EVENT_MATCH is not proof of whole-game parity. Original source labels alone do not prove provenance.

Official sources: https://eka2l1.github.io/quickstart/basic/installdevice/ ; https://eka2l1.github.io/docs/ ; https://github.com/EKA2L1/EKA2L1/releases ; https://research.google.com/colaboratory/faq.html . Free managed Colab sessions are finite; no SSH/remote desktop, no keepalive tricks. If original runtime cannot run headlessly, capture traces on a supported local emulator and import them into Colab.

Status at creation: source only; no Colab session or original game execution verified.
