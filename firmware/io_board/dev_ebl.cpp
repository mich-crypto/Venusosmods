// EBL 119 on ST1, in place of the LT 100 panel:
//   ON  = pulse the green wire to GND (photoMOS U5, GPIO35 high)
//   OFF = pulse the yellow wire to GND (photoMOS U6, GPIO36 high)
//   "12 V on" (white wire, PC817 U7 -> GPIO37 LOW) and mains (pink wire, U8 -> GPIO42 LOW).
// The front-plate toggle button SW3 does the same pulses in hardware, also with the ESP32 off.
// Keep 12 V on (5.23, "ebl keep on", on by default): after a start the board switches the 12 V system on, and
// switches it on again when it went off (front button, panel, a short power cut). Not while the battery is low
// (the EBL cuts at 10.5 V: no fighting it), and an "ebl off" command pauses it until "ebl on" or a restart.
#include "devices.h"

static Debounce on12, mains;
static uint32_t pulseUntil = 0, confirmAt = 0;
static int8_t pulsePin = -1;
static int8_t wanted = -1;          // what the last pulse asked for (1 on, 0 off)
static String lastResult = "";
static bool keepOn = true;          // "ebl keep on|off", kept in flash
static bool keepPaused = false;     // "ebl off" was asked for: not switched back on until "ebl on" or a restart
static uint32_t offSince = 0;       // when the 12 V was last seen going off (0 = on)
static uint8_t keepFails = 0;       // ON pulses in a row after which the 12 V stayed off

static void pulse(bool on) {
  digitalWrite(PIN_EBL_ON, LOW);
  digitalWrite(PIN_EBL_OFF, LOW);
  pulsePin = on ? PIN_EBL_ON : PIN_EBL_OFF;
  digitalWrite(pulsePin, HIGH);
  pulseUntil = nonZero(millis() + EBL_PULSE_MS);
  confirmAt = nonZero(millis() + EBL_CONFIRM_MS);
  wanted = on;
  dlog("EBL: %s pulse", on ? "ON" : "OFF");
}

void ebl_begin() {
  if (!HAS_BOARD_IO) return;
  pinMode(PIN_EBL_ON, OUTPUT); digitalWrite(PIN_EBL_ON, LOW);
  pinMode(PIN_EBL_OFF, OUTPUT); digitalWrite(PIN_EBL_OFF, LOW);
  pinMode(PIN_EBL_12V, INPUT);      // 10 k pull-up on the board (R15)
  pinMode(PIN_EBL_MAINS, INPUT);    // R16
  on12.state = on12.cand = digitalRead(PIN_EBL_12V) == LOW;
  mains.state = mains.cand = digitalRead(PIN_EBL_MAINS) == LOW;
  prefs.begin("ebl", true); keepOn = prefs.getBool("keep", true); prefs.end();
  offSince = on12.state ? 0 : nonZero(millis() - EBL_KEEP_RETRY_MS + EBL_KEEP_START_MS);   // first try soon after the start
}

// keep 12 V on: may the board switch it on now?
static void keepPoll(uint32_t now) {
  if (on12.state) { offSince = 0; keepFails = 0; return; }
  if (!offSince) offSince = nonZero(now);
  if (!keepOn || keepPaused || pulseUntil || confirmAt || !used(P_EBL)) return;
  uint32_t wait = keepFails >= EBL_KEEP_TRIES ? EBL_KEEP_BACKOFF_MS : EBL_KEEP_RETRY_MS;
  if ((int32_t)(now - offSince) < (int32_t)wait) return;
  float v = power_volts();
  if (!isnan(v) && v < EBL_KEEP_MIN_V) return;          // the battery is low: the EBL may have cut it on purpose
  dlog("EBL: 12 V is off, switching it on (keep 12 V on)");
  if (keepFails < 255) keepFails++;
  offSince = nonZero(now);
  pulse(true);
}

void ebl_poll() {
  if (!HAS_BOARD_IO) return;
  uint32_t now = millis();
  if (pulseUntil && (int32_t)(now - pulseUntil) >= 0) { digitalWrite(pulsePin, LOW); pulseUntil = 0; }
  if (on12.update(digitalRead(PIN_EBL_12V) == LOW)) { dlog("EBL: 12 V %s", on12.state ? "on" : "off"); pi_notify(NOTIFY_IO); }
  if (mains.update(digitalRead(PIN_EBL_MAINS) == LOW)) { dlog("EBL: mains %s", mains.state ? "present" : "gone"); pi_notify(NOTIFY_IO); }
  if (confirmAt && (int32_t)(now - confirmAt) >= 0) {
    confirmAt = 0;
    pi_notify(NOTIFY_IO);
    bool ok = on12.state == (wanted == 1);
    lastResult = ok ? (wanted ? "on" : "off") : (wanted ? "ON pulse sent, but 12 V stayed off" : "OFF pulse sent, but 12 V stayed on");
    if (!ok) dlog("EBL: %s", lastResult.c_str());
    if (ok && wanted == 1) keepFails = 0;
  }
  keepPoll(now);
}

String ebl_json() {
  return "{\"on\":" + String(jb(on12.state)) + ",\"mains\":" + jb(mains.state) + ",\"busy\":" + jb(confirmAt != 0) +
         ",\"result\":\"" + jsonEsc(lastResult) +
         "\",\"keep\":" + jb(keepOn) + ",\"keep_paused\":" + jb(keepPaused) + ",\"used\":" + jb(used(P_EBL)) + "}";
}

const char *ebl_help() {
  return
    "EBL 119 (ST1):\n"
    "  ebl                 12 V on/off, mains\n"
    "  ebl on | off | toggle   switch the 12 V system (pulse like the panel buttons)\n"
    "  ebl keep on | off   keep 12 V on: switch it on after a start and when it went off\n";
}

bool ebl_cmd(const String &cmd, String &rest) {
  if (!HAS_BOARD_IO) {
    if (cmd == "ebl") { out->println("Not on the dev board (BOARD_DEVKIT 1)."); return true; }
    return false;
  }
  if (cmd != "ebl") return false;
  String a = rest; a.toLowerCase();
  if (a.startsWith("keep")) {
    String v = a.substring(4); v.trim();
    if (v != "on" && v != "off") { out->printf("keep 12 V on is %s (ebl keep on | off)", keepOn ? "on" : "off"); return true; }
    keepOn = v == "on";
    keepPaused = false;
    prefs.begin("ebl", false); prefs.putBool("keep", keepOn); prefs.end();
    pi_notify(NOTIFY_IO);
    out->printf("ok ebl keep %s", keepOn ? "on" : "off");
    return true;
  }
  if ((a == "on" || a == "off" || a == "toggle") && !used(P_EBL)) { out->print("error ebl: not used (use ebl on)"); return true; }
  if (a == "on" || a == "off" || a == "toggle") {
    if (pulseUntil) { out->print("error ebl: a pulse is running"); return true; }
    bool on = a == "toggle" ? !on12.state : a == "on";
    keepPaused = !on;               // switched off on purpose: keep 12 V on waits until "ebl on" or a restart
    if (on == on12.state && a != "toggle") { out->printf("ok ebl already %s", on ? "on" : "off"); return true; }
    pulse(on);
    out->printf("ok ebl %s", on ? "on" : "off");
    return true;
  }
  if (a.length()) { out->print("ebl on | off | toggle"); return true; }
  out->printf("EBL: 12 V %s, mains %s%s%s, keep 12 V on: %s\n", on12.state ? "on" : "off", mains.state ? "present" : "not present",
              lastResult.length() ? ", last switch: " : "", lastResult.c_str(),
              !keepOn ? "off" : keepPaused ? "paused (ebl off)" : "on");
  return true;
}
