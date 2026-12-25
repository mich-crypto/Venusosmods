// Bluetooth (firmware 5.25+): only for the owner's iPhone (dev_phone.cpp: presence for the alarm's Auto mode,
// "phone pair"). The broadcast and the GATT link to Venus OS are gone: the Pi reads the board over the
// Wi-Fi network only (docs/protocols/io-board.md). The ble_* functions stay so the rest of the firmware and
// the status fields ("ble_adv", "ble_conn", "ble_restarts", "mac") keep their meaning: nothing advertised, no link.
#include "devices.h"
#include <BLEDevice.h>

bool btEnabled = true;

bool ble_otaActive() { return false; }
void ble_otaAbort() {}
bool ble_advertising() { return false; }
int ble_connections() { return 0; }
uint32_t ble_restarts() { return 0; }
String ble_mac() { return btEnabled ? String(BLEDevice::getAddress().toString().c_str()) : String(); }
void ble_advertiseNow() {}
void ble_pause(bool) {}

void ble_begin() {
  if (!btEnabled) { dlog("Bluetooth off (setting): no iPhone presence"); return; }
  if (phone_pairingBegin()) return;              // "phone pair": the board is the iPhone's "Van alarm" for 3 min
  BLEDevice::init(ADV_NAME);                     // the radio for the iPhone scan; nothing is advertised
  Serial.printf("Bluetooth on for the iPhone, MAC %s\n", BLEDevice::getAddress().toString().c_str());
}

void ble_poll() {}

bool ble_cmd(const String &cmd, String &rest) {
  if (cmd == "ota") {                            // the old Bluetooth update of a Pi before mods 2.37
    out->print("error ota: no Bluetooth update since firmware 5.25: update over the Wi-Fi network");
    return true;
  }
  return false;
}
