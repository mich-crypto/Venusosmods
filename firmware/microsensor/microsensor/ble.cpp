// Paired iPhones nearby, by Bluetooth.
//
// Pairing (once per phone): "Pair iPhone" on the page makes the sensor show up for 3 min in the iPhone's
// Settings -> Bluetooth as a small remote control (a HID device, like a camera shutter button; it never sends
// a key). Tapping it pairs the phone, and the phone hands over its identity key (IRK). The sensor keeps that key
// and from then on recognises the phone's changing Bluetooth addresses (logic.h, rpaMatches). It only listens:
// after pairing it doesn't advertise or connect any more.
//
// Bluetooth takes memory the HTTPS connection to GitHub needs: ble_pauseForNet() turns it off for updates.
#include "common.h"
#include <BLE.h>
#include <Preferences.h>

static const int MAXP = 8, PHONES = 4;          // slots 0-3 iPhones (key), 4-7 devices (fixed address)
static const uint32_t LEARN_MS = 120000;
static const uint32_t PAIR_MS = 180000;

struct Phone { bool used; bool dev; char name[25]; uint8_t irk[16]; };
static Phone ph[MAXP];
static int16_t phRssi[MAXP];
static uint32_t phSeen[MAXP];
static bool phHeard[MAXP], phNear[MAXP];
// The phone's identity address. Once a phone is bonded, the Bluetooth controller resolves its private addresses
// itself and reports this fixed address instead: match on it too. Found again at each start from the bonds.
static uint8_t phId[MAXP][6];
static bool phIdOk[MAXP];
static AddrCache cache;
static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;

static bool up = false, srvMade = false, deadUntilRestart = false, loaded = false;
static uint32_t lastTry = 0, holdUntil = 0, pairUntil = 0;
static String err, msg;
static BLEServer srv;
static volatile bool authDone = false, authOk = false;
static volatile uint16_t connHandle = 0xFFFF;
static volatile bool secPending = false;
static BTAddress authAddr;
static uint32_t dropAt = 0, restartAt = 0;
static bool pairBoot = false;
// Pairing runs in its own start of the sensor (the pairing server takes memory that HTTPS and normal running
// need): "Pair iPhone" restarts into pairing, and the end of pairing restarts back. These survive a restart.
static const uint32_t MAGIC = 0x50a1e7c3;
RTC_NOINIT_ATTR static uint32_t rtcPair, rtcMsgMagic;
RTC_NOINIT_ATTR static char rtcMsg[160];

static void setMsg(const String &m) {
  msg = m;
  strlcpy(rtcMsg, m.c_str(), sizeof rtcMsg);
  rtcMsgMagic = MAGIC;
}

static void restartSoon(uint32_t ms) {
  if (!restartAt) restartAt = millis() + ms;
}

// ------------------------------------------------------------------ stored phones
static void loadPhones() {
  Preferences p;
  memset(ph, 0, sizeof ph);
  if (p.begin("phones", true)) {
    for (int i = 0; i < MAXP; i++) {
      bool dev = i >= PHONES;
      String k = (dev ? "a" : "k") + String(i);
      if (p.getBytesLength(k.c_str()) != (dev ? 6u : 16u)) continue;
      if (dev) { p.getBytes(k.c_str(), phId[i], 6); phIdOk[i] = true; }
      else p.getBytes(k.c_str(), ph[i].irk, 16);
      String n = p.getString(("n" + String(i)).c_str(), (dev ? "Device " + String(i - PHONES + 1) : "iPhone " + String(i + 1)));
      strlcpy(ph[i].name, n.c_str(), sizeof ph[i].name);
      ph[i].used = true; ph[i].dev = dev;
    }
    p.end();
  }
  loaded = true;
  if (rtcMsgMagic == MAGIC) { rtcMsg[sizeof rtcMsg - 1] = 0; msg = rtcMsg; }
  rtcMsgMagic = 0;                                                // shown after this one restart only
  if (rtcPair == MAGIC) { pairBoot = true; pairUntil = millis() + PAIR_MS + 10000; dlog("pairing mode: Bluetooth starts in a few seconds"); }
  rtcPair = 0;
}

static void savePhone(int i) {
  Preferences p;
  if (!p.begin("phones", false)) return;
  String k = (i >= PHONES ? "a" : "k") + String(i), n = "n" + String(i);
  if (ph[i].used) {
    if (i >= PHONES) p.putBytes(k.c_str(), phId[i], 6); else p.putBytes(k.c_str(), ph[i].irk, 16);
    p.putString(n.c_str(), ph[i].name);
  }
  else { p.remove(k.c_str()); p.remove(n.c_str()); }
  p.end();
}

// ------------------------------------------------------------------ scanning
static volatile uint32_t nPkt = 0, nRpa = 0, nMatch = 0, nConn = 0, nId = 0;
static volatile int8_t matchMode = -1;     // which byte order matched (0 = as the spec says), for the page

// One phone against one address, in all four byte orders: the spec order first. The library's byte order
// for addresses and keys isn't documented for every path; a wrong guess would just never match.
static int matchAny(const uint8_t irk[16], const uint8_t a[6]) {
  uint8_t ar[6], ir[16];
  for (int i = 0; i < 6; i++) ar[i] = a[5 - i];
  for (int i = 0; i < 16; i++) ir[i] = irk[15 - i];
  if (rpaMatches(irk, a)) return 0;
  if (rpaMatches(ir, a)) return 1;
  if (rpaMatches(irk, ar)) return 2;
  if (rpaMatches(ir, ar)) return 3;
  return -1;
}

// What the last matched packet said about itself (for the page: is it really the phone?)
static uint8_t lastAddr[6], lastMfr[10], lastAddrType = 0;
static uint8_t lastMfrLen = 0;
static char lastName[17] = "";

static void noteMatch(const BLEAdvertisedDevice &d) {
  size_t len = 0;
  const uint8_t *m = d.getManufacturerData(&len);
  String n = d.haveName() ? d.getName() : String("");
  portENTER_CRITICAL(&mux);
  memcpy(lastAddr, d.getAddress().data(), 6);
  lastAddrType = (uint8_t)d.getAddressType();
  lastMfrLen = m ? (uint8_t)(len < sizeof lastMfr ? len : sizeof lastMfr) : 0;
  if (m) memcpy(lastMfr, m, lastMfrLen);
  strlcpy(lastName, n.c_str(), sizeof lastName);
  portEXIT_CRITICAL(&mux);
}

static void hit(int who, int rssi) {
  nMatch++;
  portENTER_CRITICAL(&mux);
  phRssi[who] = phHeard[who] ? (int16_t)((3 * phRssi[who] + rssi) / 4) : (int16_t)rssi;
  phSeen[who] = millis();
  phHeard[who] = true;
  portEXIT_CRITICAL(&mux);
}

// "Add device": the devices with a fixed address heard lately (a watch, tag or beacon; phones use changing ones)
struct Seen { uint8_t a[6]; char name[21]; int16_t rssi; uint16_t maker; uint32_t seen; };
static const int NSEEN = 16;
static Seen seenT[NSEEN];
static int nSeen = 0;
static uint32_t learnUntil = 0;
// Guided adding: the device held against the sensor is much stronger than anything else. Once one stays
// >= -55 dBm and 12 dB above the next for 3 s, it is offered ("Add fenix 7?"). "Not this one" skips it.
static uint8_t candA[6], foundA[6], skipA[4][6];
static int candN = 0, nSkip = 0;
static bool found = false;

static bool fixedAddr(const BLEAdvertisedDevice &d) {
  uint8_t t = (uint8_t)d.getAddressType();
  if (t == BTAddress::Public || t == BTAddress::PublicID || t == BTAddress::RandomID) return true;
  return (d.getAddress().data()[5] & 0xC0) == 0xC0;              // random static
}

static void noteSeen(const BLEAdvertisedDevice &d) {
  const uint8_t *a = d.getAddress().data();
  String n = d.haveName() ? d.getName() : String("");
  uint16_t mk = d.haveManufacturerData() ? d.getManufacturerCompanyId() : 0xFFFF;
  int rssi = d.getRSSI();
  uint32_t now = millis();
  portENTER_CRITICAL(&mux);
  int slot = -1;
  for (int i = 0; i < nSeen; i++) if (!memcmp(seenT[i].a, a, 6)) { slot = i; break; }
  if (slot < 0) {
    if (nSeen < NSEEN) slot = nSeen++;
    else { slot = 0; for (int i = 1; i < NSEEN; i++) if ((int32_t)(seenT[i].seen - seenT[slot].seen) < 0) slot = i; }
    memcpy(seenT[slot].a, a, 6); seenT[slot].name[0] = 0; seenT[slot].rssi = (int16_t)rssi; seenT[slot].maker = 0xFFFF;
  }
  Seen &e = seenT[slot];
  e.rssi = (int16_t)((e.rssi + rssi) / 2);
  e.seen = now;
  if (n.length()) strlcpy(e.name, n.c_str(), sizeof e.name);
  if (mk != 0xFFFF) e.maker = mk;
  portEXIT_CRITICAL(&mux);
}

static void onAdv(const BLEAdvertisedDevice &d) {
  nPkt++;
  const uint8_t *a = d.getAddress().data();
  if (learnUntil && fixedAddr(d)) noteSeen(d);
  for (int i = 0; i < MAXP; i++) {
    bool same;
    portENTER_CRITICAL(&mux);
    same = ph[i].used && phIdOk[i] && !memcmp(phId[i], a, 6);
    portEXIT_CRITICAL(&mux);
    if (same) { nId++; noteMatch(d); hit(i, d.getRSSI()); return; }
  }
  if (!isResolvableAddr(a) && (a[0] & 0xC0) != 0x40) return;   // not a private address in either order
  nRpa++;
  int8_t who;
  bool known;
  portENTER_CRITICAL(&mux);
  known = cache.find(a, who);
  portEXIT_CRITICAL(&mux);
  if (!known) {
    who = -1;
    for (int i = 0; i < MAXP && who < 0; i++) {
      uint8_t irk[16];
      bool used;
      portENTER_CRITICAL(&mux);
      used = ph[i].used;
      memcpy(irk, ph[i].irk, 16);
      portEXIT_CRITICAL(&mux);
      if (!used || ph[i].dev) continue;
      int m = matchAny(irk, a);
      if (m >= 0) { who = i; matchMode = m; }
    }
    portENTER_CRITICAL(&mux);
    cache.put(a, who);
    portEXIT_CRITICAL(&mux);
  }
  if (who < 0) return;
  noteMatch(d);
  hit(who, d.getRSSI());
}

// Each bond whose key belongs to one of our phones gives that phone's identity address.
static void mapBonds() {
  int found = 0;
  for (const BTAddress &b : BLE.getSecurity().getBondedDevices()) {
    uint8_t irk[16];
    if (!BLE.getPeerIRK(b, irk)) continue;
    for (int i = 0; i < PHONES; i++) {
      if (!ph[i].used || memcmp(ph[i].irk, irk, 16)) continue;
      portENTER_CRITICAL(&mux);
      memcpy(phId[i], b.data(), 6); phIdOk[i] = true;
      portEXIT_CRITICAL(&mux);
      found++;
    }
  }
  dlog("Bluetooth: %d paired phone(s) found in the bonds", found);
}

// ------------------------------------------------------------------ pairing server
// A consumer-control remote with volume up/down (never sent): iOS lists it under Settings -> Bluetooth.
static const uint8_t REPORT_MAP[] = {
  0x05, 0x0C, 0x09, 0x01, 0xA1, 0x01, 0x85, 0x01, 0x15, 0x00, 0x25, 0x01, 0x75, 0x01,
  0x95, 0x02, 0x09, 0xE9, 0x09, 0xEA, 0x81, 0x02, 0x95, 0x06, 0x81, 0x03, 0xC0};

static String bleName() {
  String n = cfg.name.length() ? cfg.name : String("Micro sensor");
  return n.substring(0, 18);
}

static bool makeServer() {
  if (srvMade) return true;
  BLESecurity sec = BLE.getSecurity();
  sec.setIOCapability(BLEIOCapability::NoInputNoOutput);
  sec.setAuthenticationMode(true, false, true);          // bond, no PIN (Just Works), Secure Connections
  sec.setInitiatorKeys(BLESecurity::KeyDist::EncKey | BLESecurity::KeyDist::IdKey);
  sec.setResponderKeys(BLESecurity::KeyDist::EncKey | BLESecurity::KeyDist::IdKey);
  sec.onAuthenticationComplete([](const BLEConnInfo &c, bool ok) {
    authAddr = c.getIdAddress(); authOk = ok; connHandle = c.getHandle(); authDone = true;
  });
  srv = BLE.createServer();
  if (!srv) { err = "Bluetooth: no server"; return false; }
  srv.advertiseOnDisconnect(false);
  srv.onConnect([](BLEServer &, const BLEConnInfo &c) { connHandle = c.getHandle(); secPending = true; nConn++; });
  srv.onDisconnect([](BLEServer &, const BLEConnInfo &, uint8_t) { connHandle = 0xFFFF; });
  BLEHIDDevice hid(srv);
  hid.manufacturer("Venus Mods");
  hid.pnp(0x02, 0x303A, 0x8001, 0x0100);
  hid.hidInfo(0x00, 0x01);
  hid.reportMap(REPORT_MAP, sizeof REPORT_MAP);
  hid.inputReport(1);
  if (!srv.start()) { err = "Bluetooth: server did not start"; return false; }
  srvMade = true;
  return true;
}

static int addPhone(const uint8_t irk[16]) {
  for (int i = 0; i < PHONES; i++) if (ph[i].used && !memcmp(ph[i].irk, irk, 16)) return -2 - i;   // already known
  for (int i = 0; i < PHONES; i++) {
    if (ph[i].used) continue;
    portENTER_CRITICAL(&mux);
    ph[i].used = true;
    memcpy(ph[i].irk, irk, 16);
    snprintf(ph[i].name, sizeof ph[i].name, "iPhone %d", i + 1);
    phHeard[i] = phNear[i] = false;
    cache.clear();
    portEXIT_CRITICAL(&mux);
    savePhone(i);
    return i;
  }
  return -1;
}

static void stopPairing() {
  pairUntil = 0;
  if (!up) return;
  BLEAdvertising adv = BLE.getAdvertising();
  if (adv && adv.isAdvertising()) adv.stop();
}

static void afterAuth() {
  authDone = false;
  dlog("pairing: %s", authOk ? "phone paired" : "pairing failed");
  if (!authOk) { setMsg("Pairing failed. Try again; if the iPhone already lists the sensor, tap (i) → Forget This Device first."); restartSoon(3000); return; }
  uint8_t irk[16];
  bool got = BLE.getPeerIRK(authAddr, irk);
  if (!got) {                                                       // the bond under another address form
    for (const BTAddress &b : BLE.getSecurity().getBondedDevices()) if (BLE.getPeerIRK(b, irk)) { got = true; break; }
  }
  if (!got) { setMsg("The phone paired but did not hand over its Bluetooth identity. Try again."); dlog("pair: no IRK"); }
  else {
    int r = addPhone(irk);
    if (r >= 0) { portENTER_CRITICAL(&mux); memcpy(phId[r], authAddr.data(), 6); phIdOk[r] = true; portEXIT_CRITICAL(&mux); }
    if (r >= 0) setMsg(String("Paired: ") + ph[r].name + ". Rename it below if you like.");
    else if (r == -1) setMsg("Already 4 phones paired: forget one first.");
    else setMsg(String("This phone was already paired (") + ph[-2 - r].name + ").");
    dlog("pair: %s", msg.c_str());
    stopPairing();
  }
  dropAt = millis() + 1500;                                         // let the phone finish, then hang up
  restartSoon(4000);                                                // back to normal running
}

static String openPairing() {
  dlog("pairing: setting up");
  if (!makeServer()) { dlog("pairing: %s", err.c_str()); return err; }
  BLEAdvertising adv = BLE.getAdvertising();
  adv.reset();
  adv.setName(bleName());
  adv.addServiceUUID(BLEUUID((uint16_t)0x1812));
  adv.setAppearance(0x03C0);
  adv.setScanResponse(true);
  BTStatus as = adv.start(PAIR_MS);
  if (!as) { dlog("pairing: advertising failed: %s", as.toString()); return String("Bluetooth: could not advertise (") + as.toString() + ")"; }
  pairUntil = millis() + PAIR_MS;
  dlog("pairing: open for 3 min as '%s' (advertising %s)", bleName().c_str(), adv.isAdvertising() ? "on" : "OFF");
  return "";
}

// ------------------------------------------------------------------ start / stop
static void startBle() {
  BTStatus s = BLE.begin(bleName());
  if (!s) { err = String("Bluetooth did not start: ") + s.toString(); dlog("%s", err.c_str()); return; }
  BLEScan sc = BLE.getScan();
  if (!sc) { err = "no Bluetooth scanner"; return; }
  sc.setActiveScan(false);           // listen only
  sc.setInterval(100);
  sc.setWindow(30);                  // 30 % of the time: Wi-Fi keeps the radio the rest
  sc.setFilterDuplicates(false);     // every packet: the signal strength stays current
  sc.onResult(onAdv);
  up = true; err = "";
  dlog("Bluetooth on");
  mapBonds();
}

static void bleOff() {
  BLEScan sc = BLE.getScan();
  if (sc && sc.isScanning()) sc.stop();
  stopPairing();
  BLE.end(false);
  up = false;
}

void ble_pauseForNet(bool forUpdate) {
  if (!up) return;
  if (pairUntil) setMsg("Pairing stopped for the update. Press Pair iPhone again.");
  bleOff();
  holdUntil = millis() + (forUpdate ? 600000 : 30000);
  dlog("Bluetooth off for %s", forUpdate ? "the update" : "GitHub");
}

String ble_cmd(const String &word, const String &rest) {
  if (!loaded) loadPhones();
  if (word == "phone-pair") {
    if (!cfg.phOn) return "Turn on iPhone detection in Settings first.";
    if (ota_busy()) return "An update is running.";
    if (pairBoot && up) { String e = openPairing(); return e.length() ? e : "Pairing open."; }
    rtcPair = MAGIC;
    msg = "";
    rtcMsgMagic = 0;
    restartSoon(800);
    return millis() > 65000 ? "Restarting into pairing mode: the page is back in about 15 s."
                            : "Restarting into pairing mode within a minute (a fresh update must run 1 min first).";
  }
  if (word == "device-learn") {
    if (!cfg.phOn) return "Turn on detection in Settings → Phones first.";
    if (ota_busy()) return "An update is running.";
    if (pairBoot) return "Pairing an iPhone is running: try again after it.";
    if (!up) { holdUntil = 0; lastTry = millis(); startBle(); if (!up) return err; }
    portENTER_CRITICAL(&mux); nSeen = 0; portEXIT_CRITICAL(&mux);
    learnUntil = millis() + LEARN_MS;
    found = false; candN = 0; nSkip = 0;
    BLEScan sc = BLE.getScan();
    if (sc && sc.isScanning()) sc.stop();                 // the next round asks for names (active scan)
    dlog("devices: listening for 2 min");
    return "Listening for 2 minutes: hold the device next to the sensor.";
  }
  if (word == "device-stop") { learnUntil = 0; found = false; return "Stopped."; }
  if (word == "device-skip") {
    if (found && nSkip < 4) memcpy(skipA[nSkip++], foundA, 6);
    found = false; candN = 0;
    return "Looking for another one.";
  }
  if (word == "device-add") {
    uint8_t a[6];
    unsigned v[6];
    if (sscanf(rest.c_str(), "%x:%x:%x:%x:%x:%x", &v[0], &v[1], &v[2], &v[3], &v[4], &v[5]) != 6) return "No such device.";
    for (int k = 0; k < 6; k++) a[k] = (uint8_t)v[5 - k];
    for (int i = PHONES; i < MAXP; i++) if (ph[i].used && !memcmp(phId[i], a, 6)) return String("Already added (") + ph[i].name + ").";
    int slot = -1;
    for (int i = PHONES; i < MAXP && slot < 0; i++) if (!ph[i].used) slot = i;
    if (slot < 0) return "Already 4 devices: forget one first.";
    char nm[25] = "";
    portENTER_CRITICAL(&mux);
    for (int i = 0; i < nSeen; i++) if (!memcmp(seenT[i].a, a, 6)) strlcpy(nm, seenT[i].name, sizeof nm);
    if (!nm[0]) snprintf(nm, sizeof nm, "Device %d", slot - PHONES + 1);
    ph[slot].used = true; ph[slot].dev = true;
    strlcpy(ph[slot].name, nm, sizeof ph[slot].name);
    memcpy(phId[slot], a, 6); phIdOk[slot] = true;
    phHeard[slot] = phNear[slot] = false;
    portEXIT_CRITICAL(&mux);
    savePhone(slot);
    learnUntil = 0; found = false;
    dlog("devices: added %s", nm);
    return String("Added: ") + nm + ".";
  }
  if (word == "phone-stop") { stopPairing(); msg = ""; if (pairBoot) restartSoon(800); return "Stopped."; }
  int i = rest.toInt();
  if (i < 0 || i >= MAXP || !ph[i].used || !isDigit(rest.length() ? rest[0] : 'x')) return "Not in the list.";
  if (word == "phone-forget") {
    portENTER_CRITICAL(&mux);
    ph[i].used = false; phHeard[i] = phNear[i] = false; phIdOk[i] = false; cache.clear();
    portEXIT_CRITICAL(&mux);
    savePhone(i);
    return "Forgotten.";
  }
  if (word == "phone-name") {
    int sp = rest.indexOf(' ');
    String n = sp > 0 ? rest.substring(sp + 1) : String("");
    n.trim();
    if (!n.length() || n.length() > 24) return "A name of 1 to 24 characters.";
    portENTER_CRITICAL(&mux);
    strlcpy(ph[i].name, n.c_str(), sizeof ph[i].name);
    portEXIT_CRITICAL(&mux);
    savePhone(i);
    return "Renamed.";
  }
  return "unknown command";
}

void ble_poll() {
  if (!loaded) loadPhones();
  uint32_t now = millis();
  // A restart in the first minute after an update makes the bootloader go back to the old firmware
  // (ota_guard.h): wait until the new one has passed its trial.
  if (restartAt && (int32_t)(now - restartAt) >= 0 && !ota_busy() && now > 65000) {
    dlog("restart (%s)", pairBoot ? "pairing done" : "into pairing");
    hist_save();
    delay(100);
    ESP.restart();
  }
  bool anyPhone = false;
  for (int i = 0; i < MAXP; i++) anyPhone |= ph[i].used;
  if (!cfg.phOn) {
    if (up && !srvMade) bleOff();
    else if (up) { BLEScan sc = BLE.getScan(); if (sc && sc.isScanning()) sc.stop(); stopPairing(); }
    for (int i = 0; i < MAXP; i++) phNear[i] = false;
    return;
  }
  if (ota_busy() || deadUntilRestart) return;
  if (holdUntil && (int32_t)(now - holdUntil) < 0) return;
  holdUntil = 0;
  if (!up) {
    if (!anyPhone && !pairBoot && !learnUntil) return;   // nothing to look for: Bluetooth stays off
    if (srvMade) { restartSoon(1000); return; }      // the pairing server can't be set up twice in one run
    if (lastTry && now - lastTry < 60000) return;
    if (now < 8000u) return;                         // Wi-Fi first: starting both at once can hang
    lastTry = now ? now : 1;
    dlog("Bluetooth starting (free %u kB)", (unsigned)(ESP.getMaxAllocHeap() / 1024));
    startBle();
    if (!up) return;
    if (pairBoot && !srvMade) {
      String e = openPairing();
      if (e.length()) { setMsg("Pairing did not start: " + e); restartSoon(3000); }
    }
  }
  if (secPending && connHandle != 0xFFFF) { secPending = false; dlog("pairing: a phone connected, asking it to pair"); BLE.getSecurity().startSecurity(connHandle); }
  if (authDone) afterAuth();
  if (dropAt && (int32_t)(now - dropAt) >= 0) {
    dropAt = 0;
    if (srvMade && connHandle != 0xFFFF) srv.disconnect(connHandle);
  }
  if (pairUntil && (int32_t)(now - pairUntil) >= 0) {
    stopPairing();
    if (!msg.length()) setMsg("Pairing timed out: no phone paired.");
    if (pairBoot) restartSoon(1000);
  }
  if (learnUntil && (int32_t)(now - learnUntil) >= 0) { learnUntil = 0; found = false; dlog("devices: stopped listening"); }
  static uint32_t lastCand = 0;
  if (learnUntil && !found && now - lastCand >= 1000) {
    lastCand = now;
    int b = -1, b2 = -1;
    portENTER_CRITICAL(&mux);
    for (int i = 0; i < nSeen; i++) {
      if (now - seenT[i].seen > 4000) continue;
      bool skip = false;
      for (int k = 0; k < nSkip; k++) skip |= !memcmp(skipA[k], seenT[i].a, 6);
      if (skip) continue;
      if (b < 0 || seenT[i].rssi > seenT[b].rssi) { b2 = b; b = i; }
      else if (b2 < 0 || seenT[i].rssi > seenT[b2].rssi) b2 = i;
    }
    bool ok = b >= 0 && seenT[b].rssi >= -55 && (b2 < 0 || seenT[b].rssi - seenT[b2].rssi >= 12);
    if (ok && candN && !memcmp(candA, seenT[b].a, 6)) candN++;
    else if (ok) { memcpy(candA, seenT[b].a, 6); candN = 1; }
    else candN = 0;
    if (candN >= 3) { memcpy(foundA, candA, 6); found = true; }
    portEXIT_CRITICAL(&mux);
    if (found) dlog("devices: one held against the sensor");
  }
  BLEScan sc = BLE.getScan();
  if ((anyPhone || pairUntil || learnUntil) && sc && !sc.isScanning()) {
    sc.setActiveScan(learnUntil != 0);                  // names come in the scan response
    sc.start(10000);                                    // a new round clears the library's list
  }
  static uint32_t lastSum = 0;
  if (now - lastSum < 1000) return;
  lastSum = now;
  for (int i = 0; i < MAXP; i++) {
    if (!ph[i].used) continue;
    portENTER_CRITICAL(&mux);
    bool heard = phHeard[i];
    uint32_t ago = now - phSeen[i];
    int rssi = phRssi[i];
    portEXIT_CRITICAL(&mux);
    bool was = phNear[i];
    phNear[i] = heard && phoneNear(was, ago, (uint32_t)cfg.phAwayS * 1000, rssi, cfg.phRssi);
    if (phNear[i] != was) dlog("%s %s (%d dBm)", ph[i].name, phNear[i] ? "here" : "gone", rssi);
  }
}

String ble_json() {
  uint32_t now = millis();
  String j = "\"phones\":{\"on\":" + String(jb(cfg.phOn)) + ",\"pairing\":" +
             String(pairUntil ? (long)((pairUntil - now) / 1000) : 0L) + ",\"name\":\"" + jsonEsc(bleName()) + "\"";
  BLEScan sc = up ? BLE.getScan() : BLEScan();
  j += ",\"bt\":{\"up\":" + String(jb(up)) + ",\"scan\":" + jb(up && sc && sc.isScanning()) + ",\"pkt\":" + String(nPkt) +
       ",\"rpa\":" + String(nRpa) + ",\"match\":" + String(nMatch) + ",\"by_id\":" + String(nId) + ",\"mode\":" + String(matchMode) + ",\"free_kb\":" + String(ESP.getMaxAllocHeap() / 1024);
  {
    char ab[18], mb[2 * sizeof lastMfr + 1] = "", ib[18] = "";
    portENTER_CRITICAL(&mux);
    snprintf(ab, sizeof ab, "%02x:%02x:%02x:%02x:%02x:%02x", lastAddr[5], lastAddr[4], lastAddr[3], lastAddr[2], lastAddr[1], lastAddr[0]);
    for (int k = 0; k < lastMfrLen; k++) snprintf(mb + 2 * k, 3, "%02x", lastMfr[k]);
    if (phIdOk[0]) snprintf(ib, sizeof ib, "%02x:%02x:%02x:%02x:%02x:%02x", phId[0][5], phId[0][4], phId[0][3], phId[0][2], phId[0][1], phId[0][0]);
    String nm = lastName;
    uint8_t at = lastAddrType;
    portEXIT_CRITICAL(&mux);
    if (nMatch) j += String(",\"last\":{\"addr\":\"") + ab + "\",\"type\":" + String(at) + ",\"mfr\":\"" + mb + "\",\"name\":\"" + jsonEsc(nm) + "\"}";
    j += String(",\"id0\":\"") + ib + "\"";
  }
  j += "}";
  j += ",\"msg\":\"" + jsonEsc(msg) + "\",\"err\":\"" + jsonEsc(err) + "\",\"threshold\":" + String(cfg.phRssi) + ",\"list\":[";
  bool first = true;
  for (int i = 0; i < MAXP; i++) {
    if (!ph[i].used) continue;
    portENTER_CRITICAL(&mux);
    bool heard = phHeard[i];
    long ago = (long)((now - phSeen[i]) / 1000);
    int rssi = phRssi[i];
    portEXIT_CRITICAL(&mux);
    if (!first) j += ",";
    first = false;
    j += "{\"i\":" + String(i) + ",\"dev\":" + jb(ph[i].dev) + ",\"name\":\"" + jsonEsc(ph[i].name) + "\",\"near\":" + jb(phNear[i]);
    j += ",\"rssi\":" + (heard ? String(rssi) : String("null")) + ",\"ago_s\":" + String(heard ? ago : -1L) + "}";
  }
  j += "]";
  if (learnUntil) {
    j += ",\"learn\":{\"left\":" + String((long)((learnUntil - now) / 1000));
    if (found) {
      portENTER_CRITICAL(&mux);
      Seen f = {};
      for (int i = 0; i < nSeen; i++) if (!memcmp(seenT[i].a, foundA, 6)) f = seenT[i];
      portEXIT_CRITICAL(&mux);
      char fb[18];
      snprintf(fb, sizeof fb, "%02x:%02x:%02x:%02x:%02x:%02x", foundA[5], foundA[4], foundA[3], foundA[2], foundA[1], foundA[0]);
      j += String(",\"found\":{\"addr\":\"") + fb + "\",\"name\":\"" + jsonEsc(f.name) + "\",\"rssi\":" + String(f.rssi) +
           ",\"maker\":" + String(f.maker == 0xFFFF ? -1 : (int)f.maker) + "}";
    }
    j += ",\"seen\":[";
    Seen cp[NSEEN];
    int n;
    portENTER_CRITICAL(&mux);
    n = nSeen;
    memcpy(cp, seenT, sizeof cp);
    portEXIT_CRITICAL(&mux);
    bool f = true;
    for (int r = 0; r < 10; r++) {                         // the 10 strongest heard in the last 20 s
      int best = -1;
      for (int i = 0; i < n; i++) if (cp[i].seen && now - cp[i].seen < 20000 && (best < 0 || cp[i].rssi > cp[best].rssi)) best = i;
      if (best < 0) break;
      Seen &e = cp[best];
      char ab[18];
      snprintf(ab, sizeof ab, "%02x:%02x:%02x:%02x:%02x:%02x", e.a[5], e.a[4], e.a[3], e.a[2], e.a[1], e.a[0]);
      if (!f) j += ",";
      f = false;
      j += String("{\"addr\":\"") + ab + "\",\"name\":\"" + jsonEsc(e.name) + "\",\"rssi\":" + String(e.rssi) + ",\"maker\":" + String(e.maker == 0xFFFF ? -1 : (int)e.maker) + "}";
      e.seen = 0;
    }
    j += "]}";
  }
  return j + "}";
}
