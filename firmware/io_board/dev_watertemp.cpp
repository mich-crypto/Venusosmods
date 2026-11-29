// Water temperature: DS18B20 probe at the tank, on ST2 grey (GPIO5, 4.7 k pull-up on the board).
// Temperature slot 1 = this probe; slot 2 = the SHT40 on the board (dev_climate), as the old probe 2.
#include "devices.h"
#include <OneWire.h>
#include <DallasTemperature.h>

static OneWire oneWire(PIN_ONEWIRE);
static DallasTemperature ds(&oneWire);
static float waterC = NAN;
static uint8_t addr[8];
static bool present = false;
static uint8_t fails = 0;
static String name;

static String addrHex(const uint8_t *a) {
  char b[24];
  snprintf(b, sizeof b, "%02X%02X%02X%02X%02X%02X%02X%02X", a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]);
  return String(b);
}
// NVS keys are at most 15 characters: "t" + the 7 bytes after the family code (as 4.17)
static String nameKey(const uint8_t *a) { return "t" + addrHex(a).substring(2); }

static void loadName() {
  name = "";
  if (present) { prefs.begin("temps", true); name = prefs.getString(nameKey(addr).c_str(), ""); prefs.end(); }
  if (!name.length()) name = "Water temperature";
}

static bool findProbe() {
  ds.begin();
  uint8_t a[8];
  bool was = present;
  present = ds.getDeviceCount() > 0 && ds.getAddress(a, 0);
  if (present) {
    bool changed = memcmp(a, addr, 8) != 0;
    memcpy(addr, a, 8);
    ds.setResolution(11);                 // 0.125 C, 375 ms
    ds.setWaitForConversion(false);
    if (changed || !was) { loadName(); dlog("water temperature probe found: %s", addrHex(addr).c_str()); }
  } else if (was) {
    dlog("water temperature probe lost");
  }
  return present;
}

float temp_c(uint8_t i) { return i == 0 ? waterC : i == 1 ? climate_tempC() : NAN; }
bool temp_present(uint8_t i) { return i == 0 ? present : i == 1 ? climate_ok() : false; }
String temp_name(uint8_t i) { return i == 0 ? name : i == 1 ? climate_name() : String(); }

bool temp_setName(uint8_t i, String n) {
  if (!cleanName(n)) return false;
  if (i == 1) return climate_setName(n);
  if (i != 0 || !present) return false;
  prefs.begin("temps", false); prefs.putString(nameKey(addr).c_str(), n); prefs.end();
  name = n;
  return true;
}

String temps_json() {
  String j = "[";
  bool first = true;
  if (present) {
    j += "{\"n\":1,\"pin\":" + String(PIN_ONEWIRE) + ",\"name\":\"" + jsonEsc(name) + "\",\"addr\":\"" + addrHex(addr) + "\",\"c\":" + jsonF(waterC, 2) + "}";
    first = false;
  }
  if (climate_ok()) {
    if (!first) j += ',';
    j += "{\"n\":2,\"pin\":" + String(PIN_SDA) + ",\"name\":\"" + jsonEsc(climate_name()) + "\",\"addr\":\"SHT40\",\"c\":" + jsonF(climate_tempC(), 2) + "}";
  }
  return j + "]";
}

void watertemp_begin() {
  pinMode(PIN_ONEWIRE, INPUT_PULLUP);
  findProbe();
  loadName();
  if (present) ds.requestTemperatures();
}

void watertemp_poll() {
  static uint32_t last = 0, lastSearch = 0;
  static bool pending = false;
  uint32_t now = millis();
  if (now - last < TREND_PERIOD_MS) return;
  last = now;
  if ((!present || (isnan(waterC) && fails >= TEMP_MAX_FAILS)) && now - lastSearch > 30000) {
    lastSearch = now;
    findProbe();
    pending = false;
  }
  if (!present) { waterC = NAN; return; }
  if (pending) {
    float t = ds.getTempC(addr);           // checks the CRC; DEVICE_DISCONNECTED_C when missing
    bool bad = t == DEVICE_DISCONNECTED_C || t < -55.0f || t > 125.0f;
    if (t == 85.0f && (isnan(waterC) || fabsf(waterC - 85.0f) > 5.0f)) bad = true;   // power-on value
    if (!bad) { waterC = t; fails = 0; }
    else if (++fails >= TEMP_MAX_FAILS) waterC = NAN;
  }
  ds.requestTemperatures();
  pending = true;
}

String watertemp_json() {
  return "{\"present\":" + String(jb(present)) + ",\"c\":" + jsonF(waterC, 2) + ",\"name\":\"" + jsonEsc(name) + "\"}";
}

const char *watertemp_help() {
  return
    "Temperatures:\n"
    "  temps               list the temperatures (1 water probe, 2 SHT40 on the board)\n"
    "  name <1|2> <text>   name temperature 1 or 2\n";
}

bool watertemp_cmd(const String &cmd, String &rest) {
  if (cmd == "temps") {
    for (uint8_t i = 0; i < MAX_TEMPS; i++) {
      if (!temp_present(i)) { out->printf("  %u  (%s not found)\n", i + 1, i ? "SHT40" : "water probe"); continue; }
      out->printf("  %u  %-24s %6.2f C  %s\n", i + 1, temp_name(i).c_str(), temp_c(i),
                  i == 0 ? ("GPIO" + String(PIN_ONEWIRE) + "  address " + addrHex(addr)).c_str() : "SHT40 (I2C 0x44)");
    }
  } else if (cmd == "name") {
    String num, txt; splitWord(rest, num, txt);
    int i = num.toInt();
    if (i < 1 || i > MAX_TEMPS || !temp_setName(i - 1, txt))
      out->printf("Usage: name <1..%u> <text up to 32 characters> (the sensor must be found)\n", (unsigned)MAX_TEMPS);
    else
      out->printf("Temperature %d is now '%s'.\n", i, temp_name(i - 1).c_str());
  } else {
    return false;
  }
  return true;
}
