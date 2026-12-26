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

static const int MAXP = 4;
static const uint32_t PAIR_MS = 180000;

struct Phone { bool used; char name[25]; uint8_t irk[16]; };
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
      String k = "k" + String(i);
      if (p.getBytesLength(k.c_str()) != 16) continue;
      p.getBytes(k.c_str(), ph[i].irk, 16);
      String n = p.getString(("n" + String(i)).c_str(), "iPhone " + String(i + 1));
      strlcpy(ph[i].name, n.c_str(), sizeof ph[i].name);
      ph[i].used = true;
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
  String k = "k" + String(i), n = "n" + String(i);
  if (ph[i].used) { p.putBytes(k.c_str(), ph[i].irk, 16); p.putString(n.c_str(), ph[i].name); }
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

static void onAdv(const BLEAdvertisedDevice &d) {
  nPkt++;
  const uint8_t *a = d.getAddress().data();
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
      if (!used) continue;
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
    for (int i = 0; i < MAXP; i++) {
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
  for (int i = 0; i < MAXP; i++) if (ph[i].used && !memcmp(ph[i].irk, irk, 16)) return -2 - i;   // already known
  for (int i = 0; i < MAXP; i++) {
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
  if (word == "phone-stop") { stopPairing(); msg = ""; if (pairBoot) restartSoon(800); return "Stopped."; }
  int i = rest.toInt();
  if (i < 0 || i >= MAXP || !ph[i].used || !isDigit(rest.length() ? rest[0] : 'x')) return "No such phone.";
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
    if (!anyPhone && !pairBoot) return;              // nothing to look for: Bluetooth stays off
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
  BLEScan sc = BLE.getScan();
  if ((anyPhone || pairUntil) && sc && !sc.isScanning()) sc.start(10000);   // a new round clears the library's list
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
    j += "{\"i\":" + String(i) + ",\"name\":\"" + jsonEsc(ph[i].name) + "\",\"near\":" + jb(phNear[i]);
    j += ",\"rssi\":" + (heard ? String(rssi) : String("null")) + ",\"ago_s\":" + String(heard ? ago : -1L) + "}";
  }
  return j + "]}";
}
