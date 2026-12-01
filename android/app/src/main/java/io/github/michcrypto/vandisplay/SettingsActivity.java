package io.github.michcrypto.vandisplay;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.Intent;
import android.graphics.Color;
import android.net.wifi.WifiManager;
import android.os.Bundle;
import android.provider.Settings;
import android.text.InputType;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/** Set-up (first start) and settings (behind the PIN). */
public class SettingsActivity extends Activity {
    private EditText address, pin, lux;
    private CheckBox sleep, flip;
    private RadioGroup rotation;
    private TextView status;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        boolean setup = getIntent().getBooleanExtra("setup", false);
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(20);
        l.setPadding(pad, pad, pad, pad);

        title(l, setup ? "Van Display: set-up" : "Van Display: settings");
        status = text(l, "Version " + version() + (Kiosk.isOwner(this) ? " · dedicated device" : " · normal app (not installed with the QR code)"));

        text(l, "Address of the Pi (the settings page, port 8088), or \"demo\" to try it with made-up values");
        LinearLayout row = new LinearLayout(this);
        address = new EditText(this);
        address.setHint("192.168.1.20:8088");
        address.setText(Prefs.address(this));
        address.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        row.addView(address, new LinearLayout.LayoutParams(0, -2, 1));
        button(row, "Search", v -> search());
        button(row, "Demo", v -> address.setText("demo"));
        l.addView(row);

        text(l, "Phone position (where the front camera is)");
        rotation = new RadioGroup(this);
        rotation.setOrientation(RadioGroup.HORIZONTAL);
        String r = Prefs.rotation(this);
        radio(rotation, 1, "Camera on the right", "right".equals(r));
        radio(rotation, 2, "Camera on the left", "left".equals(r));
        radio(rotation, 3, "Turn with the phone", "auto".equals(r));
        l.addView(rotation);

        sleep = new CheckBox(this);
        sleep.setText("Black screen when the van is dark after sunset (a touch or the lights wake it)");
        sleep.setChecked(Prefs.sleepOn(this));
        l.addView(sleep);
        text(l, "Dark below this many lux (now: " + (MainActivity.lastLux < 0 ? "no reading" : Math.round(MainActivity.lastLux) + " lux") + ")");
        lux = new EditText(this);
        lux.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
        lux.setText(String.valueOf(Prefs.darkLux(this)));
        l.addView(lux);

        flip = new CheckBox(this);
        flip.setText("Alarm photos upside down: turn them 180°");
        flip.setChecked(Prefs.of(this).getBoolean("photo_flip", false));
        l.addView(flip);

        text(l, "PIN for these settings (hold the top left corner of the dashboard for 5 seconds). Empty = no PIN");
        pin = new EditText(this);
        pin.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_VARIATION_PASSWORD);
        pin.setText(Prefs.pin(this));
        l.addView(pin);

        LinearLayout buttons = new LinearLayout(this);
        button(buttons, "Save", v -> save());
        if (!setup) {
            button(buttons, "Reload dashboard", v -> { MainActivity.reloadNext = true; finish(); });
            button(buttons, "Check for update", v -> Updater.check(this, true));
            button(buttons, "Android settings", v -> leave());
            if (Kiosk.isOwner(this)) button(buttons, "Make a normal phone again", v -> release());
        }
        l.addView(buttons);

        ScrollView sv = new ScrollView(this);
        sv.addView(l);
        sv.setBackgroundColor(Color.rgb(17, 20, 23));
        setContentView(sv);
    }

    private void save() {
        String a = address.getText().toString().trim();
        String p = pin.getText().toString().trim();
        if (a.isEmpty()) { toast("Enter the address of the Pi, or press Search."); return; }
        if (!p.isEmpty() && p.length() < 4) { toast("A PIN needs at least 4 digits (or leave it empty: no PIN)."); return; }
        float darkLux;
        try { darkLux = Float.parseFloat(lux.getText().toString()); } catch (NumberFormatException e) { darkLux = 5f; }
        int id = rotation.getCheckedRadioButtonId();
        Prefs.of(this).edit().putString("address", a).putString("pin", p).putBoolean("sleep", sleep.isChecked())
            .putFloat("dark_lux", darkLux).putBoolean("photo_flip", flip.isChecked()).putString("rotation", id == 2 ? "left" : id == 3 ? "auto" : "right").apply();
        MainActivity.reloadNext = true;                   // Save always loads the dashboard again (e.g. after a Pi update)
        startActivity(new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP));
        finish();
    }

    /** Leave the kiosk for a moment (Wi-Fi, updates); the home button brings the dashboard back. */
    private void leave() {
        try { stopLockTask(); } catch (IllegalStateException | SecurityException ignored) { }
        startActivity(new Intent(Settings.ACTION_SETTINGS));
    }

    private void release() {
        new AlertDialog.Builder(this).setTitle("Make a normal phone again?")
            .setMessage("The dashboard stops being the only app. Afterwards it can be uninstalled.")
            .setPositiveButton("Yes", (d, w) -> {
                try { stopLockTask(); } catch (IllegalStateException | SecurityException ignored) { }
                Kiosk.release(this);
                toast("Done: this is a normal phone again.");
            })
            .setNegativeButton("Cancel", null).show();
    }

    /** Ask every address of the Wi-Fi network (x.x.x.1-254) for the dashboard on port 8088. */
    private void search() {
        WifiManager wm = (WifiManager) getApplicationContext().getSystemService(Context.WIFI_SERVICE);
        @SuppressWarnings("deprecation") int ip = wm.getConnectionInfo().getIpAddress();
        if (ip == 0) { toast("Connect the phone to the van's Wi-Fi first."); return; }
        final String prefix = (ip & 0xff) + "." + ((ip >> 8) & 0xff) + "." + ((ip >> 16) & 0xff) + ".";
        status.setText("Searching " + prefix + "1-254 …");
        new Thread(() -> {
            AtomicReference<String> found = new AtomicReference<>();
            ExecutorService pool = Executors.newFixedThreadPool(32);
            for (int i = 1; i < 255; i++) {
                final String host = prefix + i;
                pool.execute(() -> { if (found.get() == null && isDashboard(host)) found.compareAndSet(null, host + ":8088"); });
            }
            pool.shutdown();
            try { pool.awaitTermination(30, TimeUnit.SECONDS); } catch (InterruptedException ignored) { }
            runOnUiThread(() -> {
                if (found.get() != null) { address.setText(found.get()); status.setText("Found the Pi at " + found.get()); }
                else status.setText("No Pi found. Is the settings page (web_ui) running? Enter the address by hand.");
            });
        }).start();
    }

    private static boolean isDashboard(String host) {
        try {
            HttpURLConnection h = (HttpURLConnection) new URL("http://" + host + ":8088/dashboard").openConnection();
            h.setConnectTimeout(600);
            h.setReadTimeout(1500);
            if (h.getResponseCode() != 200) return false;
            byte[] buf = new byte[2048];
            int n;
            try (InputStream in = h.getInputStream()) { n = in.read(buf); }
            return n > 0 && new String(buf, 0, n, "UTF-8").contains("Van Dashboard");
        } catch (Exception e) {
            return false;
        }
    }

    // ------------------------------------------------------------------ little helpers
    private String version() {
        try { return getPackageManager().getPackageInfo(getPackageName(), 0).versionName; } catch (Exception e) { return "?"; }
    }
    private void title(LinearLayout l, String s) { TextView t = text(l, s); t.setTextSize(22); t.setTextColor(Color.WHITE); }
    private TextView text(LinearLayout l, String s) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextColor(Color.rgb(185, 189, 193));
        t.setPadding(0, dp(12), 0, dp(2));
        l.addView(t);
        return t;
    }
    private void button(LinearLayout l, String s, View.OnClickListener on) {
        Button b = new Button(this);
        b.setText(s);
        b.setAllCaps(false);
        b.setOnClickListener(on);
        l.addView(b);
    }
    private void radio(RadioGroup g, int id, String s, boolean on) {
        RadioButton r = new RadioButton(this);
        r.setId(id);
        r.setText(s);
        g.addView(r);
        if (on) g.check(id);
    }
    private void toast(String s) { Toast.makeText(this, s, Toast.LENGTH_LONG).show(); }
    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }
}
