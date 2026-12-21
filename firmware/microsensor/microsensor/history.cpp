// The history for the sensor's own page: CO2, temperature and humidity every 15 min, presence changes.
// In RAM only (AirHistory / PresenceLog in logic.cpp); GET /api/history sends it in pieces.
#include "common.h"
#include <esp_timer.h>

static AirHistory airHist;
static PresenceLog presLog;

uint32_t uptimeS() { return (uint32_t)(esp_timer_get_time() / 1000000LL); }   // no 49-day wrap like millis()

void hist_air(int co2, float temp, float rh) { airHist.add(uptimeS(), co2, temp, rh); }

void hist_poll() {
  if (nodeType != NODE_PRESENCE) return;
  static uint32_t last = 0;
  uint32_t now = millis();
  if (now - last < 1000) return;
  last = now;
  bool ok = !radar_fault();
  presLog.update(uptimeS(), ok && alarmSm.detects(radar_view(), alarmSettings()), alarmSm.state() == PresenceAlarm::INTRUSION);
}

// {"up":<s>,"step":900,"air":[[t,co2,temp,rh],...]} or {"up":<s>,"events":[[t,"seen"],...]}; t: s since boot
void hist_stream(void (*out)(const String &)) {
  String j = "{\"up\":" + String(uptimeS());
  if (nodeType == NODE_AIR) {
    j += ",\"step\":" + String(AirHistory::STEP) + ",\"air\":[";
    for (int i = 0; i < airHist.size(); i++) {
      const AirPoint &p = airHist.at(i);
      if (i) j += ',';
      j += "[" + String(p.t) + "," + String(p.co2) + "," + String(p.temp10 / 10.0f, 1) + "," + String(p.rh10 / 10.0f, 1) + "]";
      if (j.length() > 1200) { out(j); j = ""; }
    }
    j += "]";
  } else if (nodeType == NODE_PRESENCE) {
    j += ",\"events\":[";
    for (int i = 0; i < presLog.size(); i++) {
      const PresEvent &e = presLog.at(i);
      if (i) j += ',';
      j += "[" + String(e.t) + ",\"" + presKindName(e.kind) + "\"]";
      if (j.length() > 1200) { out(j); j = ""; }
    }
    j += "]";
  }
  out(j + "}");
}
