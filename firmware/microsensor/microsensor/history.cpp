// The history for the sensor's own page: CO2, temperature and humidity every 15 min (48 h), presence changes.
// AirHistory / PresenceLog (logic.cpp) hold it; GET /api/history sends it in pieces.
//
// The clock: the sensor has none. It takes the time from the internet (SNTP, once it is on a Wi-Fi with
// internet), from Venus OS (t= in its poll) or from the phone that opens the page, the best one it has.
// Until then times are seconds since boot; when the clock comes they become clock times.
//
// Kept through a restart: saved in the NVS ("hist") at every new 15-min point, a minute after a presence
// change, and before a planned restart. Only clock times are saved, so nothing is kept before the clock comes.
#include "common.h"
#include <esp_timer.h>
#include <time.h>

static AirHistory airHist;
static PresenceLog presLog;
static uint32_t clockOff = 0;            // clock time - uptime; 0 = no clock yet
static ClockSrc clockSrc = CLK_NONE;
static bool loaded = false;
static uint32_t lastAirSaved = 0, presDirtyAt = 0, presSeenN = 0, presSeenT = 0;

uint32_t uptimeS() { return (uint32_t)(esp_timer_get_time() / 1000000LL); }   // no 49-day wrap like millis()
uint32_t clock_now() { return clockOff ? clockOff + uptimeS() : 0; }
String clock_json() {
  return String("\"clock\":{\"now\":") + clock_now() + ",\"src\":\"" + clockSrcName(clockSrc) + "\"}";
}

static uint32_t histNow() { uint32_t c = clock_now(); return c ? c : uptimeS(); }

void clock_set(uint32_t epoch, ClockSrc src) {
  if (!clockTake(clockSrc, src, epoch)) return;
  uint32_t off = epoch - uptimeS();
  int32_t jump = (int32_t)(off - clockOff);
  bool first = !clockOff;
  if (!first && src == clockSrc && jump > -5 && jump < 5) return;     // the same clock, a little drift
  if (first) {
    airHist.rebase(off);                   // the points since boot get their clock times
    presLog.rebase(off);
    time_t t = epoch;
    struct tm g;
    gmtime_r(&t, &g);
    dlog("clock from %s: %04d-%02d-%02d %02d:%02d UTC", clockSrcName(src), g.tm_year + 1900, g.tm_mon + 1, g.tm_mday, g.tm_hour, g.tm_min);
  } else if (src != clockSrc || jump > 60 || jump < -60) {
    dlog("clock now from %s (%+d s)", clockSrcName(src), (int)jump);
  }
  clockOff = off;
  clockSrc = src;
}

void hist_begin() {
  static uint8_t buf[AirHistory::BYTES > PresenceLog::BYTES ? AirHistory::BYTES : PresenceLog::BYTES];
  prefs.begin("hist", true);
  if (nodeType == NODE_AIR) {
    int len = prefs.getBytes("air", buf, sizeof(buf));
    airHist.load(buf, len);
    if (airHist.size()) dlog("history: %d points kept from before the restart", airHist.size());
  } else if (nodeType == NODE_PRESENCE) {
    int len = prefs.getBytes("pres", buf, sizeof(buf));
    presLog.load(buf, len);
    if (presLog.size()) dlog("history: %d presence events kept from before the restart", presLog.size());
  }
  prefs.end();
  presSeenN = presLog.size();
  presSeenT = presSeenN ? presLog.at(presSeenN - 1).t : 0;
  lastAirSaved = airHist.size() ? airHist.at(airHist.size() - 1).t : 0;
  loaded = true;
}

void hist_save() {
  if (!loaded || !clock_now()) return;     // without a clock there is nothing to keep
  static uint8_t buf[AirHistory::BYTES > PresenceLog::BYTES ? AirHistory::BYTES : PresenceLog::BYTES];
  int len = 0;
  const char *key = nullptr;
  if (nodeType == NODE_AIR) { len = airHist.save(buf); key = "air"; }
  else if (nodeType == NODE_PRESENCE) { len = presLog.save(buf, clock_now()); key = "pres"; }
  if (!key) return;
  prefs.begin("hist", false);
  bool ok = prefs.putBytes(key, buf, len) == (size_t)len;
  prefs.end();
  if (!ok) dlog("history: saving failed (%d bytes)", len);
  presDirtyAt = 0;
}

void hist_air(int co2, float temp, float rh) {
  airHist.add(histNow(), co2, temp, rh);
  // a new 15-min point began: save the one before (so a power cut loses at most 15 min)
  uint32_t last = airHist.at(airHist.size() - 1).t;
  if (last != lastAirSaved && clock_now()) { lastAirSaved = last; hist_save(); }
}

void hist_poll() {
  static uint32_t last = 0;
  uint32_t now = millis();
  if (now - last < 1000) return;
  last = now;
  time_t t = time(nullptr);                // set by SNTP (net.cpp starts it once on a Wi-Fi)
  if (t > (time_t)EPOCH_MIN) clock_set((uint32_t)t, CLK_NET);
  if (nodeType != NODE_PRESENCE) return;
  bool ok = !radar_fault();
  presLog.update(histNow(), ok && alarmSm.detects(radar_view(), alarmSettings()), alarmSm.state() == PresenceAlarm::INTRUSION);
  int n = presLog.size();
  uint32_t lt = n ? presLog.at(n - 1).t : 0;
  if ((uint32_t)n != presSeenN || lt != presSeenT) { presSeenN = n; presSeenT = lt; if (!presDirtyAt) presDirtyAt = now ? now : 1; }
  if (presDirtyAt && now - presDirtyAt > 60000) hist_save();   // at most once a minute
}

// {"up":<s>,"now":<clock or 0>,"step":900,"air":[[t,co2,temp,rh],...]} or {...,"events":[[t,"seen"],...]}
// t: clock times when "now" is not 0, else seconds since boot (saved points wait for the clock)
void hist_stream(void (*out)(const String &)) {
  uint32_t c = clock_now();
  String j = "{\"up\":" + String(uptimeS()) + ",\"now\":" + String(c);
  if (nodeType == NODE_AIR) {
    j += ",\"step\":" + String(AirHistory::STEP) + ",\"air\":[";
    bool any = false;
    for (int i = 0; i < airHist.size(); i++) {
      const AirPoint &p = airHist.at(i);
      if (isClock(p.t) != (c != 0)) continue;
      if (any) j += ',';
      any = true;
      j += "[" + String(p.t) + "," + String(p.co2) + "," + String(p.temp10 / 10.0f, 1) + "," + String(p.rh10 / 10.0f, 1) + "]";
      if (j.length() > 1200) { out(j); j = ""; }
    }
    j += "]";
  } else if (nodeType == NODE_PRESENCE) {
    j += ",\"events\":[";
    bool any = false;
    for (int i = 0; i < presLog.size(); i++) {
      const PresEvent &e = presLog.at(i);
      if (isClock(e.t) != (c != 0)) continue;
      if (any) j += ',';
      any = true;
      j += "[" + String(e.t) + ",\"" + presKindName(e.kind) + "\"]";
      if (j.length() > 1200) { out(j); j = ""; }
    }
    j += "]";
  }
  out(j + "}");
}
