// Paired iPhones nearby, by Bluetooth.
//
// Pairing (once per phone): "Add iPhone" on the page restarts the sensor into pairing mode. For 3 min it shows
// up in the iPhone's Settings -> Bluetooth as a small remote control (a HID device, like a camera shutter
// button; it never sends a key). Tapping it pairs the phone, and the phone hands over its identity key (IRK).
// The sensor keeps the key and restarts into normal running, where it only listens.
//
// Recognising: the bond lets the Bluetooth controller resolve the phone's changing addresses itself; it then
// reports the phone's fixed identity address (found again from the bonds at each start). Addresses it doesn't
// resolve are checked against the stored keys in software (logic.h, rpaMatches), in every byte order.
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
static uint8_t phId[MAXP][6];       // identity address, from the bond
static bool phIdOk[MAXP];
static AddrCache cache;
static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
static volatile uint32_t nPkt = 0, nRpa = 0, nMatch = 0, nId = 0;

// Arrived / left history, newest last, kept in the NVS. t is a clock time, or seconds since the start with
// UPT set when the sensor had no clock yet. A phone gets an entry only when its state really changes.
struct PhEv { uint32_t t; uint8_t who; uint8_t here; };
static const int NEV = 30;
static const uint8_t UPT = 0x80;
static PhEv ev[NEV];
static int nEv = 0;
static uint32_t graceUntil = 0;      // no "left" before this: Bluetooth was just (re)started

static bool up = false, srvMade = false, loaded = false, pairBoot = false;
static uint32_t lastTry = 0, holdUntil = 0, pairUntil = 0, dropAt = 0, restartAt = 0;
static String err, msg;
static BLEServer srv;
static volatile bool authDone = false, authOk = false, secPending = false;
static volatile uint16_t connHandle = 0xFFFF;
static BTAddress authAddr;

// Pairing runs in its own start of the sensor (the pairing server takes memory that HTTPS and normal running
// need). These survive the restarts into and out of it.
static const uint32_t MAGIC = 0x50a1e7c3;
RTC_NOINIT_ATTR static uint32_t rtcPair, rtcMsgMagic;
RTC_NOINIT_ATTR static char rtcMsg[160];
// The phone just added: 3 blue flashes once it is heard after the restart back, so "it works" is visible.
RTC_NOINIT_ATTR static uint32_t rtcNewMagic, rtcNewSlot;
static int newSlot = -1;
static bool advOpen = false;        // the sensor is visible to iPhones right now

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
  if (p.begin("phones", true)) {
    size_t len = p.getBytesLength("ev");
    if (len && len % sizeof(PhEv) == 0 && len <= sizeof ev) { p.getBytes("ev", ev, len); nEv = len / sizeof(PhEv); }
    p.end();
  }
  for (int k = 0; k < nEv; k++) { int w = ev[k].who & 0x7F; if (w < MAXP) phNear[w] = ev[k].here; }   // where we left off
  loaded = true;
  if (rtcMsgMagic == MAGIC) { rtcMsg[sizeof rtcMsg - 1] = 0; msg = rtcMsg; }
  rtcMsgMagic = 0;                                                // shown after this one restart only
  if (rtcNewMagic == MAGIC && rtcNewSlot < (uint32_t)MAXP) newSlot = (int)rtcNewSlot;
  rtcNewMagic = 0;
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

static void logEv(int who, bool here) {
  uint32_t c = clock_now();
  if (nEv == NEV) { memmove(ev, ev + 1, sizeof(PhEv) * (NEV - 1)); nEv--; }
  ev[nEv++] = {c ? c : millis() / 1000, (uint8_t)(who | (c ? 0 : UPT)), (uint8_t)here};
  Preferences p;
  if (p.begin("phones", false)) { p.putBytes("ev", ev, sizeof(PhEv) * nEv); p.end(); }
}

// ------------------------------------------------------------------ listening
static int matchAny(const uint8_t irk[16], const uint8_t a[6]) {   // all byte orders, the spec's first
  uint8_t ar[6], ir[16];
  for (int i = 0; i < 6; i++) ar[i] = a[5 - i];
  for (int i = 0; i < 16; i++) ir[i] = irk[15 - i];
  return rpaMatches(irk, a) || rpaMatches(ir, a) || rpaMatches(irk, ar) || rpaMatches(ir, ar);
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
  for (int i = 0; i < MAXP; i++) {                               // resolved by the controller
    bool same;
    portENTER_CRITICAL(&mux);
    same = ph[i].used && phIdOk[i] && !memcmp(phId[i], a, 6);
    portEXIT_CRITICAL(&mux);
    if (same) { nId++; hit(i, d.getRSSI()); return; }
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
      if (used && matchAny(irk, a)) who = i;
    }
    portENTER_CRITICAL(&mux);
    cache.put(a, who);
    portEXIT_CRITICAL(&mux);
  }
  if (who >= 0) hit(who, d.getRSSI());
}

static void mapBonds() {            // each bond whose key is one of our phones gives its identity address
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

// ------------------------------------------------------------------ pairing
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
  srv.onConnect([](BLEServer &, const BLEConnInfo &c) { connHandle = c.getHandle(); secPending = true; });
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
  advOpen = false;
  if (!up) return;
  BLEAdvertising adv = BLE.getAdvertising();
  if (adv && adv.isAdvertising()) adv.stop();
}

static void afterAuth() {
  authDone = false;
  dlog("pairing: %s", authOk ? "phone paired" : "pairing failed");
  if (!authOk) {
    led_flash(255, 0, 0, 3, 180);
    setMsg("fail:Pairing didn't work. On the iPhone tap (i) next to the sensor → Forget This Device, then try again.");
    restartSoon(3000);
    return;
  }
  uint8_t irk[16];
  bool got = BLE.getPeerIRK(authAddr, irk);
  if (!got) for (const BTAddress &b : BLE.getSecurity().getBondedDevices()) if (BLE.getPeerIRK(b, irk)) { got = true; break; }
  if (!got) setMsg("fail:The iPhone paired but didn't share its Bluetooth identity. Please try again.");
  else {
    int r = addPhone(irk);
    if (r >= 0) { setMsg(String("ok:") + ph[r].name + " added."); rtcNewSlot = r; rtcNewMagic = MAGIC; }
    else if (r == -1) setMsg("fail:4 phones are added already: remove one first.");
    else setMsg(String("ok:This iPhone was added already (") + ph[-2 - r].name + ").");
  }
  dlog("pairing: %s", msg.c_str());
  if (!msg.startsWith("ok:")) led_flash(255, 0, 0, 3, 180);
  stopPairing();
  dropAt = millis() + 1500;                                         // let the phone finish, then hang up
  restartSoon(4000);                                                // back to normal running
}

static String openPairing() {
  if (!makeServer()) { dlog("pairing: %s", err.c_str()); return err; }
  BLEAdvertising adv = BLE.getAdvertising();
  adv.reset();
  adv.setName(bleName());
  adv.addServiceUUID(BLEUUID((uint16_t)0x1812));
  adv.setAppearance(0x03C0);
  adv.setScanResponse(true);
  BTStatus as = adv.start(PAIR_MS);
  if (!as) { dlog("pairing: advertising failed: %s", as.toString()); return String("Bluetooth could not advertise (") + as.toString() + ")"; }
  pairUntil = millis() + PAIR_MS;
  advOpen = true;
  dlog("pairing: open for 3 min as '%s'", bleName().c_str());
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
  graceUntil = millis() + (uint32_t)cfg.phAwayS * 1000 + 15000;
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
  if (pairUntil) setMsg("fail:Adding was stopped for an update. Please try again.");
  bleOff();
  holdUntil = millis() + (forUpdate ? 600000 : 30000);
  graceUntil = holdUntil + (uint32_t)cfg.phAwayS * 1000 + 15000;
  dlog("Bluetooth off for %s", forUpdate ? "the update" : "GitHub");
}

// ------------------------------------------------------------------ commands, loop, status
String ble_cmd(const String &word, const String &rest) {
  if (!loaded) loadPhones();
  if (word == "phone-pair") {
    if (!cfg.phOn) return "Turn on iPhone detection in Settings first.";
    if (ota_busy()) return "An update is running.";
    if (pairBoot && up) { String e = openPairing(); return e.length() ? e : "ok"; }
    rtcPair = MAGIC;
    msg = "";
    rtcMsgMagic = 0;
    restartSoon(800);                // waits out the 1-min trial of a fresh update (see ble_poll)
    return "ok";
  }
  if (word == "phone-stop") { stopPairing(); msg = ""; if (pairBoot) restartSoon(800); return "Stopped."; }
  if (word == "phone-ack") { msg = ""; return "ok"; }
  int i = rest.toInt();
  if (i < 0 || i >= MAXP || !ph[i].used || !isDigit(rest.length() ? rest[0] : 'x')) return "Not in the list.";
  if (word == "phone-forget") {
    portENTER_CRITICAL(&mux);
    ph[i].used = false; phHeard[i] = phNear[i] = false; phIdOk[i] = false; cache.clear();
    portEXIT_CRITICAL(&mux);
    savePhone(i);
    { int k2 = 0; for (int k = 0; k < nEv; k++) if ((ev[k].who & 0x7F) != i) ev[k2++] = ev[k]; nEv = k2;
      Preferences p; if (p.begin("phones", false)) { p.putBytes("ev", ev, sizeof(PhEv) * nEv); p.end(); } }
    return "Removed.";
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
  if (ota_busy()) return;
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
    if (!up) {
      if (pairBoot) { setMsg("fail:Bluetooth didn't start (" + err + "). Please try again."); restartSoon(3000); }
      return;
    }
    if (pairBoot) {
      String e = openPairing();
      if (e.length()) { setMsg("fail:Adding didn't start: " + e); restartSoon(3000); }
    }
  }
  if (secPending && connHandle != 0xFFFF) { secPending = false; dlog("pairing: a phone connected"); BLE.getSecurity().startSecurity(connHandle); }
  if (authDone) afterAuth();
  if (dropAt && (int32_t)(now - dropAt) >= 0) {
    dropAt = 0;
    if (srvMade && connHandle != 0xFFFF) srv.disconnect(connHandle);
  }
  if (pairUntil && (int32_t)(now - pairUntil) >= 0) {
    stopPairing();
    if (!msg.length()) setMsg("fail:No iPhone paired within 3 minutes. Please try again.");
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
    if (i == newSlot && heard) { newSlot = -1; dlog("%s heard: blue flashes", ph[i].name); led_flash(0, 60, 255, 3, 220); }
    bool now_ = heard && phoneNear(was, ago, (uint32_t)cfg.phAwayS * 1000, rssi, cfg.phRssi);
    if (was && !now_ && (int32_t)(now - graceUntil) < 0) continue;     // just (re)started: not "left" yet
    phNear[i] = now_;
    if (now_ != was) { dlog("%s %s (%d dBm)", ph[i].name, now_ ? "here" : "gone", rssi); logEv(i, now_); }
  }
}

bool ble_ledPairing() {             // from "Add iPhone" until the result (both restarts included)
  return pairBoot ? !restartAt || !msg.length() : (restartAt && rtcPair == MAGIC);
}

bool ble_anyHere() {
  for (int i = 0; i < MAXP; i++) if (ph[i].used && phNear[i]) return true;
  return false;
}

String ble_json() {
  uint32_t now = millis();
  // pairing: -1 = restarting into pairing mode, 0 = not pairing, >0 = seconds left
  long pairing = advOpen && pairUntil ? (long)((pairUntil - now) / 1000)
               : (pairBoot && !msg.length()) || (restartAt && !pairBoot && rtcPair == MAGIC) ? -1L : 0L;
  String j = "\"phones\":{\"on\":" + String(jb(cfg.phOn)) + ",\"here\":" + jb(ble_anyHere()) + ",\"pairing\":" + String(pairing) +
             ",\"name\":\"" + jsonEsc(bleName()) + "\",\"msg\":\"" + jsonEsc(msg) + "\",\"err\":\"" + jsonEsc(err) + "\"";
  j += ",\"bt\":{\"up\":" + String(jb(up)) + ",\"pkt\":" + String(nPkt) + ",\"rpa\":" + String(nRpa) + ",\"match\":" + String(nMatch) +
       ",\"by_id\":" + String(nId) + ",\"free_kb\":" + String(ESP.getMaxAllocHeap() / 1024) + "}";
  j += ",\"list\":[";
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
  // history, newest first: [t, i, here, clock] (clock 0: t is seconds since the start)
  j += "],\"now\":" + String(clock_now()) + ",\"up\":" + String(now / 1000) + ",\"log\":[";
  for (int k = nEv - 1; k >= 0; k--) {
    j += String(k == nEv - 1 ? "" : ",") + "[" + String(ev[k].t) + "," + String(ev[k].who & 0x7F) + "," + String(ev[k].here) + "," + String((ev[k].who & UPT) ? 0 : 1) + "]";
  }
  return j + "]}";
}
