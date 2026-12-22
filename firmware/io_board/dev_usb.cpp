// USB-C tablet charging: the IP6520 USB PD charger (U80) on the board, behind J2 in the front plate,
// fed from 12 V AUX through F7 and switched by Q80 (P-MOSFET) / Q81. GPIO41 high = charger on.
// GPIO3 reads its output (R130 100 k / R131 22 k): about 0 V while nothing charges, then 5 / 9 / 12 V.
//
// "usb on|off" is what the owner (or the Pi) wants; it is kept over a restart. The charger only
// runs while none of these rules holds (BENCH-TEST.md, "Firmware rules the hardware relies on"):
//   hot     the SHT40 or the ESP32 chip above USB_HOT_C (no airflow in the wall); on 10 °C lower
//   low     battery below the "usb low" voltage; on again above it + USB_LOW_HYST_V
//   ground  the battery reading dropped more than USB_GROUND_DROP_V within 2 s of switching on:
//           a missing or loose J5 ground. Latched until "usb reset" or a restart.
#include "devices.h"

static bool wanted = true;           // the setting
static bool active = false;          // the charger really on
static String block = "";            // "", "hot", "low battery", "ground", "paused"
static bool hot = false, lowBat = false, groundFault = false, paused = false;
static float lowV = USB_LOW_V;
static float vout = NAN;             // charger output, V
static float vBefore = NAN;          // battery just before switching on
static uint32_t onSince = 0;

static float readOut() {
  if (PIN_USB_VSENSE < 0) return NAN;
  float s = 0;
  for (int i = 0; i < 8; i++) s += analogReadMilliVolts(PIN_USB_VSENSE);
  return s / 8 / 1000.0f * USB_RATIO;
}

static void apply() {
  block = !used(P_USB) ? "not used" : paused ? "paused" : groundFault ? "ground" : hot ? "hot" : lowBat ? "low battery" : "";
  bool a = wanted && block.length() == 0;
  if (a && !active) { vBefore = power_volts(); onSince = millis(); }
  if (a != active) {
    active = a;
    digitalWrite(PIN_USB_EN, active ? HIGH : LOW);
    if (!paused) dlog("USB charger %s%s%s", active ? "on" : "off", block.length() ? ": " : "", block.c_str());
  }
}

void usb_pause(bool p) {
  if (!HAS_BOARD_IO) return;
  paused = p;
  apply();
}

void usb_begin() {
  if (!HAS_BOARD_IO) return;
  prefs.begin("io", true);
  wanted = prefs.getBool("usb", true);
  lowV = prefs.getFloat("usblow", USB_LOW_V);
  prefs.end();
  pinMode(PIN_USB_EN, OUTPUT);
  digitalWrite(PIN_USB_EN, LOW);
  pinMode(PIN_USB_VSENSE, INPUT);
  apply();
}

void usb_poll() {
  if (!HAS_BOARD_IO) return;
  static uint32_t last = 0;
  if (millis() - last < 1000) return;
  last = millis();
  float v = readOut();
  vout = isnan(vout) ? v : vout + 0.5f * (v - vout);

  float chip = temperatureRead(), room = climate_tempC();
  float t = isnan(room) ? chip : max(chip, room);
  bool h = t > USB_HOT_C ? true : t < USB_HOT_C - 10 ? false : hot;
  if (h != hot) { hot = h; dlog("USB charger: board %s (%.0f °C)", hot ? "too hot" : "cool again", t); }

  float b = power_volts();
  if (!isnan(b)) lowBat = b < lowV ? true : b > lowV + USB_LOW_HYST_V ? false : lowBat;

  // ground check: the first 2 s after switching on
  if (active && !isnan(vBefore) && millis() - onSince < 2500 && !isnan(b) && vBefore - b > USB_GROUND_DROP_V) {
    groundFault = true;
    dlog("USB charger off: battery reading fell %.2f V as it started - check the J5 ground", vBefore - b);
  }
  apply();
}

static const char *state() {
  if (!active) return wanted ? "blocked" : "off";
  return vout > 4.0f ? "charging" : "idle";
}

String usb_json() {
  return "{\"on\":" + String(jb(wanted)) + ",\"active\":" + jb(active) + ",\"state\":\"" + state() + "\",\"block\":\"" + block +
         "\",\"v\":" + jsonF(active ? vout : 0.0f, 1) + ",\"low_v\":" + jsonF(lowV) + ",\"used\":" + jb(used(P_USB)) + "}";
}

const char *usb_help() {
  return
    "USB-C tablet charger:\n"
    "  usb [on | off]      switch the charger (kept over a restart); shows its output voltage\n"
    "  usb low <volts>     switch off below this battery voltage (default 12.8, LiFePO4)\n"
    "  usb reset           clear a ground fault and try again\n";
}

bool usb_cmd(const String &cmd, String &rest) {
  if (!HAS_BOARD_IO) {
    if (cmd == "usb") { out->println("Not on the dev board (BOARD_DEVKIT 1)."); return true; }
    return false;
  }
  if (cmd != "usb") return false;
  String a, arg; splitWord(rest, a, arg); a.toLowerCase();
  if (a == "on" && !used(P_USB)) {
    out->print("error usb: not used (use usb on)");
  } else if (a == "on" || a == "off") {
    wanted = a == "on";
    prefs.begin("io", false); prefs.putBool("usb", wanted); prefs.end();
    apply();
    out->printf("ok usb %s", wanted ? "on" : "off");
    if (wanted && !active) out->printf(" (blocked: %s)", block.c_str());
  } else if (a == "reset") {
    groundFault = false;
    apply();
    out->printf("ok usb reset: %s", state());
  } else if (a == "low") {
    float v = arg.toFloat();
    if (v < 10.0f || v > 14.0f) { out->print("usb low <volts, 10..14>"); return true; }
    lowV = v;
    prefs.begin("io", false); prefs.putFloat("usblow", lowV); prefs.end();
    apply();
    out->printf("ok usb low %.1f V", lowV);
  } else if (a.length()) {
    out->print("usb on | off | low <volts> | reset");
  } else {
    out->printf("USB-C charger %s (%s)", wanted ? "on" : "off", state());
    if (active) out->printf(", output %.1f V", vout);
    if (block.length() && wanted) out->printf(", blocked: %s", block.c_str());
    out->printf(", off below %.1f V battery\n", lowV);
  }
  return true;
}
