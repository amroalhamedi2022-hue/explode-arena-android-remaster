# RE-27: original grid collision contract and pair dispatch

The exact original 1.1 APP identity was verified privately. No original binary, disassembly, resources or raw evidence vectors are committed here.

Executed four original grid routines on 4,096 synthetic cases without import or callback hooks. Zero mismatches against an independent model. The same 4,096 cases passed a locally compiled Kotlin differential harness using OriginalGridCollision. Confirmed behaviors: out-of-grid point query returns literal 3 even with mask 0; 12 fractional bits in grid coordinates; in-bounds rectangle query samples only four corners; actor-specific exception removes only bit 4; occupancy changes only bit 4 and associated pointer and sets dirty marker for in-bounds cell. Native wrapper rejects invalid corner indexes, uses adapter tokens instead of guest pointers, and expects a pure exception predicate.

Separately, original pair-dispatch routine was executed on 2,584 synthetic cases, zero callback sequence mismatches (819 cases with callbacks, 3,382 logged callback events). Three unrelated pre/post/helper functions stubbed and collision callbacks logged rather than executed; object classes and live-state semantics not yet verified. Do not replace existing entity collisions based on this experiment.

OriginalGridCollision is now a native core component, not yet wired to the playable simulation. The current stage catalog uses different visual-map geometry/values. Mapping original cell flags, actor ownership and fixed-point coordinate scale to actual stage records is an explicit acceptance gate before switching gameplay. No full-match parity claimed. No APK or main-branch change. Private evidence belongs in the owner's Drive.
