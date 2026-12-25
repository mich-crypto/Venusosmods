package io.github.michcrypto.vandisplay;

import android.content.Context;
import android.content.SharedPreferences;

/** The few settings of the app, kept on the phone. */
final class Prefs {
    static final String DEFAULT_PIN = "";               // no PIN: holding the corner opens the settings
    /** The dashboard built into the app, with made-up values: for trying it without a Pi. */

    private Prefs() {}

    static SharedPreferences of(Context c) {
        return c.getSharedPreferences("vandisplay", Context.MODE_PRIVATE);
    }

    /** "192.168.1.20:8088", or "" before the set-up. */
    static String address(Context c) { return of(c).getString("address", ""); }
    /** The settings PIN, or "" for none. The old preset 1234 (app 1.0 - 1.1.2) counts as none. */
    static String pin(Context c) {
        String p = of(c).getString("pin", DEFAULT_PIN);
        return "1234".equals(p) ? "" : p;
    }
    /** This device is a car radio (CarActivity), not the display on the wall. */
    static boolean car(Context c) { return of(c).getBoolean("car", false); }
    /** "right" = camera on the right (reverse landscape), "left", or "auto". */
    static String rotation(Context c) { return of(c).getString("rotation", "right"); }
    static boolean sleepOn(Context c) { return of(c).getBoolean("sleep", true); }
    /** While the Orion XS charges (engine running) the dashboard shows the driving view. */
    static boolean driveView(Context c) { return of(c).getBoolean("drive_view", true); }
    /** Below this many lux the van counts as dark. */
    static float darkLux(Context c) { return of(c).getFloat("dark_lux", 5f); }
    /** The phone switches its hotspot on while the van Wi-Fi is gone (Fallback). */
    static boolean autoHotspot(Context c) { return of(c).getBoolean("auto_hotspot", true); }
    /** A status line on the screen (Wi-Fi, Pi, backup hotspot), for finding out what happens. */
    static boolean statusLine(Context c) { return of(c).getBoolean("status_line", true); }

    static String dashboardUrl(Context c) {
        String a = address(c).trim();
        if (a.isEmpty()) return null;
        if (a.equalsIgnoreCase("demo")) return null;          // the old built-in demo (gone): set up a Pi
        if (!a.contains(":")) a = a + ":8088";
        return "http://" + a + "/dashboard" + (car(c) ? "?view=car" : "");
    }
}
