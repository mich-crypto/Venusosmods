// Status LED (SK6812MINI-HS on GPIO48, seen through the light pipe in the front plate).
// One short dim flash every 2 s: blue = Venus OS in touch, green = own Wi-Fi (AP) on, both take
// turns; red = error (pressure sensor fault, or neither Venus OS nor the AP).
// Bright green/red alternating = firmware update running.
#include "devices.h"

void led_write(uint8_t r, uint8_t g, uint8_t b) { rgbLedWrite(PIN_LED, r, g, b); }

void led_begin() { led_write(0, 0, 0); }

void led_poll() {
  static uint32_t last = 0;
  static int lastR = -1, lastG = -1, lastB = -1;
  uint32_t now = millis();
  if (now - last < 20) return;
  last = now;
  int r = 0, g = 0, b = 0;
  bool venus = piRecent(), ap = wifi_apOn();
  bool err = fault || (!venus && !ap);
  bool flash = now % BLINK_PERIOD_MS < BLINK_ON_MS;
  if (otaBusy()) {
    if ((now / OTA_BLINK_MS) % 2) g = STATUS_LED_MAX; else r = STATUS_LED_MAX;
  } else if (flash) {
    if (err) r = STATUS_LED_DIM;
    else if (venus && (!ap || (now / BLINK_PERIOD_MS) % 2 == 0)) b = STATUS_LED_DIM;
    else if (ap) g = STATUS_LED_DIM;
  }
  if (r != lastR || g != lastG || b != lastB) { led_write(r, g, b); lastR = r; lastG = g; lastB = b; }
}

String led_json() { return "{}"; }
const char *led_help() { return ""; }
bool led_cmd(const String &, String &) { return false; }
