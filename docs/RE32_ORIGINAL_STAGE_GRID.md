# RE-32: original stage tiles and collision initializer

This is a data-adapter milestone, not full match parity. Reused the previously recovered private resources for all 41 arenas.

- Executed original compressed row decoder without call hooks for 5,863 rows. Compared independent Python decoding and locally compiled Kotlin. All 229 layers and 284,749 tiles matched, including the raw layers read directly from data. Corrected prior candidate interpretation: format 9 runs increment tile IDs, and the row footer restores high-bit tile flags. 1,991,843 original interpreter steps for compressed rows.
- Executed original grid initializer on decoded data from each arena (synthetic runtime layer objects; allocator, item-weight lookup and unsigned division modeled, actual original tile access and cell constructor executed). 5,552,702 interpreter steps; all 14,118 initial grid cells and their four stored soft tile values matched the independent model and locally compiled Kotlin.
- Observed grid flags: 5,965 empty, 5,303 hard-only, 2,769 soft-only, 81 both. The initializer uses floor(base tile width/2), floor(base tile height/2); respects layer offsets. The actual level assets include odd height and a negative offset.
- This corrects the RE-23 structural candidate decoder; it is not a visual-only comparison.
- No original game bytes or private vectors in the public repository. OriginalStageGrid accepts raw layer sections supplied by an authorized adapter and fails closed on malformed data. Untested format/token variants not asserted identical. Remaining: asset packaging/authorization, full level loader, spawn/actor bindings, gameplay clock and integrated match tests. No APK or GUI run.
