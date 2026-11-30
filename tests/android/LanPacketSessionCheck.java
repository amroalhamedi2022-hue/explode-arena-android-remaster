import com.explodearena.remaster.lan.LanPacketSession;

import java.io.EOFException;
import java.io.IOException;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.util.Arrays;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;

class LanPacketSessionCheck {
    private static final int SECONDS = 5;
    private static final int CONNECT_MILLIS = 2000;

    public static void main(String[] args) throws Exception {
        var loopback = new InetSocketAddress(InetAddress.getLoopbackAddress(), 0);
        var workers = Executors.newFixedThreadPool(2);
        try {
            InetSocketAddress address;
            try (var host = LanPacketSession.host(loopback)) {
                address = host.address();
                var waiting = new CountDownLatch(1);
                var accepting = workers.submit(() -> {
                    waiting.countDown();
                    return host.awaitConnection();
                });
                check(waiting.await(SECONDS, TimeUnit.SECONDS), "Host task did not start");
                check(!accepting.isDone(), "Host accepted without a remote peer");
                host.close();
                try {
                    accepting.get(SECONDS, TimeUnit.SECONDS);
                    throw new AssertionError("Host accepted after lifecycle closure");
                } catch (ExecutionException expected) {
                    check(expected.getCause() instanceof IOException, "Wrong host cancellation error");
                }
            }

            try (var client = LanPacketSession.client(address, CONNECT_MILLIS)) {
                client.close();
                expectIo(client::awaitConnection);
            }

            for (int session = 0; session < 2; session++) {
                try (var host = LanPacketSession.host(address);
                        var client = LanPacketSession.client(address, CONNECT_MILLIS)) {
                    var accepting = workers.submit(host::awaitConnection);
                    var local = client.awaitConnection();
                    var remote = accepting.get(SECONDS, TimeUnit.SECONDS);
                    byte[] payload = {(byte) session, 43};
                    local.send(payload);
                    check(Arrays.equals(remote.receive(), payload), "New session changed the payload");
                    try {
                        host.awaitConnection();
                        throw new AssertionError("Host started a second connection");
                    } catch (IllegalStateException expected) {
                        // The current game session owns exactly one peer.
                    }

                    if (session == 0) {
                        var waitingRead = workers.submit(local::receive);
                        host.close();
                        expectEof(waitingRead);
                        expectIo(remote::receive);
                    } else {
                        var waitingRead = workers.submit(remote::receive);
                        client.close();
                        expectEof(waitingRead);
                        expectIo(local::receive);
                    }
                }
            }
        } finally {
            workers.shutdownNow();
        }
        System.out.println("PASS LAN host cancellation, client cancellation, peer EOF, and fresh same-port sessions");
    }

    private static void expectEof(Future<byte[]> waitingRead) throws Exception {
        try {
            waitingRead.get(SECONDS, TimeUnit.SECONDS);
            throw new AssertionError("Peer received data after transport closure");
        } catch (ExecutionException expected) {
            check(expected.getCause() instanceof EOFException, "Peer did not receive clean EOF");
        }
    }

    private static void expectIo(IoCall operation) throws Exception {
        try {
            operation.run();
            throw new AssertionError("Expected closed LAN transport to reject operation");
        } catch (IOException expected) {
            // A closed session rejects connection and packet operations.
        }
    }

    private static void check(boolean condition, String message) {
        if (!condition) {
            throw new AssertionError(message);
        }
    }

    @FunctionalInterface
    private interface IoCall {
        void run() throws IOException;
    }
}
