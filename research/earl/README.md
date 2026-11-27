# Permanent Colab entrypoint

Use [EARL Master Controller](https://colab.research.google.com/github/amroalhamedi2022-hue/explode-arena-android-remaster/blob/research/earl-colab-lab-20261127/research/earl/00_MASTER_CONTROLLER.ipynb) for all future rounds. Reopen/reload the branch version and review/run cells; a running Colab session does not live-sync. Previous rounds are preserved in commit history and Drive. Current round EARL-03 diagnoses the legacy archive using existing checkpoints; no repeat of the full inventory. The original bootstrap documentation follows (historical).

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
