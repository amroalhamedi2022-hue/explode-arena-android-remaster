# Android direct launcher

This small Android companion opens the locally installed original
Explode Arena in the existing EKA2L1 Android runtime. It targets the owner's
verified N70 (RM-99) profile and passes the original game's UID via EKA2L1's
external launch contract. On the first run use runtime setup to install the
owner's firmware and SIS. Use **Play Explode Arena** to configure the guest
or launch it. Later starts open the game directly.

The companion verifies the upstream EKA2L1 signer before establishing a
launch target. EKA2L1 continues to own guest input, audio, saves and lifecycle.
The companion contains only a launcher activity. It has no network permission
or bundled game, firmware, runtime library or HD atlas.

Build privately with Android API 35, build-tools 35.0.0, and a JDK that can run
D8. Provide a private PKCS12 keystore with alias `ea-launcher`. To avoid
interactive prompting, set `EA_LAUNCHER_KS_PASS_FILE` to a private password file.

```sh
integration/eka2l1/android-launcher/build.sh SDK PRIVATE/launcher.p12 PRIVATE/launcher.apk
```
