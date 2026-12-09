package io.github.michcrypto.vandisplay;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.content.pm.PackageManager;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * Updates from the GitHub releases of the repository: the newest release tagged display-vX.Y.Z with an .apk.
 * As device owner the app installs it without asking; Android only accepts it when it is signed with the same key.
 */
final class Updater {
    static final String RELEASES = "https://api.github.com/repos/mich-crypto/Venusosmods/releases?per_page=30";
    /** The app in the repository itself (android/release/), for versions published without a GitHub release. */
    static final String LATEST = "https://raw.githubusercontent.com/mich-crypto/Venusosmods/master/android/release/latest.json";
    static final String TAG_PREFIX = "display-v";
    private static final String LOG = "VanDisplay";
    private static volatile boolean running;

    private Updater() {}

    /** X.Y.Z -> number, the same formula as versionCode in app/build.gradle. */
    static int code(String version) {
        String[] p = version.split("\\.");
        if (p.length != 3) return -1;
        try {
            return Integer.parseInt(p[0]) * 10000 + Integer.parseInt(p[1]) * 100 + Integer.parseInt(p[2]);
        } catch (NumberFormatException e) {
            return -1;
        }
    }

    static int installedCode(Context c) {
        try {
            return code(c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionName);
        } catch (PackageManager.NameNotFoundException e) {
            return -1;
        }
    }

    /** Check in the background; `loud` shows the result (from the settings screen). */
    static void check(final Context ctx, final boolean loud) { check(ctx, loud, null); }

    /** done runs on the main thread when the check has finished (the Settings button shows it is busy until then). */
    static void check(final Context ctx, final boolean loud, final Runnable done) {
        final Handler main = new Handler(Looper.getMainLooper());
        if (running) { if (done != null) main.post(done); return; }
        running = true;
        final Context c = ctx.getApplicationContext();
        new Thread(() -> {
            String msg;
            try {
                msg = checkNow(c);
            } catch (Exception e) {
                Log.w(LOG, "update check", e);
                msg = "Update check failed: " + e.getMessage();
            } finally {
                running = false;
            }
            if (loud) {
                final String m = msg;
                main.post(() -> Toast.makeText(c, m, Toast.LENGTH_LONG).show());
            }
            if (done != null) main.post(done);
        }).start();
    }

    private static String checkNow(Context c) throws Exception {
        String best = null, url = null;
        int bestCode = -1;
        // 1. android/release/latest.json in the repository: {"version": "1.0.1", "apk": "https://..."}
        try {
            JSONObject l = new JSONObject(new String(get(LATEST), "UTF-8"));
            int code = code(l.optString("version"));
            if (code > 0 && l.optString("apk").startsWith("https://")) {
                bestCode = code; best = l.optString("version"); url = l.optString("apk");
            }
        } catch (Exception e) {
            Log.i(LOG, "no latest.json: " + e.getMessage());
        }
        // 2. GitHub releases tagged display-vX.Y.Z (built by .github/workflows/display-app.yml)
        JSONArray releases;
        try {
            releases = new JSONArray(new String(get(RELEASES), "UTF-8"));
        } catch (Exception e) {
            if (url == null) throw e;
            releases = new JSONArray();
        }
        for (int i = 0; i < releases.length(); i++) {
            JSONObject r = releases.getJSONObject(i);
            String tag = r.optString("tag_name");
            if (r.optBoolean("draft") || r.optBoolean("prerelease") || !tag.startsWith(TAG_PREFIX)) continue;
            int code = code(tag.substring(TAG_PREFIX.length()));
            JSONArray assets = r.optJSONArray("assets");
            String apk = null;
            for (int j = 0; assets != null && j < assets.length(); j++) {
                JSONObject a = assets.getJSONObject(j);
                if (a.optString("name").endsWith(".apk")) apk = a.optString("browser_download_url");
            }
            if (apk != null && code > bestCode) {
                bestCode = code; best = tag; url = apk;
            }
        }
        if (url == null) return "No app version on GitHub yet.";
        if (bestCode <= installedCode(c)) return "Up to date (" + best + ").";
        Log.i(LOG, "updating to " + best);
        install(c, get(url));
        return "Installing " + best + "…";
    }

    private static byte[] get(String address) throws Exception {
        HttpURLConnection h = (HttpURLConnection) new URL(address).openConnection();
        h.setConnectTimeout(15000);
        h.setReadTimeout(60000);
        h.setInstanceFollowRedirects(true);
        h.setRequestProperty("Accept", "application/vnd.github+json, application/octet-stream");
        h.setRequestProperty("User-Agent", "VanDisplay");
        if (h.getResponseCode() != 200) throw new Exception("HTTP " + h.getResponseCode());
        try (InputStream in = h.getInputStream()) {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[65536];
            for (int n; (n = in.read(buf)) > 0; ) out.write(buf, 0, n);
            return out.toByteArray();
        } finally {
            h.disconnect();
        }
    }

    private static void install(Context c, byte[] apk) throws Exception {
        PackageInstaller pi = c.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams p = new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        p.setAppPackageName(c.getPackageName());
        int id = pi.createSession(p);
        try (PackageInstaller.Session s = pi.openSession(id)) {
            try (OutputStream o = s.openWrite("app.apk", 0, apk.length)) {
                o.write(apk);
                s.fsync(o);
            }
            int flags = PendingIntent.FLAG_UPDATE_CURRENT | (Build.VERSION.SDK_INT >= 31 ? PendingIntent.FLAG_MUTABLE : 0);
            PendingIntent done = PendingIntent.getBroadcast(c, id, new Intent(c, Result.class), flags);
            s.commit(done.getIntentSender());
        }
    }

    /** The installer's answer. Without device owner Android asks the user first. */
    public static class Result extends BroadcastReceiver {
        @Override
        public void onReceive(Context c, Intent i) {
            int status = i.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
            if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
                Intent confirm = i.getParcelableExtra(Intent.EXTRA_INTENT);
                if (confirm != null) c.startActivity(confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            } else if (status != PackageInstaller.STATUS_SUCCESS) {
                Log.w(LOG, "update failed: " + i.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE));
            }
        }
    }
}
