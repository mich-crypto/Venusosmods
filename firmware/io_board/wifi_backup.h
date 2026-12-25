// When to move to the backup network (the phone hotspot) and back. Pure logic, tested on the PC
// (tests/firmware/test_wifi_backup.cpp). The same file is in firmware/microsensor/microsensor: keep both equal.
//
//   The van Wi-Fi is gone for BACKUP_AFTER_MS -> scan every BACKUP_LOST_SCAN_MS. Van Wi-Fi not in range and
//   the backup in range -> join the backup. On the backup: scan every BACKUP_ON_SCAN_MS (BACKUP_LOST_SCAN_MS
//   when the backup is gone too); the van Wi-Fi seen in BACKUP_BACK_RUNS scans in a row (1 when the backup is
//   gone) -> back to the van Wi-Fi.
#pragma once
#include <stdint.h>

#define BACKUP_AFTER_MS      90000UL
#define BACKUP_LOST_SCAN_MS  30000UL
#define BACKUP_ON_SCAN_MS   120000UL
#define BACKUP_BACK_RUNS     2

enum BackupAction { BK_STAY, BK_SCAN, BK_TO_BACKUP, BK_TO_VAN };

struct BackupState {
  bool onBackup = false;
  uint32_t lostSince = 0;     // 0: connected (or not looking)
  uint32_t lastScan = 0;      // 0: never
  uint8_t vanRuns = 0;        // scans in a row that saw the van Wi-Fi while on the backup
};

static inline uint32_t backup_nz(uint32_t t) { return t ? t : 1; }

// Every second. up: connected to the network in use; haveBackup: a backup network is set and the Wi-Fi
// client is wanted. BK_SCAN: start a scan now and hand its result to backup_scanned().
static inline BackupAction backup_tick(BackupState &s, uint32_t now, bool up, bool haveBackup) {
  if (!haveBackup) {
    bool was = s.onBackup;
    s = BackupState();
    return was ? BK_TO_VAN : BK_STAY;
  }
  if (up) s.lostSince = 0;
  else if (!s.lostSince) s.lostSince = backup_nz(now);
  if (!s.onBackup && up) { s.vanRuns = 0; return BK_STAY; }
  if (!s.onBackup && now - s.lostSince < BACKUP_AFTER_MS) return BK_STAY;
  uint32_t every = s.onBackup && up ? BACKUP_ON_SCAN_MS : BACKUP_LOST_SCAN_MS;
  if (s.lastScan && now - s.lastScan < every) return BK_STAY;
  s.lastScan = backup_nz(now);
  return BK_SCAN;
}

// A scan finished: was the van Wi-Fi in range, the backup in range, and are we connected right now.
static inline BackupAction backup_scanned(BackupState &s, uint32_t now, bool vanSeen, bool backupSeen, bool up) {
  if (s.onBackup) {
    s.vanRuns = vanSeen ? s.vanRuns + 1 : 0;
    if (s.vanRuns >= (up ? BACKUP_BACK_RUNS : 1)) {
      s.onBackup = false; s.vanRuns = 0; s.lastScan = 0; s.lostSince = backup_nz(now);
      return BK_TO_VAN;
    }
    return BK_STAY;
  }
  if (!vanSeen && backupSeen) {
    s.onBackup = true; s.vanRuns = 0; s.lastScan = backup_nz(now); s.lostSince = backup_nz(now);
    return BK_TO_BACKUP;
  }
  return BK_STAY;
}

// ---- several remembered networks (I/O 5.29, micro sensor 1.0.24)
// The network in use is out of range and we are not connected, but another remembered one is there: use that.
// (On the backup the way back is backup_scanned's: call it with vanSeen || otherSeen.)
static inline bool wifi_roam(const BackupState &s, bool vanSeen, bool otherSeen, bool up) {
  return !up && !s.onBackup && !vanSeen && otherSeen;
}

// ---- "take the devices along" (wifi try): Venus OS moves every device to a new network at once. A device that
// never hears from Venus OS there goes back, so a move that failed on the Pi cannot leave it stranded.
#define WIFI_TRY_MS 300000UL
struct WifiTry { bool on = false; uint32_t at = 0; };
static inline void wifi_tryStart(WifiTry &t, uint32_t now) { t.on = true; t.at = now; }
// heardAgo: ms since Venus OS last asked (anything >= the time since the start counts as "not on this network").
// Returns true once, when it is time to go back.
static inline bool wifi_tryPoll(WifiTry &t, uint32_t now, bool up, bool heard, uint32_t heardAgo) {
  if (!t.on) return false;
  uint32_t age = now - t.at;
  if (up && heard && heardAgo + 5000 < age) { t.on = false; return false; }   // Venus OS found us: it stays
  if (age < WIFI_TRY_MS) return false;
  t.on = false;
  return true;
}
