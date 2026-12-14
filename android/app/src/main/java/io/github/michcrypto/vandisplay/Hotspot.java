package io.github.michcrypto.vandisplay;

import android.app.Activity;
import android.content.Context;
import android.content.Intent;
import android.net.Uri;
import android.net.wifi.WifiManager;
import android.os.Build;
import android.provider.Settings;
import android.util.Log;

import org.lsposed.hiddenapibypass.HiddenApiBypass;

import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.util.concurrent.Executor;

/**
 * The phone's Wi-Fi hotspot, switched by the app: the backup Wi-Fi while the van Wi-Fi is gone.
 *
 * Android has no public call for this. Android 11+ has TetheringManager.startTethering (a system API) that
 * also lets an app with "Modify system settings" switch the hotspot (as automation apps do); the phone's
 * maker can still refuse it. lastError says why it did not work; the dashboard then shows a one-tap button
 * to Android's hotspot switch instead.
 */
final class Hotspot {
    private static final String TAG = "VanDisplay";
    private static final int TETHERING_WIFI = 0;
    static volatile String lastError = "";
    static volatile long lastResultAt;
    static volatile boolean lastOk;

    private Hotspot() {}

    /** Android 11+ (the hidden call this needs). */
    static boolean supported() { return Build.VERSION.SDK_INT >= 30; }

    /** "Modify system settings" granted (Settings → Apps → Van Display). */
    static boolean permitted(Context c) { return Settings.System.canWrite(c); }

    /** Opens the one screen where the user allows "Modify system settings" for this app. */
    static void askPermission(Activity a) {
        try { a.stopLockTask(); } catch (IllegalStateException | SecurityException ignored) { }
        a.startActivity(new Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS, Uri.parse("package:" + a.getPackageName())));
    }

    /** Android's own hotspot screen (the manual way). */
    static void openSettings(Activity a) {
        try { a.stopLockTask(); } catch (IllegalStateException | SecurityException ignored) { }
        Intent i = new Intent().setClassName("com.android.settings", "com.android.settings.TetherSettings");
        try {
            a.startActivity(i);
        } catch (RuntimeException e) {
            a.startActivity(new Intent(Settings.ACTION_WIRELESS_SETTINGS));
        }
    }

    /** Automatic switching can work on this phone (it may still be refused: see lastError). */
    static boolean canControl(Context c) { return supported() && permitted(c); }

    private static void exempt() {
        if (Build.VERSION.SDK_INT >= 28) HiddenApiBypass.addHiddenApiExemptions("Landroid/net/", "Landroid/net/wifi/");
    }

    /** Switch the hotspot on; done.run(ok) on the main thread's executor of the caller. */
    static void start(Context c, Executor executor, Done done) {
        if (!supported()) { fail("needs Android 11 or newer", done); return; }
        if (!permitted(c)) { fail("allow \"Modify system settings\" first", done); return; }
        try {
            exempt();
            Object tm = c.getSystemService("tethering");
            Class<?> tmClass = Class.forName("android.net.TetheringManager");
            Class<?> cbClass = Class.forName("android.net.TetheringManager$StartTetheringCallback");
            Object cb = Proxy.newProxyInstance(cbClass.getClassLoader(), new Class<?>[] {cbClass}, (proxy, m, args) -> {
                switch (m.getName()) {
                    case "onTetheringStarted": result(true, "", done); return null;
                    case "onTetheringFailed": result(false, "Android refused (error " + (args != null && args.length > 0 ? args[0] : "?") + ")", done); return null;
                    case "hashCode": return System.identityHashCode(proxy);
                    case "equals": return proxy == (args != null ? args[0] : null);
                    case "toString": return "VanDisplayTetheringCallback";
                    default: return null;
                }
            });
            Method start = tmClass.getMethod("startTethering", int.class, Executor.class, cbClass);
            start.invoke(tm, TETHERING_WIFI, executor, cb);
        } catch (Throwable e) {                               // reflection: anything can go wrong on a maker's Android
            Log.w(TAG, "hotspot start", e);
            Throwable cause = e.getCause() != null ? e.getCause() : e;
            fail(cause instanceof SecurityException ? "Android refused: not allowed" : "this phone does not allow it (" + cause.getClass().getSimpleName() + ")", done);
        }
    }

    static void stop(Context c) {
        if (!supported()) return;
        try {
            exempt();
            Object tm = c.getSystemService("tethering");
            Class.forName("android.net.TetheringManager").getMethod("stopTethering", int.class).invoke(tm, TETHERING_WIFI);
        } catch (Throwable e) {
            Log.w(TAG, "hotspot stop", e);
        }
    }

    /** The hotspot is on (whoever switched it on). */
    static boolean isOn(Context c) {
        try {
            exempt();
            WifiManager wm = (WifiManager) c.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            return (Boolean) WifiManager.class.getMethod("isWifiApEnabled").invoke(wm);
        } catch (Throwable e) {
            return false;
        }
    }

    /** The phone can look for Wi-Fi networks while it is the hotspot. */
    static boolean scansWhileOn(Context c) {
        if (Build.VERSION.SDK_INT < 30) return false;
        WifiManager wm = (WifiManager) c.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
        try { return wm.isStaApConcurrencySupported(); } catch (RuntimeException e) { return false; }
    }

    interface Done { void run(boolean ok); }

    private static void result(boolean ok, String error, Done done) {
        lastOk = ok;
        lastError = error;
        lastResultAt = System.currentTimeMillis();
        if (done != null) done.run(ok);
    }

    private static void fail(String error, Done done) { result(false, error, done); }
}
