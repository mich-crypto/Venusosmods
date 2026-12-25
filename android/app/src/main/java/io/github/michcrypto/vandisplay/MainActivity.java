package io.github.michcrypto.vandisplay;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.ActivityManager;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ActivityInfo;
import android.graphics.Color;
import android.hardware.Sensor;
import android.hardware.SensorEvent;
import android.hardware.SensorEventListener;
import android.hardware.SensorManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.net.Uri;
import android.text.InputType;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowInsetsController;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;

import java.util.Calendar;

/**
 * The dashboard from the Pi, full screen, as the only app on the phone.
 * Sleeps to a black screen when the van is dark in the evening; a touch or the lights wake it.
 */
public class MainActivity extends Activity implements SensorEventListener {
    static volatile float lastLux = -1;                 // for the settings screen
    static volatile boolean reloadNext;                 // set by the settings screen: load the dashboard again

    private static final long DARK_FOR_MS = 5 * 60_000;     // dark this long before the screen sleeps
    private static final long AWAKE_AFTER_TOUCH_MS = 60_000;
    private static final long VENUS_IDLE_MS = 2 * 60_000;    // back from the Venus OS screen after this
    private static final long UPDATE_EVERY_MS = 6 * 3600_000L;

    private final Handler ui = new Handler(Looper.getMainLooper());
    private WebView web;
    private View black;
    private Button back;
    private Button offlineSettings;              // shown only while the Pi does not answer
    private boolean asleep, sleptByButton;
    private volatile boolean driving;                       // the dashboard shows the driving view: no night sleep
    private long darkSince, lastTouch = System.currentTimeMillis();
    private long sunRise, sunSet;                           // epoch ms from the Pi (GPS), 0 = unknown
    private String dashboard;
    private long hotspotOnAt;                               // the status line: since when the hotspot is on
    private volatile String piAuth;                         // the mods page login, from the dashboard
    private CameraWatch camera;
    private Fallback fallback;
    private boolean loadFailed;                  // the last load of the Pi's page failed (the waiting screen shows)
    private Button hotspotBtn;
    private android.widget.TextView statusLine;  // Wi-Fi · Pi · backup hotspot, always on screen (Settings can hide it)                   // the van Wi-Fi is gone and the app can't switch the hotspot itself

    private boolean shown;                       // between onStart and onStop

    /** On a car radio (CarActivity): an ordinary app. No kiosk, sleep, camera, hotspot or status line. */
    protected boolean car() { return false; }

    @SuppressLint({"SetJavaScriptEnabled", "ClickableViewAccessibility"})
    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        if (!car()) {
            Kiosk.applyPolicies(this);
            getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        }
        if (!car() && Build.VERSION.SDK_INT >= 28) {
            getWindow().getAttributes().layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        }
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        root.setFitsSystemWindows(car());                  // the radio keeps its own bars

        web = new WebView(this);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setTextZoom(100);
        s.setAllowFileAccess(false);
        web.setBackgroundColor(Color.BLACK);
        // a kiosk: no text selection, no Copy / Share menu on a long press (the page gets its touches as before)
        web.setOnLongClickListener(v -> true);
        web.setLongClickable(false);
        web.setHapticFeedbackEnabled(false);
        web.addJavascriptInterface(new Bridge(), "VanApp");
        web.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageStarted(WebView v, String url, android.graphics.Bitmap icon) {
                if (url != null && url.startsWith("http")) loadFailed = false;
            }

            @Override
            public void onPageFinished(WebView v, String url) {
                showBack(url);
                // the Pi answered: Settings back in the hidden corner. A failed load also "finishes": keep the button then.
                if (url != null && url.startsWith("http") && !loadFailed) offlineSettings.setVisibility(View.GONE);
            }

            /** Only the Pi (dashboard, Venus OS screen): VanApp must not reach other sites. */
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
                return !allowed(r.getUrl());
            }

            @Override
            public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
                if (r.isForMainFrame()) { loadFailed = true; waitForPi(); }
            }
        });
        root.addView(web, new FrameLayout.LayoutParams(-1, -1));

        // back from the Venus OS screen
        back = new Button(this);
        back.setText("‹  Dashboard");
        back.setAllCaps(false);
        back.setTextColor(Color.WHITE);
        back.setBackgroundColor(0xE0387DC5);
        back.setVisibility(View.GONE);
        back.setOnClickListener(v -> load());
        FrameLayout.LayoutParams bl = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.START);
        bl.setMargins(dp(12), 0, 0, dp(12));
        root.addView(back, bl);

        // the Pi does not answer: Settings must be reachable without the hidden corner (wrong address, other Wi-Fi)
        offlineSettings = new Button(this);
        offlineSettings.setText("Settings");
        offlineSettings.setAllCaps(false);
        offlineSettings.setTextSize(18);
        offlineSettings.setPadding(dp(32), dp(14), dp(32), dp(14));
        offlineSettings.setTextColor(Color.WHITE);
        offlineSettings.setBackgroundColor(0xE0387DC5);
        offlineSettings.setVisibility(View.GONE);
        offlineSettings.setOnClickListener(v -> askPin());
        FrameLayout.LayoutParams ol = new FrameLayout.LayoutParams(-2, -2, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        ol.setMargins(0, 0, 0, dp(28));
        root.addView(offlineSettings, ol);

        // backup Wi-Fi by hand: one tap to Android's hotspot switch (when this phone does not let the app do it)
        hotspotBtn = new Button(this);
        hotspotBtn.setText("Van Wi-Fi gone  ·  Hotspot on");
        hotspotBtn.setAllCaps(false);
        hotspotBtn.setTextSize(20);
        hotspotBtn.setTextColor(Color.BLACK);
        hotspotBtn.setBackgroundColor(0xF0F59E0B);
        hotspotBtn.setPadding(dp(28), dp(18), dp(28), dp(18));
        hotspotBtn.setVisibility(View.GONE);
        hotspotBtn.setOnClickListener(v -> Hotspot.openSettings(this));
        root.addView(hotspotBtn, new FrameLayout.LayoutParams(-2, -2, Gravity.CENTER));

        // the status line: what the phone sees (touches go through to the page)
        statusLine = new android.widget.TextView(this);
        statusLine.setTextSize(11);
        statusLine.setTextColor(0xFFCCCCCC);
        statusLine.setBackgroundColor(0xB0000000);
        statusLine.setPadding(dp(8), dp(3), dp(8), dp(3));
        statusLine.setClickable(false);
        statusLine.setFocusable(false);
        if (car()) statusLine.setVisibility(View.GONE);
        root.addView(statusLine, new FrameLayout.LayoutParams(-2, -2, Gravity.TOP | Gravity.CENTER_HORIZONTAL));

        // sleep: black (AMOLED pixels off), a touch wakes it
        black = new View(this);
        black.setBackgroundColor(Color.BLACK);
        black.setVisibility(View.GONE);
        root.addView(black, new FrameLayout.LayoutParams(-1, -1));

        setContentView(root);
        if (car()) return;                                 // the rest is for the display on the wall
        SensorManager sm = (SensorManager) getSystemService(Context.SENSOR_SERVICE);
        Sensor light = sm.getDefaultSensor(Sensor.TYPE_LIGHT);
        if (light != null) sm.registerListener(this, light, SensorManager.SENSOR_DELAY_NORMAL);
        camera = new CameraWatch(this, new CameraWatch.Target() {
            @Override public String base() {
                String d = dashboard;
                return d != null && d.startsWith("http") ? d.substring(0, d.indexOf("/dashboard")) : null;
            }
            @Override public String auth() { return piAuth; }
            @SuppressWarnings("deprecation")
            @Override public int displayDegrees() { return getWindowManager().getDefaultDisplay().getRotation() * 90; }
            @Override public boolean flip() { return Prefs.of(MainActivity.this).getBoolean("photo_flip", false); }
        });
        ui.postDelayed(tick, 15_000);
        ui.post(status);
        ui.postDelayed(update, 60_000);
        fallback = new Fallback(this, ui, new Fallback.Host() {
            @Override public void piMoved() {
                dashboard = Prefs.dashboardUrl(MainActivity.this);
                load();
            }
            @Override public void manualHotspot(boolean show) {
                hotspotBtn.setVisibility(show ? View.VISIBLE : View.GONE);
                if (show && asleep) wake();
            }
        });
        fallback.start();
    }

    @Override
    protected void onResume() {
        super.onResume();
        String url = Prefs.dashboardUrl(this);
        if (url == null) {
            if (Kiosk.isOwner(this)) mount();
            startActivity(new Intent(this, SettingsActivity.class).putExtra("setup", true));
            return;
        }
        if (!car()) mount();
        if (!url.equals(dashboard) || reloadNext) { reloadNext = false; dashboard = url; load(); }
    }

    /** The radio shows another app: no refreshing meanwhile; back again: at once a fresh answer. */
    @Override
    protected void onStart() {
        super.onStart();
        shown = true;
        if (car()) {
            web.onResume();
            if (loadFailed && dashboard != null) load();
        }
    }

    @Override
    protected void onStop() {
        shown = false;
        if (car()) web.onPause();
        super.onStop();
    }

    /** The wall display: its position, full screen, and the only app on a dedicated phone. */
    private void mount() {
        String r = Prefs.rotation(this);
        setRequestedOrientation("right".equals(r) ? ActivityInfo.SCREEN_ORIENTATION_REVERSE_LANDSCAPE
            : "left".equals(r) ? ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE : ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
        immersive();
        if (Kiosk.isOwner(this)) {
            ActivityManager am = (ActivityManager) getSystemService(Context.ACTIVITY_SERVICE);
            if (am.getLockTaskModeState() == ActivityManager.LOCK_TASK_MODE_NONE) {
                try { startLockTask(); } catch (IllegalStateException | SecurityException ignored) { }
            }
        }
    }

    @Override
    public void onWindowFocusChanged(boolean focus) {
        super.onWindowFocusChanged(focus);
        if (focus) immersive();
    }

    /** No status bar, no navigation bar; a swipe shows them only for a moment. */
    private void immersive() {
        if (car()) return;
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController c = getWindow().getInsetsController();
            if (c != null) {
                c.hide(WindowInsets.Type.systemBars());
                c.setSystemBarsBehavior(WindowInsetsController.BEHAVIOR_SHOW_TRANSIENT_BARS_BY_SWIPE);
            }
        } else {
            getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN
                | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_LAYOUT_STABLE
                | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
        }
    }

    /** The Pi's address (any port: 8088 dashboard, 80 Venus OS). */
    private boolean allowed(Uri u) {
        if (!"http".equals(u.getScheme()) || dashboard == null) return false;
        String pi = Uri.parse(dashboard).getHost();
        return pi != null && pi.equalsIgnoreCase(u.getHost());
    }

    private void load() {
        if (dashboard != null) web.loadUrl(dashboard);
    }

    private void showBack(String url) {
        back.setVisibility(url != null && url.startsWith("http") && !url.contains("/dashboard") ? View.VISIBLE : View.GONE);   // the Venus OS screen
    }

    /** The Pi does not answer (yet): a quiet page, and try again every 10 seconds. */
    private void waitForPi() {
        boolean on = !car() && Hotspot.isOn(this), up = Fallback.wifiUp(this);
        String ssid = up ? Fallback.ssid(this) : null;
        String wifi = on ? "This phone's hotspot is on" : !up ? "No Wi-Fi" : ssid != null ? "Wi-Fi: " + ssid : car() ? "Wi-Fi connected" : "Wi-Fi connected (name hidden: allow location in Settings)";
        web.loadDataWithBaseURL(null, "<body style='background:#000;color:#777;font:16px sans-serif;display:flex;height:80vh;"
            + "align-items:center;justify-content:center;text-align:center;-webkit-user-select:none;user-select:none'><div>"
            + "Waiting for Venus OS at " + TextUtils.htmlEncode(Prefs.address(this)) + " …"
            + "<div style='margin-top:14px;color:#bbb'>" + TextUtils.htmlEncode(wifi) + "</div>"
            + (car() || Fallback.status.isEmpty() ? "" : "<div style='margin-top:4px;color:#f59e0b;font-size:14px'>" + TextUtils.htmlEncode(Fallback.status) + "</div>")
            + "</div></body>", "text/html", "utf-8", null);
        offlineSettings.setVisibility(View.VISIBLE);
        ui.removeCallbacks(retry);                     // one retry pending at a time, however many errors came in
        ui.postDelayed(retry, 10_000);
    }

    private final Runnable retry = () -> { if (shown || !car()) load(); };       // a radio showing another app: onStart does it

    /** The status line, every 3 s: the Wi-Fi now, the Pi, the backup hotspot and how old the last check is. */
    private final Runnable status = new Runnable() {
        @Override
        public void run() {
            ui.postDelayed(this, 3000);
            if (!Prefs.statusLine(MainActivity.this)) { statusLine.setVisibility(View.GONE); return; }
            boolean on = Hotspot.isOn(MainActivity.this), up = Fallback.wifiUp(MainActivity.this);
            String ssid = up ? Fallback.ssid(MainActivity.this) : null;
            String wifi = !up ? "No Wi-Fi" : ssid != null ? "Wi-Fi " + ssid : "Wi-Fi (name hidden)";
            long now = System.currentTimeMillis();
            if (on && hotspotOnAt == 0) hotspotOnAt = now;
            if (!on) hotspotOnAt = 0;
            java.text.DateFormat hm = android.text.format.DateFormat.getTimeFormat(MainActivity.this);
            String hs = on ? "Hotspot ON since " + hm.format(new java.util.Date(hotspotOnAt))
                : "Hotspot off" + (Hotspot.lastResultAt == 0 ? ""
                    : ", last try " + hm.format(new java.util.Date(Hotspot.lastResultAt)) + (Hotspot.lastOk ? " OK" : " failed: " + Hotspot.lastError));
            if (!Hotspot.canControl(MainActivity.this)) hs += " (app not allowed to switch it)";
            long age = Fallback.lastTick == 0 ? -1 : (now - Fallback.lastTick) / 1000;
            statusLine.setText(wifi + "  ·  " + hs + "  ·  " + Fallback.piLine + "  ·  " + (Fallback.status.isEmpty() ? "backup: –" : Fallback.status)
                + "  ·  " + (age < 0 ? "first check soon" : "checked " + age + " s ago"));
            statusLine.setVisibility(View.VISIBLE);
        }
    };

    // ------------------------------------------------------------------ sleep
    private final Runnable tick = new Runnable() {
        @Override
        public void run() {
            long now = System.currentTimeMillis();
            boolean dark = lastLux >= 0 && lastLux < Prefs.darkLux(MainActivity.this);
            if (!asleep && !driving) {
                darkSince = dark && evening(now) ? (darkSince == 0 ? now : darkSince) : 0;
                if (Prefs.sleepOn(MainActivity.this) && darkSince != 0 && now - darkSince >= DARK_FOR_MS
                        && now - lastTouch >= AWAKE_AFTER_TOUCH_MS) sleep(false);
            }
            String url = web.getUrl();
            if (!asleep && url != null && url.startsWith("http") && !url.contains("/dashboard") && now - lastTouch > VENUS_IDLE_MS) load();
            ui.postDelayed(this, 15_000);
        }
    };

    /** After sunset or before sunrise (from the Pi's GPS); without a position 19:00 to 07:00. */
    private boolean evening(long now) {
        if (sunRise > 0 && sunSet > 0) {
            long day = 86_400_000L, r = Math.floorMod(sunRise, day), st = Math.floorMod(sunSet, day), t = Math.floorMod(now, day);
            return st > r ? (t >= st || t < r) : (t >= st && t < r);
        }
        int h = Calendar.getInstance().get(Calendar.HOUR_OF_DAY);
        return h >= 19 || h < 7;
    }

    private void sleep(boolean byButton) {
        asleep = true;
        sleptByButton = byButton;
        black.setVisibility(View.VISIBLE);
        WindowManager.LayoutParams lp = getWindow().getAttributes();
        lp.screenBrightness = 0.004f;
        getWindow().setAttributes(lp);
    }

    private void wake() {
        asleep = false;
        darkSince = 0;
        black.setVisibility(View.GONE);
        WindowManager.LayoutParams lp = getWindow().getAttributes();
        lp.screenBrightness = WindowManager.LayoutParams.BRIGHTNESS_OVERRIDE_NONE;
        getWindow().setAttributes(lp);
        immersive();
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent e) {
        lastTouch = System.currentTimeMillis();
        if (asleep) {
            if (e.getAction() == MotionEvent.ACTION_DOWN) wake();
            return true;                                   // the touch that wakes does not press a button
        }
        cornerHold(e);
        return super.dispatchTouchEvent(e);
    }

    /**
     * Hidden way out: hold the top left corner for 5 seconds, then the PIN. Only watched here, never taken:
     * the dashboard's "‹ Home" button sits in that corner and must get every tap (an invisible view on top
     * of it used to swallow most of them).
     */
    private final Runnable cornerPin = this::askPin;
    private void cornerHold(MotionEvent e) {
        int a = e.getActionMasked();
        boolean inCorner = e.getPointerCount() == 1 && e.getX() < dp(64) && e.getY() < dp(48);
        if (a == MotionEvent.ACTION_DOWN && inCorner) ui.postDelayed(cornerPin, 5000);
        else if (a != MotionEvent.ACTION_MOVE || !inCorner) ui.removeCallbacks(cornerPin);
    }

    @Override
    public void onSensorChanged(SensorEvent e) {
        lastLux = e.values[0];
        // lights switched on: wake (not after the Night button, the lights are usually still on then)
        if (asleep && !sleptByButton && lastLux > Math.max(20f, Prefs.darkLux(this) * 4)) wake();
    }

    @Override
    public void onAccuracyChanged(Sensor s, int a) { }

    // ------------------------------------------------------------------ exit, updates
    private void askPin() {
        if (Prefs.pin(this).isEmpty()) { startActivity(new Intent(this, SettingsActivity.class)); return; }
        final EditText pin = new EditText(this);
        pin.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_VARIATION_PASSWORD);
        new AlertDialog.Builder(this).setTitle("PIN").setView(pin)
            .setPositiveButton("OK", (d, w) -> {
                if (Prefs.pin(this).equals(pin.getText().toString())) startActivity(new Intent(this, SettingsActivity.class));
            })
            .setNegativeButton("Cancel", null).show();
    }

    private final Runnable update = new Runnable() {
        @Override
        public void run() {
            Updater.check(MainActivity.this, false);
            ui.postDelayed(this, UPDATE_EVERY_MS);
        }
    };

    @Override
    public void onBackPressed() {
        if (back.getVisibility() == View.VISIBLE) { load(); return; }
        if (!car()) return;                                // the wall display: nowhere to go back to
        // one page back; from the page with the large buttons (or without the Pi) back to the radio
        web.evaluateJavascript("typeof carBack === 'function' && carBack()", handled -> {
            if (!"true".equals(handled)) moveTaskToBack(true);
        });
    }

    @Override
    protected void onDestroy() {
        if (!car()) ((SensorManager) getSystemService(Context.SENSOR_SERVICE)).unregisterListener(this);
        if (camera != null) camera.close();
        if (fallback != null) fallback.stop();
        ui.removeCallbacks(status);
        ui.removeCallbacksAndMessages(null);
        if (car()) web.destroy();
        super.onDestroy();
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    /** What the dashboard page can ask the app (window.VanApp). */
    class Bridge {
        @JavascriptInterface
        public String battery() {
            if (car()) return "{}";                        // the USB socket follows the wall phone's battery only
            Intent b = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (b == null) return "{}";
            int level = b.getIntExtra(BatteryManager.EXTRA_LEVEL, -1), scale = b.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
            int plugged = b.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0);
            int status = b.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
            boolean charging = status == BatteryManager.BATTERY_STATUS_CHARGING || status == BatteryManager.BATTERY_STATUS_FULL;
            return "{\"level\":" + Math.round(level * 100f / scale) + ",\"charging\":" + charging + ",\"plugged\":" + (plugged != 0) + "}";
        }

        @JavascriptInterface
        public boolean drivingView() { return Prefs.driveView(MainActivity.this); }

        /** The driving view is on (the engine runs): keep the screen on, also at night; wake it if it sleeps. */
        @JavascriptInterface
        public void setDriving(boolean on) {
            if (car()) return;
            driving = on;
            if (on) ui.post(() -> { if (asleep) wake(); });
        }

        @JavascriptInterface
        public void sleep() { if (!car()) ui.post(() -> MainActivity.this.sleep(true)); }

        @JavascriptInterface
        public void setSun(double rise, double set) { sunRise = (long) (rise * 1000); sunSet = (long) (set * 1000); }

        @JavascriptInterface
        public float lux() { return lastLux; }

        /** The alarm: the front camera watches while armed (the Pi keeps the armed switch). */
        @JavascriptInterface
        public void setAlarm(boolean on) {
            if (car()) return;
            if (on && !CameraWatch.permitted(MainActivity.this) && !Kiosk.isOwner(MainActivity.this)) {
                ui.post(() -> requestPermissions(new String[] {android.Manifest.permission.CAMERA}, 1));
            }
            camera.setArmed(on);
        }

        /** "Take photo" from the dashboard (also from far away, through the Pi). */
        @JavascriptInterface
        public void snapshot(String requestId) {
            if (car()) return;
            if (!CameraWatch.permitted(MainActivity.this) && !Kiosk.isOwner(MainActivity.this)) {
                ui.post(() -> requestPermissions(new String[] {android.Manifest.permission.CAMERA}, 1));
            }
            camera.snapshot(requestId);
        }

        /** The car page's Settings button; on the wall the hidden corner (and its PIN) is the only way. */
        @JavascriptInterface
        public void openSettings() {
            if (car()) ui.post(() -> startActivity(new Intent(MainActivity.this, SettingsActivity.class)));
        }

        /** What the camera is doing, shown on the dashboard's Alarm camera section. */
        @JavascriptInterface
        public String cameraStatus() { return car() ? "" : camera.status; }

        /** The login the dashboard uses, for sending the photos to the Pi. */
        @JavascriptInterface
        public void setAuth(String auth) { piAuth = auth; }

        @JavascriptInterface
        public boolean hasCamera() { return !car() && CameraWatch.permitted(MainActivity.this); }

        @JavascriptInterface
        public String version() {
            try {
                return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            } catch (Exception e) {
                return "";
            }
        }
    }
}
