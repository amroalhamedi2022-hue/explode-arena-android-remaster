# Original-runtime LAN testing

EKA2L1's original Direct IP path completed a timed Explode Arena Deathmatch
between two desktop instances at EKA2L1 commit
`c1d921acc0f290ec66619485efa32bed46980e9f`. The instances ran isolated
RM-99 profiles on one machine and connected over localhost. Both displayed
the same 1–0 final standings. Continuing from the results on both guests
started a new arena with reset round scores and synchronized clocks.

Pausing the client for three seconds while its connection stayed open held
the host clock and showed a link warning. Both resumed on the same clock
after the client continued. Closing the client ended the connection and
left the host at the link warning. Recovering a match after a full socket
disconnect and Android Wi-Fi or hotspot routing remain unverified.

## Independent Android transport

The Android app module now contains an independent two-player TCP transport. It accepts a listener bound to the Android device's local address or dials the host's entered address and port. The stream carries one unsigned, big-endian 16-bit length followed by 1–200 VM payload bytes per frame. It uses a single receive thread and serialized sends. Closing it unblocks readers. On a failed read, the caller must discard the connection. There is no cloud service or discovery dependency.

An Android host should bind the listener on the selected Wi-Fi or hotspot interface, accept on a worker thread and close it with the activity or service. The peer connects to the host's address. The activity must configure the platform's sockets permission and apply Android local-network permission requirements for its target SDK. Radio routing, hotspot client isolation and the two-device path still require device tests. The TCP framing is independent of the upstream WebSocket and UDP protocols.

## Integration boundary

The activity needs a runtime provider whose reuse in this project is authorized. Keep the SIS import, frame/audio output, config, and native scheduler behind that provider. Feed its existing outgoing RFCOMM HLE payloads to the connection and enqueue incoming payloads on the VM thread. Preserve guest step cadence and packet order. A socket reconnect does not by itself restore guest lockstep or a disconnected player's state. Exposing a new-session flow is safer than claiming an in-place recovery before it is verified.

The Java transport is compiled into the existing source set. It has no call site yet. The desktop results above use EKA2L1's own Direct IP implementation. An Android run with that same original runtime needs a locally installed system image and SIS, followed by a peer test over Wi-Fi and hotspot.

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
