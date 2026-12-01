# Protonsky Android runtime audit

Reviewed [revision 032dc7234a04407c5081f9a3f50c34ba1cad1f67](https://github.com/protonsky001/explode-arena-android/tree/032dc7234a04407c5081f9a3f50c34ba1cad1f67). The owner reports smooth gameplay, enemies, bombs and audio on Android. This review adds source inspection and tests against the owner's original E32 routines. It does not add another device run of that APK.

| Area | Integration finding |
| --- | --- |
| ARM and Symbian HLE | `ea_host.c` interprets original ARMv4 instructions and services the game's memory, file, timer, graphics and audio calls. Boot and each frame call revision-specific guest entry points. Its mapped image size and draw entry offsets differ from those verified against the supplied SIS. Pin and identify each code image before using an offset. |
| JNI and provisioning | `Engine` loads a code image, PAK header and numbered, decoded payloads from Android assets. JNI exposes screen copy, key events, audio and guest config. A bring-your-own build needs local import before initialization. |
| Rendering | Native tile intercepts already identify opaque, transparent, additive and subtractive operations. Final presentation still copies an RGB565 bitmap with a 192×224 guarded layout into a 176×208 viewport. Capture draw identity and destination before writes, and compare ordered replay to the final guest framebuffer. |
| Timing and controls | The Java worker targets 32 frames per second and supplies a 64 Hz guest clock. Input is drained before stepping and quick taps remain visible to the guest. The view maps touch and hardware inputs, with configurable orientation. Preserve this cadence and delivery behavior in comparisons. |
| Lifecycle and saves | Backgrounding pauses the worker and requests guest config persistence. `game.cfg` is loaded from app-private storage, passed as bytes to the guest, and directly rewritten after dirty or explicit save. Fault recovery resets the guest, so restart and reconnection are distinct from retaining a running match. |
| Audio | The guest's audio callbacks feed a PCM ring, drained through an Android AudioTrack worker. The owner verified audio playback. Latency and background transitions still need measurement on the integration build. |
| Offline LAN | The port has no working Bluetooth discovery or guest LAN route. Work’s verified RFCOMM behavior calls for ordered packets consumed on the guest thread. Our independent TCP transport passes loopback framing, cancellation and same-port restart. Guest session recovery and device routing require live validation. |

Protonsky is the shorter dedicated Android path if permission to reuse its
host code is established. This revision has no host reuse grant and its
packaging embeds original game data. The independent integration remains on
the licensed EKA2L1 path, which booted the supplied SIS to its original menu
and produced PCM on desktop at `c1d921acc0f290ec66619485efa32bed46980e9f`.
The upstream signed EKA2L1 APK is a separate baseline. An original-runtime
Android release still requires live draw and session wiring, Android
integration tests and project signing.
