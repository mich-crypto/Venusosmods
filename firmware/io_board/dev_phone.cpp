// The owner's iPhone over Bluetooth Low Energy, for the van's alarm (Auto: armed while the iPhone is away).
//
// An iPhone sends BLE advertisements all the time, also locked, but from an address that changes every
// ~15 minutes (a "resolvable private address"). Its Identity Resolving Key (IRK) tells which of those
// addresses are the iPhone's: address = prand (24 bit) + hash (24 bit), hash = AES-128(IRK, prand).
// The IRK is learned once by pairing: "phone pair" restarts the board into a pairing mode in which it
// shows up as "Van alarm" in the iPhone's Settings → Bluetooth (as a keyboard, so iOS lists it); after
// the pairing the IRK is kept, the bond is deleted and the board restarts normally. The iPhone's IRK does
// not change, so "Forget this device" on the iPhone afterwards is fine.
//
// Normal mode: a passive scan (30 ms every 300 ms) beside the advertising and the link to the Pi. The
// iPhone's last seen time and signal go to the Pi in "io" (phone.seen = seconds ago).
#include "devices.h"
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEHIDDevice.h>
#include <BLESecurity.h>
#include "mbedtls/aes.h"
#include "host/ble_hs.h"
#include "host/ble_store.h"
#include "store/config/ble_store_config.h"

#define PAIR_WINDOW_MS   (3UL * 60UL * 1000UL)
#define SCAN_ITVL        480    // 300 ms (0.625 ms units)
#define SCAN_WINDOW      48     // 30 ms: 10 % duty

static uint8_t irkBE[16];        // the key, most significant byte first (as AES takes it)
static bool haveIrk = false;
static mbedtls_aes_context aes;
static volatile uint32_t lastSeen = 0;      // millis() of the last advertisement from the iPhone
static volatile int8_t lastRssi = 0;
static volatile uint32_t matches = 0;
static uint8_t knownRpa[6];                 // the iPhone's current address: most adverts are a plain compare
static bool knownValid = false;
static bool scanning = false;
static uint32_t scanRetryAt = 0;

static bool pairingMode = false, pairedNow = false;
static uint32_t pairingSince = 0;
static String pairMsg = "";

// ------------------------------------------------------------------ resolving
// addr: NimBLE order (least significant byte first). True when addr is the iPhone's.
static bool resolves(const uint8_t *addr) {
  if ((addr[5] & 0xC0) != 0x40) return false;              // not a resolvable private address
  uint8_t in[16] = {0}, out[16];
  in[13] = addr[5]; in[14] = addr[4]; in[15] = addr[3];      // prand, MSB first, after 13 zero bytes
  mbedtls_aes_crypt_ecb(&aes, MBEDTLS_AES_ENCRYPT, in, out);
  return out[13] == addr[2] && out[14] == addr[1] && out[15] == addr[0];
}

static int onDisc(struct ble_gap_event *ev, void *) {
  if (ev->type == BLE_GAP_EVENT_DISC) {
    const ble_addr_t &a = ev->disc.addr;
    if (a.type != BLE_ADDR_RANDOM) return 0;
    bool mine = knownValid && memcmp(a.val, knownRpa, 6) == 0;
    if (!mine && haveIrk && resolves(a.val)) { memcpy(knownRpa, a.val, 6); knownValid = true; mine = true; }
    if (mine) { lastSeen = millis(); lastRssi = ev->disc.rssi; matches++; }
  } else if (ev->type == BLE_GAP_EVENT_DISC_COMPLETE) {
    scanning = false;
    scanRetryAt = millis() + 2000;
  }
  return 0;
}

static void startScan() {
  if (!haveIrk || scanning || !btEnabled) return;
  struct ble_gap_disc_params p = {};
  p.itvl = SCAN_ITVL;
  p.window = SCAN_WINDOW;
  p.passive = 1;
  p.filter_duplicates = 0;                                  // every advert: the iPhone repeats its address
  uint8_t own;
  if (ble_hs_id_infer_auto(0, &own) != 0) own = BLE_OWN_ADDR_PUBLIC;
  int rc = ble_gap_disc(own, BLE_HS_FOREVER, &p, onDisc, nullptr);
  scanning = rc == 0 || rc == BLE_HS_EALREADY;
  if (!scanning) { scanRetryAt = millis() + 10000; dlog("phone scan not started (%d)", rc); }
}

static void loadIrk() {
  prefs.begin("phone", true);
  haveIrk = prefs.getBytes("irk", irkBE, 16) == 16;
  prefs.end();
  if (haveIrk) { mbedtls_aes_init(&aes); mbedtls_aes_setkey_enc(&aes, irkBE, 128); }
  knownValid = false;
}

static void saveIrk(const uint8_t *be) {
  prefs.begin("phone", false);
  if (be) prefs.putBytes("irk", be, 16); else prefs.remove("irk");
  prefs.end();
  if (haveIrk) mbedtls_aes_free(&aes);
  loadIrk();
}

// ------------------------------------------------------------------ pairing mode
class PairSecurity : public BLESecurityCallbacks {
  void onAuthenticationComplete(ble_gap_conn_desc *desc, int status) override {
    pairMsg = status == 0 ? "paired" : "pairing failed (" + String(status) + ")";
    dlog("phone pairing: %s", pairMsg.c_str());
    if (status == 0) pairedNow = true;
  }
  bool onConfirmPIN(uint32_t) override { return true; }     // "Just Works": the iPhone asks "Pair?"
};

class PairServer : public BLEServerCallbacks {
  void onConnect(BLEServer *s, ble_gap_conn_desc *d) override {
    pairMsg = "iPhone connected, pairing…";
    int rc = -1;
    bool ok = BLESecurity::startSecurity(d->conn_handle, &rc);   // ask for pairing at once
    dlog("phone pairing: a device connected, pairing requested %s (rc %d)", ok ? "ok" : "FAILED", rc);
  }
  void onDisconnect(BLEServer *s) override {
    BLESecurity::resetSecurity();
    if (!pairedNow) { dlog("phone pairing: disconnected (%s)", pairMsg.c_str()); BLEDevice::startAdvertising(); }
  }
};

static const uint8_t REPORT_MAP[] = {                       // a minimal keyboard: iOS lists HID devices only
  0x05, 0x01, 0x09, 0x06, 0xA1, 0x01, 0x85, 0x01, 0x05, 0x07, 0x19, 0xE0, 0x29, 0xE7, 0x15, 0x00,
  0x25, 0x01, 0x75, 0x01, 0x95, 0x08, 0x81, 0x02, 0x95, 0x01, 0x75, 0x08, 0x81, 0x01, 0x95, 0x06,
  0x75, 0x08, 0x15, 0x00, 0x25, 0x65, 0x05, 0x07, 0x19, 0x00, 0x29, 0x65, 0x81, 0x00, 0xC0 };

// Called by ble_begin(): true = the board is in pairing mode (no link to the Pi until it restarts).
bool phone_pairingBegin() {
  prefs.begin("phone", false);
  bool want = prefs.getBool("pair", false);
  if (want) prefs.remove("pair");                           // once: a crash does not loop into pairing
  prefs.end();
  if (!want) return false;
  pairingMode = true;
  pairingSince = millis();
  pairMsg = "waiting: open Settings → Bluetooth on the iPhone and tap \"Van alarm\"";
  BLEDevice::init("Van alarm");
  ble_store_clear();                                        // no old bond may pass for the new one
  // a new random address: the iPhone's "Van alarm" entry never meets the board's normal address
  uint8_t rnd[6];
  esp_fill_random(rnd, 6);
  rnd[5] |= 0xC0;                                           // static random address
  int rc = ble_hs_id_set_rnd(rnd);
  bool rndOk = rc == 0 && BLEDevice::setOwnAddrType(BLE_OWN_ADDR_RANDOM);
  dlog("phone pairing: own address %s (rc %d)", rndOk ? "random" : "public (random refused)", rc);
  // security through the library (startSecurity() does nothing unless it is switched on there):
  // bonding, no MITM ("Just Works": the iPhone asks "Pair?"), secure connections, and both sides hand over
  // their identity key - the iPhone's IRK is what this is all for
  BLESecurity *sec = new BLESecurity();
  sec->setAuthenticationMode(true, false, true);
  sec->setCapability(ESP_IO_CAP_NONE);
  sec->setInitEncryptionKey(ESP_BLE_ENC_KEY_MASK | ESP_BLE_ID_KEY_MASK);
  sec->setRespEncryptionKey(ESP_BLE_ENC_KEY_MASK | ESP_BLE_ID_KEY_MASK);
  ble_hs_cfg.sm_our_key_dist = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;
  ble_hs_cfg.sm_their_key_dist = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;
  BLEDevice::setSecurityCallbacks(new PairSecurity());
  BLEServer *srv = BLEDevice::createServer();
  srv->setCallbacks(new PairServer());
  BLEHIDDevice *hid = new BLEHIDDevice(srv);
  hid->manufacturer()->setValue(String("Venus OS mods"));    // manufacturer() creates it; the String form only sets it
  hid->pnp(0x02, 0xe502, 0xa111, 0x0210);
  hid->hidInfo(0x00, 0x01);
  hid->reportMap((uint8_t *)REPORT_MAP, sizeof(REPORT_MAP));
  hid->inputReport(1);
  hid->startServices();
  BLEAdvertising *adv = BLEDevice::getAdvertising();
  adv->setAppearance(0x03C1);                               // keyboard
  adv->addServiceUUID(hid->hidService()->getUUID());
  adv->setScanResponse(false);                              // all in one packet: name, keyboard, HID service
  adv->setName("Van alarm");
  bool started = adv->start();
  dlog("phone pairing: advertising as \"Van alarm\" %s", started ? "started" : "FAILED");
  pairMsg = started ? pairMsg : String("could not start Bluetooth advertising: restart the board and try again");
  dlog("phone pairing mode: \"Van alarm\" for 3 min");
  Serial.println("Phone pairing mode: open Settings -> Bluetooth on the iPhone and tap \"Van alarm\".");
  return true;
}

// the iPhone's identity key in the bond store (it arrives after encryption is on, in the key exchange)
static bool storedIrk(uint8_t *be) {
  ble_addr_t peers[MYNEWT_VAL(BLE_STORE_MAX_BONDS)];
  int n = 0;
  if (ble_store_util_bonded_peers(peers, &n, MYNEWT_VAL(BLE_STORE_MAX_BONDS)) != 0) return false;
  for (int i = n - 1; i >= 0; i--) {
    struct ble_store_key_sec key = {};
    struct ble_store_value_sec val = {};
    key.peer_addr = peers[i];
    if (ble_store_read_peer_sec(&key, &val) == 0 && val.irk_present) {
      for (int b = 0; b < 16; b++) be[b] = val.irk[15 - b];   // the store keeps it LSB first
      return true;
    }
  }
  return false;
}

static void finishPairing() {
  uint8_t be[16];
  bool got = false;
  for (int i = 0; i < 20 && !(got = storedIrk(be)); i++) delay(250);   // up to 5 s for the key exchange
  if (got) saveIrk(be);
  ble_store_clear();                                        // the bond itself is not needed
  dlog(got ? "phone paired: key stored" : "phone paired, but it sent no identity key");
  Serial.println(got ? "Phone paired: key stored. Restarting." : "Paired, but no identity key received. Restarting.");
  delay(300);
  ESP.restart();
}

// ------------------------------------------------------------------ device
void phone_begin() { loadIrk(); }

void phone_poll() {
  if (pairingMode) {
    static uint32_t tCheck = 0;
    uint8_t be[16];
    if (pairedNow) finishPairing();
    else if (millis() - tCheck > 500) {                     // the callback may not come: look in the store
      tCheck = millis();
      if (storedIrk(be)) { dlog("phone pairing: key found in the bond store"); finishPairing(); }
    }
    if (millis() - pairingSince > PAIR_WINDOW_MS) {
      dlog("phone pairing mode ended: nothing paired");
      delay(100);
      ESP.restart();
    }
    return;
  }
  if (haveIrk && !scanning && (int32_t)(millis() - scanRetryAt) >= 0) startScan();
}

String phone_json() {
  String j = "{\"paired\":" + String(jb(haveIrk)) + ",\"pairing\":" + String(jb(pairingMode));
  if (pairingMode) j += ",\"msg\":\"" + pairMsg + "\"";
  if (haveIrk) j += ",\"scan\":" + String(jb(scanning)) + ",\"seen\":" + (lastSeen ? String((millis() - lastSeen) / 1000) : String(-1)) +
                    ",\"rssi\":" + String(lastSeen ? lastRssi : 0);
  return j + "}";
}

const char *phone_help() {
  return
    "Phone (the alarm's Auto mode, Bluetooth):\n"
    "  phone               paired? last seen, signal\n"
    "  phone pair          restart into pairing mode for 3 min: on the iPhone Settings -> Bluetooth, tap \"Van alarm\"\n"
    "  phone forget        forget the phone's key\n"
    "  phone key <32 hex>  set the phone's identity key (IRK) by hand, most significant byte first\n";
}

bool phone_cmd(const String &cmd, String &rest) {
  if (cmd != "phone") return false;
  String a = rest; a.trim();
  String low = a; low.toLowerCase();
  if (low == "pair") {
    if (!btEnabled) { out->print("error phone pair: Bluetooth is off (bt on)"); return true; }
    prefs.begin("phone", false); prefs.putBool("pair", true); prefs.end();
    rebootAt = nonZero(millis() + 1500);
    dlog("phone pairing asked for: restarting");
    out->print("ok phone pair: restarting into pairing mode for 3 min. On the iPhone: Settings -> Bluetooth, tap \"Van alarm\", then Pair.");
  } else if (low == "forget") {
    saveIrk(nullptr);
    out->print("ok phone forgotten");
  } else if (low.startsWith("key ")) {
    String h = a.substring(4); h.trim(); h.replace(" ", ""); h.replace(":", "");
    uint8_t be[16];
    bool ok = h.length() == 32;
    for (int i = 0; ok && i < 16; i++) {
      char *end;
      String byteHex = h.substring(i * 2, i * 2 + 2);
      be[i] = (uint8_t)strtol(byteHex.c_str(), &end, 16);
      ok = *end == 0;
    }
    if (!ok) { out->print("error phone key: 32 hex digits"); return true; }
    saveIrk(be);
    out->print("ok phone key stored");
  } else {
    out->print("phone " + phone_json());
  }
  return true;
}
