package com.dip.webcam;

import android.Manifest;
import android.app.Activity;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.graphics.ImageFormat;
import android.graphics.Rect;
import android.graphics.SurfaceTexture;
import android.graphics.YuvImage;
import android.hardware.Camera;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.TextureView;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.TextView;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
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

        FrameLayout root = new FrameLayout(this);
        preview = new TextureView(this);
        preview.setSurfaceTextureListener(this);
        root.addView(preview);

        info = new TextView(this);
        info.setTextColor(0xFFFFFFFF);
        info.setBackgroundColor(0x99000000);
        info.setTextSize(18);
        info.setPadding(32, 24, 32, 24);
        root.addView(info, new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.START));

        Button flip = new Button(this);
        flip.setText("Switch camera");
        flip.setOnClickListener(v -> {
            int count = Camera.getNumberOfCameras();
            if (count < 2) return;
            closeCamera();
            cameraId = (cameraId + 1) % count;
            openCamera();
        });
        root.addView(flip, new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL));
        setContentView(root);
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (Build.VERSION.SDK_INT >= 23
                && checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
            info.setText("Allow camera access to use this app.");
            if (!asked) {
                asked = true;
                requestPermissions(new String[]{Manifest.permission.CAMERA}, 1);
            }
            return;
        }
        startServer();
        openCamera();
    }

    private boolean asked;

    @Override
    protected void onPause() {
        closeCamera();
        if (server != null) server.stop();
        server = null;
        super.onPause();
    }

    private void startServer() {
        server = new StreamServer(pin, Build.MODEL);
        try {
            server.start();
            info.setText("Dip Web Cam\nIP: " + localIp() + "\nPIN: " + pin
                    + "\nOpen Dip Web Cam on your PC (same Wi-Fi).");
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
                for (InetAddress a : Collections.list(n.getInetAddresses())) {
                    if (a instanceof Inet4Address && a.isSiteLocalAddress()) {
                        if (ips.length() > 0) ips.append(", ");
                        ips.append(a.getHostAddress());
                    }
                }
            }
        } catch (IOException ignored) { }
        return ips.length() == 0 ? "no Wi-Fi (USB still works)" : ips.toString();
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
                cam.addCallbackBuffer(data);
            });
            camera.startPreview();
        } catch (IOException | RuntimeException e) {
            closeCamera();
            info.setText("Camera error: " + e.getMessage());
        }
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
