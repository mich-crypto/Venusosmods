// HLK-LD2410C on Serial1 (RX GPIO1, TX GPIO2, 256000 baud) + OUT on GPIO3, and the alarm logic.
// Engineering mode stays on, so the page can show the energy in every gate.
#include "common.h"

PresenceAlarm alarmSm;
static LdParser parser;
static LdReport last;
static LdParams params;
static String radarFw;
static uint32_t lastFrame = 0, calibUntil = 0;
static uint8_t calMove[LD_GATES], calStill[LD_GATES];
static bool armedStored = false;

static void send(const uint8_t *f, size_t n) { Serial1.write(f, n); Serial1.flush(); }

// Send one command and wait for its answer (other frames keep being read)
static bool command(const uint8_t *f, size_t n, uint16_t cmd, LdAck *ack = nullptr, uint32_t ms = 400) {
  send(f, n);
  uint32_t t0 = millis();
  while (millis() - t0 < ms) {
    while (Serial1.available()) {
      LdParser::Got g = parser.feed((uint8_t)Serial1.read());
      if (g == LdParser::ACK && parser.ack().cmd == cmd) {
        if (ack) *ack = parser.ack();
        return parser.ack().status == 0;
      }
    }
    delay(1);
  }
  return false;
}

static bool configMode(bool on) {
  uint8_t f[32];
  if (on) {
    for (int i = 0; i < 3; i++) if (command(f, ldEnableConfig(f), 0x00FF)) return true;
    return false;
  }
  return command(f, ldEndConfig(f), 0x00FE);
}

static void readBack() {
  uint8_t f[32];
  LdAck a;
  if (!configMode(true)) { dlog("radar: no answer to 'enable config'"); return; }
  if (command(f, ldReadParams(f), 0x0061, &a)) params = ldParseParams(a);
  if (command(f, ldReadFirmware(f), 0x00A0, &a) && a.len >= 8) {
    // type(2), major(2: minor.major bytes), build(4)
    char b[24];
    snprintf(b, sizeof(b), "V%u.%02u.%02x%02x%02x%02x", a.data[3], a.data[2], a.data[7], a.data[6], a.data[5], a.data[4]);
    radarFw = b;
  }
  command(f, ldEngineering(f, true), 0x0062);
  configMode(false);
}

// Range and sensitivity as the page shows them -> the radar's gates and thresholds
static uint8_t rangeGate() { int g = cfg.range.toInt(); return g < 1 ? 6 : g > 8 ? 8 : g; }
static bool effectiveGates(uint8_t mv[LD_GATES], uint8_t st[LD_GATES]) {
  if (!parseGates(cfg.moveSens, mv) || !parseGates(cfg.stillSens, st)) return false;
  int off = cfg.sens == "low" ? 15 : cfg.sens == "high" ? -10 : 0;
  for (int g = 0; g < LD_GATES; g++) {
    mv[g] = (uint8_t)constrain((int)mv[g] + off, 0, 100);
    st[g] = g < 2 ? 0 : (uint8_t)constrain((int)st[g] + off, 0, 100);
  }
  return true;
}

void radar_applyConfig() {
  uint8_t f[32], mv[LD_GATES], st[LD_GATES];
  if (!effectiveGates(mv, st)) return;
  if (!configMode(true)) { dlog("radar: can't enter config mode"); return; }
  bool ok = command(f, ldSetMaxGates(f, rangeGate(), rangeGate(), cfg.noOneS), 0x0060);
  for (uint8_t g = 0; g < LD_GATES; g++) ok &= command(f, ldSetGateSensitivity(f, g, mv[g], st[g]), 0x0064);
  ok &= command(f, ldSetBluetooth(f, cfg.radarBt), 0x00A4);
  ok &= command(f, ldSetResolution(f, false), 0x00AA);
  command(f, ldRestart(f), 0x00A3);           // resolution and Bluetooth need a radar restart
  dlog("radar: settings written%s", ok ? "" : " (some were refused)");
  delay(1500);
  readBack();
}

void radar_begin() {
  Serial1.setRxBufferSize(512);
  Serial1.begin(PRES_BAUD, SERIAL_8N1, PRES_PIN_RX, PRES_PIN_TX);
  pinMode(PRES_PIN_OUT, INPUT);
  readBack();
  // first start (or after a factory reset): put our defaults on the radar
  uint8_t mv[LD_GATES], st[LD_GATES];
  if (params.ok && effectiveGates(mv, st) && (params.maxMovingGate != rangeGate() || params.moving[2] != mv[2]))
    radar_applyConfig();
  prefs.begin("ms", true);
  armedStored = prefs.getBool("armed", false);
  prefs.end();
  if (armedStored) alarmSm.setArmed(true, millis()), dlog("alarm: armed again after the restart");
}

void radar_calibrate(uint16_t seconds) {
  memset(calMove, 0, sizeof(calMove));
  memset(calStill, 0, sizeof(calStill));
  calibUntil = millis() + (uint32_t)seconds * 1000;
  dlog("radar: calibrating for %u s: leave the van empty", seconds);
}

static void finishCalibration() {
  // threshold = the highest energy seen in the empty van + a margin, so nothing in it triggers
  String m, s;
  for (int g = 0; g < LD_GATES; g++) {
    int tm = calMove[g] + 15, ts = calStill[g] + 15;
    if (tm > 100) tm = 100;
    if (ts > 100) ts = 100;
    if (g < 2) ts = 0;                        // gates 0 and 1 can't be set for still targets
    if (g) { m += ','; s += ','; }
    m += String(tm); s += String(ts);
  }
  cfg.moveSens = m; cfg.stillSens = s;
  settings_save();
  dlog("radar: calibrated, moving %s, still %s", m.c_str(), s.c_str());
  radar_applyConfig();
}

void radar_poll() {
  while (Serial1.available()) {
    if (parser.feed((uint8_t)Serial1.read()) == LdParser::REPORT) {
      last = parser.report();
      lastFrame = millis();
      if (calibUntil && last.engineering) {
        for (int g = 0; g < LD_GATES; g++) {
          if (last.gateMoving[g] > calMove[g]) calMove[g] = last.gateMoving[g];
          if (last.gateStill[g] > calStill[g]) calStill[g] = last.gateStill[g];
        }
      }
    }
  }
  if (calibUntil && (int32_t)(millis() - calibUntil) >= 0) { calibUntil = 0; finishCalibration(); }
}

bool radar_fault() { return !lastFrame || millis() - lastFrame > 5000; }

RadarView radar_view() {
  RadarView v;
  if (radar_fault()) return v;
  v.moving = last.target & 1;
  v.still = last.target & 2;
  v.movingCm = last.movingCm;
  v.stillCm = last.stillCm;
  return v;
}

void alarm_setArmed(bool on, const char *by) {
  on = on && cfg.useAlarm;
  if (on == alarmSm.armed()) return;
  alarmSm.setArmed(on, millis());
  prefs.begin("ms", false); prefs.putBool("armed", on); prefs.end();
  dlog("alarm %s by %s", on ? "ARMED" : "disarmed", by);
}

bool alarm_poll() {
  if (!cfg.useAlarm && alarmSm.armed()) alarm_setArmed(false, "not used");   // a disabled alarm never arms
  PresenceAlarm::State before = alarmSm.state();
  bool changed = alarmSm.update(radar_view(), millis(), alarmSettings());
  if (changed) {
    dlog("alarm: %s -> %s", PresenceAlarm::name(before), PresenceAlarm::name(alarmSm.state()));
    if (alarmSm.state() == PresenceAlarm::INTRUSION) link_event("intrusion", String(radar_view().movingCm));
    else if (before == PresenceAlarm::INTRUSION) link_event("clear", "");
  }
  return changed;
}

String radar_json() {
  RadarView v = radar_view();
  String j = "\"radar\":{\"ok\":" + String(jb(!radar_fault())) + ",\"target\":" + String(radar_fault() ? 0 : last.target);
  j += ",\"moving\":" + String(jb(v.moving)) + ",\"still\":" + String(jb(v.still));
  j += ",\"mv_cm\":" + String(last.movingCm) + ",\"mv_e\":" + String(last.movingEnergy);
  j += ",\"st_cm\":" + String(last.stillCm) + ",\"st_e\":" + String(last.stillEnergy);
  j += ",\"det_cm\":" + String(last.detectCm) + ",\"out\":" + String(jb(digitalRead(PRES_PIN_OUT)));
  j += ",\"light\":" + String(last.light) + ",\"fw\":\"" + radarFw + "\"";
  j += ",\"gate_cm\":75,\"range_cm\":" + String(rangeGate() * 75);
  j += ",\"gm\":[";
  for (int g = 0; g < LD_GATES; g++) { if (g) j += ','; j += String(last.engineering ? last.gateMoving[g] : 0); }
  j += "],\"gs\":[";
  for (int g = 0; g < LD_GATES; g++) { if (g) j += ','; j += String(last.engineering ? last.gateStill[g] : 0); }
  j += "],\"calib_s\":" + String(calibUntil ? (long)((calibUntil - millis()) / 1000) + 1 : 0L);
  j += ",\"present\":" + String(jb(alarmSm.detects(v, alarmSettings()))) + "}";
  AlarmSettings s = alarmSettings();
  j += ",\"alarm\":{\"state\":\"" + String(PresenceAlarm::name(alarmSm.state())) + "\",\"armed\":" + jb(alarmSm.armed());
  j += ",\"intrusion\":" + String(jb(alarmSm.state() == PresenceAlarm::INTRUSION));
  j += ",\"exit_left_s\":" + String((alarmSm.exitLeftMs(millis(), s) + 999) / 1000) + "}";
  return j;
}

bool radar_present() { return !radar_fault() && alarmSm.detects(radar_view(), alarmSettings()); }
