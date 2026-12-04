package com.explodearena.remaster.core.hd;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.List;
import java.util.Objects;

/** Replays a complete original draw stream before attempting any texture substitution. */
public final class GuardedHdFrame {
    private static final int MAX_FRAME_EDGE = 512;
    private static final int MAX_DRAWS = 8192;
    private static final int MAX_CAPTURE_BYTES = 8 * 1024 * 1024;
    private static final int MAX_DRAW_PIXELS = 1024 * 1024;

    public enum Mode {
        OPAQUE, INDEX_ZERO_KEY, KEYED_75_PERCENT, KEYED_50_PERCENT, KEYED_25_PERCENT,
        KEYED_ADD, KEYED_SUBTRACT, KEYED_SHADOW;

        boolean blends() {
            return this != OPAQUE && this != INDEX_ZERO_KEY;
        }
    }

    /** Destination and viewport clip use logical top-left coordinates. */
    public static final class Draw {
        private final String filename;
        private final int offset, bpp, width, height, left, top;
        private final int clipLeft, clipTop, clipRight, clipBottom;
        private final byte[] indexed, palette;
        private final Mode mode;

        public Draw(String filename, int offset, int bpp, int width, int height,
                    int left, int top, int clipLeft, int clipTop, int clipRight, int clipBottom,
                    byte[] indexed, byte[] palette, Mode mode) {
            if ((bpp != 4 && bpp != 8) || width <= 0 || height <= 0 || width > MAX_FRAME_EDGE
                    || height > MAX_FRAME_EDGE || clipLeft > clipRight || clipTop > clipBottom
                    || indexed.length != (width * height * bpp + 7) / 8
                    || palette.length != 2 * (1 << bpp)) {
                throw new IllegalArgumentException("Invalid captured indexed draw");
            }
            this.filename = filename;
            this.offset = offset;
            this.bpp = bpp;
            this.width = width;
            this.height = height;
            this.left = left;
            this.top = top;
            this.clipLeft = clipLeft;
            this.clipTop = clipTop;
            this.clipRight = clipRight;
            this.clipBottom = clipBottom;
            this.indexed = indexed.clone();
            this.palette = palette.clone();
            this.mode = Objects.requireNonNull(mode);
        }

        private int paletteIndex(int x, int y) {
            int position = y * width + x;
            if (bpp == 8) return indexed[position] & 255;
            int pair = indexed[position / 2] & 255;
            return position % 2 == 0 ? pair & 15 : pair >> 4;
        }

        private int originalColor(int index) {
            return (palette[2 * index] & 255) | ((palette[2 * index + 1] & 255) << 8);
        }

        private boolean visible(int index) {
            return mode == Mode.OPAQUE || index != 0;
        }
    }

    public static final class Result {
        public final int width;
        public final int height;
        public final int substitutedDraws;
        public final int[] argb;

        private Result(int width, int height, int substitutedDraws, int[] argb) {
            this.width = width;
            this.height = height;
            this.substitutedDraws = substitutedDraws;
            this.argb = argb;
        }
    }

    private final int width, height;
    private final short clear;
    private final short[] initial;
    private final List<Draw> draws = new ArrayList<>();
    private final List<Flash> flashes = new ArrayList<>();
    private boolean complete = true;
    private int captureBytes;
    private int drawPixels;

    public GuardedHdFrame(int width, int height, short clear) {
        this(width, height, clear, null);
    }

    /** Seed replay with the original pixels captured immediately before the first draw. */
    public GuardedHdFrame(int width, int height, short[] initialPixels) {
        this(width, height, (short) 0, Objects.requireNonNull(initialPixels));
    }

    private GuardedHdFrame(int width, int height, short clear, short[] initialPixels) {
        if (width <= 0 || height <= 0 || width > MAX_FRAME_EDGE || height > MAX_FRAME_EDGE) {
            throw new IllegalArgumentException("Unsupported frame dimensions");
        }
        this.width = width;
        this.height = height;
        this.clear = clear;
        if (initialPixels != null && initialPixels.length != width * height) {
            throw new IllegalArgumentException("Invalid initial frame length");
        }
        this.initial = initialPixels == null ? null : initialPixels.clone();
    }

    public void add(Draw draw) {
        if (!complete) return;
        Objects.requireNonNull(draw);
        Bounds box = new Bounds(draw, width, height);
        if (box.empty()) return;
        int bytes = draw.indexed.length + draw.palette.length;
        int pixels = (box.right - box.left) * (box.bottom - box.top);
        if (draws.size() == MAX_DRAWS || captureBytes + bytes > MAX_CAPTURE_BYTES
                || drawPixels + pixels > MAX_DRAW_PIXELS) {
            abandon();
            return;
        }
        captureBytes += bytes;
        drawPixels += pixels;
        draws.add(draw);
    }

    private record Flash(int index, short[] source, short[] strength) {}

    /** Record the publisher transition from the original guarded bitmap and history maps. */
    public void addFlash(short[] saved, byte[] thresholds, byte[] initialHistory,
                         boolean invert, int progress) {
        if (!complete) return;
        int pitch = width + 16;
        int length = pitch * (height + 9);
        if (width != 176 || height != 208 || progress < 0 || progress > 256
                || saved.length != length || thresholds.length != length
                || initialHistory.length != length || flashes.size() == 4) {
            abandon();
            return;
        }
        byte[] history = initialHistory.clone();
        for (int i = 7 * pitch; i < 9 * pitch; i++) {
            if ((thresholds[i] & 255) < progress) {
                history[i] = (byte) Math.min(255, (history[i] & 255) + 32);
            }
        }
        short[] source = new short[width * height];
        short[] strength = new short[source.length];
        for (int y = 0; y < height; y++) {
            for (int x = 0; x < pitch; x++) {
                int i = (y + 8) * pitch + x;
                int below = history[i + pitch] & 255;
                if ((thresholds[i + pitch] & 255) < progress) {
                    history[i + pitch] = (byte) Math.min(255, below + 64);
                }
                int value = (below + (history[i - 1] & 255) + (history[i + 1] & 255)
                        + (history[i - pitch] & 255)) / 4;
                history[i] = (byte) value;
                if (x >= 8 && x < width + 8) {
                    int pixel = y * width + x - 8;
                    source[pixel] = saved[i];
                    strength[pixel] = (short) (invert ? 256 - value : value);
                }
            }
        }
        flashes.add(new Flash(draws.size(), source, strength));
    }

    private static int flashColor(int color, int strength) {
        if (strength > 192) return 65535;
        int amount = strength / 8;
        return Math.min(31, (color >>> 11) + amount) << 11
                | Math.min(31, ((color >>> 6) & 31) + amount) << 6
                | Math.min(31, (color & 31) + amount);
    }

    /** Call for an unsupported operation or a dropped hook. */
    public void abandon() {
        complete = false;
        draws.clear();
        flashes.clear();
    }

    /**
     * Returns null when the caller should present its original frame. The authorized runtime must
     * explicitly confirm stream completeness, including all writes that could be hidden by the
     * original palette or that could become visible only after replacement.
     */
    public Result compose(GuardedHdAtlas atlas, byte[] archiveHash, short[] original,
                          boolean allWritesCaptured) {
        if (!complete || !allWritesCaptured || atlas == null || !atlas.matchesArchive(archiveHash)
                || original.length != width * height) return null;

        short[] baseline = initial == null ? new short[original.length] : initial.clone();
        if (initial == null) Arrays.fill(baseline, clear);
        int flashIndex = 0;
        for (int i = 0; i <= draws.size(); i++) {
            while (flashIndex < flashes.size() && flashes.get(flashIndex).index() == i) {
                Flash flash = flashes.get(flashIndex++);
                if (!Arrays.equals(flash.source(), baseline)) return null;
                for (int pixel = 0; pixel < baseline.length; pixel++) {
                    baseline[pixel] = (short) flashColor(baseline[pixel] & 65535, flash.strength()[pixel]);
                }
            }
            if (i == draws.size()) break;
            Draw draw = draws.get(i);
            Bounds box = new Bounds(draw, width, height);
            for (int y = box.top; y < box.bottom; y++) {
                for (int x = box.left; x < box.right; x++) {
                    int index = draw.paletteIndex(x - draw.left, y - draw.top);
                    if (draw.visible(index)) {
                        int target = y * width + x;
                        baseline[target] = (short) blend(draw.mode, draw.originalColor(index),
                                                        baseline[target] & 65535);
                    }
                }
            }
        }
        if (!Arrays.equals(original, baseline)) return null;

        List<GuardedHdAtlas.Region> replacements = new ArrayList<>(draws.size());
        int substitutedDraws = 0;
        Map<GuardedHdAtlas.Region, Boolean> opaqueCoverage = new IdentityHashMap<>();
        Map<GuardedHdAtlas.Region, Boolean> keyedCoverage = new IdentityHashMap<>();
        for (Draw draw : draws) {
            Bounds visible = new Bounds(draw, width, height);
            GuardedHdAtlas.Region region = draw.mode.blends() || visible.empty() ? null
                    : atlas.resolve(draw.filename, draw.offset, draw.bpp,
                                    draw.width, draw.height, draw.indexed, draw.palette);
            if (region != null) {
                Map<GuardedHdAtlas.Region, Boolean> coverage = draw.mode == Mode.OPAQUE
                        ? opaqueCoverage : keyedCoverage;
                // Atlas positions can be shared by distinct bindings. Keyed masks must use
                // the fully verified draw identity, not the coordinates at which it is stored.
                if (!coverage.computeIfAbsent(region, match -> preservesCoverage(atlas, match, draw))) {
                    region = null;
                }
            }
            if (region != null) substitutedDraws++;
            replacements.add(region);
        }
        if (substitutedDraws == 0) return null;

        int density = GuardedHdAtlas.SCALE;
        int outputWidth = width * density;
        int outputHeight = height * density;
        int[] output = new int[outputWidth * outputHeight];
        if (initial == null) {
            Arrays.fill(output, argb(clear & 65535));
        } else {
            for (int y = 0; y < outputHeight; y++) {
                for (int x = 0; x < outputWidth; x++) {
                    output[y * outputWidth + x] = argb(initial[y / density * width + x / density] & 65535);
                }
            }
        }
        flashIndex = 0;
        for (int i = 0; i <= draws.size(); i++) {
            while (flashIndex < flashes.size() && flashes.get(flashIndex).index() == i) {
                Flash flash = flashes.get(flashIndex++);
                for (int y = 0; y < outputHeight; y++) {
                    for (int x = 0; x < outputWidth; x++) {
                        int offset = y * outputWidth + x;
                        int strength = flash.strength()[y / density * width + x / density];
                        output[offset] = argb(flashColor(rgb565(output[offset]), strength));
                    }
                }
            }
            if (i == draws.size()) break;
            Draw draw = draws.get(i);
            GuardedHdAtlas.Region region = replacements.get(i);
            Bounds box = new Bounds(draw, width, height);
            for (int y = box.top; y < box.bottom; y++) {
                for (int x = box.left; x < box.right; x++) {
                    int sourceX = x - draw.left;
                    int sourceY = y - draw.top;
                    int index = draw.paletteIndex(sourceX, sourceY);
                    if (!draw.visible(index)) continue;
                    int color = draw.originalColor(index);
                    int base = y * density * outputWidth + x * density;
                    int originalArgb = region == null ? argb(color) : 0;
                    for (int dy = 0; dy < density; dy++) {
                        for (int dx = 0; dx < density; dx++) {
                            int target = base + dy * outputWidth + dx;
                            if (region != null) {
                                output[target] = atlas.color(region, sourceX * density + dx,
                                                             sourceY * density + dy);
                            } else if (draw.mode.blends()) {
                                output[target] = argb(blend(draw.mode, color, rgb565(output[target])));
                            } else {
                                output[target] = originalArgb;
                            }
                        }
                    }
                }
            }
        }
        return new Result(outputWidth, outputHeight, substitutedDraws, output);
    }

    private static boolean preservesCoverage(GuardedHdAtlas atlas, GuardedHdAtlas.Region region,
                                             Draw draw) {
        int density = GuardedHdAtlas.SCALE;
        for (int y = 0; y < draw.height * density; y++) {
            for (int x = 0; x < draw.width * density; x++) {
                int alpha = atlas.color(region, x, y) >>> 24;
                // The original index mask always controls writes, including opaque index zero.
                if (draw.visible(draw.paletteIndex(x / density, y / density)) && alpha != 255) {
                    return false;
                }
            }
        }
        return true;
    }

    private static int blend(Mode mode, int source, int destination) {
        if (!mode.blends()) return source;
        return blendChannel(mode, source >>> 11, destination >>> 11) << 11
                | blendChannel(mode, (source >>> 6) & 31, (destination >>> 6) & 31) << 6
                | blendChannel(mode, source & 31, destination & 31);
    }

    private static int blendChannel(Mode mode, int source, int destination) {
        switch (mode) {
            case KEYED_75_PERCENT: return (3 * source + destination) / 4;
            case KEYED_50_PERCENT: return (source + destination) / 2;
            case KEYED_25_PERCENT: return (source + 3 * destination) / 4;
            case KEYED_ADD: return Math.min(31, source + destination);
            case KEYED_SUBTRACT: return Math.max(0, destination - source);
            case KEYED_SHADOW: return 3 * destination / 4;
            default: throw new IllegalArgumentException("Not a blend mode");
        }
    }

    private static int rgb565(int color) {
        int red = ((color >>> 16 & 255) * 31 + 127) / 255;
        int green = ((color >>> 8 & 255) * 63 + 127) / 255;
        int blue = ((color & 255) * 31 + 127) / 255;
        return red << 11 | green << 5 | blue;
    }

    private static int argb(int rgb565) {
        int red = ((rgb565 >> 11) & 31) * 255 / 31;
        int green = ((rgb565 >> 5) & 63) * 255 / 63;
        int blue = (rgb565 & 31) * 255 / 31;
        return 0xff000000 | (red << 16) | (green << 8) | blue;
    }

    private static final class Bounds {
        final int left, top, right, bottom;

        Bounds(Draw draw, int width, int height) {
            left = Math.max(0, Math.max(draw.left, draw.clipLeft));
            top = Math.max(0, Math.max(draw.top, draw.clipTop));
            right = (int) Math.min(width, Math.min((long) draw.left + draw.width, draw.clipRight));
            bottom = (int) Math.min(height, Math.min((long) draw.top + draw.height, draw.clipBottom));
        }

        boolean empty() {
            return left >= right || top >= bottom;
        }
    }
}
