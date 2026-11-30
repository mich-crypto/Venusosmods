package io.github.michcrypto.vandisplay;

import android.content.Context;
import android.content.SharedPreferences;

/** The few settings of the app, kept on the phone. */
final class Prefs {
    static final String DEFAULT_PIN = "1234";
    /** The dashboard built into the app, with made-up values: for trying it without a Pi. */
    static final String DEMO_URL = "file:///android_asset/dashboard.html";

    private Prefs() {}

    static SharedPreferences of(Context c) {
        return c.getSharedPreferences("vandisplay", Context.MODE_PRIVATE);
    }

    /** "192.168.1.20:8088", or "" before the set-up. */
    static String address(Context c) { return of(c).getString("address", ""); }
    static String pin(Context c) { return of(c).getString("pin", DEFAULT_PIN); }
    /** "right" = camera on the right (reverse landscape), "left", or "auto". */
    static String rotation(Context c) { return of(c).getString("rotation", "right"); }
    static boolean sleepOn(Context c) { return of(c).getBoolean("sleep", true); }
    /** Below this many lux the van counts as dark. */
    static float darkLux(Context c) { return of(c).getFloat("dark_lux", 5f); }

    static String dashboardUrl(Context c) {
        String a = address(c).trim();
        if (a.isEmpty()) return null;
        if (a.equalsIgnoreCase("demo")) return DEMO_URL;
        if (!a.contains(":")) a = a + ":8088";
        return "http://" + a + "/dashboard";
    }
}
