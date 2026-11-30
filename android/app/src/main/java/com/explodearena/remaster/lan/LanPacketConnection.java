package com.explodearena.remaster.lan;

import java.io.Closeable;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;

/**
 * Reliable, ordered local transport for one pair of players. The caller owns the
 * VM session and must decide whether a new connection starts a new game.
 */
public final class LanPacketConnection implements Closeable {
    public static final int MAX_PACKET_BYTES = 200;

    private final Socket socket;
    private final DataInputStream input;
    private final DataOutputStream output;

    private LanPacketConnection(Socket socket) throws IOException {
        this.socket = socket;
        socket.setTcpNoDelay(true);
        input = new DataInputStream(socket.getInputStream());
        output = new DataOutputStream(socket.getOutputStream());
    }

    public static LanPacketConnection connect(InetSocketAddress address, int timeoutMillis)
            throws IOException {
        if (timeoutMillis <= 0) {
            throw new IllegalArgumentException("A positive connection timeout is required");
        }
        return connect(new Socket(), address, timeoutMillis);
    }

    static LanPacketConnection connect(Socket socket, InetSocketAddress address, int timeoutMillis)
            throws IOException {
        try {
            socket.connect(address, timeoutMillis);
            return new LanPacketConnection(socket);
        } catch (IOException | RuntimeException failure) {
            closeAfterFailure(socket, failure);
            throw failure;
        }
    }

    public static LanPacketConnection accept(ServerSocket listener) throws IOException {
        Socket socket = listener.accept();
        try {
            return new LanPacketConnection(socket);
        } catch (IOException | RuntimeException failure) {
            closeAfterFailure(socket, failure);
            throw failure;
        }
    }

    /** Call on one receive thread. EOF or a malformed frame ends the connection. */
    public byte[] receive() throws IOException {
        try {
            int length = input.readUnsignedShort();
            if (length < 1 || length > MAX_PACKET_BYTES) {
                throw new IOException("Invalid LAN packet length: " + length);
            }
            byte[] payload = new byte[length];
            input.readFully(payload);
            return payload;
        } catch (IOException failure) {
            closeAfterFailure(socket, failure);
            throw failure;
        }
    }

    public synchronized void send(byte[] payload) throws IOException {
        if (payload.length < 1 || payload.length > MAX_PACKET_BYTES) {
            throw new IllegalArgumentException("LAN packet length must be between 1 and 200");
        }
        try {
            output.writeShort(payload.length);
            output.write(payload);
        } catch (IOException failure) {
            closeAfterFailure(socket, failure);
            throw failure;
        }
    }

    @Override
    public void close() throws IOException {
        socket.close();
    }

    static void closeAfterFailure(Closeable resource, Throwable failure) {
        try {
            resource.close();
        } catch (IOException closing) {
            failure.addSuppressed(closing);
        }
    }
}
