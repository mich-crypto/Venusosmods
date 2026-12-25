/*
 * microsensor: one firmware for both micro sensors (ESP32-C3 SuperMini).
 *
 * At every start it looks at what is soldered on the header and becomes that node:
 *   presence  HLK-LD2410C 24 GHz radar (UART GPIO1/2, OUT GPIO3), LED on GPIO7: alarm for the van
 *   air       Sensirion SCD40 (I2C GPIO3/4), LED on GPIO7: CO2 as green / orange / red
 *
 * Wi-Fi set-up page, Venus Mods pairing (UDP 41900 + HTTP), firmware updates from Venus Mods or GitHub.
 * Factory reset: power it on 5 times in a row, unplugging within 5 s each time (or hold BOOT 10 s,
 * or the button on the page / in Venus Mods).
 *
 * Build: esp32 core 4.x, board "ESP32C3 Dev Module", USB CDC On Boot: Enabled, Flash Size 4MB,
 * Partition Scheme "No FS 4MB (2MB APP x2)". No extra libraries. See ../README.md.
 */
#include "common.h"
#include "ota_guard.h"

static uint32_t bootCountClearAt = 0, buttonDown = 0;

static const char *resetReason(esp_reset_reason_t r) {
  switch (r) {
    case ESP_RST_POWERON: return "power on";
    case ESP_RST_SW: return "restart";
    case ESP_RST_PANIC: return "CRASH (panic)";
    case ESP_RST_INT_WDT: case ESP_RST_TASK_WDT: case ESP_RST_WDT: return "CRASH (watchdog)";
    case ESP_RST_BROWNOUT: return "brownout (supply dropped)";
    case ESP_RST_USB: return "USB";
    default: return "other";
  }
}

static void pollSerial() {
  static String line;
  while (Serial.available()) {
    char c = Serial.read();
    if (c != '\n' && c != '\r') { if (line.length() < 120) line += c; continue; }
    line.trim();
    if (line == "log") Serial.print(dlogText());
    else if (line == "factory-reset") factoryReset();
    else if (line == "reboot") { hist_save(); ESP.restart(); }
    else if (line == "unpair") link_unpair();
    else if (line.length()) Serial.println("commands: log | reboot | unpair | factory-reset");
    line = "";
  }
}

void setup() {
  Serial.begin(115200);
  ota_guard_begin();
  uint64_t mac = ESP.getEfuseMac();         // bytes in the order they're sent: last 3 = the end of the MAC
  char id[7];
  snprintf(id, sizeof(id), "%02x%02x%02x", (uint8_t)(mac >> 24), (uint8_t)(mac >> 32), (uint8_t)(mac >> 40));
  nodeId = id;

  // factory reset by power cycles: count first, before anything slow
  esp_reset_reason_t rr = esp_reset_reason();
  bool powerOn = rr == ESP_RST_POWERON || rr == ESP_RST_BROWNOUT;
  prefs.begin("boot", false);
  bool doReset = false;
  uint8_t n = resetCountStep(prefs.getUChar("n", 0), powerOn, RESET_POWER_CYCLES, doReset);
  prefs.putUChar("n", n);
  prefs.end();
  bootCountClearAt = millis() + RESET_WINDOW_MS;

  dlog("microsensor " FW_VERSION ", id %s, start: %s, power-on count %u", nodeId.c_str(), resetReason(rr), n);
  nodeType = detectSensor();
  led_begin(nodeType == NODE_PRESENCE ? PRES_PIN_LED : nodeType == NODE_AIR ? AIR_PIN_LED : -1);
  if (!doReset) led_test();                       // red, green, blue: the LED is wired right
  if (doReset) factoryReset();                    // 3 white flashes, wipes, restarts
  if (n >= 2) led_flash(255, 160, 0, n, 120);     // yellow: "power-on n of 5" (unplug again to go on)

  pinMode(PIN_BOOT_BUTTON, INPUT_PULLUP);
  settings_load();
  hist_begin();
  if (nodeType == NODE_PRESENCE) radar_begin();
  if (nodeType == NODE_AIR) scd_begin();
  link_begin();
  net_begin();
}

void loop() {
  uint32_t now = millis();
  if (bootCountClearAt && (int32_t)(now - bootCountClearAt) >= 0) {
    bootCountClearAt = 0;
    prefs.begin("boot", false); prefs.putUChar("n", 0); prefs.end();
  }
  if (digitalRead(PIN_BOOT_BUTTON) == LOW) {
    if (!buttonDown) buttonDown = now ? now : 1;
    else if (now - buttonDown > RESET_BUTTON_MS) factoryReset();
  } else {
    buttonDown = 0;
  }
  if (nodeType == NODE_PRESENCE) { radar_poll(); alarm_poll(); }
  hist_poll();
  if (nodeType == NODE_AIR) scd_poll();
  net_poll();
  link_poll();
  homey_poll();
  ota_poll();
  led_poll();
  ota_guard_poll();
  pollSerial();
  if (rebootAt && (int32_t)(now - rebootAt) >= 0) { hist_save(); ESP.restart(); }
  delay(2);
}
