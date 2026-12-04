package com.explodearena.remaster.core.hd;

/**
 * Exchanges ordered draws between a guest capture thread and an original-frame presenter.
 * Create one feed per authenticated guest run, using the digest of the installed archive.
 */
public final class GuardedHdFrameFeed implements AutoCloseable {
    private static final int MAX_OPERATIONS = 8192;

    private final byte[] archiveHash;
    private long latestId = -1;
    private GuardedHdFrame capturing;
    private int nextOperation;
    private CapturedFrame ready;
    private boolean closed;

    private record CapturedFrame(long id, GuardedHdFrame frame) {}

    public GuardedHdFrameFeed(byte[] archiveHash) {
        if (archiveHash == null || archiveHash.length != 32) {
            throw new IllegalArgumentException("Expected the installed archive's SHA-256");
        }
        this.archiveHash = archiveHash.clone();
    }

    /** Use the identifier that the runtime associates with the presented original frame. */
    public synchronized void begin(long frameId, int width, int height, short[] before) {
        if (closed || frameId < 0 || frameId < latestId) return;
        capturing = null;
        if (frameId == latestId) {
            if (ready != null && ready.id() == frameId) ready = null;
            return;
        }

        latestId = frameId;
        nextOperation = 0;
        if (before == null) return;
        try {
            capturing = new GuardedHdFrame(width, height, before);
        } catch (IllegalArgumentException ignored) {
            // An invalid capture cannot replace the corresponding original frame.
        }
    }

    /** The producer numbers writes from zero in guest execution order. */
    public synchronized void indexed(long frameId, int sequence, GuardedHdFrame.Draw draw) {
        if (!accept(frameId, sequence)) return;
        if (draw == null) {
            capturing = null;
            return;
        }
        capturing.add(draw);
    }

    public synchronized void flash(long frameId, int sequence, short[] saved, byte[] levels,
                                   byte[] history, boolean invert, int progress) {
        if (!accept(frameId, sequence)) return;
        if (saved == null || levels == null || history == null) {
            capturing = null;
            return;
        }
        capturing.addFlash(saved, levels, history, invert, progress);
    }

    private boolean accept(long frameId, int sequence) {
        if (frameId != latestId || capturing == null) return false;
        if (sequence != nextOperation || sequence >= MAX_OPERATIONS) {
            capturing = null;
            return false;
        }
        ++nextOperation;
        return true;
    }

    /** Seal only when the runtime knows all writes, including hidden writes, were observed. */
    public synchronized void finish(long frameId, int operationCount, boolean allWritesCaptured) {
        if (frameId != latestId || capturing == null) return;
        if (allWritesCaptured && operationCount == nextOperation) {
            ready = new CapturedFrame(frameId, capturing);
        }
        capturing = null;
    }

    /** Discard a capture when a hook drops data or cannot explain a guest operation. */
    public synchronized void abandon(long frameId) {
        if (frameId == latestId) capturing = null;
        if (ready != null && ready.id() == frameId) ready = null;
    }

    /** Pass the presentation thread's original frame. A missing or invalid match returns null. */
    public GuardedHdFrame.Result compose(long frameId, GuardedHdAtlas atlas, short[] original) {
        CapturedFrame snapshot;
        synchronized (this) {
            snapshot = ready;
        }
        if (snapshot == null || snapshot.id() != frameId) return null;
        GuardedHdFrame.Result result = snapshot.frame().compose(atlas, archiveHash, original, true);
        synchronized (this) {
            return snapshot == ready ? result : null;
        }
    }

    @Override
    public synchronized void close() {
        closed = true;
        capturing = null;
        ready = null;
    }
}
