package io.github.michcrypto.vandisplay;

import android.app.Activity;
import android.content.Context;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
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

    static volatile String status = "";               // for the settings screen and the waiting screen: why (not) the hotspot
    static volatile String wifiLine = "";             // the waiting screen: which Wi-Fi the phone is on
    static volatile String piLine = "Pi: not asked yet"; // the status line: does the Pi answer
    static volatile long lastTick;                    // when the last check ran (the status line shows its age)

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
            lastTick = System.currentTimeMillis();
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
        boolean noPi = addr.isEmpty() || addr.equalsIgnoreCase("demo");
        if (noPi) piLine = "Pi: not set up";
        if (!noPi) {
            backup = piBackup(addr.contains(":") ? addr : addr + ":8088");
            if (backup == null) piLine = "Pi: no answer at " + addr + " (" + (piFails + 1) + "×)";
            if (backup == null && ++piFails >= 3 && !searching) {
                searching = true;
                piLine = "Pi: no answer, searching the network…";
                String found = PiFinder.find(a);
                searching = false;
                if (found == null) piLine = "Pi: not found on this network (" + piFails + "×)";
                if (found != null && !found.equals(addr) && !found.equals(addr + ":8088")) {
                    Log.i(TAG, "Pi found at " + found);
                    Prefs.of(a).edit().putString("address", found.endsWith(":8088") ? found.substring(0, found.length() - 5) : found).apply();
                    piFails = 0;
                    ui.post(host::piMoved);
                    backup = piBackup(found);
                }
            }
            if (backup != null) { piFails = 0; piLine = "Pi: OK at " + Prefs.address(a) + (backup.has("set") ? "" : " (mods without backup Wi-Fi)"); }
        }
        final JSONObject b = backup;
        ui.post(() -> { try { decide(b, noPi); } finally { busy = false; } });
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

    /** The phone is a Wi-Fi client of some network (works without the location permission, unlike the name). */
    @SuppressWarnings("deprecation")
    static boolean wifiUp(Context c) {
        try {
            ConnectivityManager cm = (ConnectivityManager) c.getSystemService(Context.CONNECTIVITY_SERVICE);
            for (Network n : cm.getAllNetworks()) {
                NetworkCapabilities nc = cm.getNetworkCapabilities(n);
                if (nc != null && nc.hasTransport(NetworkCapabilities.TRANSPORT_WIFI)) return true;
            }
        } catch (RuntimeException ignored) { }
        return false;
    }

    /** The name of the Wi-Fi the phone is on; null when not connected or Android hides it (no location permission). */
    @SuppressWarnings("deprecation")
    static String ssid(Context c) {
        try {
            String s = ((WifiManager) c.getApplicationContext().getSystemService(Context.WIFI_SERVICE)).getConnectionInfo().getSSID();
            if (s == null || s.contains("unknown ssid")) return null;
            s = s.replaceAll("^\"|\"$", "");
            return s.isEmpty() ? null : s;
        } catch (RuntimeException e) {
            return null;
        }
    }

    @SuppressWarnings("deprecation")
    private void decide(JSONObject bk, boolean noPi) {
        WifiManager wm = wifi();
        boolean on = Hotspot.isOn(a), up = wifiUp(a);
        String ssid = up ? ssid(a) : null;
        wifiLine = on ? "This phone's hotspot is on" : !up ? "No Wi-Fi" : ssid != null ? "Wi-Fi: " + ssid : "Wi-Fi connected";
        if (noPi) { status = ""; return; }
        android.content.SharedPreferences p = Prefs.of(a);
        if (bk != null) {
            if (bk.has("set")) {                            // older mods answer without it: keep what we know
                p.edit().putBoolean("bk_set", bk.optBoolean("set", false)).putBoolean("bk_auto", bk.optBoolean("auto", true)).apply();
            }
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
        // The phone's hotspot needs nothing from the Pi: it goes on whenever the Wi-Fi is gone. Whether the Pi knows
        // the hotspot only decides if the Pi follows (the status says so).
        boolean piKnows = p.getBoolean("bk_set", false);
        in.configured = true;
        in.vanConnected = up && !on && (van == null || ssid == null || van.equals(ssid));
        in.vanInScan = vanInScan;
        in.hotspotOn = on;
        in.scansWhileOn = Hotspot.scansWhileOn(a);
        in.piVanSeen = bk == null ? null : bk.optBoolean("van_seen", false);
        long now = System.currentTimeMillis();
        FallbackRule.Act act = rule.step(now, in);
        if (act == FallbackRule.Act.ON) {
            Log.i(TAG, "hotspot on: " + rule.why);
            if (Hotspot.canControl(a)) Hotspot.start(a, ui::post, ok -> { if (!ok) showManual(true); });
            else showManual(true);
        } else if (act == FallbackRule.Act.OFF) {
            Log.i(TAG, "hotspot off: " + rule.why);
            Hotspot.stop(a);
        }
        if (manual && (in.vanConnected || on || !in.auto)) showManual(false);
        long left = Math.max(0, FallbackRule.GONE_MS - (now - rule.vanSeenAt)) / 1000;
        // while the hotspot is on: how the phone will notice the van Wi-Fi is back (the same order as FallbackRule)
        String back = bk != null ? "back: Pi watches the van Wi-Fi"
            : in.scansWhileOn && van != null ? "back: phone scans"
            : "back: test off in " + Math.max(0, (Math.max(rule.onSince, rule.piOkAt) + FallbackRule.CHECK_AFTER_MS - now + 59_999) / 60_000) + " min";
        status = !Prefs.autoHotspot(a) ? "Backup hotspot switched off (Settings)"
            : !p.getBoolean("bk_auto", true) ? "Backup hotspot switched off on the Pi"
            : rule.checkUntil > 0 ? "Hotspot off for a minute: looking for the van Wi-Fi"
            : on ? "Hotspot on" + (rule.ours ? " · " + back : " (by hand)") + (piKnows ? "" : ", but the Pi has no hotspot: mods page → Settings → Backup Wi-Fi")
            : in.vanConnected ? (piKnows ? "Van Wi-Fi OK" : "Van Wi-Fi OK. Pi has no hotspot: mods page → Settings → Backup Wi-Fi")
            : !Hotspot.canControl(a) ? "Van Wi-Fi gone. Allow \"Modify system settings\" (Settings → Backup Wi-Fi)"
            : Hotspot.lastResultAt != 0 && !Hotspot.lastOk && Hotspot.lastResultAt >= rule.lastOnTry ? "Hotspot failed: " + Hotspot.lastError
            : left > 0 ? "Van Wi-Fi gone: hotspot in " + left + " s" : "Van Wi-Fi gone: switching the hotspot on";
    }

    private void showManual(boolean show) {
        manual = show;
        host.manualHotspot(show);
    }
}
