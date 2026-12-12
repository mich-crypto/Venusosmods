package io.github.michcrypto.vandisplay;

import android.Manifest;
import android.app.admin.DevicePolicyManager;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Build;
import android.provider.Settings;
import android.util.Log;

/** Dedicated-device mode: only this app, no status bar, no home screen, screen on while charging. */
final class Kiosk {
    private static final String TAG = "VanDisplay";

    private Kiosk() {}

    static ComponentName admin(Context c) { return new ComponentName(c, AdminReceiver.class); }

    static DevicePolicyManager dpm(Context c) {
        return (DevicePolicyManager) c.getSystemService(Context.DEVICE_POLICY_SERVICE);
    }

    /** Installed through the QR code (or adb dpm set-device-owner): the app owns the phone. */
    static boolean isOwner(Context c) { return dpm(c).isDeviceOwnerApp(c.getPackageName()); }

    static void applyPolicies(Context c) {
        if (!isOwner(c)) return;
        DevicePolicyManager d = dpm(c);
        ComponentName a = admin(c);
        try {
            d.setLockTaskPackages(a, new String[] {c.getPackageName()});
            // only the power menu (long press on the power button: Power off, Restart); no status bar, home or recents
            if (Build.VERSION.SDK_INT >= 28) d.setLockTaskFeatures(a, DevicePolicyManager.LOCK_TASK_FEATURE_GLOBAL_ACTIONS);
            IntentFilter home = new IntentFilter(Intent.ACTION_MAIN);
            home.addCategory(Intent.CATEGORY_HOME);
            home.addCategory(Intent.CATEGORY_DEFAULT);
            d.addPersistentPreferredActivity(a, home, new ComponentName(c, MainActivity.class));
            d.setKeyguardDisabled(a, true);                 // no lock screen after a reboot
            d.setStatusBarDisabled(a, true);                // no pull-down shade
            d.setGlobalSetting(a, Settings.Global.STAY_ON_WHILE_PLUGGED_IN, "7");   // AC, USB, wireless
            d.setPermissionGrantState(a, c.getPackageName(), Manifest.permission.CAMERA,
                DevicePolicyManager.PERMISSION_GRANT_STATE_GRANTED);                 // the alarm camera, without asking
        } catch (SecurityException | IllegalArgumentException e) {
            Log.w(TAG, "policy", e);
        }
    }

    /**
     * Before the settings list Wi-Fi networks: Android only shows them (and the network name) to an app with
     * location access while location is on. The dedicated phone grants itself that, without asking.
     */
    static void prepareWifi(Context c) {
        if (!isOwner(c)) return;
        DevicePolicyManager d = dpm(c);
        ComponentName a = admin(c);
        try {
            d.setPermissionGrantState(a, c.getPackageName(), Manifest.permission.ACCESS_FINE_LOCATION,
                DevicePolicyManager.PERMISSION_GRANT_STATE_GRANTED);
            if (Build.VERSION.SDK_INT >= 30) d.setLocationEnabled(a, true);
        } catch (SecurityException | IllegalArgumentException e) {
            Log.w(TAG, "wifi", e);
        }
    }

    /** Restart the phone (device owner only). False when Android refuses. */
    static boolean reboot(Context c) {
        if (!isOwner(c)) return false;
        try {
            dpm(c).reboot(admin(c));
            return true;
        } catch (SecurityException | IllegalStateException e) {   // e.g. during a phone call
            Log.w(TAG, "reboot", e);
            return false;
        }
    }

    /** Back to a normal phone (the app can then be uninstalled). */
    static void release(Context c) {
        if (!isOwner(c)) return;
        DevicePolicyManager d = dpm(c);
        ComponentName a = admin(c);
        try {
            d.clearPackagePersistentPreferredActivities(a, c.getPackageName());
            d.setLockTaskPackages(a, new String[0]);
            d.setStatusBarDisabled(a, false);
            d.setKeyguardDisabled(a, false);
            d.setGlobalSetting(a, Settings.Global.STAY_ON_WHILE_PLUGGED_IN, "0");
            d.clearDeviceOwnerApp(c.getPackageName());
        } catch (SecurityException | IllegalArgumentException e) {
            Log.w(TAG, "release", e);
        }
    }
}
