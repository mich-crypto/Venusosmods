// Find My trackers nearby (AirTag, Fresh 'n Rebel Smart Finder and other Find My tags), by Bluetooth.
// Listens only (passive scan, 30 % of the time, in 10 s rounds so the library's result list stays short);
// never connects to anything. Find My tags change their address, so the page can only say that one is near,
// how strong, and whether its owner's iPhone is with it (see logic.h).
#include "common.h"
#include <BLE.h>

static TrackerTable table;
static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
static bool up = false, near = false;
static uint32_t lastTry = 0;
static String err;
static TrackerTable::Best seen;

static const uint32_t KEEP_MS = 30000;     // a tag not heard for this long is gone

static void onAdv(const BLEAdvertisedDevice &d) {
  size_t len = 0;
  const uint8_t *m = d.getManufacturerData(&len);
  FindMyState st = findMyState(m, len);
  if (st == FM_NONE) return;
  uint32_t key = fnv1a(d.getAddress().data(), 6);
  uint32_t now = millis();
  portENTER_CRITICAL(&mux);
  table.see(key, d.getRSSI(), st, now);
  portEXIT_CRITICAL(&mux);
}

static void startBle() {
  BTStatus s = BLE.begin("");
  if (!s) { err = String("Bluetooth did not start: ") + s.toString(); dlog("%s", err.c_str()); return; }
  BLEScan sc = BLE.getScan();
  if (!sc) { err = "no Bluetooth scanner"; return; }
  sc.setActiveScan(false);           // listen only: nothing is sent
  sc.setInterval(100);
  sc.setWindow(30);                  // 30 % of the time: Wi-Fi keeps the radio the rest
  sc.setFilterDuplicates(false);     // every packet: the signal strength stays current
  sc.onResult(onAdv);
  up = true; err = "";
  dlog("Bluetooth: looking for Find My trackers");
}

void ble_poll() {
  uint32_t now = millis();
  if (!cfg.trkOn) {
    if (up) { BLEScan sc = BLE.getScan(); if (sc && sc.isScanning()) sc.stop(); }
    near = false; seen = TrackerTable::Best();
    return;
  }
  if (ota_busy()) return;
  if (!up) {
    if (lastTry && now - lastTry < 60000) return;
    if (now < 8000) return;                          // Wi-Fi first
    lastTry = now ? now : 1;
    startBle();
    if (!up) return;
  }
  BLEScan sc = BLE.getScan();
  if (sc && !sc.isScanning()) sc.start(10000);        // a new round clears the library's list
  static uint32_t lastSum = 0;
  if (now - lastSum < 1000) return;
  lastSum = now;
  portENTER_CRITICAL(&mux);
  TrackerTable::Best b = table.best(now, KEEP_MS);
  portEXIT_CRITICAL(&mux);
  bool was = near;
  near = trackerNear(near, b.count > 0, b.rssi, cfg.trkRssi);
  seen = b;
  if (near != was) dlog("Find My tracker %s (%d dBm)", near ? "nearby" : "gone", b.count ? b.rssi : 0);
}

String ble_json() {
  String j = "\"trk\":{\"on\":" + String(jb(cfg.trkOn)) + ",\"near\":" + jb(near) + ",\"count\":" + String(seen.count);
  j += ",\"rssi\":" + (seen.count ? String(seen.rssi) : String("null"));
  j += ",\"state\":\"" + String(findMyName(seen.count ? seen.st : FM_NONE)) + "\"";
  j += ",\"ago_s\":" + String(seen.count ? (long)(seen.agoMs / 1000) : -1L);
  j += ",\"threshold\":" + String(cfg.trkRssi) + ",\"err\":\"" + jsonEsc(err) + "\"}";
  return j;
}
