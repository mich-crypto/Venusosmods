// The devices on the board, one tab (dev_<name>.cpp) each. Every device has
//   <name>_begin()   once in setup()
//   <name>_poll()    every loop()
//   <name>_cmd(cmd, rest)   a command for it? print the answer to `out`, return true
//   <name>_json()    its state as a JSON object (for "io", /api/io and the page)
//   <name>_help()    its lines for "help"
#pragma once
#include "common.h"

#define DEVICE(n) \
  void n##_begin(); void n##_poll(); bool n##_cmd(const String &cmd, String &rest); \
  String n##_json(); const char *n##_help();

DEVICE(power)      // battery voltage (VBAT)
DEVICE(ebl)        // EBL 119: 12 V on/off pulses, "12 V on", mains
DEVICE(fresh)      // fresh water: pressure sensor, filter, calibration, tanks
DEVICE(watertemp)  // water temperature (DS18B20); temperature 2 = climate
DEVICE(grey)       // grey water rods
DEVICE(outputs)    // Output 1 / 2 relays with load sense
DEVICE(inputs)     // inputs 1..3
DEVICE(usb)        // USB-C tablet charger: on/off, output voltage, safety rules
DEVICE(tilt)       // LIS3DH: pitch, roll, movement
DEVICE(climate)    // SHT40: room temperature, humidity
DEVICE(truma)      // Truma CP plus (LIN)
DEVICE(led)        // status LED
DEVICE(phone)      // the owner's iPhone over Bluetooth (alarm Auto mode)
#undef DEVICE

// ---- what the Bluetooth broadcast and the page read from the devices
// fresh
struct TankPoint { float mm; float litres; };
extern float emaHeight, lastSignal, lastRawHeight, activity;
extern bool fault, sloshing, filling, draining, fillFast;
float heightToLitres(float mm);
float capacityL();
bool fresh_simActive();
void fresh_statusJson(String &j);                // the tank fields of /api/status (no braces)
String fresh_liveJson();
String ota_guard_json();          // ota_guard.h: "rolled_back":…,"trial":…
// temperatures: slot 0 = water (DS18B20), slot 1 = climate (SHT40)
#define MAX_TEMPS 2
float temp_c(uint8_t i);
bool temp_present(uint8_t i);
String temp_name(uint8_t i);
bool temp_setName(uint8_t i, String name);
String temps_json();                             // [{n,pin,name,addr,c}, ...]
// climate
float climate_tempC();
bool climate_ok();
String climate_name();
bool climate_setName(String name);
// grey
uint8_t grey_payloadByte();                      // byte 18 of the broadcast
String grey_liveFields();                        // ,"g":..,"gf":..,"gr":..
// truma
String trumaJson();                              // "truma {...}"
String truma_linJson();                          // LIN frames seen on the bus
// power
float power_volts();
// usb
void usb_pause(bool p);                         // charger off for a clean battery reading (vbat cal)
// led
void led_write(uint8_t r, uint8_t g, uint8_t b);

bool phone_pairingBegin();                       // ble_begin(): true = pairing mode instead of the link
// everything at once: "io" command, /api/io, /api/status "io"
String ioJson();
