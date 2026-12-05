package com.dip.webcam;

import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicInteger;

/** MJPEG server + LAN discovery. Plain Java (no Android imports) so it can be tested on a PC. */
public class StreamServer {
    public static final int HTTP_PORT = 8088;
    public static final int DISCOVERY_PORT = 8089;
    private static final int MAX_CLIENTS = 4;

    private final String pin, name;
    private final Object lock = new Object();
    private final AtomicInteger clients = new AtomicInteger();
    private final java.util.Set<Socket> sockets = ConcurrentHashMap.newKeySet();
    private final java.util.Set<BlockingQueue<byte[]>> listeners = ConcurrentHashMap.newKeySet();
    private byte[] frame;
    private long seq;
    private int failures;
    private long blockedUntil;
    private volatile boolean running;
    private ServerSocket server;
    private DatagramSocket discovery;
    private ExecutorService pool;

    public StreamServer(String pin, String name) {
        this.pin = pin;
        this.name = name.replace('|', ' ');
    }

    public void start() throws IOException {
        server = new ServerSocket();
        server.setReuseAddress(true);
        server.bind(new InetSocketAddress(HTTP_PORT));
        running = true;
        pool = Executors.newCachedThreadPool();
        pool.execute(this::acceptLoop);
        pool.execute(this::discoveryLoop);
    }

    public void stop() {
        running = false;
        try { if (server != null) server.close(); } catch (IOException ignored) { }
        if (discovery != null) discovery.close();
        for (Socket s : sockets) {
            try { s.close(); } catch (IOException ignored) { }
        }
        synchronized (lock) { lock.notifyAll(); }
        if (pool != null) pool.shutdown();
    }

    public boolean hasClients() { return clients.get() > 0; }

    public boolean hasAudioClients() { return !listeners.isEmpty(); }

    /** 16 kHz mono 16-bit PCM. A slow listener loses old sound instead of falling behind. */
    public void publishAudio(byte[] pcm) {
        for (BlockingQueue<byte[]> q : listeners) {
            while (!q.offer(pcm)) q.poll();
        }
    }

    public void publish(byte[] jpeg) {
        synchronized (lock) {
            frame = jpeg;
            seq++;
            lock.notifyAll();
        }
    }

    private void acceptLoop() {
        while (running) {
            try {
                Socket s = server.accept();
                pool.execute(() -> serve(s));
            } catch (IOException | RejectedExecutionException e) {
                if (!running) return;
            }
        }
    }

    private void discoveryLoop() {
        try {
            discovery = new DatagramSocket(null);
            discovery.setReuseAddress(true);
            discovery.bind(new InetSocketAddress(DISCOVERY_PORT));
            byte[] buf = new byte[64];
            byte[] reply = ("DIPCAM|" + name + "|" + HTTP_PORT).getBytes(StandardCharsets.UTF_8);
            while (running) {
                DatagramPacket p = new DatagramPacket(buf, buf.length);
                discovery.receive(p);
                String msg = new String(p.getData(), 0, p.getLength(), StandardCharsets.UTF_8);
                if (msg.equals("DIPCAM_DISCOVER")) {
                    discovery.send(new DatagramPacket(reply, reply.length, p.getSocketAddress()));
                }
            }
        } catch (IOException ignored) {
            // Discovery is optional; the PC can still connect by IP address.
        }
    }

    /** Wrong guesses lock everyone out for a while, so the PIN cannot be brute forced quickly. */
    private synchronized int checkPin(String given) {
        if (System.currentTimeMillis() < blockedUntil) return 429;
        if (pin.equals(given)) { failures = 0; return 200; }
        if (++failures >= 5) {
            failures = 0;
            blockedUntil = System.currentTimeMillis() + 30000;
        }
        return 403;
    }

    private void serve(Socket s) {
        sockets.add(s);
        try {
            s.setSoTimeout(5000);
            InputStream in = s.getInputStream();
            String request = readLine(in);
            for (int i = 0; i < 100 && !readLine(in).isEmpty(); i++) { }
            OutputStream out = new BufferedOutputStream(s.getOutputStream());
            String[] parts = request.split(" ");
            if (parts.length < 2 || !parts[0].equals("GET")) { status(out, 400); return; }
            String path = parts[1];
            boolean audio = path.startsWith("/audio");
            if (!audio && !path.startsWith("/video")) { status(out, 404); return; }
            int q = path.indexOf("?pin=");
            int code = checkPin(q < 0 ? "" : path.substring(q + 5));
            if (code != 200) { status(out, code); return; }
            if (audio) { streamAudio(out); return; }
            if (clients.incrementAndGet() > MAX_CLIENTS) {
                clients.decrementAndGet();
                status(out, 503);
                return;
            }
            try { stream(out); } finally { clients.decrementAndGet(); }
        } catch (IOException | InterruptedException ignored) {
            // Client went away.
        } finally {
            sockets.remove(s);
            try { s.close(); } catch (IOException ignored) { }
        }
    }

    private void streamAudio(OutputStream out) throws IOException, InterruptedException {
        if (listeners.size() >= MAX_CLIENTS) { status(out, 503); return; }
        BlockingQueue<byte[]> q = new ArrayBlockingQueue<>(25);
        listeners.add(q);
        try {
            write(out, "HTTP/1.0 200 OK\r\nContent-Type: audio/L16;rate=16000;channels=1\r\n\r\n");
            out.flush();
            while (running) {
                byte[] pcm = q.poll(1, TimeUnit.SECONDS);
                if (pcm == null) continue;
                out.write(pcm);
                out.flush();
            }
        } finally {
            listeners.remove(q);
        }
    }

    private void stream(OutputStream out) throws IOException, InterruptedException {
        write(out, "HTTP/1.0 200 OK\r\nCache-Control: no-store\r\n"
                + "Content-Type: multipart/x-mixed-replace; boundary=frame\r\n\r\n");
        out.flush();
        long sent = 0;
        while (running) {
            byte[] f;
            synchronized (lock) {
                while (running && seq == sent) lock.wait(1000);
                f = frame;
                sent = seq;
            }
            if (!running) return;
            write(out, "--frame\r\nContent-Type: image/jpeg\r\nContent-Length: " + f.length + "\r\n\r\n");
            out.write(f);
            write(out, "\r\n");
            out.flush();
        }
    }

    private static void status(OutputStream out, int code) throws IOException {
        write(out, "HTTP/1.0 " + code + " Error\r\nContent-Length: 0\r\n\r\n");
        out.flush();
    }

    private static void write(OutputStream out, String s) throws IOException {
        out.write(s.getBytes(StandardCharsets.US_ASCII));
    }

    private static String readLine(InputStream in) throws IOException {
        StringBuilder b = new StringBuilder();
        int c;
        while ((c = in.read()) != -1 && c != '\n') {
            if (c != '\r') b.append((char) c);
            if (b.length() > 2048) throw new IOException("line too long");
        }
        return b.toString();
    }
}
