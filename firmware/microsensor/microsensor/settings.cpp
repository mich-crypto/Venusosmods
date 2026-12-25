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
  {"name", "Name", "General", 's', &cfg.name, 0, 32, 0, "", ALL, false, false, ""},
  // in use: off = not used (left out of Venus OS, the pages and the alarms)
  {"use_co2", "CO\xE2\x82\x82 and its alarm", "In use", 'b', &cfg.useCo2, 0, 1, 1, "", AIR, false, false, "Off = not used"},
  {"use_climate", "Temperature and humidity", "In use", 'b', &cfg.useClimate, 0, 1, 1, "", AIR, false, false, "Off = not used"},
  {"use_presence", "Presence", "In use", 'b', &cfg.usePresence, 0, 1, 1, "", PRES, false, false, "Off = not used"},
  {"use_alarm", "Intrusion alarm", "In use", 'b', &cfg.useAlarm, 0, 1, 1, "", PRES, false, false, "Off = never triggers"},
  {"bright", "LED brightness", "LED", 'i', &cfg.bright, 0, 100, 5, "%", ALL, false, false, "0 = off"},
  {"led_on", "CO\xE2\x82\x82 LED", "LED", 'b', &cfg.ledOn, 0, 1, 1, "", AIR, false, false, ""},
  {"co2_warn", "Orange from", "LED", 'i', &cfg.co2Warn, 400, 5000, 50, "ppm", AIR, false, false, ""},
  {"co2_bad", "Red from", "LED", 'i', &cfg.co2Bad, 400, 5000, 50, "ppm", AIR, false, false, ""},
  // air sensor
  {"t_offset", "Temperature offset", "Sensor", 'f', &cfg.tOffset, 0, 20, 0.1f, "\xC2\xB0""C", AIR, false, true, "Compare with a thermometer"},
  {"scd_every", "Measure every", "Sensor", 'e', &cfg.scdEvery, 0, 0, 0, "30:30 s (less self-heating)|5:5 s", AIR, false, true, "5 s warms the sensor: raise the temperature offset"},
  {"asc", "Self-calibration", "Sensor", 'b', &cfg.asc, 0, 1, 1, "", AIR, false, true, "Lowest value of the week = outside air"},
  // presence: radar (range and sensitivity; the raw radar values under Advanced)
  {"range", "Range", "Radar", 'e', &cfg.range, 0, 0, 0, "2:1.5 m|3:2.25 m|4:3 m|5:3.75 m|6:4.5 m|8:6 m", PRES, true, false, ""},
  {"sens", "Sensitivity", "Radar", 'e', &cfg.sens, 0, 0, 0, "low:Low|normal:Normal|high:High", PRES, true, false, "Low = fewer false alarms"},
  {"move_sens", "Moving thresholds", "Advanced", 'g', &cfg.moveSens, 0, 100, 1, "", PRES, true, false, "Per 0.75 m. Set by Calibrate."},
  {"still_sens", "Still thresholds", "Advanced", 'g', &cfg.stillSens, 0, 100, 1, "", PRES, true, false, "Per 0.75 m. Set by Calibrate."},
  {"no_one_s", "Nobody after", "Advanced", 'i', &cfg.noOneS, 0, 600, 1, "s", PRES, true, false, ""},
  {"radar_bt", "Radar Bluetooth", "Advanced", 'b', &cfg.radarBt, 0, 1, 1, "", PRES, true, false, "Leave off"},
  // presence: alarm
  {"exit_delay", "Exit delay", "Alarm", 'i', &cfg.exitDelayS, 0, 600, 5, "s", PRES, false, false, ""},
  {"trigger_ms", "Trigger after", "Alarm", 'i', &cfg.triggerMs, 100, 10000, 100, "ms", PRES, false, false, ""},
  {"hold_s", "Alarm hold", "Alarm", 'i', &cfg.holdS, 5, 3600, 5, "s", PRES, false, false, ""},
  {"still_counts", "Still people trigger", "Alarm", 'b', &cfg.stillCounts, 0, 1, 1, "", PRES, false, false, "Off = only movement"},
  {"min_cm", "Ignore closer than", "Alarm", 'i', &cfg.minCm, 0, 600, 10, "cm", PRES, false, false, ""},
  {"max_cm", "Ignore farther than", "Alarm", 'i', &cfg.maxCm, 50, 600, 10, "cm", PRES, false, false, ""},
  // AP and general
  {"wifi_mode", "AP", "Wi-Fi", 'e', &cfg.wifiMode, 0, 0, 0, "auto:Automatic|on:Always on|off:Off", ALL, false, false, "Automatic: on without network or Venus OS"},
  {"ap_no_venus_min", "AP without Venus OS after", "Wi-Fi", 'i', &cfg.apNoVenusMin, 0, 240, 5, "min", ALL, false, false, "0 = never"},
  {"ap_pass", "AP password", "Wi-Fi", 'p', &cfg.apPass, 0, 63, 0, "", ALL, false, false, "Empty = open"},
  {"page_pass", "Page password", "General", 'p', &cfg.pagePass, 0, 32, 0, "", ALL, false, false, "Optional"},
  {"pi_host", "Venus OS address", "General", 's', &cfg.piHost, 0, 64, 0, "", ALL, false, false, "Empty = automatic"},
  // Homey: pushed to its built-in webhook (Flow: Logic > Webhook event received), no app needed
  {"homey_host", "Homey address", "Homey", 's', &cfg.homeyHost, 0, 64, 0, "", ALL, false, false, "Your Homey Pro's IP address. Empty = off"},
  {"homey_model", "Homey model", "Homey", 'e', &cfg.homeyModel, 0, 0, 0, "2023:Homey Pro 2023 / mini|2019:Homey Pro 2016-2019", ALL, false, false, ""},
  {"homey_event", "Event name", "Homey", 's', &cfg.homeyEvent, 0, 24, 0, "", ALL, false, false, "Empty = from the name (Van air: van_air_co2 ...)"},
  {"homey_every", "Send values every", "Homey", 'i', &cfg.homeyEvery, 10, 3600, 10, "s", AIR, false, false, "CO\xE2\x82\x82 alarm: at once"},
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
  if (!cfg.name.length()) cfg.name = nodeType == NODE_AIR ? "Air quality" : nodeType == NODE_PRESENCE ? "Presence sensor" : "Micro sensor";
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
