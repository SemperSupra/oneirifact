import org.oneirifact.tierprobe.RawProject;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;

public final class RawProjectTest {
    private static void check(boolean value) { if (!value) throw new IllegalStateException("source roundtrip failed"); }
    public static void main(String[] args) throws Exception {
        byte[] source = "{\"name\":\"Deutsch / ไทย\",\"name\":\"duplicate preserved for engine\"}\n".getBytes(StandardCharsets.UTF_8);
        byte[] result = RawProject.read(new ByteArrayInputStream(source));
        check(Arrays.equals(source, result));
        check(RawProject.sha256(source).length() == 64);
        result[0] = (byte) 'A';
        check(source[0] == '{');
        byte[][] bad = {new byte[0], new byte[]{(byte)0xff}, new byte[RawProject.MAX_BYTES+1]};
        for (byte[] candidate : bad) {
            boolean rejected = false;
            try { RawProject.read(new ByteArrayInputStream(candidate)); }
            catch (IOException expected) { rejected = true; }
            check(rejected);
        }
        check(RawProject.read(new ByteArrayInputStream(new byte[RawProject.MAX_BYTES])).length == RawProject.MAX_BYTES);
        boolean tooLarge = false;
        try { RawProject.sha256(new byte[RawProject.MAX_BYTES+1]); }
        catch (IllegalArgumentException expected) { tooLarge = true; }
        check(tooLarge);
        System.out.println("R266_RAW_BYTES_TEST_PASS 7 checks; source remains unverified and unchanged");
    }
}
