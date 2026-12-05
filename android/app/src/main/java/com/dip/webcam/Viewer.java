package com.dip.webcam;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;

/** Watches another phone running this app. Plain Java so it can be tested on a PC. */
public class Viewer {
    /** Opens /video or /audio on the other phone and returns the stream after the HTTP headers. */
    public static DataInputStream open(Socket s, String ip, String path, String pin) throws IOException {
        s.connect(new InetSocketAddress(ip, StreamServer.HTTP_PORT), 4000);
        s.setSoTimeout(8000);
        s.getOutputStream().write(("GET " + path + "?pin=" + pin + " HTTP/1.0\r\n\r\n")
                .getBytes(StandardCharsets.US_ASCII));
        DataInputStream in = new DataInputStream(new BufferedInputStream(s.getInputStream()));
        String status = line(in);
        if (status.contains(" 403")) throw new IOException("Wrong PIN");
        if (!status.contains(" 200")) throw new IOException("Refused: " + status);
        while (!line(in).isEmpty()) { }
        return in;
    }

    public static byte[] nextFrame(DataInputStream in) throws IOException {
        int length = -1;
        while (true) {
            String l = line(in);
            if (l.startsWith("Content-Length:")) length = Integer.parseInt(l.substring(15).trim());
            else if (l.isEmpty() && length >= 0) break;
        }
        if (length == 0 || length > 8 * 1024 * 1024) throw new IOException("Bad frame size");
        byte[] frame = new byte[length];
        in.readFully(frame);
        return frame;
    }

    private static String line(InputStream in) throws IOException {
        StringBuilder b = new StringBuilder();
        int c;
        while ((c = in.read()) != '\n') {
            if (c == -1) throw new EOFException("Connection closed");
            if (c != '\r') b.append((char) c);
            if (b.length() > 2048) throw new IOException("Line too long");
        }
        return b.toString();
    }
}
