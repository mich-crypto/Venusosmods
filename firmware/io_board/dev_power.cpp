// Leisure battery voltage, from the EBL cable's blue wire (ST1 pin 6) through 100 k / 22 k + 100 nF
// to GPIO10. Measured before the 0.5 A PTC and the diode, so it is the EBL's +12 V itself.
#include "devices.h"

static float volts = NAN;
static float cal = 1.0f;             // "vbat cal <real V>" makes the reading match a meter
static bool low = false;

float power_volts() { return volts; }

static float readVolts() {
  float s = 0;
  for (int i = 0; i < 16; i++) s += analogReadMilliVolts(PIN_VBAT);
  return s / 16 / 1000.0f * VBAT_RATIO * cal;
}

void power_begin() {
  if (!HAS_BOARD_IO) return;
  pinMode(PIN_VBAT, INPUT);
  prefs.begin("io", true);
  cal = prefs.getFloat("vcal", 1.0f);
  prefs.end();
  if (cal < 0.8f || cal > 1.2f) cal = 1.0f;
  volts = readVolts();
}

void power_poll() {
  if (!HAS_BOARD_IO) return;
  static uint32_t last = 0;
  if (millis() - last < VBAT_PERIOD_MS) return;
  last = millis();
  float v = readVolts();
  volts = isnan(volts) ? v : volts + 0.3f * (v - volts);
  bool l = volts < VBAT_LOW_V ? true : volts > VBAT_LOW_V + 0.3f ? false : low;   // 0.3 V hysteresis
  if (l != low) { low = l; dlog("battery %s: %.2f V", low ? "LOW" : "ok again", volts); }
}

String power_json() {
  return "{\"v\":" + jsonF(volts, 2) + ",\"low\":" + jb(low) + ",\"low_v\":" + jsonF(VBAT_LOW_V) + ",\"cal\":" + jsonF(cal, 4) + "}";
}

const char *power_help() {
  return
    "Battery voltage (ST1 blue wire):\n"
    "  vbat                battery voltage\n"
    "  vbat cal <volts>    the voltage a meter shows now: corrects the reading;  vbat cal reset\n";
}

bool power_cmd(const String &cmd, String &rest) {
  if (!HAS_BOARD_IO) {
    if (cmd == "vbat") { out->println("Not on the dev board (BOARD_DEVKIT 1)."); return true; }
    return false;
  }
  if (cmd != "vbat") return false;
  String sub, arg; splitWord(rest, sub, arg);
  if (sub == "cal") {
    float c = cal;
    if (arg == "reset") c = 1.0f;
    else {
      float real = arg.toFloat(), raw = readVolts() / cal;
      if (real < 8 || real > 17 || raw < 1) { out->println("vbat cal <volts measured with a meter, 8..17> | vbat cal reset"); return true; }
      c = real / raw;
      if (c < 0.8f || c > 1.2f) { out->printf("error vbat cal: %.3f is more than 20 %% off - check the wiring\n", c); return true; }
    }
    cal = c;
    prefs.begin("io", false); prefs.putFloat("vcal", cal); prefs.end();
    volts = readVolts();
    out->printf("ok vbat cal %.4f: %.2f V\n", cal, volts);
    return true;
  }
  out->printf("Battery %.2f V%s (warning below %.1f V)\n", volts, low ? " LOW" : "", VBAT_LOW_V);
  return true;
}
