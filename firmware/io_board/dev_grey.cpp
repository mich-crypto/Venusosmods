// Grey water: rod sender on ST3. Common rod from GPIO9 through 1 k (R30); each level rod has
// 100 k to GND (R41..44) and 10 k + 100 nF (R31..34 / C31..34) to its ADC pin.
//   forward: common high for a few ms, read each rod (wet ~3.2 V, dry 0 V)
//   reverse: the same time the other way (rod pins high through 10 k, common low), so the rods
//            don't corrode; then the rod pins low for a moment (empties the 100 nF) and back to input.
// Between the pulses no current flows.
#include "devices.h"
#include <driver/gpio.h>

static const int8_t greyPins[] = GREY_PINS;
static const uint8_t RODS = sizeof(greyPins) / sizeof(greyPins[0]);
static uint16_t mv[RODS];
static uint16_t thresholdMv = GREY_THRESHOLD_MV;
static uint8_t mask = 0, cand = 0, candN = 0;
static bool ready = false;

static bool greyFault() { return mask & (mask + 1); }   // a wet rod above a dry one
static uint8_t levelRods() {
  uint8_t n = 0;
  for (uint8_t i = 0; i < RODS; i++) if (mask & (1 << i)) n = i + 1;
  return n;
}

static uint16_t readMv(int pin) {
  uint16_t a = analogReadMilliVolts(pin), b = analogReadMilliVolts(pin), c = analogReadMilliVolts(pin);
  return max(min(a, b), min(max(a, b), c));             // median of three
}

#if BOARD_DEVKIT
// Dev board: the rods are straight on the pins, no resistors. The ESP32's own pulls do the work,
// set through the IDF so the pin stays attached to the ADC (pinMode would detach it).
static void pull(int pin, bool up, bool down) {
  gpio_num_t g = (gpio_num_t)pin;
  if (up) gpio_pullup_en(g); else gpio_pullup_dis(g);
  if (down) gpio_pulldown_en(g); else gpio_pulldown_dis(g);
}

static uint8_t readRods() {
  for (uint8_t i = 0; i < RODS; i++) pull(greyPins[i], false, true);
  uint32_t t0 = micros();
  digitalWrite(PIN_GREY_COMMON, HIGH);
  delay(2);
  uint8_t raw = 0;
  for (uint8_t i = 0; i < RODS; i++) {
    mv[i] = readMv(greyPins[i]);
    if (mv[i] >= thresholdMv) raw |= 1 << i;
  }
  digitalWrite(PIN_GREY_COMMON, LOW);
  uint32_t dt = micros() - t0;
  for (uint8_t i = 0; i < RODS; i++) pull(greyPins[i], true, false);    // the same time the other way
  delayMicroseconds(dt);
  for (uint8_t i = 0; i < RODS; i++) pull(greyPins[i], false, false);   // rest: no current
  return raw;
}
#else
static uint8_t readRods() {
  for (uint8_t i = 0; i < RODS; i++) pinMode(greyPins[i], INPUT);
  uint32_t t0 = millis();
  digitalWrite(PIN_GREY_COMMON, HIGH);
  delay(GREY_SETTLE_MS);                                 // 10 k x 100 nF = 1 ms; 8 ms is plenty
  uint8_t raw = 0;
  for (uint8_t i = 0; i < RODS; i++) {
    mv[i] = readMv(greyPins[i]);
    if (mv[i] >= thresholdMv) raw |= 1 << i;
  }
  digitalWrite(PIN_GREY_COMMON, LOW);
  uint32_t dt = millis() - t0;
  for (uint8_t i = 0; i < RODS; i++) { pinMode(greyPins[i], OUTPUT); digitalWrite(greyPins[i], HIGH); }
  delay(dt);
  for (uint8_t i = 0; i < RODS; i++) digitalWrite(greyPins[i], LOW);
  delay(2);
  for (uint8_t i = 0; i < RODS; i++) pinMode(greyPins[i], INPUT);
  return raw;
}
#endif

static void measure() {
  uint8_t raw = readRods();
  if (!ready) { ready = true; mask = cand = raw; candN = GREY_CONFIRM; return; }
  if (raw == cand) { if (candN < GREY_CONFIRM) candN++; }
  else { cand = raw; candN = 1; }
  if (candN >= GREY_CONFIRM && mask != cand) {
    mask = cand;
    dlog("grey tank: %u of %u rods wet%s", levelRods(), RODS, greyFault() ? " (a rod above a dry one: check the rods)" : "");
  }
}

uint8_t grey_payloadByte() {        // bits 0-3 wet rods, bit 4 fitted, bit 5 fault, bits 6-7 rods - 1
  return (mask & 0x0F) | 0x10 | (greyFault() ? 0x20 : 0) | (((RODS - 1) & 3) << 6);
}

String grey_liveFields() {
  return ",\"g\":" + String(mask) + ",\"gf\":" + String(greyFault() ? 1 : 0) + ",\"gr\":" + String(RODS);
}

void grey_begin() {
  pinMode(PIN_GREY_COMMON, OUTPUT);
  digitalWrite(PIN_GREY_COMMON, LOW);
#if BOARD_DEVKIT
  gpio_set_drive_capability((gpio_num_t)PIN_GREY_COMMON, GPIO_DRIVE_CAP_0);   // weakest: a short draws a few mA
  for (uint8_t i = 0; i < RODS; i++) { analogReadMilliVolts(greyPins[i]); pull(greyPins[i], false, false); }
#else
  for (uint8_t i = 0; i < RODS; i++) pinMode(greyPins[i], INPUT);
#endif
  prefs.begin("grey", true);
  thresholdMv = prefs.getUShort(GREY_NVS_KEY, GREY_THRESHOLD_MV);
  prefs.end();
  measure();
}

void grey_poll() {
  static uint32_t t = 0;
  if (ready && millis() - t < GREY_PERIOD_MS) return;
  t = millis();
  measure();
}

String grey_json() {
  String j = "{\"rods\":" + String(RODS) + ",\"mask\":" + String(mask) + ",\"wet\":" + String(levelRods()) +
             ",\"fault\":" + jb(greyFault()) + ",\"thr\":" + String(thresholdMv);
  String m, p;
  for (uint8_t i = 0; i < RODS; i++) {
    if (i) { m += ','; p += ','; }
    m += String(mv[i]); p += String(greyPins[i]);
  }
  return j + ",\"mv\":[" + m + "],\"pins\":[" + p + "]}";
}

const char *grey_help() {
  return
    "Grey water (rods, ST3):\n"
    "  grey                each rod's voltage, wet or dry\n"
    "  grey threshold <mV> a rod counts as wet above this\n";
}

bool grey_cmd(const String &cmd, String &rest) {
  if (cmd != "grey") return false;
  if (rest.startsWith("threshold")) {
    String v = rest.substring(9); v.trim();
    int t = v.toInt();
    if (t < 100 || t > 3000) { out->print("grey threshold <100..3000 mV>   (now " + String(thresholdMv) + " mV)"); return true; }
    thresholdMv = t;
    prefs.begin("grey", false); prefs.putUShort(GREY_NVS_KEY, thresholdMv); prefs.end();
    ready = false;
    out->print("ok grey threshold " + String(thresholdMv) + " mV");
    return true;
  }
  measure();
  out->printf("Grey tank: %u of %u rods wet%s, threshold %u mV\n", levelRods(), RODS,
              greyFault() ? " - a rod above a dry one: check the rods and wires" : "", thresholdMv);
  for (uint8_t i = 0; i < RODS; i++)
    out->printf("  rod %u  GPIO%d  %u mV  %s\n", i + 1, greyPins[i], mv[i], (mask & (1 << i)) ? "wet" : "dry");
  return true;
}
