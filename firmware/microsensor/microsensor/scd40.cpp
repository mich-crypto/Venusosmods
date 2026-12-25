// Sensirion SCD40 on I2C (SDA GPIO3, SCL GPIO4, 0x62): CO2, temperature, humidity.
// Commands are 16-bit words; every data word has a CRC-8 (polynomial 0x31, start 0xFF).
#include "common.h"
#include <Wire.h>

static float co2 = NAN, temp = NAN, rh = NAN;
static Co2Level level = CO2_NONE;
static uint32_t lastRead = 0, lastTry = 0, startedAt = 0;
static bool measuring = false;
static String lastErr, serial;

static uint8_t crc8(const uint8_t *d, int n) {
  uint8_t c = 0xFF;
  for (int i = 0; i < n; i++) {
    c ^= d[i];
    for (int b = 0; b < 8; b++) c = c & 0x80 ? (uint8_t)((c << 1) ^ 0x31) : (uint8_t)(c << 1);
  }
  return c;
}

static int pressureHpa = 0, altitudeM = -9999;   // from Venus OS; 0 = not known (the sensor assumes 1013 hPa)

static bool cmd(uint16_t c) {
  Wire.beginTransmission(SCD40_ADDR);
  Wire.write(c >> 8); Wire.write(c & 0xFF);
  return Wire.endTransmission() == 0;
}

static bool cmdArg(uint16_t c, uint16_t arg) {
  uint8_t a[2] = {(uint8_t)(arg >> 8), (uint8_t)(arg & 0xFF)};
  Wire.beginTransmission(SCD40_ADDR);
  Wire.write(c >> 8); Wire.write(c & 0xFF);
  Wire.write(a, 2); Wire.write(crc8(a, 2));
  return Wire.endTransmission() == 0;
}

static bool readWords(uint16_t *w, int n) {
  if (Wire.requestFrom((uint8_t)SCD40_ADDR, (uint8_t)(n * 3)) != n * 3) return false;
  for (int i = 0; i < n; i++) {
    uint8_t b[3];
    for (int k = 0; k < 3; k++) b[k] = Wire.read();
    if (crc8(b, 2) != b[2]) return false;
    w[i] = (uint16_t)(b[0] << 8 | b[1]);
  }
  return true;
}

static void stop() { cmd(0x3F86); delay(500); measuring = false; }

static void start() {
  // low-power periodic: a value every 30 s, little self-heating; periodic: every 5 s, warmer (higher offset)
  measuring = cmd(cfg.scdEvery == "5" ? 0x21B1 : 0x21AC);
  startedAt = millis();
  if (!measuring) lastErr = "start measurement failed";
}

void scd_applyConfig() {
  stop();
  cmdArg(0x241D, (uint16_t)(cfg.tOffset * 65535.0f / 175.0f + 0.5f)); delay(2);   // temperature offset
  cmdArg(0x2416, cfg.asc ? 1 : 0); delay(2);                                      // self-calibration
  start();
  if (pressureHpa) cmdArg(0xE000, (uint16_t)pressureHpa);                   // pressure survives the restart only if sent again
  dlog("SCD40: offset %.1f C, ASC %s, every %s s", cfg.tOffset, cfg.asc ? "on" : "off", cfg.scdEvery == "5" ? "5" : "30");
}

void scd_begin() {
  Wire.begin(AIR_PIN_SDA, AIR_PIN_SCL, 100000);
  stop();                              // it may still be measuring from before an ESP restart
  uint16_t w[3];
  if (cmd(0x3682) && (delay(1), readWords(w, 3)))
    serial = hex32(((uint32_t)w[0] << 16) | w[1]) + String(w[2], HEX);
  scd_applyConfig();
}

void scd_poll() {
  uint32_t now = millis();
  if (!measuring) { if (now - lastTry > 10000) { lastTry = now; start(); } return; }
  if (now - lastTry < 1000) return;
  lastTry = now;
  uint16_t ready;
  if (!cmd(0xE4B8) || (delay(1), !readWords(&ready, 1))) { lastErr = "no answer"; return; }
  if ((ready & 0x07FF) == 0) return;
  uint16_t w[3];
  if (!cmd(0xEC05) || (delay(1), !readWords(w, 3))) { lastErr = "read failed"; return; }
  if (w[0] == 0) return;                   // the first value after a start can be 0
  co2 = w[0];
  temp = -45.0f + 175.0f * w[1] / 65535.0f;
  rh = 100.0f * w[2] / 65535.0f;
  lastRead = now;
  lastErr = "";
  hist_air((int)co2, temp, rh);
  Co2Level l = co2Level((int)co2, cfg.co2Warn, cfg.co2Bad, level);
  if (l != level) {
    if (level != CO2_NONE && cfg.useCo2) link_event("co2", co2LevelName(l));
    level = l;
  }
}

String scd_frc(int ppm) {
  if (ppm < 400 || ppm > 2000) return "reference between 400 and 2000 ppm";
  if (!lastRead || millis() - startedAt < 180000) return "let it measure for 3 minutes in fresh air first";
  stop();
  bool ok = cmdArg(0x362F, (uint16_t)ppm);
  delay(400);
  uint16_t corr = 0xFFFF;
  if (ok) ok = readWords(&corr, 1);
  start();
  if (!ok || corr == 0xFFFF) return "the sensor refused the calibration";
  dlog("SCD40: calibrated to %d ppm (correction %d ppm)", ppm, (int)corr - 0x8000);
  return "";
}

bool scd_fault() { return !lastRead ? millis() > 90000 : millis() - lastRead > 120000UL; }

// The van's altitude from Venus OS (GPS), sent with every poll: the SCD40 gets the matching air pressure.
// set_ambient_pressure (0xE000) may be sent while it measures. Only when it changes by 2 hPa or more (~15 m).
void scd_setAltitude(int m) {
  if (m < -500 || m > 9000) return;
  int p = pressureHpaAt(m);
  if (pressureHpa && abs(p - pressureHpa) < 2) return;
  if (!measuring || !cmdArg(0xE000, (uint16_t)p)) return;
  if (!pressureHpa || abs(p - pressureHpa) >= 20) dlog("SCD40: altitude %d m from Venus OS, pressure %d hPa", m, p);
  pressureHpa = p;
  altitudeM = m;
}
Co2Level scd_level() { return scd_fault() ? CO2_NONE : level; }
int scd_co2() { return scd_fault() || isnan(co2) ? 0 : (int)co2; }
bool scd_reading(int &c, float &t, float &h) {
  if (scd_fault() || !lastRead || isnan(co2)) return false;
  c = (int)co2; t = temp; h = rh;
  return true;
}

String scd_json() {
  bool ok = !scd_fault() && lastRead;
  String j = "\"air\":{\"ok\":" + String(jb(ok));
  j += ",\"co2\":" + (ok ? String((int)co2) : String("null"));
  j += ",\"t\":" + (ok ? jsonF(temp, 1) : String("null"));
  j += ",\"rh\":" + (ok ? jsonF(rh, 0) : String("null"));
  j += ",\"level\":\"" + String(co2LevelName(scd_level())) + "\"";
  j += ",\"age_s\":" + String(lastRead ? (long)((millis() - lastRead) / 1000) : -1L);
  j += ",\"alt\":" + (pressureHpa ? String(altitudeM) : String("null")) + ",\"hpa\":" + (pressureHpa ? String(pressureHpa) : String("null"));
  j += ",\"serial\":\"" + serial + "\",\"err\":\"" + jsonEsc(lastErr) + "\"}";
  return j;
}
