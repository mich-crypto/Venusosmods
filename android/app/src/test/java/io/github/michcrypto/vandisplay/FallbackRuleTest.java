package io.github.michcrypto.vandisplay;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class FallbackRuleTest {
    private static final long S = FallbackRule.SCAN_MS;

    private static FallbackRule.In vanUp() {
        FallbackRule.In in = new FallbackRule.In();
        in.configured = true;
        in.vanConnected = true;
        in.vanInScan = true;
        in.piVanSeen = false;
        return in;
    }

    private static FallbackRule.In vanGone(boolean hotspotOn) {
        FallbackRule.In in = vanUp();
        in.vanConnected = false;
        in.vanInScan = false;
        in.hotspotOn = hotspotOn;
        in.piVanSeen = null;
        return in;
    }

    /** Ticks until the van Wi-Fi has been gone GONE_MS: then on. Returns the time it went on. */
    private static long goneUntilOn(FallbackRule r, long t) {
        assertEquals(FallbackRule.Act.NONE, r.step(t, vanUp()));
        long gone = t + S;
        t = gone;
        FallbackRule.Act a;
        do { a = r.step(t, vanGone(false)); if (a == FallbackRule.Act.NONE) t += S; } while (a == FallbackRule.Act.NONE && t < gone + 10 * S);
        assertEquals(FallbackRule.Act.ON, a);
        assertTrue(t - gone + S >= FallbackRule.GONE_MS);
        return t;
    }

    @Test public void vanWifiThere_neverOn() {
        FallbackRule r = new FallbackRule();
        for (long t = 0; t < 3_600_000; t += S) assertEquals(FallbackRule.Act.NONE, r.step(t, vanUp()));
    }

    @Test public void notConfigured_neverOn() {
        FallbackRule r = new FallbackRule();
        FallbackRule.In in = vanGone(false);
        in.configured = false;
        for (long t = 0; t < 3_600_000; t += S) assertEquals(FallbackRule.Act.NONE, r.step(t, in));
    }

    @Test public void justStarted_waitsBeforeOn() {
        FallbackRule r = new FallbackRule();
        assertEquals(FallbackRule.Act.NONE, r.step(0, vanGone(false)));
        assertEquals(FallbackRule.Act.NONE, r.step(S, vanGone(false)));
        assertEquals(FallbackRule.Act.ON, r.step(2 * S + 1, vanGone(false)));
    }

    @Test public void gone_thenOn_thenPiSeesVan_off() {
        FallbackRule r = new FallbackRule();
        long t = goneUntilOn(r, 0);
        t += S;
        assertEquals(FallbackRule.Act.NONE, r.step(t, vanGone(true)));           // the Pi not there yet
        FallbackRule.In in = vanGone(true);
        in.piVanSeen = false;
        t += S;
        assertEquals(FallbackRule.Act.NONE, r.step(t, in));
        in.vanInScan = true;                                                     // a stale scan: not trusted while on
        t += S;
        assertEquals(FallbackRule.Act.NONE, r.step(t, in));
        in.piVanSeen = true;                                                     // the Pi saw the van Wi-Fi for a minute
        t += S;
        assertEquals(FallbackRule.Act.OFF, r.step(t, in));
        // the phone reconnects: stays off
        t += S;
        assertEquals(FallbackRule.Act.NONE, r.step(t, vanUp()));
    }

    @Test public void phoneScansWhileOn_seesVan_off() {
        FallbackRule r = new FallbackRule();
        long t = goneUntilOn(r, 0);
        FallbackRule.In in = vanGone(true);
        in.scansWhileOn = true;
        in.piVanSeen = false;
        t += S;
        assertEquals(FallbackRule.Act.NONE, r.step(t, in));
        in.vanInScan = true;
        t += S;
        assertEquals(FallbackRule.Act.OFF, r.step(t, in));
    }

    @Test public void hotspotByHand_neverOff() {
        FallbackRule r = new FallbackRule();
        FallbackRule.In in = vanUp();
        in.hotspotOn = true;
        in.piVanSeen = true;
        for (long t = 0; t < 3_600_000; t += S) assertEquals(FallbackRule.Act.NONE, r.step(t, in));
    }

    @Test public void piUnreachable_checksAfter15Min_thenOnAgain() {
        FallbackRule r = new FallbackRule();
        long t = goneUntilOn(r, 0);
        long on = t;
        FallbackRule.Act a = FallbackRule.Act.NONE;
        while (a == FallbackRule.Act.NONE && t < on + 30 * 60_000) { t += S; a = r.step(t, vanGone(true)); }
        assertEquals(FallbackRule.Act.OFF, a);
        assertTrue(t - on >= FallbackRule.CHECK_AFTER_MS);
        // off for the check: the van Wi-Fi is still gone, so on again after CHECK_MS
        t += S / 3;
        assertEquals(FallbackRule.Act.NONE, r.step(t, vanGone(false)));
        t += FallbackRule.CHECK_MS;
        assertEquals(FallbackRule.Act.ON, r.step(t, vanGone(false)));
    }

    @Test public void piUnreachable_check_findsVan_staysOff() {
        FallbackRule r = new FallbackRule();
        long t = goneUntilOn(r, 0);
        FallbackRule.Act a = FallbackRule.Act.NONE;
        while (a == FallbackRule.Act.NONE) { t += S; a = r.step(t, vanGone(true)); }
        assertEquals(FallbackRule.Act.OFF, a);
        t += S / 3;
        FallbackRule.In in = vanGone(false);
        in.vanInScan = true;
        assertEquals(FallbackRule.Act.NONE, r.step(t, in));
        assertFalse(r.ours);
        for (int i = 0; i < 10; i++) { t += S; assertEquals(FallbackRule.Act.NONE, r.step(t, vanUp())); }
    }

    @Test public void startRefused_retriesOnlyAfter5Min() {
        FallbackRule r = new FallbackRule();
        long t = goneUntilOn(r, 0);
        long first = t;
        FallbackRule.Act a = FallbackRule.Act.NONE;
        while (a == FallbackRule.Act.NONE && t < first + 20 * 60_000) { t += S; a = r.step(t, vanGone(false)); }   // hotspot never came on
        assertEquals(FallbackRule.Act.ON, a);
        assertTrue(t - first >= FallbackRule.RETRY_MS);
    }

    @Test public void autoSwitchedOff_turnsOurHotspotOff() {
        FallbackRule r = new FallbackRule();
        long t = goneUntilOn(r, 0);
        FallbackRule.In in = vanGone(true);
        in.auto = false;
        assertEquals(FallbackRule.Act.OFF, r.step(t + S, in));
        assertEquals(FallbackRule.Act.NONE, r.step(t + 2 * S, vanGone(false)));
    }
}
