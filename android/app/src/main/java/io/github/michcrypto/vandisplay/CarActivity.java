package io.github.michcrypto.vandisplay;

import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;

/**
 * The dashboard on an Android car radio: an ordinary app that opens only when its icon is tapped. Its own activity,
 * because MainActivity is also a home screen; exactly one of the two is switched on (use), so a radio never offers
 * the dashboard as its home screen and nothing changes for the wall display.
 */
public class CarActivity extends MainActivity {
    @Override
    protected boolean car() { return true; }

    /** Which of the two screens this device is. */
    static Class<? extends MainActivity> screen(Context c) { return Prefs.car(c) ? CarActivity.class : MainActivity.class; }

    /** Switch the chosen screen on first, then the other off: there is always one icon. */
    static void use(Context c, boolean car) {
        set(c, car ? CarActivity.class : MainActivity.class, true);
        set(c, car ? MainActivity.class : CarActivity.class, false);
    }

    private static void set(Context c, Class<?> screen, boolean on) {
        c.getPackageManager().setComponentEnabledSetting(new ComponentName(c, screen),
            on ? PackageManager.COMPONENT_ENABLED_STATE_ENABLED : PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
            PackageManager.DONT_KILL_APP);
    }
}
