/*
 * I/O board rev 0.5 for Victron Venus OS - firmware 5.10 (version: FW_VERSION in config.h)
 * (BOARD_DEVKIT 1 in config.h: the same firmware on an ESP32-S3 dev board, for testing)
 *
 * One tab per device (dev_*.cpp), the links in link_ble.cpp / link_wifi.cpp, commands in
 * cmd.cpp, the board's own web page in web_page.h. Pins: pins.h, settings: config.h.
 *
 *   dev_power      battery voltage from the EBL cable (ST1 blue)
 *   dev_ebl        EBL 119: 12 V on/off pulses, "12 V on" and mains indicators
 *   dev_fresh      fresh water tank: pressure sensor, filter, calibration, tanks
 *   dev_watertemp  water temperature probe (DS18B20); temperature 2 is the SHT40
 *   dev_grey       grey water rods (ST3), pulsed both ways
 *   dev_outputs    Output 1 / 2 relays, load sense, direct or two-way (wall switch)
 *   dev_inputs     inputs 1..3 (optocouplers)
 *   dev_usb        USB-C tablet charger: on/off, output voltage, safety rules
 *   dev_tilt       LIS3DH: pitch, roll, how much to raise each wheel, movement
 *   dev_climate    SHT40: room temperature, humidity, dew point
 *   dev_truma      Truma CP plus over LIN: answers like an iNet box; simulation
 *   dev_led        status LED
 *   ota_guard.h    a new firmware stays only once it runs (else the previous one starts again)
 *
 * Venus OS: the "VH" v1 19-byte Bluetooth broadcast (name "VHT"), the GATT link and the
 * commands of esp32_hydro_tank.py; /api/status for the water driver plus "io" for io_board.py.
 *
 * Build: esp32 core 3.3.x, board "ESP32S3 Dev Module", USB CDC On Boot: Enabled,
 * Flash Size 8MB, PSRAM: Disabled, Partition Scheme "8M with spiffs (3MB APP/1.5MB SPIFFS)".
 * Libraries: OneWire, DallasTemperature.
 */
#include "devices.h"
#include "ota_guard.h"

static const char *resetReason() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "power on";
    case ESP_RST_SW: return "restart (command or update)";
    case ESP_RST_PANIC: return "CRASH (panic)";
    case ESP_RST_INT_WDT: case ESP_RST_TASK_WDT: case ESP_RST_WDT: return "CRASH (watchdog)";
    case ESP_RST_BROWNOUT: return "BROWNOUT (supply voltage dropped)";
    case ESP_RST_EXT: return "reset button";
    case ESP_RST_DEEPSLEEP: return "deep sleep";
    default: return "other";
  }
}

void setup() {
  // Outputs first: the relays get their last position back before anything else
  // (they drop while the ESP32 restarts; in two-way mode a wrong position would switch the light).
  use_begin();            // which parts are in use: the outputs read it
  outputs_begin();
  ebl_begin();
  usb_begin();

  setCpuFrequencyMhz(CPU_MHZ);
  ota_guard_begin();
  esp_reset_reason_t rr = esp_reset_reason();
  dlogInit(rr != ESP_RST_POWERON && rr != ESP_RST_BROWNOUT);
  if (dlogLineCount()) dlog("---- restart; the lines above are from before it ----");
  dlog("start: I/O board firmware " FW_VERSION ", last reset: %s", resetReason());
  Serial.begin(115200);
  led_begin();
  delay(300);
  analogReadResolution(12);

  power_begin();
  inputs_begin();
  climate_begin();        // starts I2C (the tilt sensor uses it too)
  tilt_begin();
  watertemp_begin();
  grey_begin();
  fresh_begin();          // primes the filter, so the first broadcast is already right
  truma_begin();

  pin_begin();
  wifi_loadSettings();    // first: the Wi-Fi password is the Bluetooth key, "bt off" is stored there
  phone_begin();
  ble_begin();
  wifi_begin();
  Serial.println(BOARD_DEVKIT ? "I/O extension " FW_VERSION " (dev board). Type 'help' for the commands."
                              : "I/O board " FW_VERSION ". Type 'help' for the commands.");
}

void loop() {
  power_poll();
  ebl_poll();
  if (used(P_FRESH)) fresh_poll();
  if (used(P_WATER)) watertemp_poll();
  if (used(P_GREY)) grey_poll();
  outputs_poll();
  inputs_poll();
  usb_poll();
  if (used(P_TILT)) tilt_poll();
  if (used(P_CLIMATE)) climate_poll();
  if (used(P_TRUMA)) truma_poll();

  ble_poll();
  phone_poll();
  pollSerial();
  wifi_poll();
  led_poll();
  ota_guard_poll();
  delay(2);
}
