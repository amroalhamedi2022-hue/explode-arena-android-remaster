/** Independent, allocation-free (caller-owned buffers) frame upscaler. No game data. */
public final class FaithfulFrameScaler {
    private FaithfulFrameScaler() {}
    public enum Mode { NEAREST, EDGE_AWARE }
    public static void scale2x(int[] src, int width, int height, int[] dst, Mode mode) {
        if (src == null || dst == null || mode == null || src == dst || width <= 0 || height <= 0)
            throw new IllegalArgumentException("invalid frame");
        long n = (long) width * height;
        if (n > Integer.MAX_VALUE / 4 || src.length < n || dst.length < n * 4)
            throw new IllegalArgumentException("invalid buffer size");
        int stride = width * 2;
        for (int y = 0; y < height; y++) {
            for (int x = 0; x < width; x++) {
                int i = y * width + x, center = src[i];
                int a = center, b = center, c = center, d = center;
                if (mode == Mode.EDGE_AWARE) {
                    int top = src[(y == 0 ? y : y - 1) * width + x];
                    int bottom = src[(y + 1 == height ? y : y + 1) * width + x];
                    int left = src[y * width + (x == 0 ? x : x - 1)];
                    int right = src[y * width + (x + 1 == width ? x : x + 1)];
                    if (top != bottom && left != right) {
                        if (left == top) a = left;
                        if (top == right) b = right;
                        if (left == bottom) c = left;
                        if (bottom == right) d = right;
                    }
                }
                int o = (y * 2) * stride + x * 2;
                dst[o] = a; dst[o + 1] = b;
                dst[o + stride] = c; dst[o + stride + 1] = d;
            }
        }
    }
}
