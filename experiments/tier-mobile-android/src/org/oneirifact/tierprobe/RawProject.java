package org.oneirifact.tierprobe;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/**
 * Opaque byte-preserving transfer of UTF-8 source. This class deliberately
 * does NOT parse or accept a Oneirifact graph; engine admission is separate.
 */
public final class RawProject {
    public static final int MAX_BYTES = 128 * 1024;

    private RawProject() {}

    public static byte[] read(InputStream in) throws IOException {
        if (in == null) throw new IOException("Missing input stream");
        ByteArrayOutputStream buffer = new ByteArrayOutputStream();
        byte[] chunk = new byte[8192];
        int n;
        while ((n = in.read(chunk)) != -1) {
            if (n == 0) continue;
            if (n > MAX_BYTES - buffer.size()) throw new IOException("Project exceeds source byte limit");
            buffer.write(chunk, 0, n);
        }
        byte[] result = buffer.toByteArray();
        if (result.length == 0) throw new IOException("Empty source");
        try {
            StandardCharsets.UTF_8.newDecoder()
                    .onMalformedInput(CodingErrorAction.REPORT)
                    .onUnmappableCharacter(CodingErrorAction.REPORT)
                    .decode(ByteBuffer.wrap(result));
        } catch (CharacterCodingException err) {
            throw new IOException("Invalid UTF-8 source", err);
        }
        return result;
    }

    public static String sha256(byte[] source) {
        if (source == null || source.length == 0 || source.length > MAX_BYTES)
            throw new IllegalArgumentException("Invalid source length");
        try {
            byte[] digest = MessageDigest.getInstance("SHA-256").digest(source);
            char[] alphabet = "0123456789abcdef".toCharArray();
            char[] out = new char[digest.length * 2];
            for (int i = 0; i < digest.length; i++) {
                int b = digest[i] & 255;
                out[i * 2] = alphabet[b >>> 4];
                out[i * 2 + 1] = alphabet[b & 15];
            }
            return new String(out);
        } catch (NoSuchAlgorithmException err) {
            throw new IllegalStateException("SHA-256 unavailable", err);
        }
    }
}
