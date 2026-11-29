// Expansion port (RJ45 J3): 12 V, GND, I2C as a differential pair through the PCA9615 (U92),
// interrupt on pin 7 (GPIO40, LOW = an expansion board asks). In rev 0.4 U92 is NOT fitted:
// until it is, no expansion board can answer. This tab finds the boards on the bus; the protocol
// of the expansion boards themselves comes with them.
#include "devices.h"
#include <Wire.h>

static uint8_t found[16];
static uint8_t nFound = 0;
static Debounce irq;

static void scan() {
  nFound = 0;
  for (uint8_t a = 0x08; a < 0x78 && nFound < sizeof(found); a++) {
    if (a == 0x18 || a == 0x44) continue;           // LIS3DH, SHT40 on the board
    Wire.beginTransmission(a);
    if (Wire.endTransmission() == 0) found[nFound++] = a;
  }
}

void expansion_begin() {
  if (!HAS_BOARD_IO) return;
  pinMode(PIN_EXP_INT, INPUT);                      // 10 k pull-up on the board (R93)
  irq.state = irq.cand = digitalRead(PIN_EXP_INT) == LOW;
  scan();
  if (nFound) dlog("expansion: %u board(s) on I2C", nFound);
}

void expansion_poll() {
  if (!HAS_BOARD_IO) return;
  static uint32_t last = 0;
  if (irq.update(digitalRead(PIN_EXP_INT) == LOW) && irq.state) dlog("expansion: interrupt");
  if (millis() - last > 60000) {                    // a board plugged in later
    last = millis();
    uint8_t before = nFound;
    scan();
    if (nFound != before) dlog("expansion: %u board(s) on I2C", nFound);
  }
}

String expansion_json() {
  String j = "{\"int\":" + String(jb(irq.state)) + ",\"found\":[";
  for (uint8_t i = 0; i < nFound; i++) { if (i) j += ','; j += String(found[i]); }
  return j + "]}";
}

const char *expansion_help() {
  return
    "Expansion port (RJ45):\n"
    "  exp                 scan for expansion boards (needs U92 PCA9615 fitted)\n";
}

bool expansion_cmd(const String &cmd, String &rest) {
  if (!HAS_BOARD_IO) {
    if (cmd == "exp") { out->println("Not on the dev board (BOARD_DEVKIT 1)."); return true; }
    return false;
  }
  if (cmd != "exp") return false;
  scan();
  out->printf("Expansion: interrupt %s, %u board(s) found", irq.state ? "ACTIVE" : "idle", nFound);
  for (uint8_t i = 0; i < nFound; i++) out->printf("%s0x%02X", i ? ", " : ": ", found[i]);
  out->println(nFound ? "" : " (U92 PCA9615 is not fitted in rev 0.4)");
  return true;
}
