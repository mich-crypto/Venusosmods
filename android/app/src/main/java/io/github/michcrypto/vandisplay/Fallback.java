package io.github.michcrypto.vandisplay;

import android.app.Activity;
import android.content.Context;
import android.net.wifi.ScanResult;
import android.net.wifi.WifiManager;
import android.os.Handler;
import android.util.Log;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.List;

/**
 * The backup Wi-Fi on the phone: every FallbackRule.SCAN_MS a Wi-Fi scan and a look at the Pi's /api/state,
 * then FallbackRule decides about the hotspot. Also finds the Pi again when its address changed (on the
 * hotspot the Pi gets an address in the phone's network).
 */
final class Fallback {
    private static final String TAG = "VanDisplay";

    interface Host {
        /** The Pi answers at a new address (already saved): load the dashboard from there. */
        void piMoved();
        /** The hotspot should be on but the app can't switch it: show (or hide) the one-tap button. */
        void manualHotspot(boolean show);
    }

    static volatile String status = "";               // for the settings screen

    private final Activity a;
    private final Handler ui;
    private final Host host;
    private final FallbackRule rule = new FallbackRule();
    private int piFails;
    private boolean busy, searching, manual;

    Fallback(Activity a, Handler ui, Host host) { this.a = a; this.ui = ui; this.host = host; }

    void start() {
        Kiosk.prepareWifi(a);                              // location on: Android tells the network name only then
        ui.postDelayed(tick, 20_000);
    }

    void stop() { ui.removeCallbacks(tick); }

    private final Runnable tick = new Runnable() {
        @Override public void run() {
            ui.postDelayed(this, FallbackRule.SCAN_MS);
            if (busy) return;
            busy = true;
            WifiManager wm = wifi();
            try { wm.startScan(); } catch (RuntimeException ignored) { }   // results are read on the next tick
            new Thread(Fallback.this::look).start();
        }
    };

    private WifiManager wifi() { return (WifiManager) a.getApplicationContext().getSystemService(Context.WIFI_SERVICE); }

    /** Background thread: ask the Pi, then decide on the main thread. */
    private void look() {
        JSONObject backup = null;
        String addr = Prefs.address(a);
        boolean demo = addr.isEmpty() || addr.equalsIgnoreCase("demo");
        if (!demo) {
            backup = piBackup(addr.contains(":") ? addr : addr + ":8088");
            if (backup == null && ++piFails >= 3 && !searching) {
                searching = true;
                String found = PiFinder.find(a);
                searching = false;
                if (found != null && !found.equals(addr) && !found.equals(addr + ":8088")) {
                    Log.i(TAG, "Pi found at " + found);
                    Prefs.of(a).edit().putString("address", found.endsWith(":8088") ? found.substring(0, found.length() - 5) : found).apply();
                    piFails = 0;
                    ui.post(host::piMoved);
                    backup = piBackup(found);
                }
            }
            if (backup != null) piFails = 0;
        }
        final JSONObject b = backup;
        ui.post(() -> { try { decide(b, demo); } finally { busy = false; } });
    }

    /** The "backup" object of the Pi's /api/state (mods 2.36.0+), or null when the Pi does not answer. */
    private static JSONObject piBackup(String hostPort) {
        try {
            HttpURLConnection h = (HttpURLConnection) new URL("http://" + hostPort + "/api/state").openConnection();
            h.setConnectTimeout(2500);
            h.setReadTimeout(5000);
            if (h.getResponseCode() != 200) return null;
            ByteArrayOutputStream buf = new ByteArrayOutputStream();
            try (InputStream in = h.getInputStream()) {
                byte[] b = new byte[8192];
                int n;
                while ((n = in.read(b)) > 0 && buf.size() < 2_000_000) buf.write(b, 0, n);
            }
            JSONObject st = new JSONObject(buf.toString("UTF-8"));
            JSONObject bk = st.optJSONObject("backup");
            return bk != null ? bk : new JSONObject();      // an older Pi: answers, no backup Wi-Fi
        } catch (Exception e) {
            return null;
        }
    }

    @SuppressWarnings("deprecation")
    private void decide(JSONObject bk, boolean demo) {
        if (demo) return;
        WifiManager wm = wifi();
        boolean on = Hotspot.isOn(a);
        String ssid = null;
        try {
            String s = wm.getConnectionInfo().getSSID();
            if (s != null && !s.contains("unknown ssid")) ssid = s.replaceAll("^\"|\"$", "");
        } catch (RuntimeException ignored) { }
        if (ssid != null && ssid.isEmpty()) ssid = null;
        android.content.SharedPreferences p = Prefs.of(a);
        if (bk != null) {
            p.edit().putBoolean("bk_set", bk.optBoolean("set", false)).putBoolean("bk_auto", bk.optBoolean("auto", true)).apply();
            if (ssid != null && !on && !bk.optBoolean("on", false)) p.edit().putString("van_ssid", ssid).apply();   // learned
        }
        String van = p.getString("van_ssid", null);
        boolean vanInScan = false;
        if (van != null) {
            try {
                List<ScanResult> res = wm.getScanResults();
                for (ScanResult r : res) if (van.equals(r.SSID)) { vanInScan = true; break; }
            } catch (RuntimeException ignored) { }
        }
        FallbackRule.In in = new FallbackRule.In();
        in.auto = Prefs.autoHotspot(a) && p.getBoolean("bk_auto", true);
        in.configured = p.getBoolean("bk_set", false) && van != null;
        in.vanConnected = van != null && van.equals(ssid);
        in.vanInScan = vanInScan;
        in.hotspotOn = on;
        in.scansWhileOn = Hotspot.scansWhileOn(a);
        in.piVanSeen = bk == null ? null : bk.optBoolean("van_seen", false);
        FallbackRule.Act act = rule.step(System.currentTimeMillis(), in);
        if (act == FallbackRule.Act.ON) {
            Log.i(TAG, "hotspot on: " + rule.why);
            if (Hotspot.canControl(a)) Hotspot.start(a, ui::post, ok -> { if (!ok) showManual(true); });
            else showManual(true);
        } else if (act == FallbackRule.Act.OFF) {
            Log.i(TAG, "hotspot off: " + rule.why);
            Hotspot.stop(a);
        }
        if (manual && (in.vanConnected || on || !in.auto || !in.configured)) showManual(false);
        status = !in.configured ? "" : on ? "Hotspot on" + (rule.ours ? "" : " (by hand)") : in.vanConnected ? "On " + van : "Looking for " + van;
    }

    private void showManual(boolean show) {
        manual = show;
        host.manualHotspot(show);
    }
}
