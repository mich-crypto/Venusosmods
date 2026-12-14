package io.github.michcrypto.vandisplay;

/**
 * When the phone's hotspot goes on and off: only while the van Wi-Fi (Starlink) is gone. Pure logic, tested
 * in FallbackRuleTest; MainActivity feeds it every SCAN_MS.
 *
 *   on   the van Wi-Fi neither connected nor seen in a scan for GONE_MS
 *   off  the Pi (still scanning while on the hotspot) reports the van Wi-Fi back, or the phone sees it itself
 *        (when it can scan while being the hotspot)
 *   check  on the hotspot, the Pi unreachable for CHECK_AFTER_MS and the phone can't scan while on: off for
 *        CHECK_MS to look for the van Wi-Fi, then on again
 * A hotspot switched on by hand is never switched off.
 */
final class FallbackRule {
    static final long SCAN_MS = 45_000;
    static final long GONE_MS = 90_000;
    static final long RETRY_MS = 5 * 60_000;
    static final long CHECK_AFTER_MS = 15 * 60_000;
    static final long CHECK_MS = 60_000;

    enum Act { NONE, ON, OFF }

    /** What the phone knows right now. */
    static final class In {
        boolean auto = true;            // the app's switch and the Pi's [backup_wifi] auto
        boolean configured;             // a hotspot is set on the Pi, and the van network is known
        boolean vanConnected;           // connected to the van Wi-Fi
        boolean vanInScan;              // the van Wi-Fi in the latest scan
        boolean hotspotOn;
        boolean scansWhileOn;           // Wi-Fi client and hotspot at the same time
        Boolean piVanSeen;              // the Pi's "backup.van_seen"; null = the Pi did not answer
    }

    long vanSeenAt = -1;                // -1: not started
    boolean ours;                       // the app switched the hotspot on
    long onSince, piOkAt, lastOnTry = -RETRY_MS, checkUntil;
    String why = "";

    Act step(long now, In in) {
        if (vanSeenAt < 0) vanSeenAt = now;                 // just started: give the Wi-Fi time
        if (in.vanConnected || (in.vanInScan && (!in.hotspotOn || in.scansWhileOn || checkUntil > 0))) vanSeenAt = now;
        if (in.piVanSeen != null) piOkAt = now;

        if (!in.auto || !in.configured) {
            checkUntil = 0;
            if (ours && in.hotspotOn) { ours = false; why = "automatic hotspot off"; return Act.OFF; }
            return Act.NONE;
        }
        if (checkUntil > 0) {                               // hotspot off for a moment: is the van Wi-Fi back?
            if (now - vanSeenAt < CHECK_MS + SCAN_MS && vanSeenAt >= checkUntil - CHECK_MS) {
                checkUntil = 0; ours = false; why = "van Wi-Fi back"; return Act.NONE;
            }
            if (now < checkUntil) return Act.NONE;
            checkUntil = 0;
            return switchOn(now, "van Wi-Fi still gone");
        }
        if (!in.hotspotOn) {
            ours = false;
            if (now - vanSeenAt >= GONE_MS && now - lastOnTry >= RETRY_MS) return switchOn(now, "van Wi-Fi gone");
            return Act.NONE;
        }
        if (!ours) return Act.NONE;                         // switched on by hand: leave it
        if (Boolean.TRUE.equals(in.piVanSeen) || (in.scansWhileOn && in.vanInScan)) {
            ours = false; vanSeenAt = now; why = "van Wi-Fi back"; return Act.OFF;
        }
        if (!in.scansWhileOn && now - Math.max(onSince, piOkAt) >= CHECK_AFTER_MS) {
            checkUntil = now + CHECK_MS; why = "looking for the van Wi-Fi"; return Act.OFF;
        }
        return Act.NONE;
    }

    private Act switchOn(long now, String reason) {
        ours = true; onSince = now; piOkAt = now; lastOnTry = now; why = reason;
        return Act.ON;
    }
}
