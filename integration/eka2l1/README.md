# EKA2L1 live draw probe

Verified against EKA2L1 desktop commit `c1d921acc0f290ec66619485efa32bed46980e9f`
and the original locally installed `ExplodeArena.app` with SHA-256
`0f08f8580b76cadd21cb70a5fac72f62465f263cfed29c9481911ab2ade1a6a3`.
Use a separate private emulator profile and check the installed binary hash
before enabling the script. Copy `ea_draw_probe.lua` to the emulator's
`scripts/` directory before launching the game. The named E32 hook rebases
guest code to the current module load address. Remove the script after the test.
The log contains original indexed pixels and palettes. Keep it private.

```sh
python3 tests/verify_live_hd_draws.py PRIVATE/emulator.log PRIVATE/Checkpoint_04.zip
```

The verifier treats an identity as resolved only if the observed geometry and
content hashes match one semantic asset in the atlas. The read-only probe
captures a bounded set of draw samples. Full ordered frame capture and
Android presentation wiring are required before substitution can be enabled.

## Ordered replay

Use `ea_frame_probe.lua` in a fresh private profile in place of the single-draw
probe. It captures before and after RGB565 rows and ordered draws at the pinned
update entry and return, including verified sprite effects. The probe is bounded
to selected frames and stops recording after the last sampled update.

```sh
python3 tests/verify_live_hd_frames.py PRIVATE/emulator.log
classes=$(mktemp -d)
javac --release 17 -d "$classes" \
  android/core/src/main/java/com/explodearena/remaster/core/hd/*.java \
  tests/android/ReplayEkaCapture.java
java -cp "$classes" com.explodearena.remaster.core.hd.ReplayEkaCapture \
  PRIVATE/arm-guarded.zip PRIVATE/emulator.log PRIVATE/output PAK_SHA256
```

Calculate PAK_SHA256 from the installed guest's actual archive. The JVM harness
uses the same guarded compositor core as the Android presenter. A trace can
emit a PNG only when its original-resolution replay is pixel-exact, every
supported record is present and a verified texture is substituted. The source
identities inferred for this offline check require a unique content match.
Android production wiring still needs actual source identity and an explicit
capture-completeness signal from the runtime.

Of 17 recorded desktop publisher splash frames, 14 matched all 36,608 RGB565
pixels with indexed draws alone and each admitted 924 texture substitutions.
The remaining updates 124, 132 and 140 apply a transition after the indexed
draws and emitted no HD output in the initial replay.

The probe captures the original RGB565 flash routine at `0x1000ad40` with
its saved source bitmap, luminance threshold and mutable mask. Its ordered
records are `EA_FLASH_BEGIN`, `EA_FLASH_ROW` and `EA_FLASH_END`. The frame
rejection count includes these operations to preserve fallback in indexed-only
consumers. The Python verifier replays fully captured flashes independently
and reports unreplayed rejections separately.

In a second desktop run, all six sampled frames 116, 124, 132, 140, 148 and
156 matched all 36,608 RGB565 pixels. The four saved flash bitmaps matched
the indexed replay immediately before the transition. Use a private copy of
the Lua probe with its sample range set to 116–156 to repeat this capture.
The private original ARM routine can also verify both directions and five
progress values directly using Unicorn.

```sh
python3 tests/verify_original_guest_flash.py PRIVATE/ExplodeArena.app
```

The JVM replay now applies captured flashes in draw order. It first verifies
that the saved RGB565 bitmap exactly equals the preceding indexed replay.
That equality lets the high-resolution pass apply the original flash to the
corresponding substituted image. A different saved bitmap still rejects the
whole HD frame. Six new captures, four containing the effect, matched all
36,608 original RGB565 pixels and emitted guarded 4× output.
