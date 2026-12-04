package com.explodearena.remaster.core.hd;

import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.zip.ZipFile;
import javax.imageio.ImageIO;

/** Headless JVM check for archive guard, ordered replay parity, clipping and original fallback. */
public final class GuardedHdFrameCheck {
    private static final int RED = 0xf800;
    private static final int GREEN = 0x07e0;
    private static final int BLUE = 0x001f;
    private static final int MAGENTA = 0xf81f;
    private static final byte[] ARCHIVE = GuardedHdAtlas.digest(new byte[] {1});
    private static final String TILE = "test.brk.dat";
    private static final String SPRITE = "test.nps.and.dat";

    public static void main(String[] args) throws IOException {
        byte[] indexed = new byte[32];
        Arrays.fill(indexed, (byte) 0x11);
        indexed[0] = 0x20; // Transparent first pixel, green second pixel.
        byte[] palette = palette(4, BLUE, RED, GREEN);
        byte[] sprite = {1, 0, 1, 1, 1, 1};
        byte[] spritePalette = palette(8, MAGENTA, BLUE, MAGENTA);
        byte[] png = atlasPng();
        byte[] catalog = catalog(png, indexed, palette, sprite, spritePalette);
        GuardedHdAtlas atlas = load(catalog, png);

        GuardedHdFrame frame = new GuardedHdFrame(9, 8, (short) BLUE);
        frame.add(draw(TILE, 128, 4, 8, 8, 0, 0, 9, 8, indexed, palette,
                       GuardedHdFrame.Mode.INDEX_ZERO_KEY));
        frame.add(draw(SPRITE, 512, 8, 3, 2, 2, 0, 4, 8, sprite, spritePalette,
                       GuardedHdFrame.Mode.INDEX_ZERO_KEY));
        frame.add(draw("unknown.dat", 0, 8, 1, 1, 4, 0, 9, 8, new byte[] {2}, spritePalette,
                       GuardedHdFrame.Mode.OPAQUE));

        short[] original = new short[9 * 8];
        Arrays.fill(original, (short) BLUE);
        for (int y = 0; y < 8; y++) Arrays.fill(original, y * 9, y * 9 + 8, (short) RED);
        original[0] = (short) BLUE;
        original[1] = (short) GREEN;
        original[2] = (short) BLUE;
        original[4] = (short) MAGENTA;
        original[11] = (short) BLUE;
        original[12] = (short) BLUE;

        GuardedHdFrame.Result result = frame.compose(atlas, ARCHIVE, original, true);
        require(result != null && result.substitutedDraws == 2);
        require(result.width == 36 && result.height == 32);
        require(result.argb[0] == 0xff0000ff); // transparent tile pixel preserves original clear
        require(result.argb[4] == 0xffffff00); // 4x artwork differs within one logical pixel
        require(result.argb[5] == 0xffeeaa00);
        require(result.argb[8] == 0xff00ffff); // later sprite replaces earlier tile
        require(result.argb[12] == 0xffeeaa00); // sprite color key preserves earlier tile
        require(result.argb[16] == 0xffff00ff); // unbound later draw still composes in order
        require(frame.compose(atlas, ARCHIVE, original, false) == null);
        require(frame.compose(atlas, new byte[32], original, true) == null);
        original[9] = 0;
        require(frame.compose(atlas, ARCHIVE, original, true) == null);
        original[9] = (short) RED;
        frame.abandon();
        require(frame.compose(atlas, ARCHIVE, original, true) == null);

        byte[] changed = palette.clone();
        changed[changed.length - 1] ^= 1;
        require(atlas.resolve(TILE, 128, 4, 8, 8, indexed, changed) == null);
        require(atlas.resolve(TILE, 129, 4, 8, 8, indexed, palette) == null);
        require(atlas.resolve(TILE, 128, 4, 8, 7, indexed, palette) == null);
        require(atlas.resolve(TILE, 128, 8, 8, 8, indexed, palette) == null);
        require(atlas.resolve("different.dat", 128, 4, 8, 8, indexed, palette) == null);
        require(atlas.resolve(TILE, 128, 4, 8, 8, Arrays.copyOf(indexed, 31), palette) == null);
        require(atlas.resolve(TILE, 128, 4, 8, 8, indexed, Arrays.copyOf(palette, 31)) == null);
        changed = indexed.clone();
        changed[31] ^= 1;
        require(atlas.resolve(TILE, 128, 4, 8, 8, changed, palette) == null);

        GuardedHdFrame wrongAlpha = new GuardedHdFrame(8, 8, (short) BLUE);
        wrongAlpha.add(draw(TILE, 128, 4, 8, 8, 0, 0, 8, 8, indexed, palette,
                            GuardedHdFrame.Mode.OPAQUE));
        short[] opaque = new short[64];
        Arrays.fill(opaque, (short) RED);
        opaque[0] = (short) BLUE;
        opaque[1] = (short) GREEN;
        require(wrongAlpha.compose(atlas, ARCHIVE, opaque, true) == null);

        GuardedHdFrame overlap = new GuardedHdFrame(8, 8, (short) BLUE);
        overlap.add(draw(TILE, 128, 4, 8, 8, 0, 0, 8, 8, indexed, palette,
                         GuardedHdFrame.Mode.INDEX_ZERO_KEY));
        overlap.add(draw(TILE, 128, 4, 8, 8, 0, 0, 8, 8, indexed, palette,
                         GuardedHdFrame.Mode.KEYED_ADD));
        short[] blended = opaque.clone();
        blended[1] = (short) 0x07c0;
        GuardedHdFrame.Result blendedHd = overlap.compose(atlas, ARCHIVE, blended, true);
        require(blendedHd.substitutedDraws == 1);
        require(blendedHd.argb[4] == 0xfffffa00); // green addition preserves red from the HD tile
        short[] seed = new short[64];
        seed[0] = (short) GREEN;
        GuardedHdFrame seeded = new GuardedHdFrame(8, 8, seed);
        seed[0] = (short) MAGENTA;
        seeded.add(draw(TILE, 128, 4, 8, 8, 0, 0, 8, 8, indexed, palette,
                        GuardedHdFrame.Mode.INDEX_ZERO_KEY));
        short[] expectedSeeded = opaque.clone();
        expectedSeeded[0] = (short) GREEN;
        require(seeded.compose(atlas, ARCHIVE, expectedSeeded, true).argb[0] == 0xff00ff00);
        short[] wrongBlend = blended.clone();
        wrongBlend[3] = (short) BLUE;
        require(overlap.compose(atlas, ARCHIVE, wrongBlend, true) == null);

        checkFrameFeed(atlas, indexed, palette, seed, expectedSeeded);
        checkFlashOrder(atlas, indexed, palette);

        byte[] corrupt = png.clone();
        corrupt[corrupt.length - 1] ^= 1;
        try {
            load(catalog, corrupt);
            throw new AssertionError("PNG hash mismatch was accepted");
        } catch (IOException expected) {
            // Invalid pack must stay inactive.
        }
        System.out.println("Guarded HD ordered frame checks passed");
        if (args.length == 2) checkPrivate(Path.of(args[0]), Path.of(args[1]));
    }

    private static void checkFrameFeed(GuardedHdAtlas atlas, byte[] indexed, byte[] palette,
                                       short[] seed, short[] expected) {
        short[] initial = seed.clone();
        initial[0] = (short) GREEN;
        GuardedHdFrame.Draw tile = draw(TILE, 128, 4, 8, 8, 0, 0, 8, 8, indexed, palette,
                                        GuardedHdFrame.Mode.INDEX_ZERO_KEY);
        GuardedHdFrameFeed feed = new GuardedHdFrameFeed(ARCHIVE);
        try (feed) {
            feed.begin(10, 8, 8, initial);
            feed.indexed(10, 0, tile);
            require(feed.compose(10, atlas, expected) == null);
            feed.finish(10, 1, true);
            require(feed.compose(10, atlas, expected).substitutedDraws == 1);
            require(feed.compose(9, atlas, expected) == null);
            require(feed.compose(11, atlas, expected) == null);
            short[] changed = expected.clone();
            changed[0] = (short) MAGENTA;
            require(feed.compose(10, atlas, changed) == null);

            feed.begin(11, 8, 8, initial);
            feed.indexed(11, 1, tile);
            feed.indexed(11, 0, tile);
            feed.finish(11, 1, true);
            require(feed.compose(11, atlas, expected) == null);

            feed.begin(12, 8, 8, initial);
            feed.indexed(11, 0, tile);
            feed.indexed(12, 0, tile);
            feed.finish(12, 2, true);
            require(feed.compose(12, atlas, expected) == null);

            feed.begin(13, 8, 8, initial);
            feed.indexed(13, 0, tile);
            feed.finish(13, 1, false);
            require(feed.compose(13, atlas, expected) == null);

            feed.begin(14, 8, 8, initial);
            feed.indexed(14, 0, tile);
            feed.finish(14, 1, true);
            require(feed.compose(14, atlas, expected) != null);
            require(feed.compose(10, atlas, expected) == null);
            feed.abandon(14);
            require(feed.compose(14, atlas, expected) == null);

            feed.begin(15, 8, 8, initial);
            feed.indexed(15, 0, tile);
            feed.finish(15, 1, true);
            feed.begin(15, 8, 8, initial);
            require(feed.compose(15, atlas, expected) == null);

            feed.begin(16, 8, 8, initial);
            feed.indexed(16, 0, tile);
            feed.finish(16, 1, true);
            require(feed.compose(16, atlas, expected) != null);
        }
        require(feed.compose(16, atlas, expected) == null);
        feed.begin(17, 8, 8, initial);
        feed.indexed(17, 0, tile);
        feed.finish(17, 1, true);
        require(feed.compose(17, atlas, expected) == null);
    }

    private static void checkFlashOrder(GuardedHdAtlas atlas, byte[] indexed, byte[] palette) {
        int width = 176;
        int height = 208;
        int pitch = width + 16;
        short[] saved = new short[pitch * (height + 9)];
        Arrays.fill(saved, (short) BLUE);
        short[] original = new short[width * height];
        Arrays.fill(original, (short) 0xffff);
        for (int y = 0; y < 8; y++) {
            Arrays.fill(saved, (y + 8) * pitch + 8, (y + 8) * pitch + 16, (short) RED);
            Arrays.fill(original, y * width + 8, y * width + 16, (short) RED);
        }
        saved[8 * pitch + 8] = (short) BLUE;
        saved[8 * pitch + 9] = (short) GREEN;
        original[8] = (short) 0xffff;
        original[9] = (short) GREEN;
        byte[] mask = new byte[saved.length];

        GuardedHdFrame frame = new GuardedHdFrame(width, height, (short) BLUE);
        frame.add(draw(TILE, 128, 4, 8, 8, 0, 0, width, height, indexed, palette,
                       GuardedHdFrame.Mode.INDEX_ZERO_KEY));
        frame.addFlash(saved, mask, mask, true, 0);
        frame.add(draw(TILE, 128, 4, 8, 8, 8, 0, width, height, indexed, palette,
                       GuardedHdFrame.Mode.INDEX_ZERO_KEY));
        GuardedHdFrame.Result result = frame.compose(atlas, ARCHIVE, original, true);
        require(result != null && result.substitutedDraws == 2);
        require(result.argb[4] == 0xffffffff);
        require(result.argb[36] == 0xffffff00);
        require(result.argb[37] == 0xffeeaa00);

        GuardedHdFrame rejected = new GuardedHdFrame(width, height, (short) BLUE);
        saved[8 * pitch + 8] ^= 1;
        rejected.add(draw(TILE, 128, 4, 8, 8, 0, 0, width, height, indexed, palette,
                          GuardedHdFrame.Mode.INDEX_ZERO_KEY));
        rejected.addFlash(saved, mask, mask, true, 0);
        rejected.add(draw(TILE, 128, 4, 8, 8, 8, 0, width, height, indexed, palette,
                          GuardedHdFrame.Mode.INDEX_ZERO_KEY));
        // Even a white flash that hides the bad source must never admit HD substitutions.
        require(rejected.compose(atlas, ARCHIVE, original, true) == null);
    }

    private static GuardedHdFrame.Draw draw(
            String file, int offset, int bpp, int width, int height, int left, int top,
            int right, int bottom, byte[] indexed, byte[] palette, GuardedHdFrame.Mode mode) {
        return new GuardedHdFrame.Draw(file, offset, bpp, width, height, left, top,
                                       0, 0, right, bottom, indexed, palette, mode);
    }

    private static GuardedHdAtlas load(byte[] catalog, byte[] png) throws IOException {
        return GuardedHdAtlas.load(new ByteArrayInputStream(catalog), png, (bytes, width, height) -> {
            BufferedImage image = ImageIO.read(new ByteArrayInputStream(bytes));
            require(image.getWidth() == width && image.getHeight() == height);
            return new GuardedHdAtlas.Pixels(image.getRGB(0, 0, width, height, null, 0, width));
        });
    }

    private static byte[] palette(int bpp, int... colors) {
        byte[] palette = new byte[2 * (1 << bpp)];
        for (int i = 0; i < colors.length; i++) {
            palette[2 * i] = (byte) colors[i];
            palette[2 * i + 1] = (byte) (colors[i] >> 8);
        }
        return palette;
    }

    private static byte[] atlasPng() throws IOException {
        BufferedImage image = new BufferedImage(44, 32, BufferedImage.TYPE_INT_ARGB);
        for (int y = 0; y < 32; y++) {
            for (int x = 0; x < 32; x++) {
                if (x < 4 && y < 4) continue;
                image.setRGB(x, y, x == 4 ? 0xffffff00 : 0xffeeaa00);
            }
        }
        for (int y = 0; y < 8; y++) {
            for (int x = 0; x < 12; x++) {
                if (y < 4 && x >= 4 && x < 8) continue;
                image.setRGB(32 + x, y, 0xff00ffff);
            }
        }
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        require(ImageIO.write(image, "PNG", bytes));
        return bytes.toByteArray();
    }

    private static byte[] catalog(byte[] png, byte[] indexed, byte[] palette,
                                  byte[] sprite, byte[] spritePalette) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try (DataOutputStream data = new DataOutputStream(bytes)) {
            data.writeInt(0x45414832);
            data.write(ARCHIVE);
            data.write(GuardedHdAtlas.digest(png));
            data.writeShort(44);
            data.writeShort(32);
            data.writeInt(2);
            writeBinding(data, TILE, 128, 4, 8, 8, indexed, palette, 0);
            writeBinding(data, SPRITE, 512, 8, 3, 2, sprite, spritePalette, 32);
        }
        return bytes.toByteArray();
    }

    private static void writeBinding(DataOutputStream out, String file, int offset,
                                     int bpp, int w, int h, byte[] indexed, byte[] palette,
                                     int x) throws IOException {
        out.writeUTF(file);
        out.writeInt(offset);
        out.writeByte(bpp);
        out.writeShort(w);
        out.writeShort(h);
        out.write(GuardedHdAtlas.digest(indexed));
        out.write(GuardedHdAtlas.digest(palette));
        out.writeShort(x);
        out.writeShort(0);
    }

    /** The optional fixture is a private TSV with archive hash followed by source draw data. */
    private static void checkPrivate(Path bundlePath, Path fixturePath) throws IOException {
        GuardedHdAtlas atlas;
        try (ZipFile bundle = new ZipFile(bundlePath.toFile())) {
            atlas = load(bundle.getInputStream(bundle.getEntry("catalog.eah2")).readAllBytes(),
                         bundle.getInputStream(bundle.getEntry("atlas.png")).readAllBytes());
        }
        boolean first = true;
        int count = 0;
        for (String line : Files.readAllLines(fixturePath)) {
            if (first) {
                require(atlas.matchesArchive(hex(line)));
                first = false;
                continue;
            }
            String[] fields = line.split("\t", -1);
            String file = fields[0];
            int offset = Integer.parseInt(fields[1]);
            int bpp = Integer.parseInt(fields[2]);
            int width = Integer.parseInt(fields[3]);
            int height = Integer.parseInt(fields[4]);
            byte[] indexed = hex(fields[5]);
            byte[] palette = hex(fields[6]);
            require(atlas.resolve(file, offset, bpp, width, height, indexed, palette) != null);
            palette[palette.length - 1] ^= 1;
            require(atlas.resolve(file, offset, bpp, width, height, indexed, palette) == null);
            count++;
        }
        require(count > 0);
        System.out.println("Private checkpoint exact bindings and mutations checked: " + count);
    }

    private static byte[] hex(String value) {
        byte[] bytes = new byte[value.length() / 2];
        for (int i = 0; i < bytes.length; i++) {
            bytes[i] = (byte) Integer.parseInt(value.substring(2 * i, 2 * i + 2), 16);
        }
        return bytes;
    }

    private static void require(boolean condition) {
        if (!condition) throw new AssertionError("Guarded HD check failed");
    }
}
