package com.dip.webcam;

import java.io.DataInputStream;
import java.net.Socket;
import java.nio.file.*;
import java.util.Arrays;

/** Test helper: one phone's viewer code watching a server on this machine. */
public class ViewClient {
    public static void main(String[] a) throws Exception {
        byte[] expected = Files.readAllBytes(Paths.get(a[0]));
        try (Socket s = new Socket()) {
            DataInputStream in = Viewer.open(s, "127.0.0.1", "/video", "123456");
            for (int i = 0; i < 10; i++) {
                if (!Arrays.equals(expected, Viewer.nextFrame(in))) System.exit(1);
            }
        }
    }
}
