# Android original-runtime LAN transport

The Android app module now contains an independent two-player TCP transport. It accepts a listener bound to the Android device's local address or dials the host's entered address and port. The stream carries one unsigned, big-endian 16-bit length followed by 1–200 VM payload bytes per frame. It uses a single receive thread and serialized sends. Closing it unblocks readers. On a failed read, the caller must discard the connection. There is no cloud service or discovery dependency.

An Android host should bind the listener on the selected Wi-Fi or hotspot interface, accept on a worker thread and close it with the activity or service. The peer connects to the host's address. The activity must configure the platform's sockets permission and apply Android local-network permission requirements for its target SDK. Radio routing, hotspot client isolation and the two-device path still require device tests. The TCP framing is independent of the upstream WebSocket and UDP protocols.

## Integration boundary

The activity needs a runtime provider whose reuse in this project is authorized. Keep the SIS import, frame/audio output, config, and native scheduler behind that provider. Feed its existing outgoing RFCOMM HLE payloads to the connection and enqueue incoming payloads on the VM thread. Preserve guest step cadence and packet order. A socket reconnect does not by itself restore guest lockstep or a disconnected player's state. Exposing a new-session flow is safer than claiming an in-place recovery before it is verified.

The Java transport is compiled into the existing source set. It has no call site yet and does not change app behavior. The pinned Agus JNI path shares the tested guest core but remains an integration dependency pending reuse permission. EKA2L1 is a separately licensed Android-capable candidate. It needs a lawful Symbian system image and independent verification of this game, its Bluetooth behavior and its draw hooks before substitution. Its availability is not compatibility evidence.

The release needs the owner-approved runtime, local SIS import, signed APK verification, real two-device boot and LAN results, and an on-device audio/config and lifecycle pass.

## JVM check

Run at the repository root with a JDK.

```sh
classes=$(mktemp -d)
javac -d "$classes" \
  android/app/src/main/java/com/explodearena/remaster/lan/LanPacketConnection.java \
  tests/android/LanPacketConnectionCheck.java
java -cp "$classes" LanPacketConnectionCheck
```

The check covers every payload length, exact bidirectional delivery, EOF, a new connection on the same listener and rejection of an oversized input frame.

`LanPacketSession` wraps a single host or client attempt. Call
`awaitConnection()` on a worker and call `close()` when leaving the connection
screen or stopping the runtime. A replacement session can bind the same
address after disconnect. The guest must explicitly leave or rejoin its match
through its own protocol. The Android runtime must supply the guest queue,
its lifecycle and the selected Wi-Fi network interface.

`tests/android/LanPacketSessionCheck.java` exercises host and client
cancellation, connection ownership and same-port restart over loopback. Include
`LanPacketSession.java` when compiling it alongside the connection check.
