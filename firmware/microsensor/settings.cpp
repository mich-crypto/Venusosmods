// Settings: stored in NVS ("ms"), described once in FIELDS for the page, the API and Venus Mods.
#include "common.h"
#include <nvs_flash.h>

Settings cfg;

enum : uint8_t { ALL = 3, PRES = 1, AIR = 2 };
struct Field {
  const char *key, *label, *group;
  char type;                 // i int, f float, b bool, s text, p password (never sent back), g 9 gate values,
                             // e choice (unit = "key:Label|key:Label")
  void *p;
  float mn, mx, step;
  const char *unit;
  uint8_t nodes;             // which node types have it
  bool radar, scd;           // changing it needs the radar / SCD40 to be set up again
  const char *help;
};

static const Field FIELDS[] = {
  {"name", "Name", "General", 's', &cfg.name, 0, 32, 0, "", ALL, false, false, "Shown in Venus OS."},
  {"bright", "LED brightness", "LED", 'i', &cfg.bright, 0, 100, 5, "%", ALL, false, false, "0 = LED off."},
  {"led_on", "CO\xE2\x82\x82 LED", "LED", 'b', &cfg.ledOn, 0, 1, 1, "", AIR, false, false, "Off: the LED stays dark (e.g. at night). Venus OS can switch it too."},
  {"co2_warn", "Orange from", "LED", 'i', &cfg.co2Warn, 400, 5000, 50, "ppm", AIR, false, false, "Below this the LED is green."},
  {"co2_bad", "Red from", "LED", 'i', &cfg.co2Bad, 400, 5000, 50, "ppm", AIR, false, false, "Red = open a window."},
  // air sensor
  {"t_offset", "Temperature offset", "Sensor", 'f', &cfg.tOffset, 0, 20, 0.1f, "\xC2\xB0""C", AIR, false, true, "Subtracted from the reading: the sensor and the ESP warm the cube. Compare with a thermometer."},
  {"altitude", "Altitude", "Sensor", 'i', &cfg.altitude, 0, 3000, 10, "m", AIR, false, true, "Corrects CO\xE2\x82\x82 for the air pressure. Set it when you stay high in the mountains."},
  {"asc", "Automatic self-calibration", "Sensor", 'b', &cfg.asc, 0, 1, 1, "", AIR, false, true, "The sensor takes the lowest value of each week as 400 ppm. Needs fresh air at least once a week; switch off if the van stays closed."},
  {"low_power", "Low-power measuring", "Sensor", 'b', &cfg.lowPower, 0, 1, 1, "", AIR, false, true, "Every 30 s instead of every 5 s. Less self-heating."},
  // presence: radar
  {"max_move_gate", "Range (moving)", "Radar", 'i', &cfg.maxMoveGate, 1, 8, 1, "gate", PRES, true, false, "Farthest gate that detects movement. One gate is 0.75 m (0.2 m with fine resolution)."},
  {"max_still_gate", "Range (still)", "Radar", 'i', &cfg.maxStillGate, 1, 8, 1, "gate", PRES, true, false, "Farthest gate that detects someone standing still."},
  {"fine_res", "Fine resolution (0.2 m gates)", "Radar", 'b', &cfg.fineRes, 0, 1, 1, "", PRES, true, false, "Range 1.8 m instead of 6 m, more precise. For a small space."},
  {"no_one_s", "Nobody after", "Radar", 'i', &cfg.noOneS, 0, 600, 1, "s", PRES, true, false, "The radar reports 'nobody' only after this long without a target."},
  {"move_sens", "Movement thresholds", "Radar", 'g', &cfg.moveSens, 0, 100, 1, "", PRES, true, false, "Per gate, 0-100. Higher = less sensitive. 'Calibrate empty van' sets them for you."},
  {"still_sens", "Still thresholds", "Radar", 'g', &cfg.stillSens, 0, 100, 1, "", PRES, true, false, "Per gate, 0-100. Gates 0 and 1 can't detect still targets."},
  {"radar_bt", "Radar Bluetooth", "Radar", 'b', &cfg.radarBt, 0, 1, 1, "", PRES, true, false, "The radar's own Bluetooth for the HLKRadarTool app. Leave off: anyone nearby could change it."},
  // presence: alarm
  {"exit_delay", "Exit delay", "Alarm", 'i', &cfg.exitDelayS, 0, 600, 5, "s", PRES, false, false, "After arming: time to leave the van (LED blinks orange)."},
  {"trigger_ms", "Trigger after", "Alarm", 'i', &cfg.triggerMs, 100, 10000, 100, "ms", PRES, false, false, "Someone must be seen this long before the alarm goes off. Higher = fewer false alarms."},
  {"hold_s", "Alarm hold", "Alarm", 'i', &cfg.holdS, 5, 3600, 5, "s", PRES, false, false, "The intrusion stays on this long after the last movement (or until disarmed)."},
  {"still_counts", "Still targets trigger", "Alarm", 'b', &cfg.stillCounts, 0, 1, 1, "", PRES, false, false, "Also someone standing still. Off: only movement (fewer false alarms from curtains, fans)."},
  {"min_cm", "Ignore closer than", "Alarm", 'i', &cfg.minCm, 0, 600, 10, "cm", PRES, false, false, "Ignore targets nearer than this (e.g. a cupboard door next to the sensor)."},
  {"max_cm", "Ignore farther than", "Alarm", 'i', &cfg.maxCm, 50, 600, 10, "cm", PRES, false, false, "Ignore targets beyond this (e.g. through the window or the door)."},
  // general (last on the page)
  {"page_pass", "Page password", "General", 'p', &cfg.pagePass, 0, 32, 0, "", ALL, false, false, "Optional. Changes on this page then need it. Venus OS uses its own key."},
  {"ap_pass", "Own Wi-Fi password", "Wi-Fi", 'p', &cfg.apPass, 0, 63, 0, "", ALL, false, false, "Optional, 8-63 characters. Empty = open own Wi-Fi."},
  {"wifi_mode", "Own Wi-Fi", "Wi-Fi", 'e', &cfg.wifiMode, 0, 0, 0, "auto:Automatic|on:Always on|off:Off", ALL, false, false, "Automatic: on while no network is set up, when the network is gone for 5 min, or when Venus OS has not been heard for the time below. Off: only until a network is set up (a factory reset brings it back)."},
  {"ap_no_venus_min", "Own Wi-Fi without Venus OS after", "Wi-Fi", 'i', &cfg.apNoVenusMin, 0, 240, 5, "min", ALL, false, false, "Automatic mode: the own Wi-Fi comes on when the sensor is in Venus OS but Venus OS has not asked for this long (Pi off, other network). 0 = never."},
  {"pi_host", "Venus OS address", "General", 's', &cfg.piHost, 0, 64, 0, "", ALL, false, false, "Empty = automatic (learned when Venus OS adds the sensor)."},
};
static const size_t NFIELDS = sizeof(FIELDS) / sizeof(FIELDS[0]);

static bool forNode(const Field &f) {
  if (nodeType == NODE_PRESENCE) return f.nodes & PRES;
  if (nodeType == NODE_AIR) return f.nodes & AIR;
  return f.nodes == ALL;
}

void settings_load() {
  prefs.begin("ms", true);
  for (size_t i = 0; i < NFIELDS; i++) {
    const Field &f = FIELDS[i];
    if (!prefs.isKey(f.key)) continue;
    switch (f.type) {
      case 'i': *(int *)f.p = prefs.getInt(f.key); break;
      case 'f': *(float *)f.p = prefs.getFloat(f.key); break;
      case 'b': *(bool *)f.p = prefs.getBool(f.key); break;
      default: *(String *)f.p = prefs.getString(f.key); break;
    }
  }
  prefs.end();
  if (!cfg.name.length()) cfg.name = nodeType == NODE_AIR ? "Air quality" : nodeType == NODE_PRESENCE ? "Presence" : "Micro sensor";
}

void settings_save() {
  prefs.begin("ms", false);
  for (size_t i = 0; i < NFIELDS; i++) {
    const Field &f = FIELDS[i];
    switch (f.type) {
      case 'i': prefs.putInt(f.key, *(int *)f.p); break;
      case 'f': prefs.putFloat(f.key, *(float *)f.p); break;
      case 'b': prefs.putBool(f.key, *(bool *)f.p); break;
      default: prefs.putString(f.key, *(String *)f.p); break;
    }
  }
  prefs.end();
}

bool parseGates(const String &s, uint8_t out[LD_GATES]) {
  int n = 0, start = 0;
  for (int i = 0; i <= (int)s.length(); i++) {
    if (i == (int)s.length() || s[i] == ',') {
      String part = s.substring(start, i);
      part.trim();
      if (!part.length() || n >= LD_GATES) return false;
      for (size_t k = 0; k < part.length(); k++) if (!isDigit(part[k])) return false;
      int v = part.toInt();
      if (v < 0 || v > 100) return false;
      out[n++] = (uint8_t)v;
      start = i + 1;
    }
  }
  return n == LD_GATES;
}

static String valueJson(const Field &f) {
  switch (f.type) {
    case 'i': return String(*(int *)f.p);
    case 'f': return jsonF(*(float *)f.p, 1);
    case 'b': return jb(*(bool *)f.p);
    case 'p': return "\"\"";
    case 'g': return "[" + *(String *)f.p + "]";
    default: return "\"" + jsonEsc(*(String *)f.p) + "\"";
  }
}

String settings_schemaJson() {
  String j = "{\"type\":\"" + String(nodeTypeName(nodeType)) + "\",\"fields\":[";
  bool first = true;
  for (size_t i = 0; i < NFIELDS; i++) {
    const Field &f = FIELDS[i];
    if (!forNode(f)) continue;
    if (!first) j += ',';
    first = false;
    j += "{\"k\":\"" + String(f.key) + "\",\"l\":\"" + jsonEsc(f.label) + "\",\"g\":\"" + f.group + "\",\"t\":\"" + String(f.type) + "\"";
    j += ",\"v\":" + valueJson(f);
    if (f.type == 'p') j += String(",\"set\":") + jb(((String *)f.p)->length() > 0);
    if (f.type == 'e') j += ",\"o\":\"" + jsonEsc(f.unit) + "\"";
    if (f.type == 'i' || f.type == 'f' || f.type == 'g') j += ",\"min\":" + String(f.mn, 0) + ",\"max\":" + String(f.mx, 0) + ",\"step\":" + String(f.step, f.type == 'f' ? 1 : 0);
    j += ",\"u\":\"" + jsonEsc(f.type == 'e' ? "" : f.unit) + "\",\"h\":\"" + jsonEsc(f.help) + "\"}";
  }
  return j + "]}";
}

String settings_apply(bool (*has)(const char *), String (*get)(const char *), bool &radarChanged, bool &scdChanged) {
  // the table points into cfg: check every value first, then copy it in
  struct Change { const Field *f; String v; };
  Change changes[NFIELDS];
  size_t nc = 0;
  for (size_t i = 0; i < NFIELDS; i++) {
    const Field &f = FIELDS[i];
    if (!forNode(f) || !has(f.key)) continue;
    String v = get(f.key);
    if (f.type != 'p' && f.type != 's') v.trim();
    String what = String(f.label) + ": ";
    switch (f.type) {
      case 'i': {
        if (!v.length() || (!isDigit(v[0]) && v[0] != '-')) return what + "not a number";
        long x = v.toInt();
        if (x < f.mn || x > f.mx) return what + "between " + String(f.mn, 0) + " and " + String(f.mx, 0);
        break;
      }
      case 'f': {
        float x = v.toFloat();
        if (!v.length() || x < f.mn || x > f.mx) return what + "between " + String(f.mn, 0) + " and " + String(f.mx, 0);
        break;
      }
      case 'b': if (v != "0" && v != "1" && v != "true" && v != "false") return what + "on or off"; break;
      case 'g': { uint8_t g[LD_GATES]; if (!parseGates(v, g)) return what + "9 values 0-100, comma separated"; break; }
      case 'e': {
        String opts = String("|") + f.unit;
        if (!v.length() || opts.indexOf("|" + v + ":") < 0) return what + "not one of the choices";
        break;
      }
      case 'p':
        if (!strcmp(f.key, "ap_pass") && v.length() && (v.length() < 8 || v.length() > 63)) return what + "8 to 63 characters (or empty)";
        if (v.length() > (size_t)f.mx) return what + "too long";
        break;
      default:
        v.trim();
        if (v.length() > (size_t)f.mx) return what + "too long";
        for (size_t k = 0; k < v.length(); k++) if ((uint8_t)v[k] < 0x20 || v[k] == '"' || v[k] == '\\') return what + "no quotes or backslashes";
        if (!strcmp(f.key, "name") && !v.length()) return what + "can't be empty";
    }
    changes[nc++] = {&f, v};
  }
  for (size_t i = 0; i < nc; i++) {
    const Field &f = *changes[i].f;
    const String &v = changes[i].v;
    String before = valueJson(f);
    switch (f.type) {
      case 'i': *(int *)f.p = v.toInt(); break;
      case 'f': *(float *)f.p = v.toFloat(); break;
      case 'b': *(bool *)f.p = v == "1" || v == "true"; break;
      case 'g': { uint8_t g[LD_GATES]; parseGates(v, g); String s; for (int k = 0; k < LD_GATES; k++) { if (k) s += ','; s += String(g[k]); } *(String *)f.p = s; break; }
      default: *(String *)f.p = v; break;
    }
    if (valueJson(f) != before || f.type == 'p') {
      if (f.radar) radarChanged = true;
      if (f.scd) scdChanged = true;
    }
  }
  if (cfg.co2Bad < cfg.co2Warn) cfg.co2Bad = cfg.co2Warn;
  if (cfg.maxCm < cfg.minCm) cfg.maxCm = cfg.minCm;
  settings_save();
  return "";
}

AlarmSettings alarmSettings() {
  AlarmSettings s;
  s.exitDelayMs = (uint32_t)cfg.exitDelayS * 1000;
  s.triggerMs = cfg.triggerMs;
  s.holdMs = (uint32_t)cfg.holdS * 1000;
  s.stillCounts = cfg.stillCounts;
  s.minCm = cfg.minCm;
  s.maxCm = cfg.maxCm;
  return s;
}

void factoryReset() {
  dlog("FACTORY RESET");
  led_flash(255, 255, 255, 3, 200);
  nvs_flash_erase();               // settings, Wi-Fi, pairing, detected type: all gone
  nvs_flash_init();
  delay(200);
  ESP.restart();
}
