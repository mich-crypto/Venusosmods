// Leisure battery voltage, from the EBL cable's blue wire (ST1 pin 6) through 100 k / 22 k + 100 nF
// to GPIO10. Measured before the 0.5 A PTC and the diode, so it is the EBL's +12 V itself.
#include "devices.h"

static float volts = NAN;
// Calibration: reading = raw * gain + offset. "vbat cal <V>" adds a point (the last two are kept):
// one point (or two closer than 1 V) only scales; two points 1 V or more apart give gain and
// offset (BENCH-TEST.md: 11.0 V and 14.0 V). The charger is paused for each point.
static float gain = 1.0f, offset = 0.0f;
static float pRaw[2] = {NAN, NAN}, pReal[2] = {NAN, NAN};
static bool low = false;

float power_volts() { return volts; }

static float readRaw() {
  float s = 0;
  for (int i = 0; i < 16; i++) s += analogReadMilliVolts(PIN_VBAT);
  return s / 16 / 1000.0f * VBAT_RATIO;
}
static float readVolts() { return readRaw() * gain + offset; }

static bool solve(float &g, float &o) {          // from the stored points
  if (isnan(pRaw[0])) { g = 1.0f; o = 0.0f; return true; }
  if (isnan(pRaw[1]) || fabsf(pRaw[1] - pRaw[0]) < 1.0f) {
    int k = isnan(pRaw[1]) ? 0 : 1;
    g = pReal[k] / pRaw[k]; o = 0.0f;
  } else {
    g = (pReal[1] - pReal[0]) / (pRaw[1] - pRaw[0]);
    o = pReal[0] - g * pRaw[0];
  }
  return g > 0.8f && g < 1.2f && fabsf(o) < 1.5f;
}

static void save() {
  prefs.begin("io", false);
  prefs.putFloat("vr0", pRaw[0]); prefs.putFloat("vt0", pReal[0]);
  prefs.putFloat("vr1", pRaw[1]); prefs.putFloat("vt1", pReal[1]);
  prefs.remove("vcal");
  prefs.end();
}

void power_begin() {
  if (!HAS_BOARD_IO) return;
  pinMode(PIN_VBAT, INPUT);
  prefs.begin("io", true);
  float old = prefs.getFloat("vcal", NAN);                  // firmware up to 5.7: one factor
  pRaw[0] = prefs.getFloat("vr0", NAN); pReal[0] = prefs.getFloat("vt0", NAN);
  pRaw[1] = prefs.getFloat("vr1", NAN); pReal[1] = prefs.getFloat("vt1", NAN);
  prefs.end();
  if (isnan(pRaw[0]) && !isnan(old) && old > 0.8f && old < 1.2f) { pRaw[0] = 12.0f; pReal[0] = 12.0f * old; }
  if (!solve(gain, offset)) { gain = 1.0f; offset = 0.0f; }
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
  int pts = isnan(pRaw[0]) ? 0 : isnan(pRaw[1]) ? 1 : 2;
  return "{\"v\":" + jsonF(volts, 2) + ",\"low\":" + jb(low) + ",\"low_v\":" + jsonF(VBAT_LOW_V) + ",\"cal\":" + jsonF(gain, 4) +
         ",\"off\":" + jsonF(offset, 3) + ",\"pts\":" + String(pts) + "}";
}

const char *power_help() {
  return
    "Battery voltage (ST1 blue wire):\n"
    "  vbat                battery voltage\n"
    "  vbat cal <volts>    the voltage a meter shows now (do it at two voltages, e.g. 11.0 and 14.0 V,\n"
    "                      for gain and offset; the last two points are kept);  vbat cal reset\n";
}

bool power_cmd(const String &cmd, String &rest) {
  if (!HAS_BOARD_IO) {
    if (cmd == "vbat") { out->println("Not on the dev board (BOARD_DEVKIT 1)."); return true; }
    return false;
  }
  if (cmd != "vbat") return false;
  String sub, arg; splitWord(rest, sub, arg);
  if (sub == "cal") {
    if (arg == "reset") {
      pRaw[0] = pRaw[1] = pReal[0] = pReal[1] = NAN;
    } else {
      float real = arg.toFloat();
      if (real < 8 || real > 17) { out->println("vbat cal <volts measured with a meter, 8..17> | vbat cal reset"); return true; }
      usb_pause(true); delay(1500);                         // no charger current through the ground
      float raw = readRaw();
      usb_pause(false);
      if (raw < 1) { out->println("error vbat cal: no voltage on ST1 pin 6 (blue)"); return true; }
      float r0 = pRaw[0], t0 = pReal[0], r1 = pRaw[1], t1 = pReal[1];
      if (!isnan(pRaw[0])) { pRaw[1] = raw; pReal[1] = real; if (!isnan(r1)) { pRaw[0] = r1; pReal[0] = t1; } }
      else { pRaw[0] = raw; pReal[0] = real; }
      float g, o;
      if (!solve(g, o)) {
        pRaw[0] = r0; pReal[0] = t0; pRaw[1] = r1; pReal[1] = t1;
        out->printf("error vbat cal: gain %.3f, offset %.2f V is too far off - check the wiring and the meter\n", g, o);
        return true;
      }
    }
    solve(gain, offset);
    save();
    volts = readVolts();
    out->printf("ok vbat cal: gain %.4f, offset %+.3f V (%d point%s): %.2f V\n", gain, offset,
                isnan(pRaw[0]) ? 0 : isnan(pRaw[1]) ? 1 : 2, isnan(pRaw[1]) ? "" : "s", volts);
    return true;
  }
  out->printf("Battery %.2f V%s (warning below %.1f V)\n", volts, low ? " LOW" : "", VBAT_LOW_V);
  return true;
}
