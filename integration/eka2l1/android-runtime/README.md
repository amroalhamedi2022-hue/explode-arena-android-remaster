# Dedicated Android runtime

The Android app uses the EKA2L1 runtime in the same package and process as the game screen. It starts the installed guest application with UID `0x10015b92` on the Nokia N70 profile (RM-99 or RM-84, or a registered alias of the verified N70 ROM). On first launch the app uses the Android document picker for the owner's ROM and SIS. ROM dumps that require a companion RPKG prompt for it separately. If the RPKG import fails, the staged ROM can be reused while choosing another RPKG; a separate button selects another ROM instead. Imported resources and saves stay in the app's own runtime directory.

The Android package is `com.explodearena.integrated`. It can be installed alongside the stock emulator and the old companion app. Its private runtime directory starts empty on a fresh installation.

The Android Back button opens the game controls menu. The joystick settings include fixed and floating modes. Multiplayer is reachable from the same menu, or from the setup screen. Configure the two devices on the same local network, apply settings and restart, then use the game's original Server and Client menu entries. Direct IP uses the other device's IPv4 address and discovery port in each device's peer list. LAN uses the original runtime's local discovery.

## Build

Use JDK 17 and Android SDK 34 with NDK 30.0.16248370 and CMake 3.22.1. Run `./build.sh /absolute/path/to/new-checkout` from this directory. The script checks out the exact upstream revision, applies the source patch and uses the upstream Android build. The output is an unsigned release package. Set `ARENA_ABIS=arm64-v8a` to build only the 64-bit ARM package. Use the deployment's private signing key for the new package ID, and retain it for updates.

EKA2L1 is distributed under GPL-3.0. The corresponding upstream source is pinned at [c1d921acc0f290ec66619485efa32bed46980e9f](https://github.com/EKA2L1/EKA2L1/tree/c1d921acc0f290ec66619485efa32bed46980e9f). This directory provides the complete patch and the build invocation.

## HD rendering

The guarded frame feed in the project core accepts complete ordered operations for a known original frame. The Android runtime still presents the original display. Feeding authenticated draw operations from the running guest into that presenter is a separate integration step.

## Release verification

Use the signed previous release and its existing app data before testing the upgrade. Record a successful in-place install and direct guest launch before checking fresh import on a separate test profile. Do not clear the user's existing data to validate an update.

- On a fresh Android test profile, choose the ROM, reject an empty or mismatched RPKG, then choose the correct RPKG without selecting the ROM again. Also test replacing the selected ROM, cancelling a picker, and recovering a failed SIS selection. Keep ROM/RPKG/SIS and logs that contain raw assets private.
- Boot the original game offline, complete a round, verify audio and save reload, rotate in both directions, and exercise joystick plus bomb/detonator simultaneously. Verify idle/resume and cancellation release held buttons.
- Direct IP: on a reciprocal pair, attempt joining twice without a host, then start the host and verify a new join, a complete match, matching results and rematch. Repeat after a dropped connection and record whether recovery uses a new session. Run the pair on physical Wi-Fi and hotspot separately; loopback, the standalone LAN implementation and source checks are not substitutes.
- Remastered presentation is not enabled by this build. Treat offline replay and filtered original output as separate from live authenticated texture substitution.
