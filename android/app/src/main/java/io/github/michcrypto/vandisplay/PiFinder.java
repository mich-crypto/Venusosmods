package io.github.michcrypto.vandisplay;

import android.content.Context;
import android.net.wifi.WifiManager;

import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.NetworkInterface;
import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;

/**
 * Finds the Pi on every network the phone is on: the van Wi-Fi, and the phone's own hotspot (where Android's
 * Wi-Fi address is 0). Asks x.x.x.1-254:8088 for the dashboard.
 */
final class PiFinder {
    private PiFinder() {}

    /** "192.168.1." for each local IPv4 network (Wi-Fi client, hotspot, cable); not the mobile network. */
    @SuppressWarnings("deprecation")
    static List<String> prefixes(Context c) {
        Set<String> out = new LinkedHashSet<>();
        try {
            WifiManager wm = (WifiManager) c.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            int ip = wm.getConnectionInfo().getIpAddress();
            if (ip != 0) out.add((ip & 0xff) + "." + ((ip >> 8) & 0xff) + "." + ((ip >> 16) & 0xff) + ".");
        } catch (RuntimeException ignored) { }
        try {
            for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                String n = ni.getName() == null ? "" : ni.getName();
                if (!ni.isUp() || ni.isLoopback() || n.startsWith("rmnet") || n.startsWith("ccmni") || n.startsWith("tun")
                        || n.startsWith("dummy") || n.startsWith("ip6") || n.startsWith("v4-")) continue;
                for (InetAddress a : Collections.list(ni.getInetAddresses())) {
                    if (a instanceof Inet4Address && a.isSiteLocalAddress()) {
                        String s = a.getHostAddress();
                        out.add(s.substring(0, s.lastIndexOf('.') + 1));
                    }
                }
            }
        } catch (Exception ignored) { }
        return new ArrayList<>(out);
    }

    /** "ip:8088" of the first address that serves the dashboard, or null. Blocking: run it off the UI thread. */
    static String find(Context c) {
        for (String prefix : prefixes(c)) {
            AtomicReference<String> found = new AtomicReference<>();
            ExecutorService pool = Executors.newFixedThreadPool(32);
            for (int i = 1; i < 255; i++) {
                final String host = prefix + i + ":8088";
                pool.execute(() -> { if (found.get() == null && SettingsActivity.isDashboard(host)) found.compareAndSet(null, host); });
            }
            pool.shutdown();
            try { pool.awaitTermination(30, TimeUnit.SECONDS); } catch (InterruptedException e) { return null; }
            if (found.get() != null) return found.get();
        }
        return null;
    }
}
