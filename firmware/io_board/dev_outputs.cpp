// Output 1 / Output 2: relays K1/K2 (changeover, C fed from 12 V AUX through 5 A fuse + 50 mOhm shunt).
// Load sense: INA180A3 (100 V/V) + LMV331 against VREF 0.148 V -> HIGH above about 30 mA.
//
// Modes per output:
//   direct  the load on NO: relay on = load on. "on" in the sense input says current really flows.
//   twoway  stairway circuit with an ON-ON wall switch on NO/NC: the relay only flips the circuit,
//           the load is on when current flows (sense). "on"/"off" flip the relay if needed.
// The relay position is kept in flash and set again first thing after a restart, so a restart
// does not switch a light (the relays drop for a moment while the ESP32 starts).
#include "devices.h"
#include "fluid_logic.h"

struct Out {
  int8_t drv, sense;
  bool relay = false, twoway = false;
  Debounce load;
  String name;
  uint32_t flipAt = 0;              // two-way: when the relay was last flipped (sense needs a moment)
  bool want = false;                // two-way: what the last command asked for
};
static Out outs[2];

static void saveRelay(uint8_t i) {
  prefs.begin("out", false); prefs.putBool(("r" + String(i)).c_str(), outs[i].relay); prefs.end();
}

static void setRelay(uint8_t i, bool on) {
  if (outs[i].relay == on) return;
  outs[i].relay = on;
  digitalWrite(outs[i].drv, on ? HIGH : LOW);
  outs[i].flipAt = nonZero(millis());
  saveRelay(i);
  pi_notify(NOTIFY_IO);
}

// two-way: right after a flip the load sense has not settled yet (relay, the lamp's driver, debounce): until then
// the output is what was asked for, so a repeated "off" does not flip the light back on (5.19)
// what Venus OS shows as the output's state
static bool isOn(uint8_t i) {
  if (!outs[i].twoway) return outs[i].relay;
  return twoway_shown(outs[i].load.state, outs[i].want, outs[i].flipAt, millis(), TWOWAY_SETTLE_MS);
}

static void setOutput(uint8_t i, bool on) {
  if (outs[i].twoway) {
    if (isOn(i) != on) setRelay(i, !outs[i].relay);
    outs[i].want = on;
  } else setRelay(i, on);
  dlog("output %u (%s) %s", i + 1, outs[i].name.c_str(), on ? "on" : "off");
}

void outputs_release(uint8_t i) {
  if (!HAS_BOARD_IO || i > 1) return;
  outs[i].want = false;
  setRelay(i, false);
  dlog("output %u (%s) off: not used", i + 1, outs[i].name.c_str());
}

void outputs_begin() {
  if (!HAS_BOARD_IO) return;
  outs[0].drv = PIN_OUT1_DRV; outs[0].sense = PIN_OUT1_SENSE;
  outs[1].drv = PIN_OUT2_DRV; outs[1].sense = PIN_OUT2_SENSE;
  prefs.begin("out", true);
  for (uint8_t i = 0; i < 2; i++) {
    outs[i].relay = prefs.getBool(("r" + String(i)).c_str(), false);
    outs[i].twoway = prefs.getBool(("w" + String(i)).c_str(), false);
    outs[i].name = prefs.getString(("n" + String(i)).c_str(), "Output " + String(i + 1));
  }
  prefs.end();
  for (uint8_t i = 0; i < 2; i++) {
    if (!used(P_OUT1 + i)) outs[i].relay = false;     // not used: the relay stays off
    pinMode(outs[i].drv, OUTPUT);
    digitalWrite(outs[i].drv, outs[i].relay ? HIGH : LOW);
    pinMode(outs[i].sense, INPUT);  // 10 k pull-up on the board
    outs[i].load.state = outs[i].load.cand = digitalRead(outs[i].sense) == HIGH;
  }
}

void outputs_poll() {
  if (!HAS_BOARD_IO) return;
  for (uint8_t i = 0; i < 2; i++) {
    bool changed = outs[i].load.update(digitalRead(outs[i].sense) == HIGH);
    if (changed) pi_notify(NOTIFY_IO);
    if (changed && outs[i].twoway)
      dlog("output %u (%s): load %s%s", i + 1, outs[i].name.c_str(), outs[i].load.state ? "on" : "off",
           millis() - outs[i].flipAt > 1000 ? " (wall switch)" : "");
  }
}

String outputs_json() {
  if (!HAS_BOARD_IO) return "[]";
  String j = "[";
  for (uint8_t i = 0; i < 2; i++) {
    if (i) j += ',';
    j += "{\"n\":" + String(i + 1) + ",\"name\":\"" + jsonEsc(outs[i].name) + "\",\"on\":" + jb(isOn(i)) +
         ",\"relay\":" + jb(outs[i].relay) + ",\"load\":" + jb(outs[i].load.state) +
         ",\"mode\":\"" + (outs[i].twoway ? "twoway" : "direct") + "\",\"used\":" + jb(used(P_OUT1 + i)) + "}";
  }
  return j + "]";
}

const char *outputs_help() {
  return
    "Outputs (J11, J12):\n"
    "  out                 both outputs: on/off, relay, load current\n"
    "  out <1|2> on | off | toggle\n"
    "  out <1|2> mode direct | twoway   twoway = with an ON-ON wall switch on NO/NC\n"
    "  out <1|2> name <text>\n";
}

bool outputs_cmd(const String &cmd, String &rest) {
  if (!HAS_BOARD_IO) {
    if (cmd == "out") { out->println("Not on the dev board (BOARD_DEVKIT 1)."); return true; }
    return false;
  }
  if (cmd != "out") return false;
  String num, sub, arg, tmp;
  splitWord(rest, num, tmp);
  splitWord(tmp, sub, arg);
  sub.toLowerCase();
  int n = num.toInt();
  if (!num.length()) {
    for (uint8_t i = 0; i < 2; i++)
      out->printf("  %u  %-20s %-3s  relay %s, load current %s, mode %s\n", i + 1, outs[i].name.c_str(), isOn(i) ? "ON" : "off",
                  outs[i].relay ? "on" : "off", outs[i].load.state ? "yes" : "no", outs[i].twoway ? "two-way" : "direct");
    return true;
  }
  if (n < 1 || n > 2) { out->print("out <1|2> on | off | toggle | mode direct|twoway | name <text>"); return true; }
  uint8_t i = n - 1;
  if ((sub == "on" || sub == "toggle") && !used(P_OUT1 + i)) {
    out->printf("error out %d: not used (use out%d on)", n, n);
  } else if (sub == "on" || sub == "off" || sub == "toggle") {
    bool on = sub == "toggle" ? !isOn(i) : sub == "on";
    setOutput(i, on);
    out->printf("ok out %d %s", n, on ? "on" : "off");
  } else if (sub == "mode") {
    arg.toLowerCase();
    if (arg != "direct" && arg != "twoway") { out->print("out <1|2> mode direct | twoway"); return true; }
    outs[i].twoway = arg == "twoway";
    prefs.begin("out", false); prefs.putBool(("w" + String(i)).c_str(), outs[i].twoway); prefs.end();
    out->printf("ok out %d mode %s", n, arg.c_str());
  } else if (sub == "name") {
    if (!cleanName(arg)) { out->print("out <1|2> name <text up to 32 characters>"); return true; }
    outs[i].name = arg;
    prefs.begin("out", false); prefs.putString(("n" + String(i)).c_str(), arg); prefs.end();
    out->printf("ok out %d name %s", n, arg.c_str());
  } else {
    out->print("out <1|2> on | off | toggle | mode direct|twoway | name <text>");
  }
  return true;
}
