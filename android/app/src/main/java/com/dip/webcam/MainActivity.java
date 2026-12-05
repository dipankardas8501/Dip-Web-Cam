package com.dip.webcam;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.ImageFormat;
import android.graphics.Rect;
import android.graphics.SurfaceTexture;
import android.graphics.YuvImage;
import android.hardware.Camera;
import android.media.AudioAttributes;
import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.AudioTrack;
import android.media.MediaRecorder;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.Gravity;
import android.view.TextureView;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.google.zxing.BinaryBitmap;
import com.google.zxing.PlanarYUVLuminanceSource;
import com.google.zxing.ReaderException;
import com.google.zxing.common.HybridBinarizer;
import com.google.zxing.qrcode.QRCodeReader;

import java.io.ByteArrayOutputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.net.Socket;
import java.security.SecureRandom;
import java.util.Collections;
import java.util.Locale;

/** Shows the preview and sends frames to StreamServer while the app is open. */
@SuppressWarnings("deprecation") // The old Camera API is the simplest one that works on every phone.
public class MainActivity extends Activity implements TextureView.SurfaceTextureListener {
    private TextureView preview;
    private TextView info;
    private Camera camera;
    private StreamServer server;
    private int cameraId = 0;
    private String pin;
    private int frames;
    private boolean pairing;
    private long nextScan;
    private FrameLayout root;
    private View watching;
    private Socket videoSocket, audioSocket;

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        SharedPreferences prefs = getPreferences(MODE_PRIVATE);
        pin = prefs.getString("pin", null);
        if (pin == null) {
            pin = String.format(Locale.US, "%06d", new SecureRandom().nextInt(1000000));
            prefs.edit().putString("pin", pin).apply();
        }

        root = new FrameLayout(this);
        preview = new TextureView(this);
        preview.setSurfaceTextureListener(this);
        root.addView(preview);

        info = new TextView(this);
        info.setTextColor(0xFFFFFFFF);
        info.setBackgroundColor(0x99000000);
        info.setTextSize(18);
        info.setPadding(32, 24, 32, 24);
        info.setTextIsSelectable(true);
        root.addView(info, new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.START));

        LinearLayout bar = new LinearLayout(this);
        addButton(bar, "Switch camera", () -> {
            int count = Camera.getNumberOfCameras();
            if (count < 2) return;
            closeCamera();
            cameraId = (cameraId + 1) % count;
            openCamera();
        });
        addButton(bar, "Copy IP", () -> copy("IP", firstIp()));
        addButton(bar, "Copy PIN", () -> copy("PIN", pin));
        addButton(bar, "Share", this::share);
        addButton(bar, "Hotspot", this::openHotspotSettings);
        addButton(bar, "View phone", this::askOtherPhone);
        android.widget.HorizontalScrollView scroll = new android.widget.HorizontalScrollView(this);
        scroll.addView(bar);
        root.addView(scroll, new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL));
        setContentView(root);
    }

    /** Records only while someone is listening. The thread ends when the server is replaced. */
    private void startMicrophone(final StreamServer target) {
        if (Build.VERSION.SDK_INT >= 23
                && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            return;
        }
        new Thread(() -> {
            AudioRecord mic = null;
            byte[] buf = new byte[640];
            try {
                while (server == target) {
                    if (!target.hasAudioClients()) {
                        if (mic != null) { mic.release(); mic = null; }
                        Thread.sleep(200);
                        continue;
                    }
                    if (mic == null) {
                        int min = AudioRecord.getMinBufferSize(16000, AudioFormat.CHANNEL_IN_MONO,
                                AudioFormat.ENCODING_PCM_16BIT);
                        mic = new AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, 16000,
                                AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
                                Math.max(min, 3200));
                        mic.startRecording();
                    }
                    int n = mic.read(buf, 0, buf.length);
                    if (n > 0) target.publishAudio(java.util.Arrays.copyOf(buf, n));
                    else Thread.sleep(100);
                }
            } catch (InterruptedException | RuntimeException ignored) {
                // Microphone unavailable; video keeps working.
            } finally {
                if (mic != null) mic.release();
            }
        }).start();
    }

    private void askOtherPhone() {
        final EditText text = new EditText(this);
        text.setHint("Other phone's IP and PIN, e.g. 192.168.43.5 123456");
        new AlertDialog.Builder(this)
                .setTitle("View another phone")
                .setView(text)
                .setPositiveButton("View", (d, which) -> {
                    String[] parts = text.getText().toString().trim().split("\\s+");
                    if (parts.length == 2 && parts[1].matches("\\d{6}")) watch(parts[0], parts[1]);
                    else Toast.makeText(this, "Type the IP, a space, then the PIN.", Toast.LENGTH_LONG).show();
                })
                .setNegativeButton("Cancel", null)
                .show();
    }

    /** Shows the other phone over our own preview, which keeps streaming underneath. */
    private void watch(String ip, String pin) {
        stopWatching();
        FrameLayout screen = new FrameLayout(this);
        screen.setBackgroundColor(0xFF000000);
        screen.setClickable(true);
        ImageView picture = new ImageView(this);
        screen.addView(picture);
        Button close = new Button(this);
        close.setText("Close");
        close.setOnClickListener(v -> stopWatching());
        screen.addView(close, new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.END));
        root.addView(screen);
        watching = screen;

        final Socket video = videoSocket = new Socket();
        final Socket sound = audioSocket = new Socket();
        new Thread(() -> {
            try {
                DataInputStream in = Viewer.open(video, ip, "/video", pin);
                new Thread(() -> playAudio(sound, ip, pin)).start();
                while (watching == screen) {
                    byte[] jpeg = Viewer.nextFrame(in);
                    Bitmap bitmap = BitmapFactory.decodeByteArray(jpeg, 0, jpeg.length);
                    // Wait for the screen to take each picture so they cannot pile up.
                    final java.util.concurrent.CountDownLatch shown = new java.util.concurrent.CountDownLatch(1);
                    runOnUiThread(() -> { picture.setImageBitmap(bitmap); shown.countDown(); });
                    shown.await();
                }
            } catch (Exception e) {
                runOnUiThread(() -> {
                    if (watching != screen) return;
                    stopWatching();
                    Toast.makeText(this, "Could not view: " + e.getMessage(), Toast.LENGTH_LONG).show();
                });
            }
        }).start();
    }

    private void playAudio(Socket socket, String ip, String pin) {
        AudioTrack track = null;
        try {
            DataInputStream in = Viewer.open(socket, ip, "/audio", pin);
            int min = AudioTrack.getMinBufferSize(16000, AudioFormat.CHANNEL_OUT_MONO,
                    AudioFormat.ENCODING_PCM_16BIT);
            track = new AudioTrack.Builder()
                    .setAudioAttributes(new AudioAttributes.Builder()
                            .setUsage(AudioAttributes.USAGE_MEDIA).build())
                    .setAudioFormat(new AudioFormat.Builder().setSampleRate(16000)
                            .setEncoding(AudioFormat.ENCODING_PCM_16BIT)
                            .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build())
                    .setBufferSizeInBytes(Math.max(min, 6400))
                    .build();
            track.play();
            byte[] buf = new byte[640];
            while (!socket.isClosed()) {
                in.readFully(buf);
                track.write(buf, 0, buf.length);
            }
        } catch (Exception ignored) {
            // No sound (microphone not allowed there, or viewing closed).
        } finally {
            if (track != null) track.release();
        }
    }

    private void stopWatching() {
        if (watching == null) return;
        root.removeView(watching);
        watching = null;
        for (Socket s : new Socket[]{videoSocket, audioSocket}) {
            try { s.close(); } catch (IOException ignored) { }
        }
    }

    private void addButton(LinearLayout bar, String label, Runnable action) {
        Button b = new Button(this);
        b.setText(label);
        b.setOnClickListener(v -> action.run());
        bar.addView(b);
    }

    private void copy(String label, String value) {
        if (value.isEmpty()) {
            Toast.makeText(this, "No IP yet. Turn on the hotspot or Wi-Fi.", Toast.LENGTH_SHORT).show();
            return;
        }
        ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE))
                .setPrimaryClip(ClipData.newPlainText(label, value));
        Toast.makeText(this, label + " copied", Toast.LENGTH_SHORT).show();
    }

    private void share() {
        Intent send = new Intent(Intent.ACTION_SEND).setType("text/plain")
                .putExtra(Intent.EXTRA_TEXT, "IP: " + firstIp() + " PIN: " + pin);
        startActivity(Intent.createChooser(send, "Send IP and PIN to your PC"));
    }

    /** Apps may not switch the hotspot on themselves, so open the screen where the user can. */
    private void openHotspotSettings() {
        try {
            startActivity(new Intent().setClassName("com.android.settings",
                    "com.android.settings.TetherSettings"));
        } catch (RuntimeException e) {
            startActivity(new Intent(Settings.ACTION_WIRELESS_SETTINGS));
        }
    }

    private static String firstIp() {
        String all = localIp();
        return all.isEmpty() ? "" : all.split(", ")[0];
    }

    /** The hotspot can be switched on while the app is open, so keep the address up to date. */
    private final Runnable refresh = new Runnable() {
        @Override
        public void run() {
            if (server == null) return;
            String ip = localIp();
            String text = "Dip Web Cam\nIP: " + (ip.isEmpty() ? "none yet (turn on Hotspot or Wi-Fi)" : ip)
                    + "\nPIN: " + pin + "\nConnect the PC to this phone's hotspot or the same Wi-Fi.";
            // Only on change, so a text selection is not cleared.
            if (!text.contentEquals(info.getText())) info.setText(text);
            info.postDelayed(this, 3000);
        }
    };

    @Override
    protected void onResume() {
        super.onResume();
        if (Build.VERSION.SDK_INT >= 23
                && checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            info.setText("Allow camera access to use this app.");
            if (!asked) {
                asked = true;
                requestPermissions(new String[]{Manifest.permission.CAMERA,
                        Manifest.permission.RECORD_AUDIO}, 1);
            }
            return;
        }
        if (Build.VERSION.SDK_INT >= 23 && !asked
                && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            asked = true;
            requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, 1);
            return;
        }
        startServer();
        openCamera();
        if (server != null) startMicrophone(server);
    }

    private boolean asked;

    @Override
    protected void onPause() {
        closeCamera();
        info.removeCallbacks(refresh);
        stopWatching();
        if (server != null) server.stop();
        server = null;
        super.onPause();
    }

    private void startServer() {
        server = new StreamServer(pin, Build.MODEL);
        try {
            server.start();
            refresh.run();
        } catch (IOException e) {
            server = null;
            info.setText("Could not start: " + e.getMessage());
        }
    }

    private static String localIp() {
        StringBuilder ips = new StringBuilder();
        try {
            for (NetworkInterface n : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!n.isUp() || n.isLoopback()) continue;
                // Skip mobile data and VPN links: the PC cannot reach those.
                if (n.getName().matches("(rmnet|ccmni|tun|ppp|v4-|dummy).*")) continue;
                for (InetAddress a : Collections.list(n.getInetAddresses())) {
                    if (a instanceof Inet4Address && a.isSiteLocalAddress()) {
                        if (ips.length() > 0) ips.append(", ");
                        ips.append(a.getHostAddress());
                    }
                }
            }
        } catch (IOException ignored) { }
        return ips.toString();
    }

    private void openCamera() {
        if (camera != null || server == null || !preview.isAvailable()) return;
        try {
            camera = Camera.open(cameraId);
            Camera.Parameters p = camera.getParameters();
            Camera.Size best = p.getPreviewSize();
            int bestDiff = Integer.MAX_VALUE;
            for (Camera.Size s : p.getSupportedPreviewSizes()) {
                int diff = Math.abs(s.width - 1280) + Math.abs(s.height - 720);
                if (diff < bestDiff) { best = s; bestDiff = diff; }
            }
            p.setPreviewSize(best.width, best.height);
            p.setPreviewFormat(ImageFormat.NV21);
            if (p.getSupportedFocusModes().contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO)) {
                p.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO);
            }
            camera.setParameters(p);

            Camera.CameraInfo ci = new Camera.CameraInfo();
            Camera.getCameraInfo(cameraId, ci);
            int degrees = getWindowManager().getDefaultDisplay().getRotation() * 90;
            camera.setDisplayOrientation(ci.facing == Camera.CameraInfo.CAMERA_FACING_FRONT
                    ? (360 - (ci.orientation + degrees) % 360) % 360
                    : (ci.orientation - degrees + 360) % 360);

            final int w = best.width, h = best.height;
            final StreamServer target = server;
            camera.setPreviewTexture(preview.getSurfaceTexture());
            camera.addCallbackBuffer(new byte[w * h * 3 / 2]);
            camera.setPreviewCallbackWithBuffer((data, cam) -> {
                if (target.hasClients()) {
                    ByteArrayOutputStream jpeg = new ByteArrayOutputStream();
                    new YuvImage(data, ImageFormat.NV21, w, h, null)
                            .compressToJpeg(new Rect(0, 0, w, h), 75, jpeg);
                    target.publish(jpeg.toByteArray());
                }
                else if (++frames % 15 == 0) {
                    scan(data, w, h);
                }
                cam.addCallbackBuffer(data);
            });
            camera.startPreview();
        } catch (IOException | RuntimeException e) {
            closeCamera();
            info.setText("Camera error: " + e.getMessage());
        }
    }

    /** While no PC is watching, look for the PC's QR code in the camera picture. */
    private void scan(byte[] data, int w, int h) {
        if (pairing || System.currentTimeMillis() < nextScan) return;
        final Pairing found;
        try {
            found = Pairing.parse(new QRCodeReader().decode(new BinaryBitmap(new HybridBinarizer(
                    new PlanarYUVLuminanceSource(data, w, h, 0, 0, w, h, false)))).getText());
        } catch (ReaderException e) {
            return;
        }
        if (found == null) return;
        pairing = true;
        // Ask first: whoever receives the PIN can watch the camera.
        new AlertDialog.Builder(this)
                .setMessage("Connect this camera to the PC at " + found.ips[0] + "?\nOnly allow your own PC.")
                .setPositiveButton("Connect", (d, which) -> new Thread(() -> {
                    boolean ok = found.send(pin);
                    runOnUiThread(() -> {
                        Toast.makeText(this, ok ? "Paired with PC"
                                : "Could not reach the PC. Same network? Or use USB.", Toast.LENGTH_LONG).show();
                        endPairing();
                    });
                }).start())
                .setNegativeButton("Cancel", (d, which) -> endPairing())
                .setOnCancelListener(d -> endPairing())
                .show();
    }

    private void endPairing() {
        pairing = false;
        nextScan = System.currentTimeMillis() + 5000;
    }

    private void closeCamera() {
        if (camera == null) return;
        camera.setPreviewCallbackWithBuffer(null);
        camera.stopPreview();
        camera.release();
        camera = null;
    }

    @Override public void onSurfaceTextureAvailable(SurfaceTexture s, int w, int h) { openCamera(); }
    @Override public void onSurfaceTextureSizeChanged(SurfaceTexture s, int w, int h) { }
    @Override public boolean onSurfaceTextureDestroyed(SurfaceTexture s) { closeCamera(); return true; }
    @Override public void onSurfaceTextureUpdated(SurfaceTexture s) { }
}
