// Parts in use (5.26): every input, output and sensor on the board can be set to "not used".
// A part that is not used is left out of the system: the board does not drive or read it, refuses its
// commands, and lists it in "unused" (io answer and /api/status), so Venus OS mods leaves it out of Venus OS,
// the pages and the alarms. Kept in flash ("use"/"off", one bit per part); everything is used by default.
#include "devices.h"

static const char *const KEYS[P_COUNT] = {
  "ebl", "out1", "out2", "usb", "in1", "in2", "in3", "fresh", "grey", "water", "climate", "tilt", "truma" };
static const char *const LABELS[P_COUNT] = {
  "12 V system (EBL)", "Output 1", "Output 2", "USB socket", "Input 1", "Input 2", "Input 3",
  "Fresh water (pressure sensor)", "Grey water (rods)", "Water temperature probe", "Climate (SHT40)",
  "Tilt and movement", "Truma heater" };
static uint32_t offMask = 0;

bool used(uint8_t p) { return p >= P_COUNT || !(offMask & (1UL << p)); }
const char *use_key(uint8_t p) { return p < P_COUNT ? KEYS[p] : ""; }

static int8_t partOf(String k) {
  k.toLowerCase();
  for (uint8_t p = 0; p < P_COUNT; p++) if (k == KEYS[p]) return p;
  return -1;
}

void use_begin() {
  prefs.begin("use", true); offMask = prefs.getULong("off", 0); prefs.end();
}

void use_poll() {}

String use_unusedJson() {
  String j = "[";
  for (uint8_t p = 0; p < P_COUNT; p++)
    if (!used(p)) { if (j.length() > 1) j += ','; j += "\"" + String(KEYS[p]) + "\""; }
  return j + "]";
}

String use_json() {
  String j = "[";
  for (uint8_t p = 0; p < P_COUNT; p++) {
    if (p) j += ',';
    j += "{\"k\":\"" + String(KEYS[p]) + "\",\"l\":\"" + LABELS[p] + "\",\"used\":" + jb(used(p)) + "}";
  }
  return j + "]";
}

const char *use_help() {
  return
    "Parts in use (a part that is not used is left out of Venus OS, the pages and the alarms):\n"
    "  use                 every part: used or not\n"
    "  use <part> on | off   ebl out1 out2 usb in1 in2 in3 fresh grey water climate tilt truma\n";
}

bool use_cmd(const String &cmd, String &rest) {
  if (cmd != "use") return false;
  String k, v; splitWord(rest, k, v); v.toLowerCase();
  if (!k.length()) {
    for (uint8_t p = 0; p < P_COUNT; p++) out->printf("  %-8s %-30s %s\n", KEYS[p], LABELS[p], used(p) ? "used" : "NOT USED");
    return true;
  }
  int8_t p = partOf(k);
  if (p < 0 || (v != "on" && v != "off")) { out->print("use <part> on | off (parts: see 'use')"); return true; }
  bool on = v == "on";
  if (on == used(p)) { out->printf("ok use %s %s", KEYS[p], v.c_str()); return true; }
  if (on) offMask &= ~(1UL << p); else offMask |= 1UL << p;
  prefs.begin("use", false); prefs.putULong("off", offMask); prefs.end();
  dlog("%s: %s", LABELS[p], on ? "used again" : "not used");
  // an output that is no longer used is switched off; the others follow on their next poll
  if (!on && (p == P_OUT1 || p == P_OUT2)) outputs_release(p - P_OUT1);
  pi_notify(NOTIFY_IO);
  out->printf("ok use %s %s", KEYS[p], v.c_str());
  return true;
}
