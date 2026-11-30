# HD texture pack and private inventory

These tools require Python 3.10+ and Pillow. All inputs and exports containing game data belong in private local storage. The existing version 1 atlas tool remains available for its existing callers.

## Inventory input

Run `python3 tools/inspect_sis_pak.py PRIVATE/Explode_Arena.sis PRIVATE/index` to
inspect the supported single-language EPOC6 SIS layout. The tool extracts
`data.pak`, verifies contiguous payload coverage, and records each numeric
index key, offset, stored and declared decoded lengths, compression tag and
stored-payload SHA-256. Tag 3 is identified by the unmasked IMP signature.
Tag 2 is reported by its numeric tag pending decoder verification. This entry
manifest uses the index keys as IDs. Filenames and the mappings to decoded
visuals require further evidence.

Run `python3 tools/export_hd_inventory.py PRIVATE/data.pak PRIVATE/evidence.json PRIVATE/export`. The export directory must be new and outside the repository. Keep the evidence and decoded PNGs in the same private directory tree.

The evidence JSON is the boundary for an authorized archive decoder. Supply `archive_sha256`, `entries`, and `assets`. Each archive entry supplies `filename`, raw payload `offset` and `size`, `format`, and `compression`. The exporter verifies the archive hash and hashes each stored payload slice. The entry ID is `pak:` followed by SHA-256 of the exact UTF-8 filename. The decoder must enumerate entries itself. The SIS inspection tool verifies archive-wide payload coverage independently. LZARI/IMP decompression and the mapping from numeric entry keys to filenames remain pending.

Each visual asset supplies `id`, `entry_filename`, `png` (relative path), and `category`. Use stable IDs tied to the source resource, subimage/frame slot and palette variant where applicable. IDs use lowercase letters, digits, underscore, dot, slash, colon or hyphen. Record verified `format`, `palette`, `pivot` (two integers in logical pixels), `animation_group`, `frame_index`, `duration_ms`, and `rendering_references`. Use null for unknown facts. An animation group requires a verified frame index. Supported categories are characters, objects, bombs, explosions, power-ups, terrain, menus, fonts, hud, backgrounds and unclassified.

Decoded PNG dimensions supply logical size. Deduplication hashes two big-endian 32-bit dimensions followed by canonical RGBA8 pixels. Each unique image retains its full list of original IDs. The output includes a manifest, CSV visual catalog, PNGs, categorized contact sheets, verified animation ordering, a recipe template for assets with known pivots, and a validation report.

## Version 2 contract

Run `python3 tools/pack_hd_textures.py recipe.json PRIVATE/export/manifest.json pack.zip` and `python3 tools/hd_texture_pack.py pack.zip PRIVATE/export/manifest.json`. The recipe has a `sprites` object keyed by stable ID. Each value has a relative `png`, a `scale` of 2, 4 or 8, and an optional `rect` of four integers `[x,y,width,height]` for sheet input. Use one binding per original frame ID. Empty PNG paths in the export template are placeholders. Remove unselected bindings before packing.

The archive contains exactly `atlas.json` and `atlas.png`. The JSON contains integer `version` 2, `atlas_sha256` (hash of encoded PNG), and `sprites`. Each binding declares `scale`, `logical_size` and `pivot` as integer pairs, plus `rect` in top-left-origin atlas pixels. The builder extrudes a one-pixel border from each region. Use clamp-to-edge and disable mipmapping if sampling the packed atlas directly. The loader converts indexed PNG palettes and their alpha to RGBA, and validates geometry against the original manifest. For dynamically selected original palettes, produce a verified ID per palette variant or use original rendering for that variant. The pack provides artwork for frame IDs already chosen by the engine. Frame order and duration belong to the engine.

Load and validate the candidate before swapping it into the renderer. A failure leaves the current pack active. Detach the pack at a frame boundary to unload. Missing bindings draw the original resource. Output density and sampling filter are independent of pack selection.

## Original-runtime interception

The Android runtime audit identifies a completed 176×208 RGBA upload. Original and filtered sampling already operate on that image. True per-asset HD needs identified draw operations before that upload, at an original sprite/tile blitter or a verified VM instrumentation boundary. A usable hook needs frame ID, palette variant, pivot/anchor, clipping, draw order and any blending or write behavior that affects pixels. Direct writes outside hooked blits must be represented for correct occlusion. A final-frame overlay cannot preserve general ordering or reveal the original pixels under a replacement's transparent regions.

The host compositor replays ordered draws with replacement alpha, original pivots and a higher-density target. It demonstrates substitution at this boundary with synthetic tiles and sprites. The original-runtime VM is outside this checkout. Its blit hook, resulting Android rendering and original-game state parity remain unverified.
