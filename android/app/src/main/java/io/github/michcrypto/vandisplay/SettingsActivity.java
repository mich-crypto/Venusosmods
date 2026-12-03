package io.github.michcrypto.vandisplay;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.wifi.ScanResult;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Set-up (first start) and settings (behind the PIN), in the dashboard's dark style:
 * Venus OS (address, search, connection), Wi-Fi (choose a network), screen, alarm camera, PIN and the phone.
 */
public class SettingsActivity extends Activity {
    // colours of the dashboard
    static final int BG = Color.rgb(17, 20, 23), CARD = Color.rgb(27, 31, 36), FIELD = Color.rgb(38, 43, 49);
    static final int TEXT = Color.WHITE, MUTED = Color.rgb(185, 189, 193), DIM = Color.rgb(124, 130, 136);
    static final int BLUE = Color.rgb(56, 125, 197), GREEN = Color.rgb(114, 184, 76), RED = Color.rgb(243, 92, 88);

    private final Handler ui = new Handler(Looper.getMainLooper());
    private EditText address, pin, lux;
    private Switch sleep, flip;
    private String rotation;
    private final List<TextView> rotationButtons = new ArrayList<>();
    private TextView venusDot, venusState, venusDetail;
    private TextView wifiName, wifiDetail;
    private LinearLayout wifiList;
    private BroadcastReceiver scanReceiver;
    private boolean setup;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        setup = getIntent().getBooleanExtra("setup", false);
        rotation = Prefs.rotation(this);

        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(16), dp(12), dp(16), dp(16));

        // header
        LinearLayout head = row();
        TextView title = label(setup ? "Set up the Van Display" : "Settings", 22, TEXT);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        head.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        head.addView(label("Van Display " + version() + (Kiosk.isOwner(this) ? " · dedicated phone" : " · normal app"), 13, DIM));
        page.addView(head);

        // two columns: connections on the left, the screen and the phone on the right
        LinearLayout cols = row();
        cols.setBaselineAligned(false);
        LinearLayout left = column(), right = column();
        cols.addView(left, new LinearLayout.LayoutParams(0, -2, 1));
        View gap = new View(this);
        cols.addView(gap, new LinearLayout.LayoutParams(dp(12), 1));
        cols.addView(right, new LinearLayout.LayoutParams(0, -2, 1));
        page.addView(cols);

        left.addView(venusCard());
        left.addView(wifiCard());
        right.addView(screenCard());
        right.addView(securityCard());
        if (!setup) right.addView(phoneCard());

        // bottom bar
        LinearLayout bar = row();
        bar.setPadding(0, dp(12), 0, 0);
        bar.setGravity(Gravity.END);
        if (!setup) bar.addView(button("Cancel", false, v -> finish()));
        bar.addView(space(dp(8)));
        bar.addView(button(setup ? "Start the dashboard" : "Save", true, v -> save()));
        page.addView(bar);

        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(BG);
        sv.addView(page);
        setContentView(sv);
    }

    @Override
    protected void onResume() {
        super.onResume();
        showWifi();
        testVenus(address.getText().toString().trim(), false);
    }

    @Override
    protected void onDestroy() {
        stopScan();
        ui.removeCallbacksAndMessages(null);
        super.onDestroy();
    }

    // ------------------------------------------------------------------ cards
    private View venusCard() {
        LinearLayout c = card("Venus OS");
        LinearLayout st = row();
        st.setGravity(Gravity.CENTER_VERTICAL);
        venusDot = label("●", 16, DIM);
        st.addView(venusDot);
        st.addView(space(dp(8)));
        LinearLayout t = column();
        venusState = label("Not checked yet", 16, TEXT);
        venusDetail = label("", 12, DIM);
        t.addView(venusState);
        t.addView(venusDetail);
        st.addView(t, new LinearLayout.LayoutParams(0, -2, 1));
        c.addView(st);

        c.addView(hint("Address of the Pi (port 8088), or \"demo\" for made-up values"));
        address = field(Prefs.address(this), "192.168.1.20:8088", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        address.setOnFocusChangeListener((v, has) -> { if (!has) testVenus(address.getText().toString().trim(), false); });
        c.addView(address);
        LinearLayout r = row();
        r.setPadding(0, dp(8), 0, 0);
        r.addView(button("Search", true, v -> search()));
        r.addView(space(dp(8)));
        r.addView(button("Test", false, v -> testVenus(address.getText().toString().trim(), true)));
        r.addView(space(dp(8)));
        r.addView(button("Demo", false, v -> { address.setText("demo"); testVenus("demo", false); }));
        c.addView(r);
        return c;
    }

    private View wifiCard() {
        LinearLayout c = card("Wi-Fi");
        LinearLayout r = row();
        r.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout t = column();
        wifiName = label("…", 16, TEXT);
        wifiDetail = label("", 12, DIM);
        t.addView(wifiName);
        t.addView(wifiDetail);
        r.addView(t, new LinearLayout.LayoutParams(0, -2, 1));
        r.addView(button("Choose network", false, v -> chooseNetwork()));
        c.addView(r);
        wifiList = column();
        c.addView(wifiList);
        return c;
    }

    private View screenCard() {
        LinearLayout c = card("Screen");
        c.addView(hint("Phone position (where the front camera is)"));
        LinearLayout seg = row();
        seg.addView(segment("Camera right", "right"), new LinearLayout.LayoutParams(0, -2, 1));
        seg.addView(segment("Camera left", "left"), new LinearLayout.LayoutParams(0, -2, 1));
        seg.addView(segment("Turn with phone", "auto"), new LinearLayout.LayoutParams(0, -2, 1));
        c.addView(seg);
        paintSegments();

        sleep = toggle(c, "Black screen at night", "When the van is dark after sunset; a touch or the lights wake it", Prefs.sleepOn(this));
        c.addView(hint("Dark below (lux) · now " + (MainActivity.lastLux < 0 ? "no reading" : Math.round(MainActivity.lastLux) + " lux")));
        lux = field(trim(Prefs.darkLux(this)), "5", InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        c.addView(lux);
        return c;
    }

    private View securityCard() {
        LinearLayout c = card("Alarm camera & PIN");
        flip = toggle(c, "Turn alarm photos 180°", "When the photos come out upside down", Prefs.of(this).getBoolean("photo_flip", false));
        c.addView(hint("PIN for these settings (hold the top left corner of the dashboard for 5 s). Empty = no PIN"));
        pin = field(Prefs.pin(this), "no PIN", InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_VARIATION_PASSWORD);
        c.addView(pin);
        return c;
    }

    private View phoneCard() {
        LinearLayout c = card("Phone");
        LinearLayout r = row();
        r.addView(button("Check for update", false, v -> Updater.check(this, true)));
        r.addView(space(dp(8)));
        r.addView(button("Reload dashboard", false, v -> { MainActivity.reloadNext = true; finish(); }));
        c.addView(r);
        LinearLayout r2 = row();
        r2.setPadding(0, dp(8), 0, 0);
        r2.addView(button("Android settings", false, v -> leave()));
        if (Kiosk.isOwner(this)) {
            r2.addView(space(dp(8)));
            TextView f = button("Factory phone", false, v -> release());
            f.setTextColor(RED);
            r2.addView(f);
        }
        c.addView(r2);
        return c;
    }

    // ------------------------------------------------------------------ Venus OS
    /** Checks the address and shows connected / not connected. */
    private void testVenus(String a, boolean loud) {
        if (a.isEmpty()) { venus(DIM, "Not set up", "Press Search to find the Pi"); return; }
        if (a.equalsIgnoreCase("demo")) { venus(BLUE, "Demo", "Made-up values, no Pi needed"); return; }
        final String hp = a.contains(":") ? a : a + ":8088";
        venus(DIM, "Checking …", hp);
        new Thread(() -> {
            boolean ok = isDashboard(hp);
            ui.post(() -> {
                if (ok) venus(BLUE, "Connected", "Venus OS at " + hp);
                else venus(RED, "Not connected", "No answer from " + hp + (loud ? ". Is the Pi on and on this Wi-Fi?" : ""));
            });
        }).start();
    }

    private void venus(int colour, String state, String detail) {
        venusDot.setTextColor(colour);
        venusState.setText(state);
        venusState.setTextColor(colour == RED ? RED : TEXT);
        venusDetail.setText(detail);
    }

    /** Ask every address of the Wi-Fi network (x.x.x.1-254) for the dashboard on port 8088. */
    private void search() {
        WifiManager wm = wifi();
        @SuppressWarnings("deprecation") int ip = wm.getConnectionInfo().getIpAddress();
        if (ip == 0) { venus(RED, "No Wi-Fi", "Connect the phone to the van's Wi-Fi first"); return; }
        final String prefix = (ip & 0xff) + "." + ((ip >> 8) & 0xff) + "." + ((ip >> 16) & 0xff) + ".";
        venus(DIM, "Searching …", prefix + "1 – 254");
        new Thread(() -> {
            AtomicReference<String> found = new AtomicReference<>();
            ExecutorService pool = Executors.newFixedThreadPool(32);
            for (int i = 1; i < 255; i++) {
                final String host = prefix + i + ":8088";
                pool.execute(() -> { if (found.get() == null && isDashboard(host)) found.compareAndSet(null, host); });
            }
            pool.shutdown();
            try { pool.awaitTermination(30, TimeUnit.SECONDS); } catch (InterruptedException ignored) { }
            ui.post(() -> {
                if (found.get() != null) { address.setText(found.get()); venus(BLUE, "Connected", "Venus OS found at " + found.get()); }
                else venus(RED, "Not found", "Is the mods page running on the Pi? Enter the address by hand.");
            });
        }).start();
    }

    /** host:port answers /dashboard with the Van Dashboard page. */
    static boolean isDashboard(String hostPort) {
        try {
            HttpURLConnection h = (HttpURLConnection) new URL("http://" + hostPort + "/dashboard").openConnection();
            h.setConnectTimeout(800);
            h.setReadTimeout(2000);
            if (h.getResponseCode() != 200) return false;
            byte[] buf = new byte[2048];
            int n;
            try (InputStream in = h.getInputStream()) { n = in.read(buf); }
            return n > 0 && new String(buf, 0, n, "UTF-8").contains("Van Dashboard");
        } catch (Exception e) {
            return false;
        }
    }

    // ------------------------------------------------------------------ Wi-Fi
    private WifiManager wifi() { return (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE); }

    @SuppressWarnings("deprecation")
    private void showWifi() {
        WifiManager wm = wifi();
        if (!wm.isWifiEnabled()) { wifiName.setText("Wi-Fi is off"); wifiDetail.setText(""); return; }
        WifiInfo w = wm.getConnectionInfo();
        if (w == null || w.getNetworkId() == -1) { wifiName.setText("Not connected"); wifiDetail.setText("Choose a network"); return; }
        String ssid = clean(w.getSSID());
        wifiName.setText(ssid.isEmpty() ? "Connected" : ssid);
        int ip = w.getIpAddress();
        wifiDetail.setText(bars(w.getRssi()) + " · " + w.getRssi() + " dBm" + (ip == 0 ? "" : " · " + (ip & 0xff) + "." + ((ip >> 8) & 0xff) + "." + ((ip >> 16) & 0xff) + "." + ((ip >> 24) & 0xff)));
    }

    /**
     * The dedicated phone lists the networks here and joins them itself (a device owner may).
     * As a normal app, Android's own Wi-Fi panel opens.
     */
    private void chooseNetwork() {
        if (!Kiosk.isOwner(this)) {
            startActivity(new Intent(Build.VERSION.SDK_INT >= 29 ? Settings.Panel.ACTION_WIFI : Settings.ACTION_WIFI_SETTINGS));
            return;
        }
        Kiosk.prepareWifi(this);
        WifiManager wm = wifi();
        if (!wm.isWifiEnabled()) {
            @SuppressWarnings("deprecation") boolean on = wm.setWifiEnabled(true);
            if (!on) { toast("Could not turn Wi-Fi on."); return; }
        }
        wifiList.removeAllViews();
        wifiList.addView(hint("Searching for networks …"));
        if (scanReceiver == null) {
            scanReceiver = new BroadcastReceiver() {
                @Override public void onReceive(Context c, Intent i) { listNetworks(); }
            };
            registerReceiver(scanReceiver, new IntentFilter(WifiManager.SCAN_RESULTS_AVAILABLE_ACTION));
        }
        @SuppressWarnings("deprecation") boolean started = wm.startScan();
        if (!started) listNetworks();                      // Android limits scans; show what it last saw
        ui.postDelayed(this::listNetworks, 6000);
    }

    private void stopScan() {
        if (scanReceiver != null) { try { unregisterReceiver(scanReceiver); } catch (IllegalArgumentException ignored) { } scanReceiver = null; }
    }

    @SuppressWarnings("deprecation")
    private void listNetworks() {
        if (wifiList == null) return;
        WifiManager wm = wifi();
        List<ScanResult> all;
        try { all = wm.getScanResults(); } catch (SecurityException e) { all = new ArrayList<>(); }
        Map<String, ScanResult> best = new LinkedHashMap<>();
        for (ScanResult s : all) {
            String n = s.SSID == null ? "" : s.SSID;
            if (n.isEmpty()) continue;
            ScanResult old = best.get(n);
            if (old == null || s.level > old.level) best.put(n, s);
        }
        List<ScanResult> list = new ArrayList<>(best.values());
        list.sort((x, y) -> y.level - x.level);
        String current = clean(wm.getConnectionInfo().getSSID());
        wifiList.removeAllViews();
        if (list.isEmpty()) {
            wifiList.addView(hint("No networks found. Location must be on for Android to show them; try again in a moment."));
            return;
        }
        for (ScanResult s : list) {
            boolean secured = secured(s), here = s.SSID.equals(current);
            LinearLayout r = row();
            r.setGravity(Gravity.CENTER_VERTICAL);
            r.setPadding(dp(12), dp(10), dp(12), dp(10));
            r.setBackground(round(FIELD, 10));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.topMargin = dp(6);
            LinearLayout t = column();
            t.addView(label(s.SSID, 15, TEXT));
            t.addView(label(bars(s.level) + (secured ? " · secured" : " · open") + (here ? " · connected" : ""), 12, here ? BLUE : DIM));
            r.addView(t, new LinearLayout.LayoutParams(0, -2, 1));
            r.addView(label(here ? "✓" : "›", 18, here ? BLUE : DIM));
            if (!here) r.setOnClickListener(v -> join(s));
            wifiList.addView(r, lp);
        }
    }

    private static boolean secured(ScanResult s) {
        String c = s.capabilities == null ? "" : s.capabilities;
        return c.contains("WPA") || c.contains("WEP") || c.contains("SAE") || c.contains("PSK");
    }

    private void join(ScanResult s) {
        if (!secured(s)) { connect(s, null); return; }
        EditText pw = field("", "Wi-Fi password", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        LinearLayout box = column();
        box.setPadding(dp(20), dp(8), dp(20), 0);
        box.addView(pw);
        new AlertDialog.Builder(this).setTitle(s.SSID).setView(box)
            .setPositiveButton("Connect", (d, w) -> connect(s, pw.getText().toString()))
            .setNegativeButton("Cancel", null).show();
    }

    /** A device owner may still add and choose networks itself (also on Android 10 and newer). */
    @SuppressWarnings("deprecation")
    private void connect(ScanResult s, String password) {
        WifiManager wm = wifi();
        android.net.wifi.WifiConfiguration c = new android.net.wifi.WifiConfiguration();
        c.SSID = "\"" + s.SSID + "\"";
        String caps = s.capabilities == null ? "" : s.capabilities;
        if (password == null) {
            c.allowedKeyManagement.set(android.net.wifi.WifiConfiguration.KeyMgmt.NONE);
        } else if (caps.contains("WEP")) {
            c.allowedKeyManagement.set(android.net.wifi.WifiConfiguration.KeyMgmt.NONE);
            c.wepKeys[0] = "\"" + password + "\"";
        } else {
            if (caps.contains("SAE") && !caps.contains("PSK") && Build.VERSION.SDK_INT >= 30) {
                c.setSecurityParams(android.net.wifi.WifiConfiguration.SECURITY_TYPE_SAE);
            } else {
                c.allowedKeyManagement.set(android.net.wifi.WifiConfiguration.KeyMgmt.WPA_PSK);
            }
            c.preSharedKey = "\"" + password + "\"";
        }
        int id = wm.addNetwork(c);
        if (id == -1) { toast("Android refused the network " + s.SSID + "."); return; }
        wm.disconnect();
        wm.enableNetwork(id, true);
        wm.reconnect();
        wifiName.setText(s.SSID);
        wifiDetail.setText("Connecting …");
        wifiList.removeAllViews();
        stopScan();
        // after the network is up: show it and look for the Pi on it
        ui.postDelayed(() -> { showWifi(); testVenus(address.getText().toString().trim(), false); }, 8000);
    }

    // ------------------------------------------------------------------ save, leave, factory phone
    private void save() {
        String a = address.getText().toString().trim();
        String p = pin.getText().toString().trim();
        if (a.isEmpty()) { toast("Enter the address of the Pi, or press Search."); return; }
        if (!p.isEmpty() && p.length() < 4) { toast("A PIN needs at least 4 digits (or leave it empty: no PIN)."); return; }
        float darkLux;
        try { darkLux = Float.parseFloat(lux.getText().toString()); } catch (NumberFormatException e) { darkLux = 5f; }
        Prefs.of(this).edit().putString("address", a).putString("pin", p).putBoolean("sleep", sleep.isChecked())
            .putFloat("dark_lux", darkLux).putBoolean("photo_flip", flip.isChecked()).putString("rotation", rotation).apply();
        MainActivity.reloadNext = true;                   // Save always loads the dashboard again (e.g. after a Pi update)
        startActivity(new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP));
        finish();
    }

    /** Leave the kiosk for a moment (updates, other settings); the home button brings the dashboard back. */
    private void leave() {
        try { stopLockTask(); } catch (IllegalStateException | SecurityException ignored) { }
        startActivity(new Intent(Settings.ACTION_SETTINGS));
    }

    private void release() {
        new AlertDialog.Builder(this).setTitle("Factory phone?")
            .setMessage("The dashboard stops being the only app: home screen, status bar and lock screen come back, "
                + "as on a phone from the factory. Your settings and data stay. Afterwards the app can be uninstalled.")
            .setPositiveButton("Make factory phone", (d, w) -> {
                try { stopLockTask(); } catch (IllegalStateException | SecurityException ignored) { }
                Kiosk.release(this);
                toast("Done: this is a factory phone again.");
                recreate();
            })
            .setNegativeButton("Cancel", null).show();
    }

    // ------------------------------------------------------------------ look
    private LinearLayout card(String title) {
        LinearLayout c = column();
        c.setBackground(round(CARD, 14));
        c.setPadding(dp(14), dp(12), dp(14), dp(14));
        TextView t = label(title.toUpperCase(), 12, DIM);
        t.setLetterSpacing(0.08f);
        t.setPadding(0, 0, 0, dp(8));
        c.addView(t);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.topMargin = dp(12);
        c.setLayoutParams(lp);
        return c;
    }

    private TextView segment(String text, String value) {
        TextView t = label(text, 13, MUTED);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(6), dp(10), dp(6), dp(10));
        t.setTag(value);
        t.setOnClickListener(v -> { rotation = value; paintSegments(); });
        rotationButtons.add(t);
        return t;
    }

    private void paintSegments() {
        for (TextView t : rotationButtons) {
            boolean on = rotation.equals(t.getTag());
            t.setBackground(round(on ? BLUE : FIELD, 10));
            t.setTextColor(on ? TEXT : MUTED);
            ViewGroup.MarginLayoutParams lp = (ViewGroup.MarginLayoutParams) t.getLayoutParams();
            if (lp != null) { lp.setMarginEnd(dp(6)); t.setLayoutParams(lp); }
        }
    }

    private Switch toggle(LinearLayout parent, String title, String sub, boolean on) {
        LinearLayout r = row();
        r.setGravity(Gravity.CENTER_VERTICAL);
        r.setPadding(0, dp(10), 0, dp(2));
        LinearLayout t = column();
        t.addView(label(title, 15, TEXT));
        t.addView(label(sub, 12, DIM));
        r.addView(t, new LinearLayout.LayoutParams(0, -2, 1));
        Switch s = new Switch(this);
        s.setChecked(on);
        r.addView(s);
        r.setOnClickListener(v -> s.toggle());
        parent.addView(r);
        return s;
    }

    private EditText field(String value, String hint, int type) {
        EditText e = new EditText(this);
        e.setText(value);
        e.setHint(hint);
        e.setHintTextColor(DIM);
        e.setTextColor(TEXT);
        e.setTextSize(15);
        e.setSingleLine(true);
        e.setInputType(type);
        e.setBackground(round(FIELD, 10));
        e.setPadding(dp(12), dp(10), dp(12), dp(10));
        return e;
    }

    private TextView button(String text, boolean primary, View.OnClickListener on) {
        TextView t = label(text, 14, primary ? TEXT : MUTED);
        t.setGravity(Gravity.CENTER);
        t.setPadding(dp(16), dp(10), dp(16), dp(10));
        t.setBackground(round(primary ? BLUE : FIELD, 10));
        t.setOnClickListener(on);
        return t;
    }

    private TextView hint(String s) {
        TextView t = label(s, 12, DIM);
        t.setPadding(0, dp(10), 0, dp(4));
        return t;
    }

    private TextView label(String s, int sp, int colour) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(sp);
        t.setTextColor(colour);
        return t;
    }

    private LinearLayout row() { LinearLayout l = new LinearLayout(this); l.setOrientation(LinearLayout.HORIZONTAL); return l; }
    private LinearLayout column() { LinearLayout l = new LinearLayout(this); l.setOrientation(LinearLayout.VERTICAL); return l; }
    private View space(int w) { View v = new View(this); v.setLayoutParams(new LinearLayout.LayoutParams(w, 1)); return v; }

    private GradientDrawable round(int colour, int radiusDp) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(colour);
        g.setCornerRadius(dp(radiusDp));
        return g;
    }

    // ------------------------------------------------------------------ little helpers
    private static String clean(String ssid) {
        if (ssid == null || ssid.equals("<unknown ssid>")) return "";
        return ssid.startsWith("\"") && ssid.endsWith("\"") && ssid.length() > 1 ? ssid.substring(1, ssid.length() - 1) : ssid;
    }

    private static String bars(int rssi) {
        return rssi >= -55 ? "▂▄▆█ strong" : rssi >= -67 ? "▂▄▆ good" : rssi >= -77 ? "▂▄ weak" : "▂ very weak";
    }

    private static String trim(float f) { return f == Math.round(f) ? String.valueOf(Math.round(f)) : String.valueOf(f); }

    private String version() {
        try { return getPackageManager().getPackageInfo(getPackageName(), 0).versionName; } catch (Exception e) { return "?"; }
    }

    private void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_LONG).show(); }
    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }
}
