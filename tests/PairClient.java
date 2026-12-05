package com.dip.webcam;

/** Test helper: sends a pairing message to this machine. */
public class PairClient {
    public static void main(String[] a) {
        System.exit(Pairing.sendTo("127.0.0.1", Integer.parseInt(a[0]), a[1], a[2]) ? 0 : 1);
    }
}
