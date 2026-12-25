package io.github.michcrypto.vandisplay;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.graphics.Typeface;
import android.content.res.ColorStateList;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.graphics.drawable.StateListDrawable;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.net.wifi.ScanResult;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.content.pm.ActivityInfo;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.text.TextUtils;
import android.widget.Spinner;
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
    private EditText address, pin;
    private Spinner rotationBox, nightBox, flipBox, driveBox;
    private String rotation;
    private boolean car, turned;                            // the choice on the screen; a phone position was picked
    private final List<View> wallOnly = new ArrayList<>();
    static final String[] PLACE_LABELS = { "Display on the wall (phone)", "Car radio (Android)" };
    // the choices of the dropdowns
    static final String[] ROTATIONS = { "right", "left", "auto" };
    static final String[] ROTATION_LABELS = { "Camera on the right", "Camera on the left", "Turn with the phone" };
    static final float[] NIGHT_LUX = { 0f, 2f, 5f, 20f };
    static final String[] NIGHT_LABELS = { "Never", "When it is very dark (2 lux)", "When it is dark (5 lux)", "Already at dusk (20 lux)" };
    static final String[] DRIVE_LABELS = { "Driving view: battery and charging current", "Normal dashboard" };
    static final String[] FLIP_LABELS = { "As taken", "Turned 180° (when they come out upside down)" };
    private TextView venusDot, venusState, venusDetail;
    private TextView searchBtn, testBtn;
    private TextView wifiName, wifiDetail;
    private LinearLayout wifiList;
    private BroadcastReceiver scanReceiver, joinReceiver;
    private TextView wifiMsg;
    private int joinSerial;                                 // a newer join ends the watch of the older one
    private boolean setup;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        setup = getIntent().getBooleanExtra("setup", false);
        rotation = Prefs.rotation(this);
        car = Prefs.car(this) && !Kiosk.isOwner(this);

        // fixed top bar: title, Cancel and Save always visible
        LinearLayout head = row();
        head.setPadding(dp(16), dp(10), dp(16), dp(10));
        head.setBackgroundColor(BG);
        head.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = label(setup ? "Set up the Dashboard" : "Dashboard settings", 22, TEXT);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        head.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        if (!setup) head.addView(button("Cancel", false, v -> finish()));
        head.addView(space(dp(8)));
        head.addView(button(setup ? "Start the dashboard" : "Save", true, v -> save()));

        // one column of cards
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(16), 0, dp(16), dp(16));
        if (!Kiosk.isOwner(this)) page.addView(placeCard());   // a dedicated phone is always the wall display
        page.addView(venusCard());
        page.addView(wifiCard());
        wall(page, screenCard());
        wall(page, securityCard());
        if (!setup) wall(page, backupCard());
        if (!setup) page.addView(phoneCard());

        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(BG);
        sv.addView(page);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(BG);
        root.addView(head);
        root.addView(sv, new LinearLayout.LayoutParams(-1, 0, 1));
        root.setFitsSystemWindows(car);
        setContentView(root);
        showPlace();
    }

    @Override
    protected void onResume() {
        super.onResume();
        showWifi();
        applyRotation();
        testVenus(currentAddress(), false);
    }

    private void wall(LinearLayout page, View card) { wallOnly.add(card); page.addView(card); }

    /** Where this screen is: the choice decides which other cards there are. */
    private View placeCard() {
        LinearLayout c = card("Where is this screen?");
        c.addView(dropdown(PLACE_LABELS, car ? 1 : 0, i -> { car = i == 1; showPlace(); applyRotation(); }));
        c.addView(hint("Car radio: large buttons, opens only when you tap the icon."));
        return c;
    }

    private void showPlace() {
        for (View v : wallOnly) v.setVisibility(car ? View.GONE : View.VISIBLE);
    }

    /** The settings keep the dashboard's position instead of turning with the phone. */
    private void applyRotation() {
        if (car) { setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_UNSPECIFIED); return; }
        if (setup && !turned && !Kiosk.isOwner(this)) {       // not known yet: never upside down on a radio
            setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
            return;
        }
        setRequestedOrientation("right".equals(rotation) ? ActivityInfo.SCREEN_ORIENTATION_REVERSE_LANDSCAPE
            : "left".equals(rotation) ? ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE : ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
    }

    /** The Pi's IP as typed (without port or http://). */
    private String currentAddress() {
        return ipOnly(address.getText().toString());
    }

    /** "http://192.168.1.20:8088/" → "192.168.1.20": the port is always 8088. */
    static String ipOnly(String a) {
        a = a.trim().replaceFirst("(?i)^https?://", "");
        int slash = a.indexOf('/');
        if (slash >= 0) a = a.substring(0, slash);
        int colon = a.indexOf(':');
        return colon >= 0 ? a.substring(0, colon) : a;
    }

    @Override
    protected void onDestroy() {
        stopScan();
        stopJoinWatch();
        ui.removeCallbacksAndMessages(null);
        super.onDestroy();
    }

    // ------------------------------------------------------------------ cards
    private View venusCard() {
        LinearLayout c = card("Raspberry Pi (Venus OS)");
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

        boolean old = Prefs.address(this).equalsIgnoreCase("demo");     // the built-in demo is gone
        c.addView(hint("IP address of the Raspberry Pi (only the address, e.g. 192.168.1.20)"));
        address = field(old ? "" : ipOnly(Prefs.address(this)), "192.168.1.20", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        address.setOnFocusChangeListener((v, has) -> { if (!has) testVenus(currentAddress(), false); });
        c.addView(address);
        LinearLayout r = row();
        r.setPadding(0, dp(8), 0, 0);
        searchBtn = button("Search for the Raspberry Pi", true, v -> search());
        r.addView(searchBtn);
        r.addView(space(dp(8)));
        testBtn = button("Test", false, v -> testVenus(currentAddress(), true));
        r.addView(testBtn);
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
        wifiMsg = label("", 13, DIM);
        wifiMsg.setVisibility(View.GONE);
        wifiMsg.setPadding(0, dp(6), 0, 0);
        c.addView(wifiMsg);
        wifiList = column();
        c.addView(wifiList);
        return c;
    }

    private View screenCard() {
        LinearLayout c = card("Screen");
        c.addView(hint("Phone position (where the front camera is)"));
        int ri = 0;
        for (int i = 0; i < ROTATIONS.length; i++) if (ROTATIONS[i].equals(rotation)) ri = i;
        rotationBox = dropdown(ROTATION_LABELS, ri, i -> { if (!ROTATIONS[i].equals(rotation)) { rotation = ROTATIONS[i]; turned = true; } applyRotation(); });
        c.addView(rotationBox);

        c.addView(hint("Black screen at night (after sunset; a touch or the lights wake it) · light now: "
            + (MainActivity.lastLux < 0 ? "no reading" : Math.round(MainActivity.lastLux) + " lux")));
        int ni = 0;
        if (Prefs.sleepOn(this)) {                          // the nearest choice to the stored level
            float want = Prefs.darkLux(this), best = Float.MAX_VALUE;
            for (int i = 1; i < NIGHT_LUX.length; i++) if (Math.abs(NIGHT_LUX[i] - want) < best) { best = Math.abs(NIGHT_LUX[i] - want); ni = i; }
        }
        nightBox = dropdown(NIGHT_LABELS, ni, null);
        c.addView(nightBox);
        c.addView(hint("While driving (the Orion XS charges). The screen stays on, also at night"));
        driveBox = dropdown(DRIVE_LABELS, Prefs.driveView(this) ? 0 : 1, null);
        c.addView(driveBox);
        return c;
    }

    private View securityCard() {
        LinearLayout c = card("Alarm camera & PIN");
        c.addView(hint("Alarm photos"));
        flipBox = dropdown(FLIP_LABELS, Prefs.of(this).getBoolean("photo_flip", false) ? 1 : 0, null);
        c.addView(flipBox);
        c.addView(hint("PIN for these settings (hold the top left corner of the dashboard for 5 s). Empty = no PIN"));
        pin = field(Prefs.pin(this), "no PIN", InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_VARIATION_PASSWORD);
        c.addView(pin);
        return c;
    }

    /** The phone's hotspot as the backup Wi-Fi while the van Wi-Fi is gone (Fallback, Hotspot). */
    private View backupCard() {
        LinearLayout c = card("Backup Wi-Fi");
        TextView st = label("", 14, TEXT);
        Runnable show = () -> {
            String van = Prefs.of(this).getString("van_ssid", null);
            String s = !Hotspot.supported() ? "Needs Android 11" : !Hotspot.permitted(this) ? "Not allowed yet"
                : Hotspot.lastResultAt == 0 ? "Allowed" : Hotspot.lastOk ? "Works" : Hotspot.lastError;
            boolean up = Fallback.wifiUp(this);
            String now = Hotspot.isOn(this) ? "hotspot on" : !up ? "no Wi-Fi" : Fallback.ssid(this) != null ? "on " + Fallback.ssid(this) : "on a Wi-Fi (name hidden)";
            st.setText(s + "  ·  " + now + (van != null ? "  ·  van Wi-Fi " + van : "") + (Fallback.status.isEmpty() ? "" : "\n" + Fallback.status));
            st.setTextColor(Hotspot.lastResultAt != 0 && !Hotspot.lastOk ? RED : TEXT);
        };
        show.run();
        c.addView(st);
        c.addView(hint("The hotspot's name and password go on the mods page: Settings → Backup Wi-Fi. Set the hotspot to 2.4 GHz."));
        c.addView(hint("Hotspot by itself"));
        Spinner auto = dropdown(new String[] {"On: while the van Wi-Fi is gone", "Off"}, Prefs.autoHotspot(this) ? 0 : 1,
            i -> Prefs.of(this).edit().putBoolean("auto_hotspot", i == 0).apply());
        c.addView(auto);
        c.addView(hint("Status line on the screen (Wi-Fi, Pi, hotspot)"));
        c.addView(dropdown(new String[] {"On", "Off"}, Prefs.statusLine(this) ? 0 : 1,
            i -> Prefs.of(this).edit().putBoolean("status_line", i == 0).apply()));
        LinearLayout r = row();
        r.setPadding(0, dp(10), 0, 0);
        if (!Hotspot.permitted(this)) {
            r.addView(button("Allow", true, v -> Hotspot.askPermission(this)));
            r.addView(space(dp(8)));
        }
        // Android tells the Wi-Fi's name only with the location permission (a kiosk phone gets it by itself)
        if (checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            r.addView(button("Allow location", true, v -> requestPermissions(new String[] {android.Manifest.permission.ACCESS_FINE_LOCATION}, 7)));
            r.addView(space(dp(8)));
        }
        TextView test = button("Test hotspot", false, null);
        test.setOnClickListener(v -> {
            busy(test, "Testing");
            Hotspot.start(this, ui::post, ok -> {
                show.run();
                if (ok) ui.postDelayed(() -> { Hotspot.stop(this); done(test); show.run(); }, 8000);
                else done(test);
            });
        });
        r.addView(test);
        r.addView(space(dp(8)));
        r.addView(button("Hotspot settings", false, v -> Hotspot.openSettings(this)));
        c.addView(r);
        return c;
    }

    private View phoneCard() {
        LinearLayout c = card(car ? "This radio" : "Phone");
        c.addView(hint("Dashboard " + version() + (Kiosk.isOwner(this) ? " · dedicated phone (kiosk)" : car ? " · car radio" : " · normal app")));
        LinearLayout r = row();
        TextView upd = button("Check for update", false, null);
        upd.setOnClickListener(v -> { busy(upd, "Checking"); Updater.check(this, true, () -> done(upd)); });
        r.addView(upd);
        r.addView(space(dp(8)));
        r.addView(button("Reload dashboard", false, v -> { MainActivity.reloadNext = true; finish(); }));
        c.addView(r);
        LinearLayout r2 = row();
        r2.setPadding(0, dp(8), 0, 0);
        r2.addView(button("Android settings", false, v -> leave()));
        if (Kiosk.isOwner(this)) {
            r2.addView(space(dp(8)));
            r2.addView(button("Restart phone", false, v -> restartPhone()));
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
        if (a.isEmpty()) { venus(DIM, "Not set up", "Enter the Pi's IP address, or press Search for the Raspberry Pi"); return; }
        final String hp = ipOnly(a) + ":8088";
        venus(DIM, "Checking …", hp);
        if (loud) busy(testBtn, "Testing");
        new Thread(() -> {
            boolean ok = isDashboard(hp);
            ui.post(() -> {
                if (loud) done(testBtn);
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

    /** Ask every address of the phone's networks (Wi-Fi, its own hotspot: x.x.x.1-254) for the dashboard on port 8088. */
    private void search() {
        java.util.List<String> prefixes = PiFinder.prefixes(this);
        if (prefixes.isEmpty()) { venus(RED, "No Wi-Fi", "Connect the phone to the van's Wi-Fi first"); return; }
        venus(DIM, "Searching …", TextUtils.join("x, ", prefixes) + "x");
        busy(searchBtn, "Searching");
        new Thread(() -> {
            String found = PiFinder.find(this);
            ui.post(() -> {
                done(searchBtn);
                if (found != null) { address.setText(ipOnly(found)); venus(BLUE, "Connected", "Venus OS found at " + ipOnly(found)); }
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
        Map<String, Integer> saved = savedNetworks();
        wifiList.removeAllViews();
        // the networks this phone remembers: Connect without typing the password again, or Forget
        if (!saved.isEmpty()) {
            wifiList.addView(label("Saved", 13, MUTED));
            for (Map.Entry<String, Integer> e : saved.entrySet()) {
                String n = e.getKey();
                int id = e.getValue();
                boolean here = n.equals(current);
                LinearLayout r = row();
                r.setGravity(Gravity.CENTER_VERTICAL);
                r.setPadding(dp(12), dp(8), dp(8), dp(8));
                r.setBackground(round(FIELD, 10));
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
                lp.topMargin = dp(6);
                r.addView(label(n, 15, TEXT), new LinearLayout.LayoutParams(0, -2, 1));
                if (here) r.addView(label("connected", 12, BLUE));
                else r.addView(button("Connect", false, v -> connectSaved(n, id)));
                r.addView(button("Forget", false, v -> forget(n, id)));
                wifiList.addView(r, lp);
            }
            TextView near = label("Nearby", 13, MUTED);
            near.setPadding(0, dp(12), 0, 0);
            wifiList.addView(near);
        }
        if (list.isEmpty()) {
            wifiList.addView(hint("No networks found. Location must be on for Android to show them; try again in a moment."));
            return;
        }
        for (ScanResult s : list) {
            boolean secured = secured(s), here = s.SSID.equals(current);
            LinearLayout r = row();
            r.setGravity(Gravity.CENTER_VERTICAL);
            r.setPadding(dp(12), dp(10), dp(12), dp(10));
            if (here) r.setBackground(round(FIELD, 10)); else pressable(r, FIELD, 10);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
            lp.topMargin = dp(6);
            LinearLayout t = column();
            t.addView(label(s.SSID, 15, TEXT));
            boolean known = saved.containsKey(s.SSID);
            t.addView(label(bars(s.level) + (secured ? " · secured" : " · open") + (known ? " · saved" : "") + (here ? " · connected" : ""), 12, here ? BLUE : DIM));
            r.addView(t, new LinearLayout.LayoutParams(0, -2, 1));
            r.addView(label(here ? "✓" : "›", 18, here ? BLUE : DIM));
            if (!here) r.setOnClickListener(v -> { if (known) connectSaved(s.SSID, saved.get(s.SSID)); else join(s); });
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
        CheckBox show = new CheckBox(this);
        show.setText("Show password");
        show.setTextColor(MUTED);
        show.setOnCheckedChangeListener((b, on) -> {
            pw.setInputType(InputType.TYPE_CLASS_TEXT | (on ? InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD : InputType.TYPE_TEXT_VARIATION_PASSWORD));
            pw.setSelection(pw.getText().length());
        });
        box.addView(show);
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
        int prev = wm.getConnectionInfo() == null ? -1 : wm.getConnectionInfo().getNetworkId();
        Integer old = savedNetworks().get(s.SSID);
        if (old != null) wm.removeNetwork(old);             // a new password replaces the remembered one
        int id = wm.addNetwork(c);
        if (id == -1) { wifiMessage("Android refused the network " + s.SSID + ".", RED); return; }
        startJoin(s.SSID, id, prev, true);
    }

    /** The networks this app may use again: name -> Android's id (as a device owner, the ones it added). */
    @SuppressWarnings("deprecation")
    private Map<String, Integer> savedNetworks() {
        Map<String, Integer> out = new LinkedHashMap<>();
        try {
            List<android.net.wifi.WifiConfiguration> all = wifi().getConfiguredNetworks();
            if (all != null) for (android.net.wifi.WifiConfiguration c : all) {
                String n = clean(c.SSID);
                if (!n.isEmpty()) out.put(n, c.networkId);
            }
        } catch (SecurityException e) { /* not allowed: no saved list */ }
        return out;
    }

    @SuppressWarnings("deprecation")
    private void connectSaved(String ssid, int id) {
        WifiInfo w = wifi().getConnectionInfo();
        startJoin(ssid, id, w == null ? -1 : w.getNetworkId(), false);
    }

    @SuppressWarnings("deprecation")
    private void forget(String ssid, int id) {
        new AlertDialog.Builder(this).setTitle("Forget " + ssid + "?")
            .setMessage("The phone no longer joins it by itself.")
            .setPositiveButton("Forget", (d, w) -> {
                boolean ok = wifi().removeNetwork(id);
                wifiMessage(ok ? ssid + " forgotten." : "Android would not forget " + ssid + " (added by another app).", ok ? DIM : RED);
                listNetworks();
                showWifi();
            })
            .setNegativeButton("Cancel", null).show();
    }

    private void wifiMessage(String text, int colour) {
        if (wifiMsg == null) return;
        wifiMsg.setText(text);
        wifiMsg.setTextColor(colour);
        wifiMsg.setVisibility(text.isEmpty() ? View.GONE : View.VISIBLE);
    }

    /**
     * Join and say what happens: "Connecting …", then "Connected" or "Wrong password". A wrong new password is
     * forgotten again and the phone goes back to the network it was on, like the I/O extension and the sensors.
     */
    @SuppressWarnings("deprecation")
    private void startJoin(String ssid, int id, int prev, boolean typed) {
        WifiManager wm = wifi();
        int serial = ++joinSerial;
        stopJoinWatch();
        wm.disconnect();
        wm.enableNetwork(id, true);
        wm.reconnect();
        wifiName.setText(ssid);
        wifiDetail.setText("Connecting …");
        wifiMessage("Connecting to " + ssid + " …", BLUE);
        wifiList.removeAllViews();
        stopScan();
        final boolean[] over = { false };
        java.util.function.Consumer<String> failed = why -> {
            if (over[0] || serial != joinSerial) return;
            over[0] = true;
            stopJoinWatch();
            if (typed) wm.removeNetwork(id);
            if (prev != -1 && prev != id) { wm.enableNetwork(prev, true); wm.reconnect(); }
            wifiMessage(why, RED);
            ui.postDelayed(this::showWifi, 3000);
        };
        joinReceiver = new BroadcastReceiver() {
            @Override public void onReceive(Context c, Intent i) {
                if (i.getIntExtra(WifiManager.EXTRA_SUPPLICANT_ERROR, 0) == WifiManager.ERROR_AUTHENTICATING)
                    failed.accept("Wrong password for " + ssid + "." + (prev != -1 && prev != id ? " Back on the previous network." : ""));
            }
        };
        registerReceiver(joinReceiver, new IntentFilter(WifiManager.SUPPLICANT_STATE_CHANGED_ACTION));
        long until = System.currentTimeMillis() + 30000;
        Runnable check = new Runnable() {
            @Override public void run() {
                if (over[0] || serial != joinSerial) return;
                WifiInfo w = wm.getConnectionInfo();
                if (w != null && ssid.equals(clean(w.getSSID())) && w.getIpAddress() != 0) {
                    over[0] = true;
                    stopJoinWatch();
                    showWifi();
                    wifiMessage("Connected to " + ssid + ".", GREEN);
                    testVenus(currentAddress(), false);          // and look for the Pi on it
                    return;
                }
                if (System.currentTimeMillis() > until) { failed.accept("Could not connect to " + ssid + " (no answer in 30 s)."); return; }
                ui.postDelayed(this, 1000);
            }
        };
        ui.postDelayed(check, 1000);
    }

    private void stopJoinWatch() {
        if (joinReceiver != null) { try { unregisterReceiver(joinReceiver); } catch (IllegalArgumentException ignored) { } joinReceiver = null; }
    }

    // ------------------------------------------------------------------ save, leave, factory phone
    private void save() {
        String a = currentAddress();
        String p = pin.getText().toString().trim();
        if (a.isEmpty()) { toast("Enter the IP address of the Pi, or press Search for the Raspberry Pi."); return; }
        if (!a.matches("[0-9A-Za-z.\\-]+")) { toast("Only the IP address, e.g. 192.168.1.20"); return; }
        if (!p.isEmpty() && p.length() < 4) { toast("A PIN needs at least 4 digits (or leave it empty: no PIN)."); return; }
        int night = nightBox.getSelectedItemPosition();
        android.content.SharedPreferences.Editor ed = Prefs.of(this).edit().putString("address", a).putString("pin", p)
            .putBoolean("sleep", night > 0).putBoolean("photo_flip", flipBox.getSelectedItemPosition() == 1).putString("rotation", rotation).putBoolean("car", car)
            .putBoolean("drive_view", driveBox.getSelectedItemPosition() == 0);
        if (night > 0) ed.putFloat("dark_lux", NIGHT_LUX[night]);
        ed.apply();
        toast(setup ? "Starting the dashboard …" : "Saved");
        MainActivity.reloadNext = true;                   // Save always loads the dashboard again (e.g. after a Pi update)
        boolean moved = car != Prefs.of(this).getBoolean("screen_car", false);
        if (moved) {                                       // the other screen from now on, with its own task
            Prefs.of(this).edit().putBoolean("screen_car", car).apply();
            CarActivity.use(this, car);
        }
        startActivity(new Intent(this, CarActivity.screen(this))
            .addFlags(moved ? Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK : Intent.FLAG_ACTIVITY_CLEAR_TOP));
        finish();
    }

    /** Leave the kiosk for a moment (updates, other settings); the home button brings the dashboard back. */
    private void leave() {
        try { stopLockTask(); } catch (IllegalStateException | SecurityException ignored) { }
        startActivity(new Intent(Settings.ACTION_SETTINGS));
    }

    private void restartPhone() {
        new AlertDialog.Builder(this).setTitle("Restart the phone?")
            .setMessage("The phone restarts; the dashboard comes back by itself in about a minute.")
            .setPositiveButton("Restart", (d, w) -> {
                if (!Kiosk.reboot(this)) toast("Android did not allow a restart now. Hold the power button for the menu.");
            })
            .setNegativeButton("Cancel", null).show();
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

    interface Picked { void at(int i); }

    /** A dropdown in the dashboard's colours. */
    private Spinner dropdown(String[] labels, int selected, Picked onPick) {
        Spinner sp = new Spinner(this, Spinner.MODE_DROPDOWN);
        ArrayAdapter<String> ad = new ArrayAdapter<String>(this, android.R.layout.simple_spinner_item, labels) {
            @Override public View getView(int i, View v, ViewGroup parent) {      // the closed box: the choice and ▾
                LinearLayout r = row();
                r.setGravity(Gravity.CENTER_VERTICAL);
                r.addView(item(labels[i], false), new LinearLayout.LayoutParams(0, -2, 1));
                TextView arrow = label("▾", 16, MUTED);
                arrow.setPadding(0, 0, dp(12), 0);
                r.addView(arrow);
                return r;
            }
            @Override public View getDropDownView(int i, View v, ViewGroup parent) { return item(labels[i], i == sp.getSelectedItemPosition()); }
        };
        sp.setAdapter(ad);
        sp.setSelection(selected, false);
        pressable(sp, FIELD, 10);
        sp.setPopupBackgroundDrawable(round(CARD, 10));
        if (onPick != null) sp.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            @Override public void onItemSelected(AdapterView<?> p, View v, int i, long id) { onPick.at(i); }
            @Override public void onNothingSelected(AdapterView<?> p) { }
        });
        return sp;
    }

    private TextView item(String text, boolean on) {
        TextView t = label(text + "", 15, on ? BLUE : TEXT);
        t.setPadding(dp(12), dp(12), dp(12), dp(12));
        return t;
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
        t.setPadding(dp(16), dp(12), dp(16), dp(12));
        t.setMinHeight(dp(44));
        pressable(t, primary ? BLUE : FIELD, 10);
        if (on != null) t.setOnClickListener(on);
        return t;
    }

    /**
     * A touch you can see and feel: lighter while the finger is on it, a ripple, a little smaller, and a tick.
     * Disabled looks disabled.
     */
    private void pressable(View v, int colour, int radiusDp) {
        StateListDrawable states = new StateListDrawable();
        states.addState(new int[] { -android.R.attr.state_enabled }, round(Color.argb(100, Color.red(colour), Color.green(colour), Color.blue(colour)), radiusDp));
        states.addState(new int[] { android.R.attr.state_pressed }, round(lighter(colour), radiusDp));
        states.addState(new int[] {}, round(colour, radiusDp));
        v.setBackground(new RippleDrawable(ColorStateList.valueOf(Color.argb(90, 255, 255, 255)), states, round(Color.WHITE, radiusDp)));
        v.setClickable(true);
        v.setHapticFeedbackEnabled(true);
        v.setOnTouchListener((x, e) -> {
            if (!x.isEnabled()) return false;
            if (e.getActionMasked() == MotionEvent.ACTION_DOWN) {
                x.animate().scaleX(0.95f).scaleY(0.95f).setDuration(70).start();
                x.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);
            } else if (e.getActionMasked() == MotionEvent.ACTION_UP || e.getActionMasked() == MotionEvent.ACTION_CANCEL) {
                x.animate().scaleX(1f).scaleY(1f).setDuration(120).start();
            }
            return false;                                  // the click itself still happens
        });
    }

    private static int lighter(int c) {
        return Color.rgb(Math.min(255, Color.red(c) + 40), Math.min(255, Color.green(c) + 40), Math.min(255, Color.blue(c) + 40));
    }

    /** A button that started something slow: "Searching …" with moving dots, not pressable, until done(). */
    private void busy(TextView b, String text) {
        if (b == null) return;
        if (b.getTag() == null) b.setTag(b.getText().toString());
        b.setEnabled(false);
        b.setAlpha(0.85f);
        final int[] n = { 0 };
        Runnable dots = new Runnable() {
            @Override public void run() {
                if (b.isEnabled()) return;                 // done() was called
                b.setText(text + " " + "•••".substring(0, n[0] % 3 + 1));
                n[0]++;
                ui.postDelayed(this, 350);
            }
        };
        dots.run();
    }

    private void done(TextView b) {
        if (b == null || b.getTag() == null) return;
        b.setText((String) b.getTag());
        b.setTag(null);
        b.setAlpha(1f);
        b.setEnabled(true);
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


    private String version() {
        try { return getPackageManager().getPackageInfo(getPackageName(), 0).versionName; } catch (Exception e) { return "?"; }
    }

    private void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_LONG).show(); }
    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }
}
