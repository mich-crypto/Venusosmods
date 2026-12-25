// Wi-Fi and the sensor's own page.
//   Not set up yet: own Wi-Fi "microsensor-<id>" (open, or the setup password) with a captive portal,
//   so a phone shows the page by itself. Set up: joins the van Wi-Fi; the own Wi-Fi comes back
//   when the network is gone for 5 minutes.
//
//   GET  /                 the page (web_page.h)
//   GET  /api/status       everything the node knows (?pi=1 + X-Token: a poll from Venus Mods, &armed=0|1,
//                          &alt=<m>, &t=<Unix s>; the page sends t= too: the clock for the history)
//   GET  /api/config       settings with ranges and help        POST /api/config  change them
//   GET  /api/wifiscan     networks nearby (202 while scanning)                     POST /api/wifi    ssid, pass: join; add=1: only
//                          remember it; try=1: join, back when Venus OS is not heard there in 5 min
//   POST /api/cmd  c=      arm | disarm | reboot | factory-reset | calibrate [s] | frc <ppm> | fwget <url>
//                          | github-check | github-install | led on|off | homey test | unpair
//                          | backup (+ ssid, pass: the phone hotspot while the van Wi-Fi is gone; empty ssid = none)
//   POST /api/pair         token, port: Venus Mods adds the sensor
//   GET  /api/log          debug log                            GET  /api/history  the page's graphs
//   POST /update           firmware file upload
// Changes need the page password if one is set (X-Pass), or Venus Mods' key (X-Token).
#include "common.h"
#include <WiFi.h>
#include <WebServer.h>
#include <DNSServer.h>
#include <ESPmDNS.h>
#include <Update.h>
#include "web_page.h"
#include "wifi_backup.h"

static WebServer server(80);
static DNSServer dns;
static String ssid, pass, knownSsid[MAX_KNOWN], knownPass[MAX_KNOWN];
static bool apOn = false, staOn = false, staDirty = false, mdnsUp = false, wasUp = false;
static uint32_t staLostSince = 0, lastWebUse = 0;
static String bkSsid, bkPass;            // the backup network (phone hotspot): only while the van Wi-Fi is gone
static BackupState bk;
static bool bkScanOwn = false;

// The join result for the page. A disconnect's reason comes from the Wi-Fi task (onEvent); updateWifi reads it.
static volatile uint8_t discReason = 0;
static volatile uint16_t discCount = 0;
static String joinSsid, joinState = "", joinMsg, prevSsid, prevPass;   // joinState: "" | trying | ok | failed
static bool joinFresh = false;          // typed in on the page just now: a wrong password takes it back
static uint8_t joinBad = 0;             // wrong-password answers in a row
static uint32_t joinAt = 0;
static WifiTry joinTry;                 // try=1: back to the old network when Venus OS does not follow (1.0.24)
static String scanSsid[20];             // the last scan, for "the signal is weak" in the message
static int8_t scanRssi[20];
static int scanN = 0;
static bool pageScan = false, staPaused = false, scanReady = false;   // the page's scan (scanStart)
static bool pageScanning() { return pageScan; }

static int scanSignal(const String &s) {
  for (int i = 0; i < scanN; i++) if (scanSsid[i] == s) return scanRssi[i];
  return 0;
}

bool net_setupMode() { return apOn && !ssid.length(); }
bool net_apOn() { return apOn; }
bool net_staUp() { return staOn && WiFi.status() == WL_CONNECTED; }
String net_ip() { return net_staUp() ? WiFi.localIP().toString() : String(); }
static String apName() { String id = nodeId; id.toUpperCase(); return AP_PREFIX + id; }

static void loadWifi() {
  prefs.begin("wifi", true);
  ssid = prefs.getString("ssid", "");
  pass = prefs.getString("pass", "");
  for (int i = 0; i < MAX_KNOWN; i++) {
    knownSsid[i] = prefs.getString(("k" + String(i)).c_str(), "");
    knownPass[i] = prefs.getString(("q" + String(i)).c_str(), "");
  }
  bkSsid = prefs.getString("bkssid", "");
  bkPass = prefs.getString("bkpass", "");
  prefs.end();
}

static void saveWifi() {
  prefs.begin("wifi", false);
  prefs.putString("ssid", ssid);
  prefs.putString("pass", pass);
  for (int i = 0; i < MAX_KNOWN; i++) {
    prefs.putString(("k" + String(i)).c_str(), knownSsid[i]);
    prefs.putString(("q" + String(i)).c_str(), knownPass[i]);
  }
  prefs.putString("bkssid", bkSsid);
  prefs.putString("bkpass", bkPass);
  prefs.end();
}

static void remember(const String &s, const String &p) {
  int at = MAX_KNOWN - 1;
  for (int i = 0; i < MAX_KNOWN; i++) if (knownSsid[i] == s) { at = i; break; }
  for (int i = at; i > 0; i--) { knownSsid[i] = knownSsid[i - 1]; knownPass[i] = knownPass[i - 1]; }
  knownSsid[0] = s; knownPass[0] = p;
}

static int knownAt(const String &s) {
  for (int i = 0; i < MAX_KNOWN; i++) if (s.length() && knownSsid[i] == s) return i;
  return -1;
}

// Remember a network without joining it (add=1, from Venus OS): behind the one used last
static void addKnown(const String &s, const String &p) {
  int at = knownAt(s);
  if (at >= 0) { knownPass[at] = p; return; }
  int to = knownSsid[0].length() ? 1 : 0;
  for (int i = MAX_KNOWN - 1; i > to; i--) { knownSsid[i] = knownSsid[i - 1]; knownPass[i] = knownPass[i - 1]; }
  knownSsid[to] = s; knownPass[to] = p;
}

// ------------------------------------------------------------------ Wi-Fi state, every second
static const char *apWhy = "";

static void startAp() {
  bool ok = cfg.apPass.length() >= 8 ? WiFi.softAP(apName().c_str(), cfg.apPass.c_str(), AP_CHANNEL)
                                     : WiFi.softAP(apName().c_str(), nullptr, AP_CHANNEL);
  if (ok) { dns.setErrorReplyCode(DNSReplyCode::NoError); dns.start(53, "*", WiFi.softAPIP()); }
  dlog("setup Wi-Fi '%s' %s, page http://%s", apName().c_str(), ok ? "on" : "FAILED", WiFi.softAPIP().toString().c_str());
}

// The backup network: joined only while the van Wi-Fi is out of range (wifi_backup.h decides)
static void backupApply(BackupAction a) {
  if (a == BK_TO_BACKUP) { dlog("van Wi-Fi '%s' gone: joining the backup '%s'", ssid.c_str(), bkSsid.c_str()); staDirty = true; }
  else if (a == BK_TO_VAN) { dlog("back to the van Wi-Fi '%s'", ssid.c_str()); staDirty = true; }
}

static void backupCheck(uint32_t now, bool wantSta) {
  if (pageScanning()) return;           // the page's scan owns the radio
  int16_t n = WiFi.scanComplete();
  if (n == WIFI_SCAN_RUNNING) return;
  if (bkScanOwn) {
    bkScanOwn = false;
    if (n >= 0) {
      bool van = false, back = false;
      int other = -1, best = -999;               // the strongest other remembered network
      for (int i = 0; i < n; i++) {
        String s = WiFi.SSID(i);
        if (s == ssid) van = true;
        else if (s == bkSsid) back = true;
        else if (knownAt(s) >= 0 && WiFi.RSSI(i) > best) { best = WiFi.RSSI(i); other = knownAt(s); }
      }
      WiFi.scanDelete();
      bool roam = wifi_roam(bk, van, other >= 0, net_staUp());
      BackupAction a = roam ? BK_STAY : backup_scanned(bk, now, van || other >= 0, back, net_staUp());
      if ((roam || a == BK_TO_VAN) && !van && other >= 0) {
        String s = knownSsid[other], p = knownPass[other];
        dlog("Wi-Fi '%s' not in range: using the remembered '%s'", ssid.c_str(), s.c_str());
        ssid = s; pass = p; remember(s, p); saveWifi();
        bk = BackupState(); staDirty = true;
      } else backupApply(a);
    }
    return;
  }
  bool others = false;
  for (int i = 0; i < MAX_KNOWN; i++) if (knownSsid[i].length() && knownSsid[i] != ssid) others = true;
  bool have = wantSta && staOn && (others || (bkSsid.length() && bkSsid != ssid));
  BackupAction a = backup_tick(bk, now, net_staUp(), have);
  if (a == BK_SCAN) { WiFi.scanNetworks(true); bkScanOwn = true; }
  else backupApply(a);
}

static void forgetKnown(const String &s) {
  for (int i = 0; i < MAX_KNOWN; i++) if (knownSsid[i] == s) {
    for (int k = i; k < MAX_KNOWN - 1; k++) { knownSsid[k] = knownSsid[k + 1]; knownPass[k] = knownPass[k + 1]; }
    knownSsid[MAX_KNOWN - 1] = ""; knownPass[MAX_KNOWN - 1] = "";
  }
}

// Each failed attempt: why. A wrong password twice on a network just typed in: it is taken back (forgotten,
// the network before it joined again), so the sensor doesn't keep trying with it.
static void joinCheck(uint32_t now) {
  static uint16_t seen = 0;
  if (discCount == seen) return;
  seen = discCount;
  int reason = discReason;
  if (reason == 8) return;                // ASSOC_LEAVE: our own disconnect (a scan, a network change)
  if (net_staUp() || !joinState.length() || joinState == "ok") {
    if (!net_staUp() && joinSsid.length()) dlog("Wi-Fi '%s': no connection (reason %d)", ssid.c_str(), reason);
    return;
  }
  WifiFail k = wifiFailKind(reason);
  dlog("Wi-Fi '%s' failed: reason %d, %s", joinSsid.c_str(), reason, wifiFailText(k));
  if (joinState == "failed") return;
  joinBad = k == WF_PASSWORD ? joinBad + 1 : 0;
  String why = wifiFailText(k);
  int r = scanSignal(joinSsid);
  if (k == WF_PASSWORD && r && r < -85) why = "The password is wrong, or the signal (" + String(r) + " dBm) is too weak to log in.";
  if (k == WF_PASSWORD && joinBad >= 2 && joinFresh) {
    forgetKnown(joinSsid);
    if (prevSsid.length() && prevSsid != joinSsid) { ssid = prevSsid; pass = prevPass; why += " Back to '" + prevSsid + "'."; }
    else { ssid = knownSsid[0]; pass = knownPass[0]; }
    saveWifi();
    staDirty = true;
    bk = BackupState();
    joinState = "failed"; joinMsg = "'" + joinSsid + "': " + why + " Not remembered: enter it again.";
    joinFresh = false;
    return;
  }
  // still trying (it may be a passing failure): show why so far
  joinMsg = "Joining '" + joinSsid + "' … " + why;
  if (k != WF_PASSWORD && now - joinAt > 60000) joinFresh = false;   // too long: the old network isn't coming back
}

static void updateWifi() {
  static uint32_t last = 0;
  static bool first = true;   // the first call (from net_begin, <1 s after boot) must run: it starts
                              // Wi-Fi and so lwIP, which server.begin() right after needs (else: assert, boot loop)
  uint32_t now = millis();
  if (!first && now - last < 1000) return;
  first = false;
  last = now;
  bool configured = ssid.length() > 0;
  bool up = configured && WiFi.status() == WL_CONNECTED;     // the van Wi-Fi or the backup
  if (up) staLostSince = 0; else if (!staLostSince) staLostSince = now ? now : 1;
  bool lost = configured && !up && now - staLostSince > STA_FAIL_AP_MS;
  bool phone = WiFi.softAPgetStationNum() > 0 && lastWebUse && now - lastWebUse < WEB_IDLE_MS;
  // own Wi-Fi, mode "auto": not set up, the network gone for 5 min, or (in Venus OS) no poll from
  // Venus OS for ap_no_venus_min; it stays while the reason lasts or a phone is still using the page
  // (to see the new address after joining). "on": always. "off": only while no network is set up.
  bool noVenus = up && cfg.apNoVenusMin > 0 && link_paired() && link_silentMs() > (uint32_t)cfg.apNoVenusMin * 60000UL;
  bool wantAp;
  if (!configured) { wantAp = true; apWhy = "no network set up"; }
  else if (cfg.wifiMode == "on") { wantAp = true; apWhy = "set to always on"; }
  else if (cfg.wifiMode == "off") { wantAp = apOn && phone; apWhy = wantAp ? "a phone is using the page" : "switched off"; }
  else if (lost) { wantAp = true; apWhy = "the network is gone"; }
  else if (noVenus) { wantAp = true; apWhy = "no contact with Venus OS"; }
  else if (apOn && (!up || phone)) { wantAp = true; apWhy = "a phone is using the page"; }
  else { wantAp = false; apWhy = "not needed"; }
  bool wantSta = configured;
  if (!pageScan && (wantAp != apOn || wantSta != staOn || staDirty)) {
    wifi_mode_t m = wantAp && wantSta ? WIFI_AP_STA : wantAp ? WIFI_AP : wantSta ? WIFI_STA : WIFI_OFF;
    if (!wantAp && apOn) { dns.stop(); WiFi.softAPdisconnect(true); dlog("setup Wi-Fi off"); }
    if (staOn && (!wantSta || staDirty)) WiFi.disconnect(false);
    WiFi.mode(m);
    WiFi.setHostname(("microsensor-" + nodeId).c_str());
    if (wantAp && !apOn) startAp();
    if (wantSta && (!staOn || staDirty)) {
      WiFi.setAutoReconnect(true);
      const String &s = bk.onBackup ? bkSsid : ssid;
      WiFi.begin(s.c_str(), (bk.onBackup ? bkPass : pass).c_str());
      dlog("joining Wi-Fi '%s'%s", s.c_str(), bk.onBackup ? " (backup)" : "");
      staLostSince = now ? now : 1;
    }
    if (m != WIFI_OFF) WiFi.setTxPower(WIFI_TX_POWER);   // after softAP/begin: they set the power back to full
    apOn = wantAp; staOn = wantSta; staDirty = false;
  }
  if (!mdnsUp && (apOn || net_staUp()) && MDNS.begin(("microsensor-" + nodeId).c_str())) {
    MDNS.addService("http", "tcp", 80);
    MDNS.addService("microsensor", "tcp", 80);
    MDNS.addServiceTxt("microsensor", "tcp", "type", nodeTypeName(nodeType));
    MDNS.addServiceTxt("microsensor", "tcp", "id", nodeId.c_str());
    MDNS.addServiceTxt("microsensor", "tcp", "fw", FW_VERSION);
    mdnsUp = true;
  }
  if (net_staUp() != wasUp) {
    wasUp = net_staUp();
    if (wasUp) {
      dlog("Wi-Fi '%s' connected: %s, %d dBm", WiFi.SSID().c_str(), WiFi.localIP().toString().c_str(), WiFi.RSSI());
      static bool sntp = false;               // the clock from the internet (history.cpp reads it), if there is one
      if (!sntp) { configTime(0, 0, "pool.ntp.org", "time.google.com"); sntp = true; }
      if (joinState == "trying" && WiFi.SSID() == joinSsid) {
        joinState = "ok"; joinMsg = "Connected to '" + joinSsid + "': " + WiFi.localIP().toString() + ", " + String(WiFi.RSSI()) + " dBm.";
        joinFresh = false;
      }
    } else dlog("Wi-Fi lost");
  }
  joinCheck(now);
  if (wifi_tryPoll(joinTry, now, net_staUp() && WiFi.SSID() == joinSsid, link_paired(), link_silentMs()) &&
      ssid == joinSsid && prevSsid.length() && prevSsid != joinSsid) {
    dlog("Wi-Fi '%s': Venus OS did not follow, back to '%s'", joinSsid.c_str(), prevSsid.c_str());
    joinState = "failed"; joinMsg = "Venus OS is not on '" + joinSsid + "'. Back on '" + prevSsid + "'.";
    ssid = prevSsid; pass = prevPass; saveWifi();
    bk = BackupState(); staDirty = true;
  }
  backupCheck(now, wantSta);
}

String net_json() {
  String j = "\"net\":{\"ssid\":\"" + jsonEsc(ssid) + "\",\"up\":" + jb(net_staUp());
  j += ",\"bk\":\"" + jsonEsc(bkSsid) + "\",\"on_bk\":" + jb(bk.onBackup);
  j += ",\"ip\":\"" + net_ip() + "\",\"rssi\":" + String(net_staUp() ? WiFi.RSSI() : 0);
  j += ",\"ap\":" + String(jb(apOn)) + ",\"ap_name\":\"" + jsonEsc(apName()) + "\",\"ap_open\":" + jb(cfg.apPass.length() < 8);
  j += ",\"ap_mode\":\"" + jsonEsc(cfg.wifiMode) + "\",\"ap_why\":\"" + String(apWhy) + "\"";
  j += ",\"join\":{\"ssid\":\"" + jsonEsc(joinSsid) + "\",\"st\":\"" + joinState + "\",\"msg\":\"" + jsonEsc(joinMsg) + "\"}";
  j += ",\"host\":\"microsensor-" + nodeId + ".local\",\"add\":true,\"known\":[";
  for (int i = 0, k = 0; i < MAX_KNOWN; i++) if (knownSsid[i].length()) { if (k++) j += ','; j += "\"" + jsonEsc(knownSsid[i]) + "\""; }
  return j + "]}";
}

// ------------------------------------------------------------------ web
static bool authed() {
  if (link_tokenOk(server.header("X-Token"))) return true;
  if (!cfg.pagePass.length()) return true;
  return server.header("X-Pass") == cfg.pagePass;
}
static bool denied() {
  if (authed()) return false;
  server.send(403, "text/plain", "The page password is needed for changes.");
  return true;
}
static void used() { lastWebUse = millis(); }

static String statusJson() {
  Rgb c = led_now();
  String j = "{\"fw\":\"" FW_VERSION "\",\"id\":\"" + nodeId + "\",\"type\":\"" + nodeTypeName(nodeType) + "\"";
  j += ",\"name\":\"" + jsonEsc(cfg.name) + "\",\"up\":" + String(millis() / 1000);
  j += ",\"detect\":\"" + jsonEsc(detectNote) + "\",\"led\":[" + c.r + "," + c.g + "," + c.b + "]";
  j += ",\"locked\":" + String(jb(cfg.pagePass.length() > 0)) + ",\"heap\":" + String(ESP.getFreeHeap());
  j += "," + net_json() + "," + link_json() + "," + homey_json() + "," + ota_json() + "," + clock_json();
  if (nodeType == NODE_PRESENCE) j += "," + radar_json();
  if (nodeType == NODE_AIR) j += "," + scd_json() + ",\"led_on\":" + jb(cfg.ledOn);
  // 1.0.21: parts that are not used (the Pi leaves them out of Venus OS and the alarms)
  String un;
  auto add = [&](bool use, const char *k) { if (!use) un += String(un.length() ? "," : "") + "\"" + k + "\""; };
  if (nodeType == NODE_AIR) { add(cfg.useCo2, "co2"); add(cfg.useClimate, "climate"); }
  if (nodeType == NODE_PRESENCE) { add(cfg.usePresence, "presence"); add(cfg.useAlarm, "alarm"); }
  j += ",\"unused\":[" + un + "]";
  return j + "}";
}

static void handleStatus() {
  if (server.hasArg("pi") && link_tokenOk(server.header("X-Token"))) {
    link_seen(server.client().remoteIP().toString());
    if (nodeType == NODE_PRESENCE && server.hasArg("armed")) alarm_setArmed(server.arg("armed") == "1", "Venus OS");
    if (nodeType == NODE_AIR && server.hasArg("alt")) scd_setAltitude(server.arg("alt").toInt());
    if (server.hasArg("t")) clock_set((uint32_t)strtoul(server.arg("t").c_str(), nullptr, 10), CLK_PI);
  } else {
    used();
    if (server.hasArg("t")) clock_set((uint32_t)strtoul(server.arg("t").c_str(), nullptr, 10), CLK_PHONE);
  }
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json", statusJson());
}

static bool formHas(const char *k) { return server.hasArg(k); }
static String formGet(const char *k) { return server.arg(k); }

static void handleConfigPost() {
  used();
  if (denied()) return;
  bool radar = false, scd = false;
  String err = settings_apply(formHas, formGet, radar, scd);
  if (err.length()) { server.send(400, "text/plain", err); return; }
  server.send(200, "text/plain", radar ? "Saved. Writing the settings to the radar ..." : "Saved.");
  if (radar && nodeType == NODE_PRESENCE) radar_applyConfig();
  if (scd && nodeType == NODE_AIR) scd_applyConfig();
}

static void handleWifi() {
  used();
  if (denied()) return;
  String s = server.arg("ssid"), p = server.arg("pass");
  s.trim();
  if (!s.length() || s.length() > 32 || p.length() > 63) { server.send(400, "text/plain", "Network name 1-32 characters, password up to 63."); return; }
  if (server.hasArg("add")) {                       // remember it, stay where we are
    addKnown(s, p);
    if (s == ssid && p != pass) { pass = p; staDirty = true; bk = BackupState(); }
    saveWifi();
    server.send(200, "text/plain", "Remembered '" + s + "'.");
    return;
  }
  if (!server.hasArg("pass")) for (int i = 0; i < MAX_KNOWN; i++) if (knownSsid[i] == s) p = knownPass[i];
  if (s != ssid) { prevSsid = ssid; prevPass = pass; } else { prevSsid = ""; prevPass = ""; }
  ssid = s; pass = p;
  bk = BackupState();
  remember(s, p);
  joinSsid = s; joinState = "trying"; joinMsg = "Joining '" + s + "' …"; joinFresh = true; joinBad = 0; joinAt = millis();
  joinTry.on = false;
  if (server.hasArg("try")) wifi_tryStart(joinTry, millis());
  saveWifi();
  staDirty = true;
  server.send(200, "text/plain", "Joining '" + s + "' …");
}

static void handleForget() {
  used();
  if (denied()) return;
  String s = server.arg("ssid");
  forgetKnown(s);
  if (s == joinSsid) { joinSsid = ""; joinState = ""; joinMsg = ""; }
  if (s == ssid) {                                  // next remembered one, or none
    ssid = knownSsid[0]; pass = knownPass[0]; staDirty = true; bk = BackupState();
  }
  saveWifi();
  server.send(200, "text/plain", "Forgotten.");
}

// The page's scan runs in the background (a blocking scan held the page's request for seconds, and the phone
// gave up: "Scan failed"). While the sensor tries to join a network that isn't there, it keeps scanning for it
// itself and the ESP refuses ours: the join pauses for the scan and starts again after it.
static uint32_t pageScanAt = 0;
static String scanJson;                 // the result, "" = failed

static void scanStart() {
  if (!(WiFi.getMode() & WIFI_STA)) WiFi.enableSTA(true);
  if (WiFi.scanComplete() == WIFI_SCAN_RUNNING && bkScanOwn) { bkScanOwn = false; }   // the backup check's: take it
  else {
    if (staOn && !net_staUp()) {
      WiFi.setAutoReconnect(false);
      WiFi.disconnect(false);
      staPaused = true;
      delay(100);
    }
    WiFi.scanDelete();
    int r = WiFi.scanNetworks(true);
    if (r == WIFI_SCAN_FAILED) { delay(300); r = WiFi.scanNetworks(true); }
    if (r == WIFI_SCAN_FAILED) dlog("Wi-Fi scan refused");
  }
  pageScan = true; scanReady = false; pageScanAt = millis();
}

static void scanPoll() {
  if (!pageScan) return;
  int n = WiFi.scanComplete();
  if (n == WIFI_SCAN_RUNNING && millis() - pageScanAt < 15000) return;
  pageScan = false; scanReady = true;
  if (n < 0) {
    dlog("Wi-Fi scan failed (%d)", n);
    scanJson = "";
  } else {
    String j = "[";
    int shown = 0;
    scanN = 0;
    for (int i = 0; i < n && shown < 20; i++) {
      String s = WiFi.SSID(i);
      if (!s.length()) continue;
      bool dup = false;
      for (int k = 0; k < i; k++) if (WiFi.SSID(k) == s) { dup = true; break; }
      if (dup) continue;
      if (scanN < 20) { scanSsid[scanN] = s; scanRssi[scanN++] = (int8_t)WiFi.RSSI(i); }
      if (shown++) j += ',';
      j += "{\"s\":\"" + jsonEsc(s) + "\",\"r\":" + String(WiFi.RSSI(i)) + ",\"o\":" + jb(WiFi.encryptionType(i) == WIFI_AUTH_OPEN) + "}";
    }
    scanJson = j + "]";
    dlog("Wi-Fi scan: %d networks", shown);
  }
  WiFi.scanDelete();
  if (staPaused) { WiFi.setAutoReconnect(true); staDirty = true; staPaused = false; }   // join again
}

// GET /api/wifiscan: 202 while it scans (it starts one if none runs), then 200 with the list once, or 503
static void handleScan() {
  used();
  if (scanReady) {
    scanReady = false;
    if (scanJson.length()) server.send(200, "application/json", scanJson);
    else server.send(503, "text/plain", "The Wi-Fi scan failed. Try again in a few seconds.");
    return;
  }
  if (!pageScan) scanStart();
  server.send(202, "text/plain", "scanning");
}

static void handleCmd() {
  used();
  String c = server.arg("c");
  c.trim();
  String word = c, rest;
  int sp = c.indexOf(' ');
  if (sp > 0) { word = c.substring(0, sp); rest = c.substring(sp + 1); rest.trim(); }
  bool fromPi = link_tokenOk(server.header("X-Token"));
  if (denied()) return;
  String r = "ok";
  int code = 200;
  if (word == "arm" || word == "disarm") {
    if (nodeType != NODE_PRESENCE) { r = "only the presence sensor has an alarm"; code = 400; }
    else if (link_paired() && !fromPi) { r = "This sensor belongs to Venus OS: arm and disarm there (Alarm card, Telegram)."; code = 409; }
    else alarm_setArmed(word == "arm", fromPi ? "Venus Mods" : "the page");
  } else if (word == "reboot") {
    rebootAt = millis() + 800; r = "Restarting.";
  } else if (word == "factory-reset") {
    server.send(200, "text/plain", "Factory reset: everything is wiped, then the setup Wi-Fi comes back.");
    delay(300);
    factoryReset();
    return;
  } else if (word == "calibrate") {
    if (nodeType != NODE_PRESENCE) { r = "only the presence sensor"; code = 400; }
    else { int s = rest.length() ? rest.toInt() : 60; if (s < 10 || s > 600) s = 60; radar_calibrate(s); r = "Calibrating for " + String(s) + " s: leave the van now and keep it empty."; }
  } else if (word == "frc") {
    if (nodeType != NODE_AIR) { r = "only the air sensor"; code = 400; }
    else { r = scd_frc(rest.length() ? rest.toInt() : 420); if (r.length()) code = 400; else r = "Calibrated."; }
  } else if (word == "led" && rest == "test") {
    if (led_test()) r = "The LED should have shown red, green, blue.";
    else { r = "No LED pin: no sensor was found at start, so the firmware doesn't know where the LED is."; code = 409; }
  } else if (word == "led") {
    cfg.ledOn = rest != "off"; settings_save(); r = cfg.ledOn ? "LED on" : "LED off";
  } else if (word == "fwget") {
    r = ota_fwget(rest); if (r.startsWith("error")) code = 400;
  } else if (word == "github-check") {
    r = ota_github(false);
  } else if (word == "github-install") {
    r = ota_github(true);
  } else if (word == "backup") {
    // backup + form fields ssid, pass (empty ssid = none): the phone hotspot, only while the van Wi-Fi is gone
    String s = server.arg("ssid"), p = server.arg("pass");
    s.trim();
    if (s.length() > 32 || p.length() > 63) { r = "Network name up to 32 characters, password up to 63."; code = 400; }
    else {
      if (!s.length()) p = "";
      if (s != bkSsid || p != bkPass) { bkSsid = s; bkPass = p; saveWifi(); if (bk.onBackup) staDirty = true; }
      r = "ok backup '" + bkSsid + "'";
    }
  } else if (word == "homey" && rest == "test") {
    r = homey_test(); if (r.length()) code = 409; else r = "Homey got the test event. In a Flow: Logic, Webhook event received.";
  } else if (word == "unpair") {
    link_unpair(); r = "Removed from Venus OS.";
  } else {
    r = "unknown command"; code = 400;
  }
  server.send(code, "text/plain", r);
}

static void handlePair() {
  String err = link_pair(server.arg("token"), server.client().remoteIP().toString(),
                         server.hasArg("port") ? server.arg("port").toInt() : PI_PORT_DEFAULT, server.header("X-Token"));
  if (err.length()) { server.send(409, "text/plain", err); return; }
  server.send(200, "application/json", statusJson());
}

static bool uploadBad = false;
static void handleUpdateDone() {
  if (uploadBad && !authed()) { denied(); return; }
  bool ok = !uploadBad && !Update.hasError();
  server.send(ok ? 200 : 400, "text/plain", ok ? "Update OK. The sensor restarts; reload the page in ~10 s."
              : uploadBad ? "Not a microsensor firmware file (use microsensor.bin, not the FLASH-AT-0x0 file). Nothing was changed."
                          : String("Update failed: ") + Update.errorString());
  if (ok) rebootAt = millis() + 500;
}
static void handleUpload() {
  HTTPUpload &u = server.upload();
  if (u.status == UPLOAD_FILE_START) {
    uploadBad = !authed();
    if (!uploadBad && !Update.begin(UPDATE_SIZE_UNKNOWN)) uploadBad = true;
  } else if (u.status == UPLOAD_FILE_WRITE) {
    if (uploadBad) return;
    if (u.totalSize == 0 && (u.currentSize < 1 || u.buf[0] != 0xE9)) { uploadBad = true; Update.abort(); return; }
    Update.write(u.buf, u.currentSize);
  } else if (u.status == UPLOAD_FILE_END) {
    if (!uploadBad) Update.end(true);
  } else if (u.status == UPLOAD_FILE_ABORTED) {
    if (!uploadBad) Update.abort();
  }
}

void net_begin() {
  loadWifi();
  WiFi.onEvent([](arduino_event_id_t, arduino_event_info_t info) {
    discReason = info.wifi_sta_disconnected.reason;
    discCount = discCount + 1;
  }, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  updateWifi();
  server.on("/", HTTP_GET, []() { used(); server.send_P(200, "text/html", PAGE); });
  server.on("/api/status", HTTP_GET, handleStatus);
  server.on("/api/config", HTTP_GET, []() { used(); server.send(200, "application/json", settings_schemaJson()); });
  server.on("/api/config", HTTP_POST, handleConfigPost);
  server.on("/api/wifiscan", HTTP_GET, handleScan);
  server.on("/api/wifi", HTTP_POST, handleWifi);
  server.on("/api/wifi/forget", HTTP_POST, handleForget);
  server.on("/api/cmd", HTTP_POST, handleCmd);
  server.on("/api/pair", HTTP_POST, handlePair);
  server.on("/api/log", HTTP_GET, []() { server.send(200, "text/plain; charset=utf-8", dlogText()); });
  server.on("/api/history", HTTP_GET, []() {
    if (server.hasArg("t")) clock_set((uint32_t)strtoul(server.arg("t").c_str(), nullptr, 10), CLK_PHONE);
    server.setContentLength(CONTENT_LENGTH_UNKNOWN);
    server.sendHeader("Cache-Control", "no-store");
    server.send(200, "application/json", "");
    hist_stream([](const String &s) { server.sendContent(s); });
    server.sendContent("");
  });
  server.on("/update", HTTP_POST, handleUpdateDone, handleUpload);
  server.onNotFound([]() {             // phones' "internet check": answer with the page's address
    String self = net_staUp() && server.hostHeader() == WiFi.localIP().toString() ? WiFi.localIP().toString() : WiFi.softAPIP().toString();
    server.sendHeader("Location", "http://" + self + "/");
    server.send(302, "text/plain", "");
  });
  static const char *headers[] = {"X-Token", "X-Pass"};
  server.collectHeaders(headers, 2);
  server.begin();
}

void net_poll() {
  updateWifi();
  scanPoll();
  if (apOn) dns.processNextRequest();
  server.handleClient();
}

// during an update: only the web server (no Wi-Fi changes), and never from inside a request
void net_serveOnly() {
  static bool inside = false;
  if (inside) return;
  inside = true;
  server.handleClient();
  inside = false;
}
