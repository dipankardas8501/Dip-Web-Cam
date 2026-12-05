package com.dip.webcam;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;

/** The QR code on the PC reads DIPCAM1|ip,ip|port|token. Plain Java so it can be tested on a PC. */
public class Pairing {
    public final String[] ips;
    public final int port;
    private final String token;

    private Pairing(String[] ips, int port, String token) {
        this.ips = ips;
        this.port = port;
        this.token = token;
    }

    public static Pairing parse(String text) {
        String[] p = text.split("\\|");
        if (p.length != 4 || !p[0].equals("DIPCAM1") || !p[3].matches("[0-9a-f]{16}")) return null;
        String[] ips = p[1].split(",");
        // Local network addresses only, so a QR code can never send the PIN out to the internet.
        for (String ip : ips) {
            if (!ip.matches("(10\\.\\d+|192\\.168|172\\.(1[6-9]|2\\d|3[01]))\\.\\d+\\.\\d+")) return null;
        }
        try {
            return new Pairing(ips, Integer.parseInt(p[2]), p[3]);
        } catch (NumberFormatException e) {
            return null;
        }
    }

    /** Tells the PC this phone's PIN; the PC takes the phone's IP from the connection itself. */
    public boolean send(String pin) {
        for (String ip : ips) {
            if (sendTo(ip, port, token, pin)) return true;
        }
        return false;
    }

    static boolean sendTo(String ip, int port, String token, String pin) {
        try (Socket s = new Socket()) {
            s.connect(new InetSocketAddress(ip, port), 2000);
            s.setSoTimeout(2000);
            s.getOutputStream().write(("PAIR " + token + " " + pin + "\n").getBytes(StandardCharsets.US_ASCII));
            BufferedReader in = new BufferedReader(new InputStreamReader(s.getInputStream()));
            return "OK".equals(in.readLine());
        } catch (IOException e) {
            return false;
        }
    }
}
