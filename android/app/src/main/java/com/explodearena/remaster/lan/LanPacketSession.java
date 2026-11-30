package com.explodearena.remaster.lan;

import java.io.Closeable;
import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketException;
import java.util.Objects;

/** Owns one cancellable host or client attempt and the resulting connection. */
public final class LanPacketSession implements Closeable {
    private final ServerSocket listener;
    private final Socket clientSocket;
    private final InetSocketAddress address;
    private final int timeoutMillis;

    private boolean started;
    private boolean closed;
    private LanPacketConnection connection;

    private LanPacketSession(ServerSocket listener, Socket clientSocket,
            InetSocketAddress address, int timeoutMillis) {
        this.listener = listener;
        this.clientSocket = clientSocket;
        this.address = address;
        this.timeoutMillis = timeoutMillis;
    }

    public static LanPacketSession host(InetSocketAddress address) throws IOException {
        Objects.requireNonNull(address, "address");
        ServerSocket listener = new ServerSocket();
        try {
            listener.setReuseAddress(true);
            listener.bind(address, 1);
            return new LanPacketSession(listener, null,
                (InetSocketAddress) listener.getLocalSocketAddress(), 0);
        } catch (IOException | RuntimeException failure) {
            LanPacketConnection.closeAfterFailure(listener, failure);
            throw failure;
        }
    }

    public static LanPacketSession client(InetSocketAddress address, int timeoutMillis) {
        Objects.requireNonNull(address, "address");
        if (timeoutMillis <= 0) {
            throw new IllegalArgumentException("A positive connection timeout is required");
        }
        return new LanPacketSession(null, new Socket(), address, timeoutMillis);
    }

    /** Returns the bound host address or the client's remote address. */
    public InetSocketAddress address() {
        return address;
    }

    /** Call once on a worker. Closing the session cancels this call and closes any accepted peer. */
    public LanPacketConnection awaitConnection() throws IOException {
        synchronized (this) {
            if (closed) {
                throw new SocketException("LAN session is closed");
            }
            if (started) {
                throw new IllegalStateException("LAN session has already started");
            }
            started = true;
        }

        try {
            LanPacketConnection peer = listener != null
                    ? LanPacketConnection.accept(listener)
                    : LanPacketConnection.connect(clientSocket, address, timeoutMillis);
            synchronized (this) {
                if (closed) {
                    IOException cancelled = new SocketException("LAN session is closed");
                    LanPacketConnection.closeAfterFailure(peer, cancelled);
                    throw cancelled;
                }
                connection = peer;
                if (listener != null) {
                    listener.close();
                }
                return peer;
            }
        } catch (IOException | RuntimeException failure) {
            LanPacketConnection.closeAfterFailure(this, failure);
            throw failure;
        }
    }

    @Override
    public void close() throws IOException {
        LanPacketConnection peer;
        synchronized (this) {
            if (closed) {
                return;
            }
            closed = true;
            peer = connection;
            connection = null;
        }
        try (ServerSocket server = listener; Socket client = clientSocket;
                LanPacketConnection connected = peer) {
            // Try-with-resources closes every allocated transport and retains suppressed errors.
        }
    }
}
