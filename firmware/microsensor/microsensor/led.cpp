// The WS2812B under the translucent cap: GPIO7 on both nodes (the air node had GPIO1 before 1.0.14).
// What it shows comes from ledColor() in logic.cpp.
#include "common.h"

static int ledPin = -1;
static Rgb shown{1, 1, 1};

void led_begin(int pin) {
  ledPin = pin;
  if (ledPin >= 0) rgbLedWrite(ledPin, 0, 0, 0);
  shown = {0, 0, 0};
}

static void write(Rgb c) {
  if (ledPin < 0 || c == shown) return;
  rgbLedWrite(ledPin, c.r, c.g, c.b);
  shown = c;
}

void led_flash(uint8_t r, uint8_t g, uint8_t b, uint8_t times, uint16_t ms) {
  for (uint8_t i = 0; i < times; i++) {
    write({r, g, b}); delay(ms);
    write({0, 0, 0}); delay(ms);
  }
}

// Red, green, blue, 250 ms each: shows the LED is soldered right (at start and with "led test").
bool led_test() {
  if (ledPin < 0) return false;
  write({0, 0, 0}); delay(50);
  write({120, 0, 0}); delay(250); write({0, 120, 0}); delay(250); write({0, 0, 120}); delay(250);
  write({0, 0, 0});
  return true;
}

Rgb led_now() { return shown; }

void led_poll() {
  static uint32_t last = 0;
  uint32_t now = millis();
  if (now - last < 20) return;
  last = now;
  LedInputs in;
  in.type = nodeType;
  in.now = now;
  in.bright = (uint8_t)cfg.bright;
  in.setup = net_setupMode();
  in.ota = ota_busy();
  in.pairing = ble_ledPairing();
  if (nodeType == NODE_PRESENCE) {
    in.fault = radar_fault();
    in.armed = alarmSm.armed();
    in.exitDelay = alarmSm.state() == PresenceAlarm::EXIT_DELAY;
    in.intrusion = alarmSm.state() == PresenceAlarm::INTRUSION;
    in.connected = link_connected();
  } else if (nodeType == NODE_AIR) {
    in.fault = scd_fault();
    in.co2 = scd_level();
    in.ledOff = !cfg.ledOn || !cfg.useCo2;
  }
  write(ledColor(in));
}
