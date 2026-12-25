// Host test of firmware/io_board/wifi_backup.h (also used by the micro sensor).
#include <cstdio>
#include "wifi_backup.h"

static int fails = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

// run ticks every second from t0 to t1 (exclusive); returns the first non-STAY action and its time
static BackupAction runUntil(BackupState &s, uint32_t &t, uint32_t t1, bool up, bool have) {
  for (; t < t1; t += 1000) { BackupAction a = backup_tick(s, t, up, have); if (a != BK_STAY) return a; }
  return BK_STAY;
}

int main() {
  // connected: never scans
  { BackupState s; uint32_t t = 1000; CHECK(runUntil(s, t, 600000, true, true) == BK_STAY); }
  // no backup set: never scans, even when lost
  { BackupState s; uint32_t t = 1000; CHECK(runUntil(s, t, 600000, false, false) == BK_STAY); }
  // lost: first scan only after 90 s
  {
    BackupState s; uint32_t t = 10000;
    CHECK(runUntil(s, t, 10000 + BACKUP_AFTER_MS - 1000, false, true) == BK_STAY);
    BackupAction a = runUntil(s, t, 200000, false, true);
    CHECK(a == BK_SCAN); CHECK(t == 10000 + BACKUP_AFTER_MS);
    // van still in range (connection trouble only): stay on the van Wi-Fi
    CHECK(backup_scanned(s, t, true, true, false) == BK_STAY); CHECK(!s.onBackup);
    // next scan 30 s later
    t += 1000; uint32_t from = t;
    CHECK(runUntil(s, t, from + 60000, false, true) == BK_SCAN); CHECK(t - (from - 1000) == BACKUP_LOST_SCAN_MS);
    // neither in range: stay
    CHECK(backup_scanned(s, t, false, false, false) == BK_STAY); CHECK(!s.onBackup);
    t += 1000;
    CHECK(runUntil(s, t, t + 60000, false, true) == BK_SCAN);
    // van gone, hotspot there: switch
    CHECK(backup_scanned(s, t, false, true, false) == BK_TO_BACKUP); CHECK(s.onBackup);
    // on the hotspot and connected: scans only every 2 min
    t += 1000; uint32_t on = t - 1000;
    CHECK(runUntil(s, t, on + BACKUP_ON_SCAN_MS - 1000, true, true) == BK_STAY);
    CHECK(runUntil(s, t, on + BACKUP_ON_SCAN_MS + 5000, true, true) == BK_SCAN);
    // van seen once while on a working hotspot: not yet
    CHECK(backup_scanned(s, t, true, true, true) == BK_STAY); CHECK(s.onBackup);
    t += 1000;
    CHECK(runUntil(s, t, t + BACKUP_ON_SCAN_MS + 5000, true, true) == BK_SCAN);
    // van not seen in between: the count starts again
    CHECK(backup_scanned(s, t, false, true, true) == BK_STAY);
    t += 1000; CHECK(runUntil(s, t, t + BACKUP_ON_SCAN_MS + 5000, true, true) == BK_SCAN);
    CHECK(backup_scanned(s, t, true, true, true) == BK_STAY);
    t += 1000; CHECK(runUntil(s, t, t + BACKUP_ON_SCAN_MS + 5000, true, true) == BK_SCAN);
    // seen twice in a row: back to the van Wi-Fi
    CHECK(backup_scanned(s, t, true, true, true) == BK_TO_VAN); CHECK(!s.onBackup);
    // back on the van Wi-Fi but not connected yet: no scan for 90 s
    t += 1000; uint32_t back = t - 1000;
    CHECK(runUntil(s, t, back + BACKUP_AFTER_MS - 1000, false, true) == BK_STAY);
  }
  // on the hotspot, the hotspot switched off (phone): scan every 30 s, back after one sighting
  {
    BackupState s; uint32_t t = 5000;
    CHECK(runUntil(s, t, 200000, false, true) == BK_SCAN);
    CHECK(backup_scanned(s, t, false, true, false) == BK_TO_BACKUP);
    t += 1000; CHECK(runUntil(s, t, t + 60000, true, true) == BK_STAY);   // connected to the hotspot
    uint32_t off = t;
    BackupAction a = runUntil(s, t, t + 200000, false, true);              // hotspot gone
    CHECK(a == BK_SCAN); CHECK(t - off <= BACKUP_ON_SCAN_MS);
    CHECK(backup_scanned(s, t, true, false, false) == BK_TO_VAN);
  }
  // backup removed while on it: back to the van Wi-Fi at once
  {
    BackupState s; uint32_t t = 5000;
    runUntil(s, t, 200000, false, true);
    CHECK(backup_scanned(s, t, false, true, false) == BK_TO_BACKUP);
    CHECK(backup_tick(s, t + 1000, true, false) == BK_TO_VAN); CHECK(!s.onBackup);
  }
  // the millis() counter wraps around
  {
    BackupState s; uint32_t t = 0xFFFFFFFFu - 30000u;
    BackupAction a = BK_STAY;
    for (int i = 0; i < 200 && a == BK_STAY; i++, t += 1000) a = backup_tick(s, t, false, true);
    CHECK(a == BK_SCAN);
  }
  // several remembered networks: only when lost, not on the backup, ours gone and another one there
  {
    BackupState s;
    CHECK(wifi_roam(s, false, true, false));
    CHECK(!wifi_roam(s, true, true, false));     // ours is in range: connection trouble only
    CHECK(!wifi_roam(s, false, true, true));     // connected
    CHECK(!wifi_roam(s, false, false, false));
    s.onBackup = true;
    CHECK(!wifi_roam(s, false, true, false));    // the way back from the backup is backup_scanned's
  }
  // "wifi try": Venus OS heard on the new network -> stay; not heard within 5 min -> back, once
  {
    WifiTry t;
    CHECK(!wifi_tryPoll(t, 999999, true, false, 0));              // not started
    wifi_tryStart(t, 10000);
    CHECK(!wifi_tryPoll(t, 14000, true, true, 3900)); CHECK(t.on);   // last heard before the move
    CHECK(!wifi_tryPoll(t, 60000, true, true, 1000)); CHECK(!t.on);  // heard here: it stays
    CHECK(!wifi_tryPoll(t, 10000 + WIFI_TRY_MS, true, true, 400000));
    wifi_tryStart(t, 10000);
    CHECK(!wifi_tryPoll(t, 9000 + WIFI_TRY_MS, true, false, 0));
    CHECK(wifi_tryPoll(t, 10000 + WIFI_TRY_MS, true, false, 0));
    CHECK(!wifi_tryPoll(t, 11000 + WIFI_TRY_MS, true, false, 0));
    wifi_tryStart(t, 0xFFFFFF00u);                                // millis() wraps around
    CHECK(!wifi_tryPoll(t, 1000, false, false, 0));
    CHECK(wifi_tryPoll(t, WIFI_TRY_MS, false, false, 0));
  }
  if (fails) { std::printf("%d failed\n", fails); return 1; }
  std::printf("wifi_backup ok\n");
  return 0;
}
