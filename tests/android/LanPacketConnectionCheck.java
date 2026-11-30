import com.explodearena.remaster.lan.LanPacketConnection;
import java.io.*;
import java.net.*;
import java.util.Arrays;
import java.util.concurrent.*;

class LanPacketConnectionCheck {
    private static void check(boolean success) {
        if (!success) throw new AssertionError();
    }
    public static void main(String[] args) throws Exception {
        var executor = Executors.newSingleThreadExecutor();
        try (var listener = new ServerSocket(0, 4, InetAddress.getLoopbackAddress())) {
            var address = (InetSocketAddress) listener.getLocalSocketAddress();
            for (int connection=0; connection<2; connection++) {
                var accepting = executor.submit(() -> LanPacketConnection.accept(listener));
                try (var client = LanPacketConnection.connect(address, 2000);
                     var host = accepting.get(2, TimeUnit.SECONDS)) {
                    for (int i=1; i<=200; i++) {
                        var data = new byte[i];
                        Arrays.fill(data, (byte)i);
                        client.send(data);
                        check(Arrays.equals(host.receive(),data));
                        host.send(data);
                        check(Arrays.equals(client.receive(),data));
                    }
                    try { client.send(new byte[201]); throw new AssertionError(); }
                    catch (IllegalArgumentException expected) {}
                    client.close();
                    try { host.receive(); throw new AssertionError(); }
                    catch (EOFException expected) {}
                }
            }
            var accepting = executor.submit(() -> LanPacketConnection.accept(listener));
            try (var raw = new Socket(address.getAddress(), address.getPort());
                 var host = accepting.get(2, TimeUnit.SECONDS)) {
                var out = new DataOutputStream(raw.getOutputStream());
                out.writeShort(201);
                try { host.receive(); throw new AssertionError(); }
                catch (IOException expected) { check(expected.getMessage().contains("Invalid LAN packet")); }
                check(raw.getInputStream().read() == -1);
            }
        } finally {
            executor.shutdownNow();
        }
        System.out.println("PASS framing lengths 1–200, 800 exact bidirectional transfers, EOF, fresh connection, oversized input rejection");
    }
}
