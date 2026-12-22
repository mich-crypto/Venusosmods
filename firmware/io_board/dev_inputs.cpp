// Inputs 1..3 on J10: optocouplers, 9-30 V between the input and COM = voltage on (pin LOW).
// Each input has a name and says whether "active" means voltage on (high) or off (low).
// What an active input does (alarm, warning, status) is set on the Pi (io_board.py).
#include "devices.h"

static const int8_t pins[3] = { PIN_IN1, PIN_IN2, PIN_IN3 };
static Debounce in[3];
static bool activeLow[3];
static String names[3];

static bool active(uint8_t i) { return used(P_IN1 + i) && in[i].state != activeLow[i]; }   // not used: never active

void inputs_begin() {
  if (!HAS_BOARD_IO) return;
  prefs.begin("in", true);
  for (uint8_t i = 0; i < 3; i++) {
    activeLow[i] = prefs.getBool(("l" + String(i)).c_str(), false);
    names[i] = prefs.getString(("n" + String(i)).c_str(), i == 0 ? "Gas alarm" : "Input " + String(i + 1));
  }
  prefs.end();
  for (uint8_t i = 0; i < 3; i++) {
    pinMode(pins[i], INPUT);        // 10 k pull-ups on the board (R74..76)
    in[i].state = in[i].cand = digitalRead(pins[i]) == LOW;
  }
}

void inputs_poll() {
  if (!HAS_BOARD_IO) return;
  for (uint8_t i = 0; i < 3; i++)
    if (in[i].update(digitalRead(pins[i]) == LOW) && used(P_IN1 + i)) {
      dlog("input %u (%s): %s", i + 1, names[i].c_str(), active(i) ? "ACTIVE" : "inactive");
      pi_notify(NOTIFY_IO);
    }
}

String inputs_json() {
  if (!HAS_BOARD_IO) return "[]";
  String j = "[";
  for (uint8_t i = 0; i < 3; i++) {
    if (i) j += ',';
    j += "{\"n\":" + String(i + 1) + ",\"name\":\"" + jsonEsc(names[i]) + "\",\"v\":" + jb(in[i].state) +
         ",\"active\":" + jb(active(i)) + ",\"when\":\"" + (activeLow[i] ? "low" : "high") + "\",\"used\":" + jb(used(P_IN1 + i)) + "}";
  }
  return j + "]";
}

const char *inputs_help() {
  return
    "Inputs (J10):\n"
    "  in                  the three inputs\n"
    "  in <1..3> active high | low   active when voltage is on (high) or off (low)\n"
    "  in <1..3> name <text>\n";
}

bool inputs_cmd(const String &cmd, String &rest) {
  if (!HAS_BOARD_IO) {
    if (cmd == "in") { out->println("Not on the dev board (BOARD_DEVKIT 1)."); return true; }
    return false;
  }
  if (cmd != "in") return false;
  String num, sub, arg, tmp;
  splitWord(rest, num, tmp);
  splitWord(tmp, sub, arg);
  sub.toLowerCase(); arg.toLowerCase();
  int n = num.toInt();
  if (!num.length()) {
    for (uint8_t i = 0; i < 3; i++)
      out->printf("  %u  %-20s voltage %-3s  %s (active %s)\n", i + 1, names[i].c_str(), in[i].state ? "on" : "off",
                  active(i) ? "ACTIVE" : "inactive", activeLow[i] ? "low" : "high");
    return true;
  }
  if (n < 1 || n > 3) { out->print("in <1..3> active high|low | name <text>"); return true; }
  uint8_t i = n - 1;
  if (sub == "active" && (arg == "high" || arg == "low")) {
    activeLow[i] = arg == "low";
    prefs.begin("in", false); prefs.putBool(("l" + String(i)).c_str(), activeLow[i]); prefs.end();
    out->printf("ok in %d active %s", n, arg.c_str());
  } else if (sub == "name") {
    String nm = tmp.substring(4);
    if (!cleanName(nm)) { out->print("in <1..3> name <text up to 32 characters>"); return true; }
    names[i] = nm;
    prefs.begin("in", false); prefs.putString(("n" + String(i)).c_str(), nm); prefs.end();
    out->printf("ok in %d name %s", n, nm.c_str());
  } else {
    out->print("in <1..3> active high|low | name <text>");
  }
  return true;
}
