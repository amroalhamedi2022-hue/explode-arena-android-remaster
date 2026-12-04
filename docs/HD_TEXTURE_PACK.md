# HD texture pack and private inventory

These tools require Python 3.10+ and Pillow. All inputs and exports containing game data belong in private local storage. The existing version 1 atlas tool remains available for its existing callers.

## Inventory input

Run `python3 tools/inspect_sis_pak.py PRIVATE/Explode_Arena.sis PRIVATE/index` to
inspect the supported single-language EPOC6 SIS layout. The tool extracts
`data.pak`, verifies contiguous payload coverage, and records each numeric
index key, offset, stored and declared decoded lengths, compression tag and
stored-payload SHA-256. Tag 3 is identified by the unmasked IMP signature.
The index reports tag 2 numerically. The decoder workflow below identifies and verifies LZARI. This entry
manifest uses the index keys as IDs. Filenames and the mappings to decoded
visuals require further evidence.

Run `python3 tools/export_hd_inventory.py PRIVATE/data.pak PRIVATE/evidence.json PRIVATE/export`. The export directory must be new and outside the repository. Keep the evidence and decoded PNGs in the same private directory tree.

The evidence JSON is the boundary for an authorized archive decoder. Supply `archive_sha256`, `entries`, and `assets`. Each archive entry supplies `filename`, raw payload `offset` and `size`, `format`, and `compression`. The exporter verifies the archive hash and hashes each stored payload slice. The entry ID is `pak:` followed by SHA-256 of the exact UTF-8 filename. An evidence producer can supply an existing entry ID to preserve that ID. The SIS inspection tool verifies archive-wide payload coverage independently.

Each visual asset supplies `id`, `entry_filename`, `png` (relative path), and `category`. Use stable IDs tied to the source resource, subimage/frame slot and palette variant where applicable. IDs use lowercase letters, digits, underscore, dot, slash, colon or hyphen. Record verified `format`, `palette`, `pivot` (two integers in logical pixels), `animation_group`, `frame_index`, `duration_ms`, and `rendering_references`. Use null for unknown facts. An animation group requires a verified frame index. Supported categories are characters, objects, bombs, explosions, power-ups, terrain, menus, fonts, hud, backgrounds and unclassified.

Decoded PNG dimensions supply logical size. Deduplication hashes two big-endian 32-bit dimensions followed by canonical RGBA8 pixels. Each unique image retains its full list of original IDs. The output includes a manifest, CSV visual catalog, PNGs, categorized contact sheets, verified animation ordering, a recipe template for assets with known pivots, and a validation report.

## Version 2 contract

Run `python3 tools/pack_hd_textures.py recipe.json PRIVATE/export/manifest.json pack.zip` and `python3 tools/hd_texture_pack.py pack.zip PRIVATE/export/manifest.json`. The recipe has a `sprites` object keyed by stable ID. Each value has a relative `png`, a `scale` of 2, 4 or 8, and an optional `rect` of four integers `[x,y,width,height]` for sheet input. Use one binding per original frame ID. Empty PNG paths in the export template are placeholders. Remove unselected bindings before packing.

The archive contains exactly `atlas.json` and `atlas.png`. The JSON contains integer `version` 2, `atlas_sha256` (hash of encoded PNG), and `sprites`. Each binding declares `scale`, `logical_size` and `pivot` as integer pairs, plus `rect` in top-left-origin atlas pixels. The builder extrudes a one-pixel border from each region. Use clamp-to-edge and disable mipmapping if sampling the packed atlas directly. The loader converts indexed PNG palettes and their alpha to RGBA, and validates geometry against the original manifest. For dynamically selected original palettes, produce a verified ID per palette variant or use original rendering for that variant. The pack provides artwork for frame IDs already chosen by the engine. Frame order and duration belong to the engine.

Load and validate the candidate before swapping it into the renderer. A failure leaves the current pack active. Detach the pack at a frame boundary to unload. Missing bindings draw the original resource. Output density and sampling filter are independent of pack selection.

## Original-runtime interception

The Android runtime audit identifies a completed 176×208 RGBA upload. Original and filtered sampling already operate on that image. True per-asset HD needs identified draw operations before that upload, at an original sprite/tile blitter or a verified VM instrumentation boundary. A usable hook needs frame ID, palette variant, pivot/anchor, clipping, draw order and any blending or write behavior that affects pixels. Direct writes outside hooked blits must be represented for correct occlusion. A final-frame overlay cannot preserve general ordering or reveal the original pixels under a replacement's transparent regions.

The host compositor replays ordered draws with replacement alpha, original pivots and a higher-density target. It demonstrates substitution at this boundary with synthetic tiles and sprites. The original-runtime VM is outside this checkout. Its blit hook, resulting Android rendering and original-game state parity remain unverified.

## Decode an existing private PAK inventory

```sh
python3 tools/decode_ea_assets.py PRIVATE/index/manifest.json PRIVATE/decoded \
  --unimp /absolute/path/to/unimp
```

The index manifest and PAK must remain together. This command uses the existing
index and checks its hashes. It verifies the recovered filename set against
all numeric keys, unmasks the payloads, runs the built-in LZARI decoder or
the local UnIMP extractor, and checks decoded lengths. Decoded files and the
resource report stay in the private output directory. The handoff ZIP contains
the visual manifest, categorized contact sheets, unique RGBA PNGs, palette
data, replacement templates, and the decoded visual and scene source tables
needed to inspect original indexed data. PCM and MOD files stay in the local
decoded directory.

The filename hash and codec facts are described in the
[reference runtime format notes](https://github.com/agusibrahim/explode-arena-s60-web/tree/2cc54e26153eb53e4eec79abcdbbf79ec41bd557#3-datapak-format-filename-hash-0x1000c05c--compression).
The Python LZARI implementation uses the Okumura format and was cross-checked
byte-for-byte against [the QuickBMS reference decoder](https://github.com/LittleBigBug/QuickBMS/blob/5315ffe664b88dc09ae783ad17d9dfd252b1c927/src/compression/lzari.c)
in fresh processes. The IMP adapter invokes Technelysium's UnIMP 1.13
under its archive-extraction terms. Build it locally from the
[SAC distribution](https://www.sac.sk/download/pack/unimp113.zip) and
review the license in the source. It runs as a subprocess, verifies the
embedded CRC, and must produce the expected single member and length. On
a 64-bit host, the 2001 source's unsigned subscript `dest[-dist]` needs
the equivalent pointer subtraction `*(dest - dist)` in the local build
copy. With GCC this build used `-Wno-implicit-function-declaration`.
The adapter and tests ship without third-party decoder source.

PIC records supply a palette and dimensions, BRK records supply high-nibble
first 8×8 tiles and per-tile palette selectors, and NPS animation headers supply
frame counts, strides, dimensions and anchor fields. Reference PNGs apply the
RGB565 magenta color key and show NPS palette bank zero. The original indexed
payloads and all available palette banks are included to support runtime
palette mapping. The manifest exports NPS storage order and category assignments
for authoring. Runtime sequence, timing, dynamic palettes, BRK selector flag
semantics and complete LVL or NPP scene assembly still need verification.

Use the handoff's `manifest.json` as the original manifest for the v2 pack
builder and validator. Stable frame and tile IDs retain their source references
even when several IDs share a PNG.

## Guarded 4x Android host bundle

```sh
python3 tools/build_android_hd_bundle.py PRIVATE/checkpoint.zip PRIVATE/visual-references.zip PRIVATE/android-hd.zip
```

The compiler validates the v2 atlas and archive identity, then recomputes the
indexed and palette hashes from the private decoded sources. It binds complete
4bpp tiles and 8bpp sprite frames only where the observed source and palette
match. An 8bpp match supplies the exact `palette_source` and byte
`palette_source_offset`. Use `--variant reference` for the nearest-art atlas.
Keep all generated bundles in private storage.

The Android bundle contains `catalog.eah2` and `atlas.png`. The binary catalog
starts with ASCII EAH2, archive SHA-256, encoded PNG SHA-256, unsigned 16-bit
atlas width and height and a 32-bit binding count. Each binding stores a
16-bit byte count and ASCII filename, 32-bit decoded byte offset, 8-bit
bits-per-pixel, 16-bit logical width and height, indexed and palette SHA-256,
and 16-bit atlas x and y. All integers use big-endian values. The region is
four times the logical dimensions. The caller supplies a PNG decoder that
returns straight ARGB pixels.

An authorized renderer must capture original operations in execution order.
`GuardedHdFrame` supports tightly packed low-nibble-first 4bpp or 8bpp
indexed draws with a little-endian RGB565 palette. The verified opaque and
index-zero-key modes can substitute exact bindings. Five keyed tile blend
modes replay in order using original palette colors. Destination coordinates
are absolute and clip limits are exclusive. Pass the
destination after the guest has applied its own anchor and animation state.
The host requires complete write coverage and independently verifies exact
RGB565 replay against the captured original frame before composing at 4x.
Unbound draws and regions with non-opaque artwork at a visible index use
the original pixels. The guest's original index mask always controls writes. Unsupported operations, incomplete captures and replay
mismatches fall back to the entire original frame.

Run the dependency-free JVM check with
`tests/android/GuardedHdFrameCheck.java` and the Java sources in
`android/core/src/main/java/com/explodearena/remaster/core/hd`.
The optional private smoke check takes an Android bundle and an evidence TSV.
The first TSV line is the archive SHA-256. Later rows give filename, offset,
bits-per-pixel, width, height, indexed hex and palette hex. The test checks
each exact identity and rejects a one-byte palette mutation.

`GuardedHdFrameFeed` accepts authenticated capture events from one guest run.
Give it the installed archive digest and use the same frame ID on the draw
stream and original presentation path. Number indexed and flash operations in
one sequence. The feed admits only the matching sealed frame with complete
operations and exact original-resolution pixel parity. Close it when the
guest shuts down. The desktop capture replay exercises this ingestion path.
The EKA2L1 Android runtime still needs an authenticated capture producer and a
shared frame ID at its native screen submission.

Checkpoint 01 reference pixels used the offline preview nibble order. Run
`tools/extend_hd_checkpoint.py` with Checkpoint 01 and the private visual
references ZIP to regenerate the tile regions in original ARM order and
resolve full sprite frames from exact NPP palette bytes. The bundle compiler
requires the resulting original ARM layout marker. Older Android bundle
catalogs cannot load in the corrected presenter.

The optional `tests/verify_original_guest_blits.py` executes the original
routines from a locally installed, hash-pinned E32 game with Unicorn. It
checks the nearest atlas against the original opaque and transparent routines
and compares five indexed tile blend modes against the ARM outputs.

To replace individual artwork while keeping the checkpoint's runtime
identities, build a v2 artwork ZIP with `tools/pack_hd_textures.py` and
pass it to `tools/build_android_hd_bundle.py --artwork`. The v2 recipe uses
the original private manifest's asset IDs. Android imports accept 4× art and reduce 8× source art to
the verified 4× runtime atlas. Unverified IDs and incorrect dimensions fail the
build. The compiler preserves all other atlas regions and regenerates the
atlas digest. The presenter checks original visibility before drawing any
new texels, so replacements cannot introduce holes in the original mask.
