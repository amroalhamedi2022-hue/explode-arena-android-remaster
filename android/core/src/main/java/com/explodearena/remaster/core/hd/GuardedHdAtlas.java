package com.explodearena.remaster.core.hd;

import java.io.BufferedInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Arrays;
import java.util.HashMap;
import java.util.Map;
import java.util.Objects;
import java.util.regex.Pattern;

/** Archive-scoped bindings for verified 4x indexed draws. */
public final class GuardedHdAtlas {
    public static final int SCALE = 4;
    private static final int MAX_ATLAS_EDGE = 4096;
    private static final int MAX_BINDINGS = 16384;
    private static final int SHA256_SIZE = 32;
    private static final Pattern FILENAME = Pattern.compile("[a-z0-9][a-z0-9_.-]{0,79}");

    @FunctionalInterface
    public interface PngDecoder {
        Pixels decode(byte[] png, int width, int height) throws IOException;
    }

    /** ARGB pixels in top-left, row-major order. The loader takes a defensive copy. */
    public static final class Pixels {
        public final int[] argb;

        public Pixels(int[] argb) {
            this.argb = Objects.requireNonNull(argb);
        }
    }

    private static final class Identity {
        final String file;
        final int offset, bpp, width, height;
        final byte[] sourceHash;
        final byte[] paletteHash;

        Identity(String file, int offset, int bpp, int width, int height,
                 byte[] sourceHash, byte[] paletteHash) {
            this.file = file;
            this.offset = offset;
            this.bpp = bpp;
            this.width = width;
            this.height = height;
            this.sourceHash = sourceHash;
            this.paletteHash = paletteHash;
        }

        @Override
        public boolean equals(Object other) {
            if (!(other instanceof Identity)) return false;
            Identity identity = (Identity) other;
            return offset == identity.offset && bpp == identity.bpp && width == identity.width
                    && height == identity.height && file.equals(identity.file)
                    && Arrays.equals(sourceHash, identity.sourceHash)
                    && Arrays.equals(paletteHash, identity.paletteHash);
        }

        @Override
        public int hashCode() {
            int value = 31 * file.hashCode() + offset;
            value = 31 * value + bpp;
            value = 31 * value + width;
            value = 31 * value + height;
            value = 31 * value + Arrays.hashCode(sourceHash);
            return 31 * value + Arrays.hashCode(paletteHash);
        }
    }

    static final class Region {
        final int x;
        final int y;

        Region(int x, int y) {
            this.x = x;
            this.y = y;
        }
    }

    private final byte[] archiveHash;
    private final int width;
    private final int[] atlas;
    private final Map<Identity, Region> bindings;

    private GuardedHdAtlas(byte[] archiveHash, int width, int[] atlas,
                           Map<Identity, Region> bindings) {
        this.archiveHash = archiveHash;
        this.width = width;
        this.atlas = atlas.clone();
        this.bindings = bindings;
    }

    public static GuardedHdAtlas load(InputStream catalog, byte[] png, PngDecoder decoder)
            throws IOException {
        if (png.length < 33 || png.length > 32 * 1024 * 1024
                || !Arrays.equals(Arrays.copyOf(png, 8),
                        new byte[] {(byte) 137, 80, 78, 71, 13, 10, 26, 10})) {
            throw new IOException("Invalid or oversized atlas PNG");
        }
        try (DataInputStream input = new DataInputStream(new BufferedInputStream(catalog))) {
            if (input.readInt() != 0x45414832) throw new IOException("Invalid HD catalog magic");
            byte[] archive = readHash(input);
            if (!MessageDigest.isEqual(readHash(input), digest(png))) {
                throw new IOException("Atlas hash differs from draw catalog");
            }
            int width = input.readUnsignedShort();
            int height = input.readUnsignedShort();
            if (width < SCALE || height < SCALE || width > MAX_ATLAS_EDGE
                    || height > MAX_ATLAS_EDGE || pngInt(png, 8) != 13
                    || pngInt(png, 12) != 0x49484452 || pngInt(png, 16) != width
                    || pngInt(png, 20) != height) {
                throw new IOException("Invalid atlas dimensions");
            }
            int count = input.readInt();
            if (count <= 0 || count > MAX_BINDINGS) throw new IOException("Invalid binding count");
            Map<Identity, Region> bindings = new HashMap<>();
            for (int i = 0; i < count; i++) {
                String file = input.readUTF();
                int offset = input.readInt();
                int bpp = input.readUnsignedByte();
                int sourceWidth = input.readUnsignedShort();
                int sourceHeight = input.readUnsignedShort();
                Identity identity = new Identity(file, offset, bpp, sourceWidth, sourceHeight,
                                                 readHash(input), readHash(input));
                int x = input.readUnsignedShort();
                int y = input.readUnsignedShort();
                if (!FILENAME.matcher(file).matches() || offset < 0
                        || !validShape(bpp, sourceWidth, sourceHeight)
                        || x > width - sourceWidth * SCALE || y > height - sourceHeight * SCALE
                        || bindings.putIfAbsent(identity, new Region(x, y)) != null) {
                    throw new IOException("Invalid or duplicate draw binding");
                }
            }
            if (input.read() != -1) throw new IOException("Unexpected bytes after draw catalog");
            Pixels pixels = decoder.decode(png, width, height);
            if (pixels == null || pixels.argb.length != width * height) {
                throw new IOException("Atlas decoder returned invalid pixels");
            }
            return new GuardedHdAtlas(archive, width, pixels.argb, bindings);
        }
    }

    private static final ThreadLocal<MessageDigest> SHA256 = ThreadLocal.withInitial(() -> {
        try {
            return MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException impossible) {
            throw new AssertionError(impossible);
        }
    });

    static byte[] digest(byte[] bytes) {
        return SHA256.get().digest(bytes);
    }

    private static byte[] readHash(DataInputStream input) throws IOException {
        byte[] bytes = new byte[SHA256_SIZE];
        input.readFully(bytes);
        return bytes;
    }

    private static int pngInt(byte[] png, int index) {
        return ((png[index] & 255) << 24) | ((png[index + 1] & 255) << 16)
                | ((png[index + 2] & 255) << 8) | (png[index + 3] & 255);
    }

    boolean matchesArchive(byte[] candidate) {
        return candidate != null && MessageDigest.isEqual(archiveHash, candidate);
    }

    private static boolean validShape(int bpp, int width, int height) {
        return width > 0 && width <= 512 && height > 0 && height <= 512
                && ((bpp == 4 && width == 8 && height == 8) || bpp == 8);
    }

    Region resolve(String file, int offset, int bpp, int sourceWidth, int sourceHeight,
                   byte[] indexed, byte[] paletteBytes) {
        if (file == null || offset < 0 || !validShape(bpp, sourceWidth, sourceHeight)
                || indexed.length != (sourceWidth * sourceHeight * bpp + 7) / 8
                || paletteBytes.length != 2 * (1 << bpp)) return null;
        return bindings.get(new Identity(file, offset, bpp, sourceWidth, sourceHeight,
                                         digest(indexed), digest(paletteBytes)));
    }

    int color(Region region, int x, int y) {
        return atlas[(region.y + y) * width + region.x + x];
    }
}
