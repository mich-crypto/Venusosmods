// Bluetooth: the "VH" v1 broadcast (19 bytes, name "VHT") and the GATT link to the Pi.
//   service 5f6d0001-...  write 5f6d0002-... commands ('C' + text) or firmware data ('D' + offset + data)
//                         read/notify 5f6d0003-... replies in chunks, ended with 0x04
// Everything except "auth" and "info" needs "auth <password>" first (the own Wi-Fi password).
#include "devices.h"
#include <BLEDevice.h>
#include <BLEAdvertising.h>
#include <BLEServer.h>
#include <BLE2902.h>
#include <Update.h>

#define LINK_SERVICE_UUID    "5f6d0001-8d4b-4bd1-9a1c-7ad0a8e3c101"
#define LINK_CMD_UUID        "5f6d0002-8d4b-4bd1-9a1c-7ad0a8e3c101"
#define LINK_REPLY_UUID      "5f6d0003-8d4b-4bd1-9a1c-7ad0a8e3c101"
#define ADV_AFTER_CONNECT_MS 3000
#define OTA_IDLE_MS          (3UL * 60UL * 1000UL)

// Protocol (keep in sync with esp32_hydro_protocol.py)
static const uint16_t COMPANY_ID = 0xFFFF;
static const uint8_t PROTO_VERSION = 1;
enum : uint8_t { FLAG_TEMP_VALID = 0x01, FLAG_FILLING = 0x02, FLAG_DRAINING = 0x04, FLAG_FAULT = 0x08,
                 FLAG_SLOSHING = 0x10, FLAG_TEMP2_VALID = 0x20 };
static const size_t PAYLOAD_LEN = 19;

bool btEnabled = true;
static BLEAdvertising *advertising = nullptr;
static BLEServer *linkServer = nullptr;
static BLECharacteristic *linkReply = nullptr;
static volatile bool linkAuthed = false, linkTrusted = false, advRestart = false, linkConnected = false;
static volatile uint32_t linkConnectedAt = 0;
static uint32_t advRestarts = 0;
static uint8_t sequence = 0;
static bool advNow = false, paused = false;

static portMUX_TYPE linkMux = portMUX_INITIALIZER_UNLOCKED;
static String linkQueue[8];
static uint8_t linkQHead = 0, linkQCount = 0;

static volatile bool otaActive = false, otaFailed = false;
static volatile uint32_t otaSize = 0, otaGot = 0, otaLastData = 0;
static uint32_t otaRestartAt = 0;

bool ble_otaActive() { return otaActive || otaRestartAt; }
void ble_otaAbort() { if (otaActive) { Update.abort(); otaActive = false; } }
bool ble_advertising() { return advertising && advertising->isAdvertising(); }
int ble_connections() { return linkServer ? linkServer->getConnectedCount() : 0; }
uint32_t ble_restarts() { return advRestarts; }
String ble_mac() { return btEnabled ? String(BLEDevice::getAddress().toString().c_str()) : String(); }
void ble_advertiseNow() { advNow = true; }

void ble_pause(bool p) {
  paused = p;
  if (!advertising) return;
  if (p) {
    if (linkServer && linkServer->getConnectedCount()) linkServer->disconnect(linkServer->getConnId());
    advertising->stop();
  } else {
    advertising->start();
  }
}

// Like a Shelly: once Venus OS talks over Wi-Fi the broadcast stops; without it for 2 min it comes back
static bool btWanted() { return btEnabled && !piWifiRecent() && !paused; }

static void put16(uint8_t *p, uint16_t v) { p[0] = v & 0xFF; p[1] = v >> 8; }

static void buildPayload(uint8_t *p) {
  float height = isnan(emaHeight) ? 0.0f : max(0.0f, emaHeight);
  float litres = heightToLitres(height);
  float level = capacityL() > 0 ? litres / capacityL() * 100.0f : 0.0f;
  float t1 = temp_c(0), t2 = temp_c(1);
  uint8_t flags = 0;
  if (!isnan(t1)) flags |= FLAG_TEMP_VALID;
  if (filling) flags |= FLAG_FILLING;
  if (draining) flags |= FLAG_DRAINING;
  if (fault || isnan(emaHeight)) flags |= FLAG_FAULT;
  if (sloshing) flags |= FLAG_SLOSHING;
  if (!isnan(t2)) flags |= FLAG_TEMP2_VALID;
  p[0] = 'V'; p[1] = 'H';
  p[2] = PROTO_VERSION;
  p[3] = DEVICE_ID;
  p[4] = flags;
  p[5] = sequence++;
  put16(p + 6, (uint16_t)lroundf(constrain(level, 0.0f, 100.0f) * 100.0f));
  put16(p + 8, (uint16_t)lroundf(litres * 10.0f));
  put16(p + 10, (uint16_t)lroundf(capacityL() * 10.0f));
  put16(p + 12, (uint16_t)lroundf(height));
  put16(p + 14, (uint16_t)(int16_t)(isnan(t1) ? 0 : lroundf(t1 * 100.0f)));
  put16(p + 16, (uint16_t)(int16_t)(isnan(t2) ? 0 : lroundf(t2 * 100.0f)));
  p[18] = grey_payloadByte();
  if (serialLog)
    Serial.printf("signal=%.3f height=%.1fmm litres=%.1f level=%.1f%% temp=%.1f temp2=%.1f vbat=%.2f ble=%s%s%s%s%s\n",
                  lastSignal, height, litres, level, t1, t2, power_volts(), ble_advertising() ? "on" : "OFF",
                  sloshing ? " SLOSH" : "", filling ? " FILLING" : "", draining ? " DRAINING" : "", (flags & FLAG_FAULT) ? " FAULT" : "");
}

static void updateAdvertisement() {
  uint8_t adv[31];                         // flags (3) + manufacturer data (4 + 19) + short name (2 + 3) = 31
  size_t n = 0;
  adv[n++] = 2; adv[n++] = 0x01; adv[n++] = 0x06;
  adv[n++] = 3 + PAYLOAD_LEN; adv[n++] = 0xFF;
  put16(adv + n, COMPANY_ID); n += 2;
  buildPayload(adv + n); n += PAYLOAD_LEN;
  adv[n++] = 1 + strlen(ADV_NAME); adv[n++] = 0x08;
  memcpy(adv + n, ADV_NAME, strlen(ADV_NAME)); n += strlen(ADV_NAME);
  if (!advertising) return;
  BLEAdvertisementData data;
  data.addData(String((const char *)adv, n));
  advertising->setAdvertisementData(data);
}

static void linkSetReply(const String &text) { if (linkReply) linkReply->setValue(text); }

static void linkNotify(const String &text) {
  if (!linkReply || !linkConnected) { dlog("reply lost: the Pi was gone (%u bytes)", text.length()); return; }
  size_t chunk = 20;
  if (linkServer) {
    uint16_t mtu = linkServer->getPeerMTU(linkServer->getConnId());
    if (mtu > 23) chunk = min((size_t)(mtu - 3), (size_t)180);
  }
  for (size_t i = 0; i < text.length(); i += chunk) {
    linkReply->setValue(text.substring(i, min(text.length(), i + chunk)));
    linkReply->notify();
    delay(5);
  }
  linkReply->setValue(String("\x04"));
  linkReply->notify();
  linkSetReply(text.length() > 500 ? text.substring(0, 500) : text);
}

extern String apPassword;

class LinkServerCallbacks : public BLEServerCallbacks {
  void onConnect(BLEServer *s) override {
    linkConnected = true; linkAuthed = false; linkTrusted = false;
    linkConnectedAt = millis();
    advRestart = true;
  }
  void onDisconnect(BLEServer *s) override {
    linkConnected = false; linkAuthed = false; linkTrusted = false;
    dlog("BT disconnected after %.1f s", (millis() - linkConnectedAt) / 1000.0f);
  }
#if defined(CONFIG_NIMBLE_ENABLED)
  void onConnect(BLEServer *s, ble_gap_conn_desc *d) override {
    dlog("BT connected (interval %u ms, latency %u, timeout %u ms)", d->conn_itvl * 5 / 4, d->conn_latency, d->supervision_timeout * 10);
  }
  void onMtuChanged(BLEServer *s, ble_gap_conn_desc *d, uint16_t mtu) override { dlog("BT packet size (MTU) %u", mtu); }
#else
  void onConnect(BLEServer *s, esp_ble_gatts_cb_param_t *p) override { dlog("BT connected"); }
#endif
};

class LinkCmdCallbacks : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic *c) override {
    String v = c->getValue();
    if (v.length() < 1) return;
    if (v[0] == 'D') {                       // firmware data
      if (!otaActive || !linkTrusted || otaFailed || v.length() < 5) return;
      const uint8_t *d = (const uint8_t *)v.c_str() + 1;
      uint32_t off = d[0] | (d[1] << 8) | (d[2] << 16) | ((uint32_t)d[3] << 24);
      const uint8_t *data = d + 4;
      size_t n = v.length() - 5;
      if (off != otaGot) return;
      if (off == 0 && n >= 28 && data[27] != 0x3C) { otaFailed = true; return; }   // not an app image
      if (Update.write((uint8_t *)data, n) != n) otaFailed = true;
      else { otaGot += n; otaLastData = millis(); }
      return;
    }
    if (v[0] != 'C') return;
    String cmd = v.substring(1);
    cmd.trim();
    if (cmd.startsWith("auth ")) {          // answered at once, in the Bluetooth task
      // the Pi sends its Wi-Fi password and then its PIN: the password allows readings,
      // the PIN (or the password while no PIN is set) allows changes. Several auths only add up.
      String key = cmd.substring(5);
      bool pw = key == apPassword, pin = pin_set() && pin_check(key);
      linkAuthed = linkAuthed || pw || pin;
      linkTrusted = linkTrusted || pin || (pw && !pin_set());
      if (pw || pin) dlog("auth ok (%s)", linkTrusted ? "may change things" : "readings only: PIN needed for changes");
      else dlog("auth DENIED (wrong password or PIN on the Pi)");
      linkSetReply(pw || pin ? "ok auth" : "denied: wrong password");
      return;
    }
    portENTER_CRITICAL(&linkMux);
    bool queued = linkQCount < 8;
    if (queued) { linkQueue[(linkQHead + linkQCount) % 8] = cmd; linkQCount++; }
    portEXIT_CRITICAL(&linkMux);
    if (!queued) dlog("command dropped (queue full): %s", dlogCmd(cmd).c_str());
  }
};

void ble_begin() {
  if (!btEnabled) { dlog("Bluetooth off (setting): the Pi talks over Wi-Fi"); return; }
  if (phone_pairingBegin()) return;              // "phone pair": the board is the iPhone's "Van alarm" for 3 min
  BLEDevice::init(ADV_NAME);
  BLEDevice::setMTU(517);
  linkServer = BLEDevice::createServer();
  linkServer->setCallbacks(new LinkServerCallbacks());
  linkServer->advertiseOnDisconnect(true);
  BLEService *svc = linkServer->createService(LINK_SERVICE_UUID);
  BLECharacteristic *cmd = svc->createCharacteristic(LINK_CMD_UUID, BLECharacteristic::PROPERTY_WRITE);
  cmd->setCallbacks(new LinkCmdCallbacks());
  linkReply = svc->createCharacteristic(LINK_REPLY_UUID, BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY);
#if defined(CONFIG_BLUEDROID_ENABLED)
  linkReply->addDescriptor(new BLE2902());
#endif
  linkReply->setValue(String("ready"));
  svc->start();
  advertising = BLEDevice::getAdvertising();
  uint16_t interval = ADV_INTERVAL_MS * 1000 / 625;
  advertising->setMinInterval(interval);
  advertising->setMaxInterval(interval + interval / 5);
  advertising->setScanResponse(false);
#if defined(CONFIG_NIMBLE_ENABLED)
  advertising->setAdvertisementType(BLE_GAP_CONN_MODE_UND);
#else
  advertising->setAdvertisementType(ADV_TYPE_IND);
#endif
  updateAdvertisement();
  advertising->start();
  Serial.printf("Advertising as %s, MAC %s\n", ADV_NAME, BLEDevice::getAddress().toString().c_str());
}

// queued commands run here, in loop(), like serial commands
static void linkPoll() {
  if (otaActive && millis() - otaLastData > OTA_IDLE_MS) {
    Update.abort();
    otaActive = false;
    dlog("BT update given up: no data for 3 min (%lu of %lu bytes)", (unsigned long)otaGot, (unsigned long)otaSize);
  }
  if (otaRestartAt && (int32_t)(millis() - otaRestartAt) >= 0) {
    Serial.println("New firmware installed over Bluetooth: restarting.");
    delay(100);
    ESP.restart();
  }
  while (true) {
    String cmd;
    portENTER_CRITICAL(&linkMux);
    bool have = linkQCount > 0;
    if (have) { cmd = linkQueue[linkQHead]; linkQHead = (linkQHead + 1) % 8; linkQCount--; }
    portEXIT_CRITICAL(&linkMux);
    if (!have) return;
    {
      static String lastLogged; static uint32_t lastAt = 0, reps = 0;
      bool repeat = (cmd == "hb" || cmd == "fast" || cmd == "live" || cmd == "io") && cmd == lastLogged && millis() - lastAt < 10000;
      if (repeat) reps++;
      else { if (reps) dlog("  (%lu more like this)", (unsigned long)reps); reps = 0; dlog("cmd %s", dlogCmd(cmd).c_str()); }
      lastLogged = cmd; lastAt = millis();
    }
    StringOut reply;
    if (!linkAuthed && cmd != "info") reply.print("denied: auth first");
    else { cmdTrusted = linkTrusted; cmdSerial = false; out = &reply; handleCommand(cmd); out = &Serial; cmdTrusted = true; cmdSerial = true; }
    if (reply.text.length() == 0) reply.text = "ok";
    linkNotify(reply.text);
  }
}

void ble_poll() {
  static uint32_t tAdv = 0, tAdvCheck = 0;
  uint32_t now = millis();
  if (advNow || now - tAdv >= (fillFast ? ADV_UPDATE_FILL_MS : ADV_UPDATE_MS)) {
    advNow = false;
    tAdv = now;
    updateAdvertisement();
  }
  if (!advertising) return;
  bool settling = linkConnected && now - linkConnectedAt < ADV_AFTER_CONNECT_MS;
  if (!settling && (advRestart || now - tAdvCheck >= 5000)) {
    tAdvCheck = now;
    static bool wasWanted = true;
    bool wanted = btWanted();
    if (wanted != wasWanted && !paused) {
      wasWanted = wanted;
      dlog(wanted ? "Bluetooth on again: no contact with Venus OS over Wi-Fi" : "Bluetooth broadcast paused: Venus OS talks over Wi-Fi");
    }
    if (!wanted) {
      advRestart = false;
      if (advertising->isAdvertising()) advertising->stop();
    } else if (advRestart || !advertising->isAdvertising()) {
      if (!advRestart) { advRestarts++; dlog("BT broadcast had stopped: started again"); }
      advRestart = false;
      advertising->start();
    }
  }
  linkPoll();
}

bool ble_cmd(const String &cmd, String &rest) {
  if (cmd == "ota") {
    if (rest.startsWith("begin ")) {
      if (wifi_otaBusy()) { out->print("error ota: another update is running"); return true; }
      String sz, md5; splitWord(rest.substring(6), sz, md5);
      uint32_t size = (uint32_t)sz.toInt();
      if (otaActive) Update.abort();
      otaActive = false; otaFailed = false; otaGot = 0; otaSize = size; otaLastData = millis();
      if (size == 0 || !Update.begin(size)) { out->print(String("error ota begin: ") + Update.errorString()); return true; }
      if (md5.length() == 32) Update.setMD5(md5.c_str());
      otaActive = true;
      dlog("BT update started: %lu bytes", (unsigned long)size);
      uint16_t mtu = linkServer ? linkServer->getPeerMTU(linkServer->getConnId()) : 23;
      out->printf("ok ota begin mtu=%u", (unsigned)mtu);
    } else if (rest == "status") {
      if (!otaActive) out->print("ota idle");
      else out->printf("ota %s %lu/%lu", otaFailed ? "failed" : "active", (unsigned long)otaGot, (unsigned long)otaSize);
    } else if (rest == "end") {
      if (!otaActive) { out->print("error ota: not started"); return true; }
      otaActive = false;
      if (otaFailed || otaGot != otaSize) {
        Update.abort();
        out->printf("error ota: %s", otaFailed ? "not an app image, or flash write failed" : "file incomplete");
      } else if (!Update.end(true)) {
        out->print(String("error ota end: ") + Update.errorString());
      } else {
        dlog("BT update complete: restarting");
        otaRestartAt = nonZero(millis() + 1500);
        out->print("ok ota done, restarting");
      }
    } else if (rest == "abort") {
      ble_otaAbort();
      out->print("ok ota aborted");
    } else {
      out->print("ota begin <size> <md5> | status | end | abort");
    }
    return true;
  }
  return false;
}
