package io.github.michcrypto.vandisplay;

import android.annotation.SuppressLint;
import android.content.Context;
import android.content.pm.PackageManager;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.ImageFormat;
import android.graphics.Matrix;
import android.graphics.Rect;
import android.graphics.YuvImage;
import android.hardware.camera2.CameraAccessException;
import android.hardware.camera2.CameraCaptureSession;
import android.hardware.camera2.CameraCharacteristics;
import android.hardware.camera2.CameraDevice;
import android.hardware.camera2.CameraManager;
import android.hardware.camera2.CaptureRequest;
import android.media.Image;
import android.media.ImageReader;
import android.os.Handler;
import android.os.HandlerThread;
import android.util.Log;

import java.io.ByteArrayOutputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.ByteBuffer;
import java.util.Collections;

/**
 * The alarm camera: the front camera at 640 x 480, only while the alarm is armed (or for one "Take photo").
 * Every half second the picture is compared with a slowly following background (a 16 x 12 grid of brightness);
 * when enough of it changes twice in a row, a JPEG goes to the Pi (/api/camera_photo), at most one per 30 s.
 * The Pi keeps the photos and sends alarm photos to Telegram.
 */
final class CameraWatch {
    private static final String LOG = "VanDisplay";
    private static final int GX = 16, GY = 12;
    private int w = 640, h = 480;                       // chosen from the sizes the front camera offers
    private static final long FRAME_MS = 500;          // analyse two frames a second
    private static final long WARMUP_MS = 3000;        // exposure settles after opening
    private static final long MOTION_GAP_MS = 30_000;  // one alarm photo per 30 s at most
    private static final int CELL_DIFF = 12;           // brightness change of a cell (0..255) that counts ...
    private static final int CELL_DIFF_DARK = 5;       // ... less in a dark picture: 30 % of the cell's brightness, at least this
    private static final double CHANGED_SHARE = 0.04;  // share of the cells that must change (8 of 192)
    private static final long STALL_MS = 15_000;       // no frame for this long while armed: open the camera again

    interface Target {
        /** "http://<pi>:8088", or null (no Pi set up: nothing is sent). */
        String base();
        /** The Authorization header the dashboard uses (the mods page PIN). */
        String auth();
        /** Display rotation in degrees (0, 90, 180, 270). */
        int displayDegrees();
        /** An extra 180° turn of the photo (a setting, if a phone mounts the camera the other way). */
        boolean flip();
    }

    private final Context ctx;
    private final Target target;
    private HandlerThread thread;
    private Handler bg;
    private CameraDevice device;
    private CameraCaptureSession session;
    private ImageReader reader;
    private int sensorDegrees;
    private volatile boolean armed;
    /** What the camera is doing, for the dashboard (window.VanApp.cameraStatus()). */
    volatile String status = "off";
    private volatile String wantRequest;               // a "Take photo" waiting for a frame
    private long openedAt, lastFrame, lastMotionPhoto;
    private float[] background;
    private int motionFrames;
    private int peakPct;                               // the biggest change of the last few seconds, for the status
    private long peakAt;

    CameraWatch(Context ctx, Target target) {
        this.ctx = ctx.getApplicationContext();
        this.target = target;
    }

    static boolean permitted(Context c) {
        return c.checkSelfPermission(android.Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
    }

    synchronized void setArmed(boolean on) {
        if (on == armed) {
            if (on) recover();
            return;
        }
        armed = on;
        Log.i(LOG, "alarm camera " + (on ? "armed" : "off"));
        if (on) open(); else if (wantRequest == null) close();
    }

    /** Called at every dashboard refresh while armed: a camera that was lost or stopped delivering is opened again. */
    private void recover() {
        long now = System.currentTimeMillis();
        if (!permitted(ctx)) { status = "no camera permission"; return; }
        if (thread == null) { Log.i(LOG, "alarm camera: opening again"); open(); return; }
        if (device != null && now - openedAt > STALL_MS && now - lastFrame > STALL_MS) {
            Log.w(LOG, "alarm camera: no frames, opening again");
            close();
            open();
        }
    }

    /** One photo now (the dashboard's "Take photo"), armed or not. */
    synchronized void snapshot(String requestId) {
        wantRequest = requestId;
        open();
    }

    // ------------------------------------------------------------------ camera
    @SuppressLint("MissingPermission")
    private synchronized void open() {
        if (device != null) return;
        if (!permitted(ctx)) { status = "no camera permission"; Log.w(LOG, "alarm camera: no camera permission"); return; }
        status = "opening";
        thread = new HandlerThread("camera");
        thread.start();
        bg = new Handler(thread.getLooper());
        CameraManager cm = (CameraManager) ctx.getSystemService(Context.CAMERA_SERVICE);
        try {
            String front = null;
            for (String id : cm.getCameraIdList()) {
                CameraCharacteristics ch = cm.getCameraCharacteristics(id);
                Integer facing = ch.get(CameraCharacteristics.LENS_FACING);
                if (facing != null && facing == CameraCharacteristics.LENS_FACING_FRONT) {
                    front = id;
                    Integer so = ch.get(CameraCharacteristics.SENSOR_ORIENTATION);
                    sensorDegrees = so == null ? 0 : so;
                    pickSize(ch);
                    break;
                }
            }
            if (front == null) { status = "no front camera"; Log.w(LOG, "alarm camera: no front camera"); stopThread(); return; }
            reader = ImageReader.newInstance(w, h, ImageFormat.YUV_420_888, 2);
            reader.setOnImageAvailableListener(this::onFrame, bg);
            cm.openCamera(front, new CameraDevice.StateCallback() {
                @Override public void onOpened(CameraDevice d) { device = d; startSession(); }
                @Override public void onDisconnected(CameraDevice d) {
                    Log.w(LOG, "alarm camera disconnected");
                    d.close();
                    lost("camera taken away by the system: opening again");
                }
                @Override public void onError(CameraDevice d, int e) {
                    Log.w(LOG, "camera error " + e); d.close();
                    lost("camera error " + e + (e == ERROR_CAMERA_IN_USE || e == ERROR_MAX_CAMERAS_IN_USE ? " (in use by another app)" : "") + ": trying again");
                }
            }, bg);
            openedAt = System.currentTimeMillis();
            background = null;
            motionFrames = 0;
        } catch (CameraAccessException | SecurityException | IllegalArgumentException e) {
            status = "cannot open the camera: " + e.getMessage();
            Log.w(LOG, "alarm camera", e);
            stopThread();
        }
    }

    /** The camera went away: free everything; recover() opens it again at the next dashboard refresh. */
    private synchronized void lost(String why) {
        device = null;
        try { if (session != null) session.close(); } catch (IllegalStateException ignored) { }
        if (reader != null) reader.close();
        session = null; reader = null;
        stopThread();
        status = why;
    }

    /** The YUV size closest to 640 x 480 that the camera offers (4:3 preferred). */
    private void pickSize(CameraCharacteristics ch) {
        android.hardware.camera2.params.StreamConfigurationMap map = ch.get(CameraCharacteristics.SCALER_STREAM_CONFIGURATION_MAP);
        android.util.Size[] sizes = map == null ? null : map.getOutputSizes(ImageFormat.YUV_420_888);
        if (sizes == null || sizes.length == 0) return;
        android.util.Size best = sizes[0];
        long bestScore = Long.MAX_VALUE;
        for (android.util.Size s : sizes) {
            long score = Math.abs((long) s.getWidth() * s.getHeight() - 640L * 480) + (s.getWidth() * 3 == s.getHeight() * 4 ? 0 : 100_000);
            if (score < bestScore) { bestScore = score; best = s; }
        }
        w = best.getWidth();
        h = best.getHeight();
    }

    @SuppressWarnings("deprecation")
    private void startSession() {
        try {
            device.createCaptureSession(Collections.singletonList(reader.getSurface()), new CameraCaptureSession.StateCallback() {
                @Override public void onConfigured(CameraCaptureSession s) {
                    session = s;
                    try {
                        CaptureRequest.Builder b = device.createCaptureRequest(CameraDevice.TEMPLATE_PREVIEW);
                        b.addTarget(reader.getSurface());
                        s.setRepeatingRequest(b.build(), null, bg);
                        status = armed ? "watching (" + w + " x " + h + ")" : "taking a photo";
                    } catch (CameraAccessException | IllegalStateException e) {
                        status = "camera request failed: " + e.getMessage();
                        Log.w(LOG, "camera request", e);
                    }
                }
                @Override public void onConfigureFailed(CameraCaptureSession s) { status = "camera session failed (" + w + " x " + h + ")"; Log.w(LOG, "camera session failed"); }
            }, bg);
        } catch (CameraAccessException | IllegalStateException e) {
            status = "camera session failed: " + e.getMessage();
            Log.w(LOG, "camera session", e);
        }
    }

    synchronized void close() {
        try { if (session != null) session.close(); } catch (IllegalStateException ignored) { }
        if (device != null) device.close();
        if (reader != null) reader.close();
        session = null; device = null; reader = null;
        stopThread();
        if (!status.startsWith("photo") && !status.startsWith("upload")) status = "off";
    }

    private void stopThread() {
        if (thread != null) thread.quitSafely();
        thread = null; bg = null;
    }

    // ------------------------------------------------------------------ frames
    private void onFrame(ImageReader r) {
        Image img;
        try { img = r.acquireLatestImage(); } catch (IllegalStateException e) { return; }
        if (img == null) return;
        try {
            long now = System.currentTimeMillis();
            if (now - lastFrame < FRAME_MS) return;
            lastFrame = now;
            boolean settled = now - openedAt > WARMUP_MS;
            String req = wantRequest;
            if (req != null && now - openedAt > 1500) {                  // "Take photo": the first good frame
                wantRequest = null;
                send(jpeg(img), "request", req);
                if (!armed) bg.post(this::close);
                return;
            }
            if (!armed) return;
            float[] grid = grid(img);
            if (background == null || !settled) { background = grid; return; }
            int changed = 0;
            for (int i = 0; i < grid.length; i++) {
                float limit = Math.max(CELL_DIFF_DARK, Math.min(CELL_DIFF, background[i] * 0.3f));
                if (Math.abs(grid[i] - background[i]) > limit) changed++;
                background[i] += (grid[i] - background[i]) * 0.15f;     // follows slow light changes
            }
            motionFrames = changed >= CHANGED_SHARE * grid.length ? motionFrames + 1 : 0;
            int pct = Math.round(100f * changed / grid.length);
            if (pct >= peakPct || now - peakAt > 5000) { peakPct = pct; peakAt = now; }
            if (!status.startsWith("sending") && !status.startsWith("upload") && (!status.startsWith("photo sent") || now - lastMotionPhoto > 10_000))
                status = "watching · movement " + peakPct + " % (alarm from " + Math.round(CHANGED_SHARE * 100) + " %)";
            if (motionFrames >= 2 && now - lastMotionPhoto > MOTION_GAP_MS) {
                lastMotionPhoto = now;
                motionFrames = 0;
                Log.i(LOG, "alarm camera: movement (" + changed + " of " + grid.length + " cells)");
                send(jpeg(img), "motion", null);
            }
        } catch (RuntimeException e) {
            status = "frame error: " + e;
            Log.w(LOG, "camera frame", e);
        } finally {
            img.close();
        }
    }

    /** Average brightness of a 16 x 12 grid, from the Y plane (every 4th pixel). */
    private static float[] grid(Image img) {
        Image.Plane y = img.getPlanes()[0];
        ByteBuffer buf = y.getBuffer();
        int rs = y.getRowStride(), ps = y.getPixelStride(), w = img.getWidth(), h = img.getHeight();
        float[] out = new float[GX * GY];
        int[] n = new int[GX * GY];
        for (int row = 0; row < h; row += 4) {
            int gy = row * GY / h;
            for (int col = 0; col < w; col += 4) {
                int i = gy * GX + col * GX / w;
                out[i] += buf.get(row * rs + col * ps) & 0xff;
                n[i]++;
            }
        }
        for (int i = 0; i < out.length; i++) out[i] = n[i] == 0 ? 0 : out[i] / n[i];
        return out;
    }

    /** YUV_420_888 -> NV21 -> JPEG, turned upright for the way the phone hangs. */
    private byte[] jpeg(Image img) {
        int w = img.getWidth(), h = img.getHeight();
        byte[] nv21 = new byte[w * h * 3 / 2];
        Image.Plane[] p = img.getPlanes();
        copyPlane(p[0], w, h, nv21, 0, 1);
        int uvW = w / 2, uvH = h / 2;
        ByteBuffer u = p[1].getBuffer(), v = p[2].getBuffer();
        int urs = p[1].getRowStride(), ups = p[1].getPixelStride(), vrs = p[2].getRowStride(), vps = p[2].getPixelStride();
        int o = w * h;
        for (int row = 0; row < uvH; row++) {
            for (int col = 0; col < uvW; col++) {
                nv21[o++] = v.get(row * vrs + col * vps);
                nv21[o++] = u.get(row * urs + col * ups);
            }
        }
        ByteArrayOutputStream raw = new ByteArrayOutputStream();
        new YuvImage(nv21, ImageFormat.NV21, w, h, null).compressToJpeg(new Rect(0, 0, w, h), 85, raw);
        // front camera: the sensor's turn minus how the phone is turned (Camera2's JPEG_ORIENTATION rule)
        int device = (360 - target.displayDegrees()) % 360;
        int turn = (sensorDegrees - device + 360 + (target.flip() ? 180 : 0)) % 360;
        if (turn == 0) return raw.toByteArray();
        Bitmap bm = BitmapFactory.decodeByteArray(raw.toByteArray(), 0, raw.size());
        Matrix m = new Matrix();
        m.postRotate(turn);
        Bitmap up = Bitmap.createBitmap(bm, 0, 0, bm.getWidth(), bm.getHeight(), m, true);
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        up.compress(Bitmap.CompressFormat.JPEG, 85, out);
        bm.recycle();
        up.recycle();
        return out.toByteArray();
    }

    private static void copyPlane(Image.Plane plane, int w, int h, byte[] out, int offset, int step) {
        ByteBuffer b = plane.getBuffer();
        int rs = plane.getRowStride(), ps = plane.getPixelStride(), o = offset;
        for (int row = 0; row < h; row++) {
            for (int col = 0; col < w; col++) {
                out[o] = b.get(row * rs + col * ps);
                o += step;
            }
        }
    }

    /** To the Pi, in the background; the Pi stores it and (motion, armed) sends it to Telegram. */
    private void send(final byte[] jpeg, final String reason, final String request) {
        final String base = target.base(), auth = target.auth();
        if (base == null) { status = "no Pi: photo not sent"; Log.i(LOG, "alarm camera: no Pi set up, photo not sent"); return; }
        status = "sending a photo…";
        new Thread(() -> {
            try {
                String q = "?reason=" + reason + (request != null ? "&req=" + URLEncoder.encode(request, "UTF-8") : "");
                HttpURLConnection h = (HttpURLConnection) new URL(base + "/api/camera_photo" + q).openConnection();
                h.setConnectTimeout(8000);
                h.setReadTimeout(15000);
                h.setDoOutput(true);
                h.setRequestMethod("POST");
                h.setRequestProperty("Content-Type", "image/jpeg");
                h.setRequestProperty("X-Requested-With", "venussettings");
                if (auth != null && !auth.isEmpty()) h.setRequestProperty("Authorization", auth);
                h.setFixedLengthStreamingMode(jpeg.length);
                try (OutputStream o = h.getOutputStream()) { o.write(jpeg); }
                int code = h.getResponseCode();
                h.disconnect();
                status = code == 200 ? "photo sent " + new java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.ROOT).format(new java.util.Date())
                    : "upload failed: HTTP " + code + (code == 401 ? " (unlock the dashboard with the PIN)" : "");
                if (code != 200) Log.w(LOG, "alarm photo: HTTP " + code);
            } catch (Exception e) {
                status = "upload failed: " + e.getMessage();
                Log.w(LOG, "alarm photo not sent", e);
            }
        }).start();
    }
}
