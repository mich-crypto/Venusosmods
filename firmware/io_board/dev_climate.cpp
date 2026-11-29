// Room climate: SHT40 on the board (I2C 0x44), behind the vent slot in the front plate.
// Temperature, humidity, dew point. Also temperature 2 of the Bluetooth broadcast.
#include "devices.h"
#include <Wire.h>

#define SHT40_ADDR 0x44
static float tC = NAN, rh = NAN, offsetC = CLIMATE_OFFSET_C;
static bool ok = false;
static uint8_t fails = 0;
static String name;

static uint8_t crc8(const uint8_t *d, int n) {      // Sensirion: poly 0x31, init 0xFF
  uint8_t c = 0xFF;
  for (int i = 0; i < n; i++) { c ^= d[i]; for (int b = 0; b < 8; b++) c = c & 0x80 ? (c << 1) ^ 0x31 : c << 1; }
  return c;
}

static bool startMeasure() {
  Wire.beginTransmission(SHT40_ADDR);
  Wire.write(0xFD);                                  // high precision, about 9 ms
  return Wire.endTransmission() == 0;
}

static bool readMeasure() {
  uint8_t d[6];
  if (Wire.requestFrom(SHT40_ADDR, 6) != 6) return false;
  for (int i = 0; i < 6; i++) d[i] = Wire.read();
  if (crc8(d, 2) != d[2] || crc8(d + 3, 2) != d[5]) return false;
  uint16_t rt = (d[0] << 8) | d[1], rr = (d[3] << 8) | d[4];
  tC = -45.0f + 175.0f * rt / 65535.0f + offsetC;
  rh = constrain(-6.0f + 125.0f * rr / 65535.0f, 0.0f, 100.0f);
  return true;
}

static float dewPoint() {                             // Magnus formula
  if (isnan(tC) || isnan(rh) || rh <= 0) return NAN;
  float g = logf(rh / 100.0f) + 17.62f * tC / (243.12f + tC);
  return 243.12f * g / (17.62f - g);
}

float climate_tempC() { return ok ? tC : NAN; }
bool climate_ok() { return ok; }
String climate_name() { return name; }
bool climate_setName(String n) {
  if (!cleanName(n)) return false;
  name = n;
  prefs.begin("climate", false); prefs.putString("name", n); prefs.end();
  return true;
}

void climate_begin() {
  if (!HAS_BOARD_IO) return;
  Wire.begin(PIN_SDA, PIN_SCL, 100000);
  prefs.begin("climate", true);
  offsetC = prefs.getFloat("off", CLIMATE_OFFSET_C);
  name = prefs.getString("name", "Living area");
  prefs.end();
  if (startMeasure()) { delay(10); ok = readMeasure(); }
  if (!ok) Serial.println("SHT40 not found (I2C 0x44).");
}

void climate_poll() {
  if (!HAS_BOARD_IO) return;
  static uint32_t last = 0;
  static bool waiting = false;
  uint32_t now = millis();
  if (waiting && now - last >= 12) {
    waiting = false;
    if (readMeasure()) {
      if (!ok) dlog("SHT40 found: %.1f C, %.0f %%", tC, rh);
      ok = true; fails = 0;
    } else if (++fails >= 3 && ok) {
      ok = false; tC = rh = NAN;
      dlog("SHT40 not answering");
    }
  }
  if (!waiting && now - last >= CLIMATE_PERIOD_MS) {
    last = now;
    waiting = startMeasure();
    if (!waiting && ++fails >= 3 && ok) { ok = false; tC = rh = NAN; dlog("SHT40 not answering"); }
  }
}

String climate_json() {
  return "{\"ok\":" + String(jb(ok)) + ",\"c\":" + jsonF(climate_tempC(), 2) + ",\"rh\":" + jsonF(ok ? rh : NAN) +
         ",\"dew\":" + jsonF(ok ? dewPoint() : NAN) + ",\"off\":" + jsonF(offsetC) + ",\"name\":\"" + jsonEsc(name) + "\"}";
}

const char *climate_help() {
  return
    "Climate (SHT40 on the board):\n"
    "  climate             temperature, humidity, dew point\n"
    "  climate offset <C>  correction added to the temperature (board warms the sensor a little)\n";
}

bool climate_cmd(const String &cmd, String &rest) {
  if (!HAS_BOARD_IO) {
    if (cmd == "climate") { out->println("Not on the dev board (BOARD_DEVKIT 1)."); return true; }
    return false;
  }
  if (cmd != "climate") return false;
  String sub, arg; splitWord(rest, sub, arg);
  if (sub == "offset") {
    float v = arg.toFloat();
    if (!arg.length() || v < -10 || v > 10) { out->printf("climate offset <-10..10 C>   (now %.1f)\n", offsetC); return true; }
    tC += v - offsetC;
    offsetC = v;
    prefs.begin("climate", false); prefs.putFloat("off", offsetC); prefs.end();
    out->printf("ok climate offset %.1f C\n", offsetC);
    return true;
  }
  if (!ok) { out->println("SHT40 not found (I2C 0x44)."); return true; }
  out->printf("%s: %.1f C, %.0f %% humidity, dew point %.1f C (offset %.1f C)\n", name.c_str(), tC, rh, dewPoint(), offsetC);
  return true;
}
