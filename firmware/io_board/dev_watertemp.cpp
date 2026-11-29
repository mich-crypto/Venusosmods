// Water temperature: DS18B20 probes.
//   I/O board:  probe 1 at the tank on ST2 grey (GPIO5, 4.7 k on the board); temperature 2 is the
//               SHT40 on the board (dev_climate).
//   dev board:  probe 1 on GPIO5, probe 2 on GPIO6 (PIN_ONEWIRE2), each with its own 4.7 k.
// A probe's name is stored with its address, so it stays with the probe.
#include "devices.h"
#include <OneWire.h>
#include <DallasTemperature.h>

struct Probe {
  int8_t pin;
  OneWire wire;
  DallasTemperature ds;
  float c = NAN;
  uint8_t addr[8] = { 0 };
  bool present = false, pending = false;
  uint8_t fails = 0;
  uint32_t lastSearch = 0;
  String name;
  Probe(int8_t p) : pin(p), wire(p < 0 ? 0 : p), ds(&wire) {}
};

static Probe probe1(PIN_ONEWIRE);
#if PIN_ONEWIRE2 >= 0
static Probe probe2(PIN_ONEWIRE2);
static Probe *probes[] = { &probe1, &probe2 };
#else
static Probe *probes[] = { &probe1 };
#endif
static const uint8_t PROBES = sizeof(probes) / sizeof(probes[0]);

static String addrHex(const uint8_t *a) {
  char b[24];
  snprintf(b, sizeof b, "%02X%02X%02X%02X%02X%02X%02X%02X", a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]);
  return String(b);
}
// NVS keys are at most 15 characters: "t" + the 7 bytes after the family code
static String nameKey(const uint8_t *a) { return "t" + addrHex(a).substring(2); }

static void loadName(Probe &p, uint8_t n) {
  p.name = "";
  if (p.present) { prefs.begin("temps", true); p.name = prefs.getString(nameKey(p.addr).c_str(), ""); prefs.end(); }
  if (!p.name.length()) p.name = n == 1 ? "Water temperature" : "Temperature " + String(n);
}

static bool findProbe(Probe &p, uint8_t n) {
  p.ds.begin();
  uint8_t a[8];
  bool was = p.present;
  p.present = p.ds.getDeviceCount() > 0 && p.ds.getAddress(a, 0);
  if (p.present) {
    bool changed = memcmp(a, p.addr, 8) != 0;
    memcpy(p.addr, a, 8);
    p.ds.setResolution(11);                 // 0.125 C, 375 ms
    p.ds.setWaitForConversion(false);
    if (changed || !was) { loadName(p, n); dlog("temperature probe %u found on GPIO%d: %s", n, p.pin, addrHex(p.addr).c_str()); }
  } else if (was) {
    dlog("temperature probe %u lost", n);
  }
  p.pending = false;
  return p.present;
}

// slot 1 (index 1) is probe 2 where there is one, else the SHT40
static Probe *slot(uint8_t i) { return i < PROBES ? probes[i] : nullptr; }

float temp_c(uint8_t i) { Probe *p = slot(i); return p ? p->c : i == 1 ? climate_tempC() : NAN; }
bool temp_present(uint8_t i) { Probe *p = slot(i); return p ? p->present : i == 1 ? climate_ok() : false; }
String temp_name(uint8_t i) { Probe *p = slot(i); return p ? p->name : i == 1 ? climate_name() : String(); }

bool temp_setName(uint8_t i, String n) {
  if (!cleanName(n)) return false;
  Probe *p = slot(i);
  if (!p) return i == 1 ? climate_setName(n) : false;
  if (!p->present) return false;
  prefs.begin("temps", false); prefs.putString(nameKey(p->addr).c_str(), n); prefs.end();
  p->name = n;
  return true;
}

String temps_json() {
  String j = "[";
  bool first = true;
  for (uint8_t i = 0; i < MAX_TEMPS; i++) {
    if (!temp_present(i)) continue;
    if (!first) j += ',';
    first = false;
    Probe *p = slot(i);
    j += "{\"n\":" + String(i + 1) + ",\"pin\":" + String(p ? p->pin : PIN_SDA) + ",\"name\":\"" + jsonEsc(temp_name(i)) +
         "\",\"addr\":\"" + (p ? addrHex(p->addr) : String("SHT40")) + "\",\"c\":" + jsonF(temp_c(i), 2) + "}";
  }
  return j + "]";
}

void watertemp_begin() {
  for (uint8_t i = 0; i < PROBES; i++) {
    pinMode(probes[i]->pin, INPUT_PULLUP);  // helps short cables when the 4.7 k is missing
    findProbe(*probes[i], i + 1);
    loadName(*probes[i], i + 1);
    if (probes[i]->present) { probes[i]->ds.requestTemperatures(); probes[i]->pending = true; }
  }
}

static void pollProbe(Probe &p, uint8_t n, uint32_t now) {
  if ((!p.present || (isnan(p.c) && p.fails >= TEMP_MAX_FAILS)) && now - p.lastSearch > 30000) {
    p.lastSearch = now;
    findProbe(p, n);
  }
  if (!p.present) { p.c = NAN; return; }
  if (p.pending) {
    float t = p.ds.getTempC(p.addr);       // checks the CRC; DEVICE_DISCONNECTED_C when missing
    bool bad = t == DEVICE_DISCONNECTED_C || t < -55.0f || t > 125.0f;
    if (t == 85.0f && (isnan(p.c) || fabsf(p.c - 85.0f) > 5.0f)) bad = true;   // power-on value
    if (!bad) { p.c = t; p.fails = 0; }
    else if (++p.fails >= TEMP_MAX_FAILS) p.c = NAN;
  }
  p.ds.requestTemperatures();
  p.pending = true;
}

void watertemp_poll() {
  static uint32_t last = 0;
  uint32_t now = millis();
  if (now - last < TREND_PERIOD_MS) return;
  last = now;
  for (uint8_t i = 0; i < PROBES; i++) pollProbe(*probes[i], i + 1, now);
}

String watertemp_json() {
  return "{\"present\":" + String(jb(probe1.present)) + ",\"c\":" + jsonF(probe1.c, 2) + ",\"name\":\"" + jsonEsc(probe1.name) + "\"}";
}

const char *watertemp_help() {
  return
    "Temperatures:\n"
    "  temps               list the temperatures (1 water probe; 2 the SHT40, or probe 2 on a dev board)\n"
    "  name <1|2> <text>   name temperature 1 or 2\n";
}

bool watertemp_cmd(const String &cmd, String &rest) {
  if (cmd == "temps") {
    for (uint8_t i = 0; i < MAX_TEMPS; i++) {
      Probe *p = slot(i);
      if (!temp_present(i)) { out->printf("  %u  (%s not found)\n", i + 1, p ? "probe" : "SHT40"); continue; }
      String where = p ? "GPIO" + String(p->pin) + "  address " + addrHex(p->addr) : String("SHT40 (I2C 0x44)");
      out->printf("  %u  %-24s %6.2f C  %s\n", i + 1, temp_name(i).c_str(), temp_c(i), where.c_str());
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
