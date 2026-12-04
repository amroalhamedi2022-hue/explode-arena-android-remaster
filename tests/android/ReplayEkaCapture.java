package com.explodearena.remaster.core.hd;

import java.awt.image.BufferedImage;
import java.io.ByteArrayInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.Map;
import java.util.Set;
import java.util.zip.ZipFile;
import javax.imageio.ImageIO;

/** Offline parity check of the Android presenter core against an ordered EKA2L1 capture. */
public final class ReplayEkaCapture {
    private static final HexFormat HEX = HexFormat.of();

    private record Source(String name, int offset) {}
    private record Identity(int bpp, int width, int height, String pixels, String palette) {}

    private final Map<Identity, Source> bindings = new HashMap<>();
    private final Set<Identity> ambiguous = new HashSet<>();
    private byte[] archiveHash;
    private GuardedHdAtlas atlas;

    public static void main(String[] args) throws IOException {
        if (args.length != 4) {
            throw new IllegalArgumentException("Expected bundle, capture log, private output dir and PAK SHA-256");
        }
        ReplayEkaCapture replay = new ReplayEkaCapture();
        replay.load(Path.of(args[0]));
        if (!HexFormat.of().formatHex(replay.archiveHash).equals(args[3])) {
            throw new IOException("Live PAK identity differs from the bundle");
        }
        replay.run(Path.of(args[1]), Path.of(args[2]));
    }

    private void load(Path path) throws IOException {
        try (ZipFile bundle = new ZipFile(path.toFile())) {
            byte[] catalog = bundle.getInputStream(bundle.getEntry("catalog.eah2")).readAllBytes();
            byte[] png = bundle.getInputStream(bundle.getEntry("atlas.png")).readAllBytes();
            atlas = GuardedHdAtlas.load(new ByteArrayInputStream(catalog), png, (data, width, height) -> {
                BufferedImage image = ImageIO.read(new ByteArrayInputStream(data));
                if (image == null || image.getWidth() != width || image.getHeight() != height) {
                    throw new IOException("Atlas dimensions differ");
                }
                return new GuardedHdAtlas.Pixels(image.getRGB(0, 0, width, height, null, 0, width));
            });
            try (DataInputStream input = new DataInputStream(new ByteArrayInputStream(catalog))) {
                input.readInt();
                archiveHash = input.readNBytes(32);
                input.skipNBytes(36);
                int count = input.readInt();
                for (int i = 0; i < count; i++) {
                    Source source = new Source(input.readUTF(), input.readInt());
                    Identity key = new Identity(input.readUnsignedByte(), input.readUnsignedShort(),
                            input.readUnsignedShort(), HEX.formatHex(input.readNBytes(32)),
                            HEX.formatHex(input.readNBytes(32)));
                    if (bindings.putIfAbsent(key, source) != null) ambiguous.add(key);
                    input.skipNBytes(4);
                }
            }
        }
    }

    private void run(Path log, Path output) throws IOException {
        Frame frame = null;
        int accepted = 0;
        int rejected = 0;
        Files.createDirectories(output);
        try (var lines = Files.newBufferedReader(log);
             GuardedHdFrameFeed feed = new GuardedHdFrameFeed(archiveHash)) {
            for (String line; (line = lines.readLine()) != null;) {
                int flashStart = line.indexOf("EA_FLASH_");
                if (flashStart >= 0) {
                    if (frame == null) throw new IOException("Flash outside capture");
                    frame.flashRow(line.substring(flashStart).trim().split(" +"));
                    continue;
                }
                int start = line.indexOf("EA_FRAME_");
                if (start < 0) continue;
                String[] fields = line.substring(start).trim().split(" +");
                if (fields[0].equals("EA_FRAME_BEGIN")) {
                    if (frame != null) {
                        feed.abandon(frame.frameId);
                        rejected++;
                    }
                    frame = new Frame(fields, feed);
                } else if (frame != null && frame.id.equals(fields[1])) {
                    switch (fields[0]) {
                        case "EA_FRAME_ROW" -> frame.row(fields);
                        case "EA_FRAME_DRAW" -> draw(frame, fields);
                        case "EA_FRAME_END" -> {
                            GuardedHdFrame.Result image = frame.finish(atlas, fields);
                            if (image == null) {
                                rejected++;
                            } else {
                                BufferedImage png = new BufferedImage(image.width, image.height,
                                        BufferedImage.TYPE_INT_ARGB);
                                png.setRGB(0, 0, image.width, image.height, image.argb, 0, image.width);
                                ImageIO.write(png, "PNG", output.resolve("frame-" + frame.id + ".png").toFile());
                                accepted++;
                                System.out.println("Frame " + frame.id + " passes parity, substitutions="
                                        + image.substitutedDraws);
                            }
                            frame = null;
                        }
                        default -> throw new IOException("Unknown capture record");
                    }
                }
            }
        }
        System.out.println("HD frames=" + accepted + ", original fallbacks=" + (rejected + (frame == null ? 0 : 1)));
    }

    private void draw(Frame frame, String[] f) throws IOException {
        if (frame.saved != null || frame.beforeRows != frame.height || frame.afterRows != 0) {
            throw new IOException("Draw outside ordered frame capture");
        }
        int width = Integer.parseInt(f[5]);
        int height = Integer.parseInt(f[6]);
        byte[] pixels = HEX.parseHex(f[8]);
        byte[] palette = HEX.parseHex(f[9]);
        int bpp = f[3].startsWith("tile-") ? 4 : 8;
        Identity key = new Identity(bpp, width, height,
                HEX.formatHex(GuardedHdAtlas.digest(pixels)), HEX.formatHex(GuardedHdAtlas.digest(palette)));
        Source source = ambiguous.contains(key) ? null : bindings.get(key);
        long relative = Long.parseUnsignedLong(f[4], 16) - frame.base + 8L * frame.stride + 16;
        if ((relative & 1) != 0 || relative < 0 || relative >= (frame.height + 16L) * frame.stride) {
            throw new IOException("Recorded draw is outside the guarded bitmap");
        }
        int x = (int) (relative % frame.stride) / 2 - 8;
        int y = (int) (relative / frame.stride) - 8;
        GuardedHdFrame.Mode mode = switch (f[3]) {
            case "tile-opaque" -> GuardedHdFrame.Mode.OPAQUE;
            case "tile-keyed", "sprite-keyed" -> GuardedHdFrame.Mode.INDEX_ZERO_KEY;
            case "tile-blend75", "sprite-blend75" -> GuardedHdFrame.Mode.KEYED_75_PERCENT;
            case "tile-blend50", "sprite-blend50" -> GuardedHdFrame.Mode.KEYED_50_PERCENT;
            case "tile-blend25", "sprite-blend25" -> GuardedHdFrame.Mode.KEYED_25_PERCENT;
            case "tile-add", "sprite-add" -> GuardedHdFrame.Mode.KEYED_ADD;
            case "tile-subtract", "sprite-subtract" -> GuardedHdFrame.Mode.KEYED_SUBTRACT;
            case "sprite-shadow" -> GuardedHdFrame.Mode.KEYED_SHADOW;
            default -> throw new IOException("Unsupported draw operation");
        };
        frame.startCapture();
        frame.feed.indexed(frame.frameId, frame.draws + frame.flashCount,
                new GuardedHdFrame.Draw(source == null ? null : source.name(),
                source == null ? -1 : source.offset(), bpp, width, height, x, y, 0, 0,
                frame.width, frame.height, pixels, palette, mode));
        frame.draws++;
    }

    private static final class Frame {
        final String id;
        final long frameId;
        final GuardedHdFrameFeed feed;
        final long base;
        final int width, height, stride;
        final short[] before, after;
        int beforeRows, afterRows, draws;
        boolean started;
        short[] saved;
        byte[] thresholds, history;
        int flashCount, flashRows, progress;
        boolean invert;

        Frame(String[] f, GuardedHdFrameFeed feed) throws IOException {
            id = f[1];
            frameId = Long.parseLong(id);
            this.feed = feed;
            base = Long.parseUnsignedLong(f[2], 16);
            width = Integer.parseInt(f[3]);
            height = Integer.parseInt(f[4]);
            stride = Integer.parseInt(f[5]);
            if (!id.matches("[0-9]+") || width != 176 || height != 208 || stride != 384) {
                throw new IOException("Unsupported captured frame shape");
            }
            before = new short[width * height];
            after = new short[width * height];
        }

        void row(String[] f) throws IOException {
            int y = Integer.parseInt(f[3]);
            byte[] bytes = HEX.parseHex(f[4]);
            boolean isBefore = f[2].equals("before");
            if (saved != null || y < 0 || y >= height || bytes.length != width * 2
                    || (!isBefore && !f[2].equals("after"))
                    || (isBefore ? started || y != beforeRows++ : y != afterRows++)) {
                throw new IOException("Invalid or out-of-order framebuffer row");
            }
            short[] target = isBefore ? before : after;
            for (int x = 0; x < width; x++) {
                target[y * width + x] = (short) ((bytes[x * 2] & 255) | (bytes[x * 2 + 1] & 255) << 8);
            }
        }

        void flashRow(String[] f) throws IOException {
            int pitch = stride / 2;
            int rows = height + 9;
            if (!id.equals(f[1]) || Integer.parseInt(f[2]) != flashCount + 1 || flashCount >= 4
                    || beforeRows != height || afterRows != 0) {
                throw new IOException("Invalid flash frame");
            }
            switch (f[0]) {
                case "EA_FLASH_BEGIN" -> {
                    if (saved != null || Integer.parseInt(f[3]) != draws
                            || (!f[4].equals("0") && !f[4].equals("1"))) {
                        throw new IOException("Flash is out of order");
                    }
                    invert = f[4].equals("1");
                    progress = Integer.parseInt(f[5]);
                    saved = new short[pitch * rows];
                    thresholds = new byte[saved.length];
                    history = new byte[saved.length];
                    flashRows = 0;
                }
                case "EA_FLASH_ROW" -> {
                    int row = Integer.parseInt(f[3]);
                    byte[] bytes = HEX.parseHex(f[4]);
                    byte[] level = HEX.parseHex(f[5]);
                    byte[] previous = HEX.parseHex(f[6]);
                    if (saved == null || row != flashRows || row >= rows
                            || bytes.length != stride || level.length != pitch || previous.length != pitch) {
                        throw new IOException("Invalid flash bitmap row");
                    }
                    for (int x = 0; x < pitch; x++) {
                        saved[row * pitch + x] = (short) ((bytes[x * 2] & 255) | (bytes[x * 2 + 1] & 255) << 8);
                    }
                    System.arraycopy(level, 0, thresholds, row * pitch, pitch);
                    System.arraycopy(previous, 0, history, row * pitch, pitch);
                    flashRows++;
                }
                case "EA_FLASH_END" -> {
                    if (saved == null || flashRows != rows) throw new IOException("Incomplete flash");
                    startCapture();
                    feed.flash(frameId, draws + flashCount, saved, thresholds, history, invert, progress);
                    saved = null;
                    flashCount++;
                }
                default -> throw new IOException("Unknown flash record");
            }
        }

        void startCapture() {
            if (!started) {
                started = true;
                feed.begin(frameId, width, height, before);
            }
        }

        GuardedHdFrame.Result finish(GuardedHdAtlas atlas, String[] f) {
            // Recorded hook completeness allows a parity test, not live provenance.
            boolean complete = started && beforeRows == height && afterRows == height
                    && saved == null && draws == Integer.parseInt(f[2])
                    && Integer.parseInt(f[3]) == flashCount;
            if (!complete) {
                feed.abandon(frameId);
                return null;
            }
            feed.finish(frameId, draws + flashCount, true);
            return feed.compose(frameId, atlas, after);
        }
    }
}
