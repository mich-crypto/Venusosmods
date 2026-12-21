// Which sensor is on the header? Checked at every start, passively first:
//   1. GPIO1 with the pull-down on: the radar's TX idles high, the LED's DIN (air node) doesn't drive it.
//      If high, listen at 256000 baud for LD2410 frames (it sends ~10 a second on its own).
//   2. I2C on SDA 3 / SCL 4: does address 0x62 (SCD40) answer?
//   3. Nothing found: the type found last time (stored), with a "sensor not answering" fault.
#include "common.h"
#include <Wire.h>

static bool radarFrames(uint32_t ms) {
  Serial1.begin(PRES_BAUD, SERIAL_8N1, PRES_PIN_RX, PRES_PIN_TX);
  LdParser p;
  uint32_t t0 = millis();
  bool got = false;
  while (!got && millis() - t0 < ms) {
    while (Serial1.available()) if (p.feed((uint8_t)Serial1.read()) != LdParser::NONE) { got = true; break; }
    delay(2);
  }
  if (!got) {                       // maybe left in config mode (the ESP restarted mid-command): end it
    uint8_t f[32];
    Serial1.write(f, ldEndConfig(f));
    t0 = millis();
    while (!got && millis() - t0 < 600) {
      while (Serial1.available()) if (p.feed((uint8_t)Serial1.read()) != LdParser::NONE) { got = true; break; }
      delay(2);
    }
  }
  Serial1.end();
  return got;
}

static bool scdAnswers() {
  Wire.begin(AIR_PIN_SDA, AIR_PIN_SCL, 100000);
  bool ok = false;
  for (int i = 0; i < 3 && !ok; i++) {     // the SCD40 needs ~30 ms after power-on
    Wire.beginTransmission(SCD40_ADDR);
    ok = Wire.endTransmission() == 0;
    if (!ok) delay(30);
  }
  Wire.end();
  return ok;
}

NodeType detectSensor() {
  prefs.begin("ms", true);
  NodeType stored = (NodeType)prefs.getUChar("type", NODE_UNKNOWN);
  prefs.end();

  pinMode(PRES_PIN_RX, INPUT_PULLDOWN);
  pinMode(AIR_PIN_SCL, INPUT_PULLDOWN);
  delay(5);
  // The radar's TX idles high but sends ~10 frames a second, so one read can land on a 0 bit:
  // high in any of 10 reads over ~20 ms counts. The air node's LED DIN never drives GPIO1.
  bool g1 = false;
  for (int i = 0; i < 10 && !g1; i++) { g1 = digitalRead(PRES_PIN_RX); if (!g1) delay(2); }
  bool g4 = digitalRead(AIR_PIN_SCL);
  pinMode(AIR_PIN_SCL, INPUT);
  NodeType found = NODE_UNKNOWN;

  if (g1 && radarFrames(1500)) {
    found = NODE_PRESENCE;
    detectNote = "LD2410 radar frames on GPIO1";
  } else if (!g1 && scdAnswers()) {      // never drive GPIO3 against the radar's OUT pin
    found = NODE_AIR;
    detectNote = "SCD40 answers at I2C 0x62";
  } else if (g1) {
    found = NODE_PRESENCE;               // something drives GPIO1 high: the radar, but silent
    detectNote = "GPIO1 high but no radar frames: radar not answering";
  } else if (stored != NODE_UNKNOWN) {
    found = stored;
    detectNote = String("nothing answered; using the type found before (") + nodeTypeName(stored) + ")";
  } else {
    detectNote = g4 ? "GPIO4 pulled up (I2C?) but no SCD40 at 0x62" : "no sensor found";
  }
  if (found != NODE_UNKNOWN && found != stored) {
    prefs.begin("ms", false); prefs.putUChar("type", found); prefs.end();
  }
  dlog("detect: %s (GPIO1 %d, GPIO4 %d) -> %s", detectNote.c_str(), g1, g4, nodeTypeName(found));
  return found;
}
