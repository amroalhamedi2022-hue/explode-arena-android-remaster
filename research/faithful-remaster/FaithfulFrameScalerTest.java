import java.util.Arrays;
import java.util.Random;
public final class FaithfulFrameScalerTest {
    static void check(boolean b) { if (!b) throw new AssertionError(); }
    public static void main(String[] args) {
        int[] out = new int[4];
        for (FaithfulFrameScaler.Mode mode : FaithfulFrameScaler.Mode.values()) {
            FaithfulFrameScaler.scale2x(new int[]{0x12345678}, 1, 1, out, mode);
            check(Arrays.equals(out, new int[]{0x12345678,0x12345678,0x12345678,0x12345678}));
        }
        int[] src={1,1,0,1,0,0,0,0,0};
        int[] edge=new int[36], nearest=new int[36];
        FaithfulFrameScaler.scale2x(src,3,3,edge,FaithfulFrameScaler.Mode.EDGE_AWARE);
        FaithfulFrameScaler.scale2x(src,3,3,nearest,FaithfulFrameScaler.Mode.NEAREST);
        check(edge[14]==1 && nearest[14]==0);
        Random r=new Random(42);
        int[] frame=new int[176*208], scaled=new int[176*208*4];
        for(int i=0;i<frame.length;i++) frame[i]=r.nextInt(8);
        int[] copy=frame.clone();
        for(FaithfulFrameScaler.Mode mode:FaithfulFrameScaler.Mode.values()) {
            FaithfulFrameScaler.scale2x(frame,176,208,scaled,mode);
            check(Arrays.equals(copy,frame));
            for(int p:scaled) check(p>=0 && p<8);
        }
        try { FaithfulFrameScaler.scale2x(frame,176,208,new int[3],FaithfulFrameScaler.Mode.NEAREST); throw new AssertionError(); } catch(IllegalArgumentException expected) {}
        System.out.println("PASS: 1x1, edge behavior, 176x208 palette and immutability, invalid buffer");
    }
}
