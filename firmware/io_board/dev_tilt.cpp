// Tilt: LIS3DH on the board (I2C 0x18). Pitch (front up = +), roll (left side up = +), how much
// to raise each wheel to stand level, and movement.
// "tilt axes" says how the board sits in the van (which board axis points forward and which left);
// "tilt level" takes the current position as level (do it once on level ground).
// INT1 (GPIO47) is wired but not used: the sensor is read 10 times a second.
#include "devices.h"
#include <Wire.h>

#define LIS3DH_ADDR 0x18
static bool ok = false;
static float ax = NAN, ay = NAN, az = NAN;        // g, board axes, filtered
static float pitch = NAN, roll = NAN, pitch0 = 0, roll0 = 0;
static int8_t fwdAxis = 1, leftAxis = 2;          // +-1 = x, +-2 = y, +-3 = z
static uint16_t wheelbase = WHEELBASE_MM, track = TRACK_MM;
static uint32_t movedAt = 0;
static bool moving = false;

static bool wr(uint8_t reg, uint8_t v) {
  Wire.beginTransmission(LIS3DH_ADDR); Wire.write(reg); Wire.write(v);
  return Wire.endTransmission() == 0;
}

static int rd(uint8_t reg) {
  Wire.beginTransmission(LIS3DH_ADDR); Wire.write(reg);
  if (Wire.endTransmission(false) != 0 || Wire.requestFrom(LIS3DH_ADDR, 1) != 1) return -1;
  return Wire.read();
}

static bool init3dh() {
  if (rd(0x0F) != 0x33) return false;             // WHO_AM_I
  return wr(0x20, 0x37)                           // CTRL_REG1: 25 Hz, x/y/z on
      && wr(0x23, 0x88);                          // CTRL_REG4: block data update, high resolution, +-2 g
}

static bool readAxes(float &x, float &y, float &z) {
  Wire.beginTransmission(LIS3DH_ADDR); Wire.write(0x28 | 0x80);   // OUT_X_L, auto-increment
  if (Wire.endTransmission(false) != 0 || Wire.requestFrom(LIS3DH_ADDR, 6) != 6) return false;
  int16_t v[3];
  for (int i = 0; i < 3; i++) { uint8_t lo = Wire.read(), hi = Wire.read(); v[i] = (int16_t)((hi << 8) | lo); }
  x = (v[0] >> 4) / 1000.0f; y = (v[1] >> 4) / 1000.0f; z = (v[2] >> 4) / 1000.0f;   // 1 mg/digit
  return true;
}

static float axis(int8_t a) {
  float v = abs(a) == 1 ? ax : abs(a) == 2 ? ay : az;
  return a < 0 ? -v : v;
}

static void compute() {
  float f = axis(fwdAxis), l = axis(leftAxis);
  // up = forward x left
  int8_t fa = abs(fwdAxis), la = abs(leftAxis);
  float fv[3] = {0, 0, 0}, lv[3] = {0, 0, 0};
  fv[fa - 1] = fwdAxis > 0 ? 1 : -1; lv[la - 1] = leftAxis > 0 ? 1 : -1;
  float uv[3] = { fv[1] * lv[2] - fv[2] * lv[1], fv[2] * lv[0] - fv[0] * lv[2], fv[0] * lv[1] - fv[1] * lv[0] };
  float u = uv[0] * ax + uv[1] * ay + uv[2] * az;
  // at rest the sensor measures +1 g upwards: front up -> forward axis sees +g * sin(pitch)
  pitch = atan2f(f, sqrtf(l * l + u * u)) * 180.0f / PI - pitch0;
  roll = atan2f(l, sqrtf(f * f + u * u)) * 180.0f / PI - roll0;
}

// mm to raise each wheel (front left, front right, rear left, rear right) so the van stands level
static void raise(float r[4]) {
  float sp = sinf(pitch * PI / 180.0f), sr = sinf(roll * PI / 180.0f);
  float h[4] = { wheelbase / 2.0f * sp + track / 2.0f * sr, wheelbase / 2.0f * sp - track / 2.0f * sr,
                 -wheelbase / 2.0f * sp + track / 2.0f * sr, -wheelbase / 2.0f * sp - track / 2.0f * sr };
  float top = max(max(h[0], h[1]), max(h[2], h[3]));
  for (int i = 0; i < 4; i++) r[i] = top - h[i];
}

static float maxRaise() {
  if (!ok || isnan(pitch)) return NAN;
  float r[4]; raise(r);
  return max(max(r[0], r[1]), max(r[2], r[3]));
}

void tilt_begin() {
  if (!HAS_BOARD_IO) return;
  prefs.begin("tilt", true);
  pitch0 = prefs.getFloat("p0", 0); roll0 = prefs.getFloat("r0", 0);
  fwdAxis = prefs.getChar("fa", 1); leftAxis = prefs.getChar("la", 2);
  wheelbase = prefs.getUShort("wb", WHEELBASE_MM); track = prefs.getUShort("tr", TRACK_MM);
  prefs.end();
  if (abs(fwdAxis) < 1 || abs(fwdAxis) > 3 || abs(leftAxis) < 1 || abs(leftAxis) > 3 || abs(fwdAxis) == abs(leftAxis)) { fwdAxis = 1; leftAxis = 2; }
  pinMode(PIN_TILT_INT, INPUT);
  ok = init3dh();
  if (!ok) Serial.println("LIS3DH not found (I2C 0x18).");
}

void tilt_poll() {
  if (!HAS_BOARD_IO) return;
  static uint32_t last = 0, retry = 0;
  static uint8_t fails = 0;
  uint32_t now = millis();
  if (!ok) {
    if (now - retry > 30000) { retry = now; if ((ok = init3dh())) dlog("LIS3DH found"); }
    return;
  }
  if (now - last < TILT_PERIOD_MS) return;
  last = now;
  float x, y, z;
  if (!readAxes(x, y, z)) { if (++fails > 10) { ok = false; dlog("LIS3DH not answering"); } return; }
  fails = 0;
  if (isnan(ax)) { ax = x; ay = y; az = z; }
  float d = fabsf(x - ax) + fabsf(y - ay) + fabsf(z - az);
  if (d * 1000.0f > MOVE_THRESHOLD_MG) movedAt = nonZero(now);
  const float a = 0.1f;                              // ~1 s smoothing for the angles
  ax += a * (x - ax); ay += a * (y - ay); az += a * (z - az);
  compute();
  bool m = movedAt && now - movedAt < MOVE_HOLD_MS;
  if (m != moving) { moving = m; dlog("tilt: %s", moving ? "moving" : "still"); }
}

String tilt_json() {
  float r[4] = { NAN, NAN, NAN, NAN };
  if (ok && !isnan(pitch)) raise(r);
  return "{\"ok\":" + String(jb(ok)) + ",\"pitch\":" + jsonF(ok ? pitch : NAN) + ",\"roll\":" + jsonF(ok ? roll : NAN) +
         ",\"moving\":" + jb(moving) + ",\"raise\":" + jsonF(maxRaise(), 0) +
         ",\"wheels\":[" + jsonF(r[0], 0) + "," + jsonF(r[1], 0) + "," + jsonF(r[2], 0) + "," + jsonF(r[3], 0) + "]" +
         ",\"wb\":" + String(wheelbase) + ",\"track\":" + String(track) + "}";
}

const char *tilt_help() {
  return
    "Tilt (LIS3DH):\n"
    "  tilt                pitch, roll, how much to raise each wheel\n"
    "  tilt level          the van stands level now: take this as zero\n"
    "  tilt axes <fwd> <left>   board axes pointing forward / left: +x -x +y -y +z -z (default +x +y)\n"
    "  tilt wheelbase <mm> [<track mm>]\n";
}

static int8_t parseAxis(String s) {
  s.toLowerCase();
  if (s.length() != 2 || (s[0] != '+' && s[0] != '-') || s[1] < 'x' || s[1] > 'z') return 0;
  return (s[1] - 'x' + 1) * (s[0] == '-' ? -1 : 1);
}
static String axisName(int8_t a) { return String(a < 0 ? "-" : "+") + (char)('x' + abs(a) - 1); }

bool tilt_cmd(const String &cmd, String &rest) {
  if (!HAS_BOARD_IO) {
    if (cmd == "tilt") { out->println("Not on the dev board (BOARD_DEVKIT 1)."); return true; }
    return false;
  }
  if (cmd != "tilt") return false;
  String sub, arg; splitWord(rest, sub, arg); sub.toLowerCase();
  if (sub == "level") {
    if (!ok) { out->print("error tilt: LIS3DH not found"); return true; }
    pitch0 += pitch; roll0 += roll;
    prefs.begin("tilt", false); prefs.putFloat("p0", pitch0); prefs.putFloat("r0", roll0); prefs.end();
    compute();
    out->print("ok tilt level: this position is level now");
  } else if (sub == "axes") {
    String a, b; splitWord(arg, a, b);
    int8_t f = parseAxis(a), l = parseAxis(b);
    if (!f || !l || abs(f) == abs(l)) { out->print("tilt axes <fwd> <left>, e.g. tilt axes +x +y   (now " + axisName(fwdAxis) + " " + axisName(leftAxis) + ")"); return true; }
    fwdAxis = f; leftAxis = l; pitch0 = roll0 = 0;
    prefs.begin("tilt", false); prefs.putChar("fa", f); prefs.putChar("la", l); prefs.putFloat("p0", 0); prefs.putFloat("r0", 0); prefs.end();
    out->print("ok tilt axes " + axisName(f) + " " + axisName(l) + " (level reset: run tilt level on level ground)");
  } else if (sub == "wheelbase") {
    String a, b; splitWord(arg, a, b);
    int w = a.toInt(), t = b.length() ? b.toInt() : track;
    if (w < 1000 || w > 8000 || t < 1000 || t > 3000) { out->printf("tilt wheelbase <1000..8000 mm> [<track 1000..3000 mm>]   (now %u / %u)", wheelbase, track); return true; }
    wheelbase = w; track = t;
    prefs.begin("tilt", false); prefs.putUShort("wb", wheelbase); prefs.putUShort("tr", track); prefs.end();
    out->printf("ok tilt wheelbase %u mm, track %u mm", wheelbase, track);
  } else {
    if (!ok) { out->println("LIS3DH not found (I2C 0x18)."); return true; }
    float r[4]; raise(r);
    out->printf("Pitch %.1f deg (front %s), roll %.1f deg (left %s)%s\n", pitch, pitch >= 0 ? "up" : "down", roll, roll >= 0 ? "up" : "down",
                moving ? ", MOVING" : "");
    out->printf("Raise: front left %.0f mm, front right %.0f mm, rear left %.0f mm, rear right %.0f mm\n", r[0], r[1], r[2], r[3]);
    out->printf("Axes fwd %s left %s, wheelbase %u mm, track %u mm\n", axisName(fwdAxis).c_str(), axisName(leftAxis).c_str(), wheelbase, track);
  }
  return true;
}
