package com.explodearena.remaster.presentation;

import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Rect;

import com.explodearena.remaster.core.hd.GuardedHdAtlas;
import com.explodearena.remaster.core.hd.GuardedHdFrame;
import com.explodearena.remaster.core.hd.GuardedHdFrameFeed;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

/** Android presentation boundary for an authorized original-runtime frame producer. */
public final class OriginalFramePresenter implements AutoCloseable {
    public enum Mode { ORIGINAL, FILTERED, GUARDED_HD }

    private static final int MAX_ATLAS_BYTES = 32 * 1024 * 1024;
    private static final int MAX_CATALOG_BYTES = 3 * 1024 * 1024;
    private final Paint paint = new Paint();
    private final Rect destination = new Rect();
    private volatile GuardedHdAtlas atlas;
    private long importGeneration;
    private Bitmap originalBitmap;
    private Bitmap hdBitmap;
    private int[] originalColors;

    /** Run on the import worker. The previous pack remains active if validation fails. */
    public void loadPack(InputStream stream) throws IOException {
        long request;
        synchronized (this) {
            request = ++importGeneration;
        }
        byte[] png = null;
        byte[] catalog = null;
        try (ZipInputStream bundle = new ZipInputStream(stream)) {
            for (ZipEntry entry = bundle.getNextEntry(); entry != null;
                 entry = bundle.getNextEntry()) {
                if (entry.getName().equals("atlas.png") && png == null) {
                    png = readMember(bundle, MAX_ATLAS_BYTES);
                } else if (entry.getName().equals("catalog.eah2") && catalog == null) {
                    catalog = readMember(bundle, MAX_CATALOG_BYTES);
                } else {
                    throw new IOException("Unexpected HD bundle member");
                }
                bundle.closeEntry();
            }
        }
        if (png == null || catalog == null) {
            throw new IOException("Incomplete HD bundle");
        }
        GuardedHdAtlas validated = GuardedHdAtlas.load(new ByteArrayInputStream(catalog), png,
                OriginalFramePresenter::decodePixels);
        synchronized (this) {
            if (request == importGeneration) atlas = validated;
        }
    }

    public synchronized void unloadPack() {
        ++importGeneration;
        atlas = null;
    }

    private static byte[] readMember(InputStream input, int limit) throws IOException {
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        byte[] buffer = new byte[8192];
        for (int count = input.read(buffer); count != -1; count = input.read(buffer)) {
            if (count > limit - output.size()) {
                throw new IOException("HD bundle member exceeds its size limit");
            }
            output.write(buffer, 0, count);
        }
        return output.toByteArray();
    }

    private static GuardedHdAtlas.Pixels decodePixels(byte[] png, int width, int height)
            throws IOException {
        BitmapFactory.Options options = new BitmapFactory.Options();
        options.inScaled = false;
        options.inPremultiplied = false;
        options.inPreferredConfig = Bitmap.Config.ARGB_8888;
        Bitmap source = BitmapFactory.decodeByteArray(png, 0, png.length, options);
        if (source == null) {
            throw new IOException("Could not decode HD atlas");
        }
        try {
            if (source.getWidth() != width || source.getHeight() != height) {
                throw new IOException("HD atlas decoded to unexpected dimensions");
            }
            int[] pixels = new int[width * height];
            source.getPixels(pixels, 0, width, 0, 0, width, height);
            return new GuardedHdAtlas.Pixels(pixels);
        } finally {
            source.recycle();
        }
    }

    /**
     * Call on the presentation thread. All writes and the original RGB565 frame must come
     * from the same authorized VM step. Missing evidence presents the original guest frame.
     */
    public int draw(Canvas canvas, Rect area, int width, int height, short[] original,
                    GuardedHdFrame drawStream, byte[] archiveHash, boolean allWritesCaptured,
                    Mode mode) {
        verifyGeometry(width, height, original);
        if (area.isEmpty()) return 0;
        GuardedHdAtlas current = atlas;
        GuardedHdFrame.Result hd = mode == Mode.GUARDED_HD && drawStream != null && current != null
                ? drawStream.compose(current, archiveHash, original, allWritesCaptured) : null;
        return present(canvas, area, width, height, original, hd, mode);
    }

    /**
     * Present independently delivered original pixels and the capture for the same frame ID.
     * A late, missing or invalid capture leaves the original presentation path available.
     */
    public int draw(Canvas canvas, Rect area, int width, int height, short[] original,
                    GuardedHdFrameFeed feed, long frameId, Mode mode) {
        verifyGeometry(width, height, original);
        if (area.isEmpty()) return 0;
        GuardedHdAtlas current = atlas;
        GuardedHdFrame.Result hd = mode == Mode.GUARDED_HD && feed != null && current != null
                ? feed.compose(frameId, current, original) : null;
        return present(canvas, area, width, height, original, hd, mode);
    }

    private static void verifyGeometry(int width, int height, short[] original) {
        if (width <= 0 || height <= 0 || width > 512 || height > 512
                || original.length != width * height) {
            throw new IllegalArgumentException("Invalid original frame geometry");
        }
    }

    private int present(Canvas canvas, Rect area, int width, int height, short[] original,
                        GuardedHdFrame.Result hd, Mode mode) {
        if (hd != null && (hd.width != width * GuardedHdAtlas.SCALE
                || hd.height != height * GuardedHdAtlas.SCALE)) {
            hd = null;
        }
        Bitmap frame;
        if (hd == null) {
            if (originalColors == null || originalColors.length != original.length) {
                originalColors = new int[original.length];
            }
            for (int i = 0; i < original.length; i++) {
                int color = original[i] & 0xffff;
                int red = (color >>> 11) * 255 / 31;
                int green = ((color >>> 5) & 63) * 255 / 63;
                int blue = (color & 31) * 255 / 31;
                originalColors[i] = 0xff000000 | red << 16 | green << 8 | blue;
            }
            originalBitmap = updateBitmap(originalBitmap, width, height, originalColors);
            frame = originalBitmap;
        } else {
            hdBitmap = updateBitmap(hdBitmap, hd.width, hd.height, hd.argb);
            frame = hdBitmap;
        }

        double scale = Math.min((double) area.width() / width, (double) area.height() / height);
        int fittedWidth = (int) Math.round(width * scale);
        int fittedHeight = (int) Math.round(height * scale);
        int left = area.left + (area.width() - fittedWidth) / 2;
        int top = area.top + (area.height() - fittedHeight) / 2;
        destination.set(left, top, left + fittedWidth, top + fittedHeight);
        paint.setFilterBitmap(mode == Mode.FILTERED);
        canvas.drawBitmap(frame, null, destination, paint);
        return hd == null ? 0 : hd.substitutedDraws;
    }

    private static Bitmap updateBitmap(Bitmap previous, int width, int height, int[] pixels) {
        Bitmap bitmap = previous;
        if (bitmap == null || bitmap.getWidth() != width || bitmap.getHeight() != height) {
            bitmap = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
        }
        bitmap.setPixels(pixels, 0, width, 0, 0, width, height);
        return bitmap;
    }

    /** Call on the presentation thread after import and guest presentation have stopped. */
    @Override
    public void close() {
        unloadPack();
        originalBitmap = null;
        hdBitmap = null;
        originalColors = null;
    }
}
