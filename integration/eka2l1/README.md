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
