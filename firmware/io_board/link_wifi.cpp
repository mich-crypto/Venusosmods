// Wi-Fi: own network "IOextension-<id>" with the page (http://192.168.4.1), the van Wi-Fi, firmware
// over Wi-Fi. Modes: auto = Bluetooth only, own Wi-Fi as fallback | van | ap | off.
//   GET  /             the page (web_page.h): one tab per device
//   GET  /api/status   the water driver's fields + "io" (everything the devices report)
//   GET  /api/io       only "io"
//   POST /api/cmd c=   any command, the answer as text   (?pi=1: from Venus OS)
//   POST /update       firmware file upload;  fwget <url>: download from the Pi
#include "devices.h"
#include <WiFi.h>
#include <WebServer.h>
#include <Update.h>
#include <DNSServer.h>
#include <HTTPUpdate.h>
#include <HTTPClient.h>
#include <NetworkClientSecure.h>
#include <ESPmDNS.h>
#include <esp_coexist.h>
#include <WiFiUdp.h>
#include "fluid_logic.h"
#include "web_page_gz.h"                 // the page as served: gzip (tools/gzip_page.py from web_page.h)
#include "wifi_backup.h"
#include "wifi_reason.h"

String apPassword;
uint32_t lastPiHeard = 0, lastPiWifi = 0;
bool cmdFromWeb = false;
static String fwError, fwUrl, fwSsid, fwPass;
static bool fwPending = false, fwBusy = false;
static String fwLatest, fwCheckErr;              // "fwcheck": the newest version on GitHub, or why it is unknown
static bool fwCheckPending = false, fwChecking = false;
static uint32_t fwCheckedAt = 0;               // millis() of the last check (0 = never): the board checks by itself
static volatile bool webOtaActive = false;

static String wifiMode = WIFI_MODE_DEFAULT;
static String staSsid, staPass;
static String knownSsid[MAX_KNOWN], knownPass[MAX_KNOWN];
static String bkSsid, bkPass;            // the backup network (phone hotspot): only while the van Wi-Fi is gone
static BackupState bk;
static bool bkScanOwn = false;           // the running scan is ours (not the page's)
static bool staDirty = false, apOn = false, staOn = false, webUp = false;
static uint32_t apOnSince = 0, buttonUntil = 0, lastWebUse = 0;
static const char *wifiReason = "";

static WebServer server(80);
static DNSServer dns;

bool piWifiRecent() { return lastPiWifi && millis() - lastPiWifi < PI_WIFI_SILENT_MS; }
bool piRecent() { return piWifiRecent(); }      // 5.25: Venus OS only talks over Wi-Fi (no Bluetooth link)
bool wifi_apOn() { return apOn; }
bool wifi_otaBusy() { return fwBusy || webOtaActive; }
// Why the last try to join a network failed (ESP-IDF reason, 0 = none): the page says it in words
static volatile uint16_t staReason = 0;
static uint32_t joinAt = 0;                  // millis() of the last "wifi join" (the page shows "joining…")
// The last join, for the page (5.28): trying -> ok | failed, with a message in words. A wrong typed password is
// taken back: the board returns to the network it was on, and the saved password of that name stays as it was.
static String joinSsid, joinState, joinMsg, prevSsid, prevPass, prevKnownPass;
static bool joinTyped = false, prevKnown = false;
static WifiTry joinTry;                       // "wifi try": back to the old network when Venus OS does not follow (5.29)
static String staErr() { const char *t = staReason ? wifi_reason_text(staReason) : nullptr; return t ? String(t) : String(); }

bool staConnected() { return staOn && WiFi.status() == WL_CONNECTED; }
String staIp() { return staConnected() ? WiFi.localIP().toString() : String(); }

static void saveWifiSetting(const char *key, const String &value) { prefs.begin("wifi", false); prefs.putString(key, value); prefs.end(); }

static int knownIndex(const String &ssid) {
  if (!ssid.length()) return -1;
  for (uint8_t i = 0; i < MAX_KNOWN; i++) if (knownSsid[i] == ssid) return i;
  return -1;
}

static void saveKnown() {
  prefs.begin("wifi", false);
  for (uint8_t i = 0; i < MAX_KNOWN; i++) {
    prefs.putString(("k" + String(i)).c_str(), knownSsid[i]);
    prefs.putString(("q" + String(i)).c_str(), knownPass[i]);
  }
  prefs.end();
}

static void rememberNetwork(const String &ssid, const String &pass) {
  if (!ssid.length()) return;
  int at = knownIndex(ssid);
  if (at == 0 && knownPass[0] == pass) return;
  int from = at < 0 ? MAX_KNOWN - 1 : at;
  for (int i = from; i > 0; i--) { knownSsid[i] = knownSsid[i - 1]; knownPass[i] = knownPass[i - 1]; }
  knownSsid[0] = ssid; knownPass[0] = pass;
  saveKnown();
}

// Remember a network without joining it ("wifi add", from Venus OS): behind the one used last
static void addNetwork(const String &ssid, const String &pass) {
  int at = knownIndex(ssid);
  if (at >= 0) {
    if (knownPass[at] == pass) return;
    knownPass[at] = pass;
  } else {
    int to = knownSsid[0].length() ? 1 : 0;
    for (int i = MAX_KNOWN - 1; i > to; i--) { knownSsid[i] = knownSsid[i - 1]; knownPass[i] = knownPass[i - 1]; }
    knownSsid[to] = ssid; knownPass[to] = pass;
  }
  saveKnown();
}

static void useNetwork(const String &ssid, const String &pass) {
  staSsid = ssid; staPass = pass;
  saveWifiSetting("ssid", ssid); saveWifiSetting("pass", pass);
  bk = BackupState();
  staDirty = true;
}

static bool forgetNetwork(const String &ssid) {
  int at = knownIndex(ssid);
  if (at < 0) return false;
  for (int i = at; i < MAX_KNOWN - 1; i++) { knownSsid[i] = knownSsid[i + 1]; knownPass[i] = knownPass[i + 1]; }
  knownSsid[MAX_KNOWN - 1] = ""; knownPass[MAX_KNOWN - 1] = "";
  saveKnown();
  return true;
}

void wifi_loadSettings() {
  prefs.begin("wifi", true);
  apPassword = prefs.getString("appass", AP_PASSWORD_DEFAULT);
  wifiMode = prefs.getString("mode", WIFI_MODE_DEFAULT);
  staSsid = prefs.getString("ssid", "");
  staPass = prefs.getString("pass", "");
  btEnabled = prefs.getBool("bt", true);
  for (uint8_t i = 0; i < MAX_KNOWN; i++) {
    knownSsid[i] = prefs.getString(("k" + String(i)).c_str(), "");
    knownPass[i] = prefs.getString(("q" + String(i)).c_str(), "");
  }
  bkSsid = prefs.getString("bkssid", "");
  bkPass = prefs.getString("bkpass", "");
  prefs.end();
  if (apPassword.length() < 8) apPassword = AP_PASSWORD_DEFAULT;
  // 5.25: "auto" (Bluetooth only) and "off" are gone with the Bluetooth link: the board joins the Wi-Fi
  if (wifiMode != "van" && wifiMode != "ap") wifiMode = WIFI_MODE_DEFAULT;
}

static String knownJson() {
  String j = "[";
  for (uint8_t i = 0, k = 0; i < MAX_KNOWN; i++)
    if (knownSsid[i].length()) { if (k++) j += ','; j += "\"" + jsonEsc(knownSsid[i]) + "\""; }
  return j + "]";
}

// What the Pi reads: firmware, Wi-Fi state, temperature names; "io":1 = this is the I/O board
String infoJson() {
  String j = "{\"fw\":\"" FW_VERSION "\",\"id\":" + String(DEVICE_ID);
  j += ",\"mode\":\"" + wifiMode + "\",\"ap\":" + String(apOn ? 1 : 0);
  j += ",\"sta\":" + String(staConnected() ? 1 : 0) + ",\"ip\":\"" + staIp() + "\"";
  j += ",\"ssid\":\"" + jsonEsc(staSsid) + "\",\"up\":" + String(millis() / 1000);
  j += ",\"pi_ago\":" + String(lastPiHeard ? (long)((millis() - lastPiHeard) / 1000) : -1L);
  j += ",\"sta_err\":\"" + jsonEsc(staErr()) + "\"";
  j += ",\"fw_err\":\"" + jsonEsc(fwError) + "\",\"bt\":" + String(btEnabled ? 1 : 0);
  j += ",\"kn\":" + knownJson() + ",\"wa\":1";      // wa: knows "wifi add" and "wifi try" (5.29)
  if (joinAt && millis() - joinAt < 180000)        // the last "wifi join": trying | ok | failed, in words (5.28)
    j += ",\"jn\":{\"s\":\"" + jsonEsc(joinSsid) + "\",\"st\":\"" + joinState + "\",\"m\":\"" + jsonEsc(joinMsg) + "\"}";
  j += ",\"bk\":\"" + jsonEsc(bkSsid) + "\",\"onbk\":" + String(bk.onBackup ? 1 : 0);
  j += ",\"tn\":[";
  for (uint8_t i = 0; i < MAX_TEMPS; i++) { if (i) j += ','; j += "\"" + jsonEsc(temp_present(i) ? temp_name(i) : String()) + "\""; }
  j += "]";
  if (USE_TRUMA) j += ",\"tr\":1";
  j += ",\"pin\":" + String(pin_set() ? 1 : 0);
  j += ",\"phone\":" + phone_json();               // 5.5: the owner's iPhone, also for the water driver
  j += ",\"io\":1,\"board\":\"" + String(BOARD_DEVKIT ? "devkit" : "io") + "\"}";
  return j;
}

// ------------------------------------------------------------------ web handlers
// ------------------------------------------------------------------ change notices to the Pi (5.19)
// One small UDP packet to the address the Pi last asked from: "vom-io io" to the I/O driver (outputs, inputs,
// EBL, wall switch), "vom-io water" to the water driver (heater status). At most one per 200 ms; the Pi then
// reads the board at once. Nothing else: no values, no commands (docs/protocols/io-board.md).
static IPAddress piAddr;
static NotifyGate notifyGate;
static WiFiUDP notifyUdp;

void pi_notify(uint8_t what) { notifyGate.ask(what); }

static void notifySend() {
  if (!notifyGate.pending) return;
  if (piAddr == IPAddress() || !lastPiWifi || millis() - lastPiWifi > 60000 || !staConnected()) {
    notifyGate.pending = 0;                 // no Pi over Wi-Fi lately: nobody to tell
    return;
  }
  uint8_t what = notifyGate.take(millis(), NOTIFY_MIN_MS);
  if (what & NOTIFY_IO) {
    notifyUdp.beginPacket(piAddr, NOTIFY_PORT_IO); notifyUdp.print("vom-io io"); notifyUdp.endPacket();
  }
  if (what & NOTIFY_WATER) {
    notifyUdp.beginPacket(piAddr, NOTIFY_PORT_WATER); notifyUdp.print("vom-io water"); notifyUdp.endPacket();
  }
}

// Venus OS is not asking (it moved, or this board got another address): say where we are, once every 15 s.
// The Pi's water driver takes the address when the one it knows does not answer.
static void helloPoll() {
  static uint32_t last = 0;
  if (!staConnected() || (lastPiWifi && millis() - lastPiWifi < 30000) || millis() - last < 15000) return;
  last = millis();
  notifyUdp.beginPacket(WiFi.broadcastIP(), NOTIFY_PORT_WATER);
  notifyUdp.print("vom-io hello");
  notifyUdp.endPacket();
}

static void webSeen() {
  if (server.hasArg("pi")) {
    piAddr = server.client().remoteIP();
    if (!lastPiHeard || millis() - lastPiHeard > 60000)
      dlog("Venus OS in touch over Wi-Fi (%s)", lastPiHeard ? "again" : "first time since start");
    lastPiHeard = nonZero(millis());
    lastPiWifi = lastPiHeard;
  } else {
    lastWebUse = millis();
  }
}

static void handleStatus() {
  webSeen();
  String j = "{\"version\":\"" FW_VERSION "\",\"device_id\":" + String(DEVICE_ID) + ",\"board\":\"" + String(BOARD_DEVKIT ? "devkit" : "io") + "\"";
  j += String(",\"pin\":") + jb(pin_set()) + ",\"pin_lock_s\":" + String(pin_lock_s()) + ",\"pin_off\":" + jb(!USE_PIN);
  j += ",\"mac\":\"" + ble_mac() + "\",\"uptime_s\":" + String(millis() / 1000);
  j += ",\"wifi_mode\":\"" + wifiMode + "\",\"pi_ago_s\":" + String(lastPiHeard ? (long)((millis() - lastPiHeard) / 1000) : -1L);
  j += ",\"sta_ip\":\"" + staIp() + "\",\"ap_on\":" + jb(apOn) + ",\"sta_ssid\":\"" + jsonEsc(bk.onBackup ? bkSsid : staSsid) + "\"";
  j += ",\"on_backup\":" + String(jb(bk.onBackup));
  j += ",\"sta_err\":\"" + jsonEsc(staErr()) + "\",\"joining\":" + jb(joinAt && millis() - joinAt < 25000 && !staConnected());
  bool joinNew = joinAt && millis() - joinAt < 180000;
  j += ",\"join\":{\"ssid\":\"" + jsonEsc(joinNew ? joinSsid : String()) + "\",\"st\":\"" + (joinNew ? joinState : String()) + "\",\"msg\":\"" + jsonEsc(joinNew ? joinMsg : String()) + "\"}";
  j += String(",\"bt\":") + jb(btEnabled) + ",\"ble_adv\":" + jb(ble_advertising()) + ",\"ble_conn\":" + String(ble_connections());
  j += ",\"fw_latest\":\"" + jsonEsc(fwLatest) + "\",\"fw_check\":\"" + (fwChecking || fwCheckPending ? String("checking") : jsonEsc(fwCheckErr)) + "\"";
  j += ",\"fw_checked_s\":" + String(fwCheckedAt ? (long)((millis() - fwCheckedAt) / 1000) : -1L);
  j += ",\"fw_err\":\"" + jsonEsc(fwError) + "\",\"fw_busy\":" + jb(fwBusy || fwPending);
  j += ",\"ble_restarts\":" + String(ble_restarts()) + ",\"wifi_reason\":\"" + String(wifiReason) + "\",";
  fresh_statusJson(j);
  j += ",\"temps\":" + temps_json() + ",\"temp_probe\":true";
  j += ",\"truma\":" + trumaJson().substring(6);
  j += ",\"grey\":" + grey_json();
  j += ",\"known\":" + knownJson();
  j += ",\"unused\":" + use_unusedJson();
  j += ",\"io\":" + ioJson() + "}";
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json", j);
}

// ---- the pin plan (pins.h) for the page's System tab: which GPIO does what, on which plug
struct PinRow { const char* what; const char* plug; int gpio; char kind; };   // kind: a analog, i input, o output, b bus
static const int GREY_GPIO[] = GREY_PINS;
static const PinRow PIN_ROWS[] = {
  {"Fresh water pressure sensor", "ST2", PIN_PRESSURE, 'a'},
  {"Water temperature (DS18B20)", "ST2", PIN_ONEWIRE, 'b'},
  {"Water temperature 2 (DS18B20)", "-", PIN_ONEWIRE2, 'b'},
  {"Grey water common rod (drive)", "ST3", PIN_GREY_COMMON, 'o'},
  {"Grey water rod 1 (lowest)", "ST3", GREY_GPIO[0], 'a'},
  {"Grey water rod 2", "ST3", GREY_GPIO[1], 'a'},
  {"Grey water rod 3", "ST3", GREY_GPIO[2], 'a'},
  {"Grey water rod 4 (top)", "ST3", GREY_GPIO[3], 'a'},
  {"Battery voltage (divider)", "ST1", PIN_VBAT, 'a'},
  {"EBL on (green wire)", "ST1", PIN_EBL_ON, 'o'},
  {"EBL off (yellow wire)", "ST1", PIN_EBL_OFF, 'o'},
  {"EBL 12 V on (white wire, low = on)", "ST1", PIN_EBL_12V, 'i'},
  {"EBL mains (pink wire, low = on)", "ST1", PIN_EBL_MAINS, 'i'},
  {"Input 1 (low = voltage)", "J10", PIN_IN1, 'i'},
  {"Input 2 (low = voltage)", "J10", PIN_IN2, 'i'},
  {"Input 3 (low = voltage)", "J10", PIN_IN3, 'i'},
  {"Output 1 relay", "J11", PIN_OUT1_DRV, 'o'},
  {"Output 2 relay", "J12", PIN_OUT2_DRV, 'o'},
  {"Output 1 current sense", "J11", PIN_OUT1_SENSE, 'i'},
  {"Output 2 current sense", "J12", PIN_OUT2_SENSE, 'i'},
  {"USB-C charger on", "J2", PIN_USB_EN, 'o'},
  {"USB-C charger output voltage", "J2", PIN_USB_VSENSE, 'i'},
  {"I2C SDA (tilt, climate)", "-", PIN_SDA, 'b'},
  {"I2C SCL", "-", PIN_SCL, 'b'},
  {"Tilt sensor interrupt", "-", PIN_TILT_INT, 'i'},
  {"Truma LIN RX", "LIN", PIN_LIN_RX, 'b'},
  {"Truma LIN TX", "LIN", PIN_LIN_TX, 'b'},
  {"Truma LIN sleep (high = on)", "LIN", PIN_LIN_SLP, 'o'},
  {"Status LED", "-", PIN_LED, 'b'},
  {"BOOT button", "-", PIN_BOOT_BUTTON, 'i'},
};

static void handlePins() {
  webSeen();
  String j = "{\"devkit\":" + String(BOARD_DEVKIT ? "true" : "false") + ",\"pins\":[";
  bool first = true;
  for (const PinRow& r : PIN_ROWS) {
    if (r.gpio < 0) continue;                                  // not on this hardware
    if (!first) j += ",";
    first = false;
    j += "{\"what\":\"" + String(r.what) + "\",\"plug\":\"" + String(r.plug) + "\",\"gpio\":" + String(r.gpio) +
         ",\"kind\":\"" + String(r.kind) + "\"";
    if (r.kind == 'i') j += ",\"level\":" + String(digitalRead(r.gpio));   // configured inputs only: reading does not disturb them
    j += "}";
  }
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json", j + "]}");
}

static void handleIo() {
  webSeen();
  server.sendHeader("Cache-Control", "no-store");
  server.send(200, "application/json", ioJson());
}

// The PIN of a request (X-Pin header): true when it may change things
static bool webTrusted() {
  if (!pin_set()) return true;
  return pin_check(server.header("X-Pin"));
}

static void denied() {
  server.send(403, "text/plain; charset=utf-8", pin_locked() ? "denied: PIN locked after wrong tries, wait " + String(pin_lock_s()) + " s"
                                                             : String("denied: PIN needed"));
}

static void handleCmd() {
  webSeen();
  String c = server.arg("c");
  cmdTrusted = webTrusted();
  cmdSerial = false;
  if (server.hasArg("pi") && !(c == "hb" || c == "info" || c == "dlog new" || c == "truma" || c == "live" || c == "fast" || c == "io"))
    dlog("cmd %s (Wi-Fi)", dlogCmd(c).c_str());
  cmdFromWeb = true;
  StringOut reply;
  out = &reply;
  handleCommand(c);
  out = &Serial;
  cmdFromWeb = false;
  cmdTrusted = true; cmdSerial = true;
  if (reply.text.length() == 0) reply.text = "OK";
  server.send(200, "text/plain; charset=utf-8", reply.text);
}

static void startAp() {
  String ssid = String(AP_SSID_PREFIX) + DEVICE_ID;
  bool ok = WiFi.softAP(ssid.c_str(), apPassword.c_str(), AP_CHANNEL);
  if (ok) { dns.setErrorReplyCode(DNSReplyCode::NoError); dns.start(53, "*", WiFi.softAPIP()); }
  Serial.printf("Own Wi-Fi %s '%s', page http://%s\n", ok ? "on:" : "FAILED to start", ssid.c_str(), WiFi.softAPIP().toString().c_str());
}

static void handlePassword() {
  if (!webTrusted()) { denied(); return; }
  String p = server.arg("p");
  if (p.length() < 8 || p.length() > 63) { server.send(400, "text/plain", "The password needs 8 to 63 characters."); return; }
  prefs.begin("wifi", false); prefs.putString("appass", p); prefs.end();
  server.send(200, "text/plain", "Saved. The Wi-Fi restarts now: join it again with the new password. "
                                 "Enter the same password as 'Sender password' on the Venus OS page.");
  delay(500);
  apPassword = p;
  if (apOn) { dns.stop(); WiFi.softAPdisconnect(false); startAp(); }
}

static bool wrongImage = false, uploadDenied = false;

static void handleUpdateDone() {
  if (uploadDenied) { denied(); return; }
  bool ok = !Update.hasError() && !wrongImage;
  server.send(200, "text/plain", ok ? "Update OK. The board restarts; reload the page in ~10 s."
              : wrongImage ? (fwBusy ? "Refused: the board is downloading an update over Wi-Fi right now. Try again in a minute."
                                     : "Wrong file: this is the full flash file for the USB flasher. Upload the WEBPAGE-UPDATE-ONLY_… file here. Nothing was changed.")
                           : String("Update failed: ") + Update.errorString());
  if (ok) { delay(500); ESP.restart(); }
}

static void handleUpdateUpload() {
  HTTPUpload &u = server.upload();
  if (u.status == UPLOAD_FILE_START) {
    wrongImage = false;
    uploadDenied = !webTrusted();
    if (uploadDenied) { wrongImage = true; return; }     // nothing is written without the PIN
    ble_otaAbort();                          // the person at the board wins over a Bluetooth upload
    if (fwBusy) { wrongImage = true; return; }
    webOtaActive = true;
    if (!Update.begin(UPDATE_SIZE_UNKNOWN)) Update.printError(Serial);
  } else if (u.status == UPLOAD_FILE_WRITE) {
    if (wrongImage) return;
    if (u.totalSize == 0 && u.currentSize >= 28 && u.buf[27] != 0x3C) { wrongImage = true; Update.abort(); return; }
    if (Update.write(u.buf, u.currentSize) != u.currentSize) Update.printError(Serial);
  } else if (u.status == UPLOAD_FILE_END) {
    if (!wrongImage && !Update.end(true)) Update.printError(Serial);
    webOtaActive = false;
  } else if (u.status == UPLOAD_FILE_ABORTED) {
    if (!wrongImage) Update.abort();
    webOtaActive = false;
  }
}

static String fwErrorText(int code) {
  switch (code) {
    case UPDATE_ERROR_STREAM: return "the download stalled (Wi-Fi too weak or busy)";
    case UPDATE_ERROR_WRITE: case UPDATE_ERROR_ERASE: case UPDATE_ERROR_READ: return "flash write failed";
    case UPDATE_ERROR_SPACE: case UPDATE_ERROR_SIZE: return "file too big for the update slot";
    case UPDATE_ERROR_MD5: return "file damaged (checksum)";
    case UPDATE_ERROR_MAGIC_BYTE: return "not a firmware file";
    default: return "download failed: " + httpUpdate.getLastErrorString();
  }
}

// the board's own update file in this repository (firmware/bin on master)
static String releaseImage() {
  return String(FW_RELEASE_URL) + (BOARD_DEVKIT ? "WEBPAGE-UPDATE-ONLY_devboard.bin" : "WEBPAGE-UPDATE-ONLY_io_board.bin");
}

// "fwcheck": read firmware/bin/VERSION from GitHub (HTTPS, checked against the built-in root certificates)
static void fwCheck() {
  fwCheckPending = false;
  if (!staConnected()) { fwCheckErr = "the board is not on a Wi-Fi with internet: join one under Wi-Fi first"; return; }
  fwChecking = true;
  NetworkClientSecure client;
  client.useBuiltinCACertBundle();
  client.setHandshakeTimeout(8);            // default 120 s: a camp site's login page would stop the board that long
  HTTPClient http;
  http.setConnectTimeout(5000);
  http.setTimeout(8000);
  http.setFollowRedirects(HTTPC_STRICT_FOLLOW_REDIRECTS);
  if (!http.begin(client, String(FW_RELEASE_URL) + "VERSION")) {
    fwCheckErr = "could not start the request";
  } else {
    int code = http.GET();
    if (code == 200) {
      String v = http.getString();
      v.trim();
      if (v.length() && v.length() < 12 && isDigit(v[0])) { fwLatest = v; fwCheckErr = ""; }
      else fwCheckErr = "GitHub sent something unexpected";
    } else {
      fwCheckErr = code < 0 ? "no connection to GitHub (" + HTTPClient::errorToString(code) + ")" : "GitHub answered " + String(code);
    }
    http.end();
  }
  fwChecking = false;
  fwCheckedAt = millis() | 1;
  if (fwCheckErr.length()) dlog("update check failed: %s (free memory %u)", fwCheckErr.c_str(), (unsigned)ESP.getFreeHeap());
  else dlog("update check: newest firmware %s, this board %s", fwLatest.c_str(), FW_VERSION);
}

static void fwGet() {
  fwPending = false;
  fwBusy = true;
  ble_pause(true);                          // one radio: give Wi-Fi all of it
  esp_coex_preference_set(ESP_COEX_PREFER_WIFI);
  dlog("Wi-Fi update: joining '%s'", fwSsid.length() ? fwSsid.c_str() : WiFi.SSID().c_str());
  if (!staConnected()) {
    WiFi.mode(apOn ? WIFI_AP_STA : WIFI_STA);
    WiFi.begin(fwSsid.c_str(), fwPass.c_str());
    for (uint32_t t0 = millis(); WiFi.status() != WL_CONNECTED && millis() - t0 < 25000; ) { led_poll(); delay(50); }
  }
  if (WiFi.status() != WL_CONNECTED) {
    fwError = "could not join the Wi-Fi '" + fwSsid + "'";
  } else {
    NetworkClient plain;
    NetworkClientSecure secure;                    // https (GitHub): checked against the built-in root certificates
    bool tls = fwUrl.startsWith("https://");
    if (tls) { secure.useBuiltinCACertBundle(); secure.setHandshakeTimeout(20); }
    NetworkClient &client = tls ? (NetworkClient &)secure : plain;
    httpUpdate.setFollowRedirects(HTTPC_STRICT_FOLLOW_REDIRECTS);
    httpUpdate.rebootOnUpdate(true);
    httpUpdate.onProgress([](int done, int total) {
      bool g = (done >> 14) & 1;
      led_write(g ? 0 : STATUS_LED_MAX, g ? STATUS_LED_MAX : 0, 0);
    });
    client.setTimeout(20);
    dlog("Wi-Fi update: joined (signal %d dBm), downloading", WiFi.RSSI());
    t_httpUpdate_return r = httpUpdate.update(client, fwUrl);
    if (r == HTTP_UPDATE_NO_UPDATES) fwError = tls ? "no file on GitHub" : "the Pi had no file";
    else fwError = httpUpdate.getLastError() > 0 ? fwErrorText(httpUpdate.getLastError()) : "download failed: " + httpUpdate.getLastErrorString();
  }
  esp_coex_preference_set(ESP_COEX_PREFER_BALANCE);
  ble_pause(false);
  dlog("Wi-Fi update failed: %s", fwError.c_str());
  staDirty = true;
  fwBusy = false;
}

static String wifiScanJson(int maxN) {
  if (!(WiFi.getMode() & WIFI_STA)) WiFi.enableSTA(true);
  for (int i = 0; i < 80 && WiFi.scanComplete() == WIFI_SCAN_RUNNING; i++) delay(100);   // our own scan first
  bkScanOwn = false;
  WiFi.scanDelete();
  int n = WiFi.scanNetworks();
  String j = "[";
  int shown = 0;
  for (int i = 0; i < n && shown < maxN; i++) {
    String ssid = WiFi.SSID(i);
    if (ssid.length() == 0) continue;
    bool dup = false;
    for (int k = 0; k < i; k++) if (WiFi.SSID(k) == ssid) { dup = true; break; }
    if (dup) continue;
    if (shown++) j += ',';
    j += "{\"s\":\"" + jsonEsc(ssid) + "\",\"r\":" + String(WiFi.RSSI(i)) + ",\"o\":" + jb(WiFi.encryptionType(i) == WIFI_AUTH_OPEN) +
         ",\"k\":" + jb(knownIndex(ssid) >= 0) + "}";
  }
  WiFi.scanDelete();
  staDirty = !staOn;
  return j + "]";
}

// The backup network: joined only while the van Wi-Fi is out of range (wifi_backup.h decides)
static void backupApply(BackupAction a) {
  if (a == BK_TO_BACKUP) { dlog("van Wi-Fi '%s' gone: joining the backup '%s'", staSsid.c_str(), bkSsid.c_str()); staDirty = true; }
  else if (a == BK_TO_VAN) { dlog("back to the van Wi-Fi '%s'", staSsid.c_str()); staDirty = true; }
}

static void backupCheck(uint32_t now, bool wantSta) {
  if (fwBusy) return;
  int16_t n = WiFi.scanComplete();
  if (n == WIFI_SCAN_RUNNING) return;
  if (bkScanOwn) {
    bkScanOwn = false;
    if (n >= 0) {
      bool van = false, back = false;
      int other = -1, best = -999;               // the strongest other remembered network
      for (int i = 0; i < n; i++) {
        String s = WiFi.SSID(i);
        if (s == staSsid) van = true;
        else if (s == bkSsid) back = true;
        else if (knownIndex(s) >= 0 && WiFi.RSSI(i) > best) { best = WiFi.RSSI(i); other = knownIndex(s); }
      }
      WiFi.scanDelete();
      bool roam = wifi_roam(bk, van, other >= 0, staConnected());
      BackupAction a = roam ? BK_STAY : backup_scanned(bk, now, van || other >= 0, back, staConnected());
      if ((roam || a == BK_TO_VAN) && !van && other >= 0) {
        String s = knownSsid[other], p = knownPass[other];
        dlog("Wi-Fi '%s' not in range: using the remembered '%s'", staSsid.c_str(), s.c_str());
        useNetwork(s, p);
        rememberNetwork(s, p);
      } else backupApply(a);
    }
    return;
  }
  bool others = false;
  for (uint8_t i = 0; i < MAX_KNOWN; i++) if (knownSsid[i].length() && knownSsid[i] != staSsid) others = true;
  bool have = wantSta && staOn && (others || (bkSsid.length() && bkSsid != staSsid));
  BackupAction a = backup_tick(bk, now, staConnected(), have);
  if (a == BK_SCAN) { WiFi.scanNetworks(true); bkScanOwn = true; }
  else backupApply(a);
}

// Decide every second which Wi-Fi is on
static void updateWifi() {
  static uint32_t last = 0;
  static bool mdnsUp = false, wasStaUp = false;
  uint32_t now = millis();
  if (now - last < 1000) return;
  last = now;
  if (digitalRead(PIN_BOOT_BUTTON) == LOW) {
    if (!buttonUntil || (int32_t)(buttonUntil - now) < (int32_t)(BUTTON_AP_MS - 5000)) Serial.println("BOOT pressed: own Wi-Fi on for 30 minutes.");
    buttonUntil = nonZero(now + BUTTON_AP_MS);
  }
  bool button = buttonUntil && (int32_t)(buttonUntil - now) > 0;
  bool wantSta = wifiMode == "van" && staSsid.length() > 0;
  bool wantAp = wifiMode == "off" ? button : wifiMode == "ap" || now < BOOT_AP_MS || button || !piRecent();
  wifiReason = button ? "BOOT button pressed" : wifiMode == "ap" ? "set to always on"
             : wifiMode == "off" ? "" : now < BOOT_AP_MS ? "first 10 minutes after power-on"
             : !piRecent() ? "no contact with Venus OS (fallback)" : "";
  bool phoneUsing = WiFi.softAPgetStationNum() > 0 && lastWebUse && now - lastWebUse < WEB_IDLE_MS;
  if (apOn && !wantAp && (phoneUsing || now - apOnSince < AP_MIN_ON_MS)) {
    wantAp = true;
    wifiReason = phoneUsing ? "a phone is using the page" : "only just switched on";
  }
  if (wantAp != apOn || wantSta != staOn || staDirty) {
    wifi_mode_t m = wantAp && wantSta ? WIFI_AP_STA : wantAp ? WIFI_AP : wantSta ? WIFI_STA : WIFI_OFF;
    if (!wantAp && apOn) { dns.stop(); WiFi.softAPdisconnect(true); dlog("own Wi-Fi (AP) off"); }
    if ((!wantSta || staDirty) && staOn) WiFi.disconnect(false);
    WiFi.mode(m);
    if (wantAp && !apOn) { startAp(); apOnSince = now; dlog("own Wi-Fi (AP) on: %s", wifiReason); }
    if (wantSta && (!staOn || staDirty)) {
      WiFi.setAutoReconnect(true);
      const String &s = bk.onBackup ? bkSsid : staSsid;
      WiFi.begin(s.c_str(), (bk.onBackup ? bkPass : staPass).c_str());
      dlog("joining Wi-Fi '%s'%s", s.c_str(), bk.onBackup ? " (backup)" : "");
    }
    apOn = wantAp; staOn = wantSta; staDirty = false;
    if (m == WIFI_OFF && mdnsUp) { MDNS.end(); mdnsUp = false; }
  }
  if (!mdnsUp && (apOn || staConnected()) && MDNS.begin(MDNS_NAME)) { MDNS.addService("http", "tcp", 80); mdnsUp = true; }
  if (staConnected() != wasStaUp) {
    wasStaUp = staConnected();
    if (wasStaUp) dlog("Wi-Fi '%s' connected: %s, signal %d dBm", WiFi.SSID().c_str(), WiFi.localIP().toString().c_str(), WiFi.RSSI());
    else dlog("Wi-Fi network lost");
  }
  webUp = apOn || staConnected();
  backupCheck(now, wantSta);
}

void wifi_begin() {
  pinMode(PIN_BOOT_BUTTON, INPUT_PULLUP);
  WiFi.onEvent([](arduino_event_id_t e, arduino_event_info_t info) {
    if (e == ARDUINO_EVENT_WIFI_STA_GOT_IP) staReason = 0;
    else if (e == ARDUINO_EVENT_WIFI_STA_DISCONNECTED && wifi_reason_text(info.wifi_sta_disconnected.reason))
      staReason = info.wifi_sta_disconnected.reason;              // our own leave (8) keeps the last real reason
  });
  updateWifi();
  server.on("/", HTTP_GET, []() {                  // gzip: 13 kB instead of 41 kB, so it arrives whole
    server.sendHeader("Content-Encoding", "gzip");
    server.send_P(200, "text/html", (PGM_P)PAGE_GZ, PAGE_GZ_LEN);
  });
  server.on("/api/status", HTTP_GET, handleStatus);
  server.on("/api/io", HTTP_GET, handleIo);
  server.on("/api/pins", HTTP_GET, handlePins);
  server.on("/api/cmd", HTTP_POST, handleCmd);
  server.on("/api/wifiscan", HTTP_GET, []() { lastWebUse = millis(); server.send(200, "application/json", wifiScanJson(25)); });
  server.on("/api/dlog", HTTP_GET, []() { if (!webTrusted()) { denied(); return; } server.sendHeader("Cache-Control", "no-store"); server.send(200, "text/plain; charset=utf-8", dlogText()); });
  server.on("/api/password", HTTP_POST, handlePassword);
  server.on("/update", HTTP_POST, handleUpdateDone, handleUpdateUpload);
  server.onNotFound([]() {                 // phones' internet checks: show the page ("sign in to network")
    String host = server.hostHeader();
    String self = staConnected() && host == WiFi.localIP().toString() ? host : WiFi.softAPIP().toString();
    server.sendHeader("Location", "http://" + self + "/");
    server.send(302, "text/plain", "");
  });
  static const char *headers[] = { "X-Pin" };
  server.collectHeaders(headers, 1);
  server.begin();
  Serial.printf("Web page: http://%s or http://%s.local\n", WiFi.softAPIP().toString().c_str(), MDNS_NAME);
}

// on a Wi-Fi with internet the board asks GitHub by itself: 20 s after joining, then every 6 h (30 min after a
// failed check). The heater is not disturbed: the LIN answers run in the UART callback.
static void fwAutoCheck() {
  static bool wasUp = false;
  static uint32_t upAt = 0;
  bool up = staConnected();
  if (up && !wasUp) upAt = millis();
  wasUp = up;
  if (!up || fwBusy || fwPending || webOtaActive || fwChecking || fwCheckPending || ble_otaActive()) return;
  if (millis() - upAt < 20000) return;
  uint32_t every = fwCheckErr.length() ? 30UL * 60000 : 6UL * 3600000;
  if (!fwCheckedAt || millis() - fwCheckedAt > every) fwCheckPending = true;
}

// how the last "wifi join" went (the page shows it under the Connect button)
static void joinPoll() {
  if (wifi_tryPoll(joinTry, millis(), staConnected() && WiFi.SSID() == joinSsid, lastPiWifi != 0, millis() - lastPiWifi) &&
      staSsid == joinSsid && prevSsid.length() && prevSsid != joinSsid) {
    dlog("Wi-Fi '%s': Venus OS did not follow, back to '%s'", joinSsid.c_str(), prevSsid.c_str());
    joinState = "failed"; joinMsg = "Venus OS is not on '" + joinSsid + "'. Back on '" + prevSsid + "'.";
    useNetwork(prevSsid, prevPass);
    return;
  }
  if (joinState != "trying") return;
  uint32_t age = millis() - joinAt;
  if (staConnected() && WiFi.SSID() == joinSsid) {
    joinState = "ok"; joinMsg = "Connected to '" + joinSsid + "': " + staIp();
    dlog("Wi-Fi: joined '%s'", joinSsid.c_str());
    return;
  }
  bool badPass = staReason == 2 || staReason == 15 || staReason == 202 || staReason == 204;
  if (badPass && joinTyped && age > 3000) {
    joinState = "failed"; joinMsg = "Wrong password for '" + joinSsid + "'.";
    dlog("Wi-Fi: wrong password for '%s', back to '%s'", joinSsid.c_str(), prevSsid.c_str());
    int k = knownIndex(joinSsid);
    if (prevKnown && k >= 0) { knownPass[k] = prevKnownPass; saveKnown(); }
    else if (!prevKnown) forgetNetwork(joinSsid);
    joinTry.on = false;
    staSsid = prevSsid; staPass = prevPass;
    saveWifiSetting("ssid", staSsid); saveWifiSetting("pass", staPass);
    if (staSsid.length()) joinMsg += " Back on '" + staSsid + "'.";
    staDirty = true; staReason = 0;
    return;
  }
  if ((staReason && age > 12000) || age > 30000) {
    String why = staErr();
    joinState = "failed";
    joinMsg = "Not connected to '" + joinSsid + "': " + (why.length() ? why : String("no answer from the network")) + ". The board keeps trying.";
  }
}

void wifi_poll() {
  joinPoll();
  if (fwPending) fwGet();
  fwAutoCheck();
  if (fwCheckPending) fwCheck();
  updateWifi();
  if (apOn) dns.processNextRequest();
  server.handleClient();
  notifySend();
  helloPoll();
}

bool wifi_cmd(const String &cmd, String &rest) {
  if (cmd == "hb") {
    lastPiHeard = nonZero(millis());
    out->print("ok");
  } else if (cmd == "info") {
    out->print(infoJson());
  } else if (cmd == "fwget") {
    int t1 = rest.indexOf('\t');
    String url = t1 < 0 ? rest : rest.substring(0, t1);
    String creds = t1 < 0 ? String() : rest.substring(t1 + 1);
    int t2 = creds.indexOf('\t');
    url.trim();
    if (url == "latest") url = releaseImage();       // this repository's newest release, straight from GitHub
    if (!url.startsWith("http://") && !url.startsWith("https://")) { out->print("error fwget: needs an http:// or https:// address, or: latest"); return true; }
    fwUrl = url;
    fwSsid = t2 < 0 ? creds : creds.substring(0, t2);
    fwPass = t2 < 0 ? String() : creds.substring(t2 + 1);
    if (fwSsid.length() == 0) { fwSsid = staSsid; fwPass = staPass; }
    if (fwSsid.length() == 0 && !staConnected()) { out->print("error fwget: no Wi-Fi to download over (connect the board to a Wi-Fi network first)"); return true; }
    fwError = "";
    fwPending = true;
    out->print("ok fwget: joining the Wi-Fi and downloading");
  } else if (cmd == "fwcheck") {
    if (!staConnected()) { out->print("error fwcheck: the board is not on a Wi-Fi with internet (join one under Wi-Fi first)"); return true; }
    fwError = "";
    fwCheckErr = "";
    fwCheckPending = true;
    out->print("ok fwcheck: asking GitHub for the newest version");
  } else if (cmd == "wifi") {
    String sub, arg;
    int sp = rest.indexOf(' ');
    sub = sp < 0 ? rest : rest.substring(0, sp);
    arg = sp < 0 ? String() : rest.substring(sp + 1);   // not trimmed: a password may start with a space
    sub.toLowerCase();
    if (sub == "mode") {
      arg.toLowerCase(); arg.trim();
      if (arg == "auto") arg = "van";               // an older Pi: Bluetooth only is gone (5.25), the Wi-Fi network takes its place
      if (arg == "off") { out->println("error wifi mode: Venus OS reaches the board only over Wi-Fi (van or ap)"); return true; }
      if (arg != "van" && arg != "ap") { out->println("wifi mode van | ap"); return true; }
      if (arg != wifiMode) { wifiMode = arg; saveWifiSetting("mode", arg); }
      out->printf("ok wifi mode %s\n", wifiMode.c_str());
    } else if (sub == "ssid") {
      if (arg == "-") arg = "";
      if (arg.length() > 32) { out->println("ssid too long"); return true; }
      if (arg != staSsid) {
        staSsid = arg; saveWifiSetting("ssid", arg); staDirty = true;
        bk = BackupState();
        int k = knownIndex(arg);
        staPass = k < 0 ? String() : knownPass[k];
        saveWifiSetting("pass", staPass);
      }
      out->println("ok wifi ssid");
    } else if (sub == "pass") {
      if (arg.length() > 63) { out->println("password too long"); return true; }
      if (arg.length() == 0 && knownIndex(staSsid) >= 0) arg = knownPass[knownIndex(staSsid)];
      if (arg != staPass) { staPass = arg; saveWifiSetting("pass", arg); staDirty = true; }
      rememberNetwork(staSsid, staPass);
      out->println("ok wifi pass");
    } else if (sub == "add") {
      // wifi add <name>[TAB<password>]: remember it, stay where we are (Venus OS passes on the networks it knows)
      int t = arg.indexOf('\t');
      String ssid = t < 0 ? arg : arg.substring(0, t);
      String pass = t < 0 ? String() : arg.substring(t + 1);
      ssid.trim();
      if (!ssid.length() || ssid.length() > 32 || pass.length() > 63) { out->println("Usage: wifi add <name>[TAB<password>]"); return true; }
      addNetwork(ssid, pass);
      if (ssid == staSsid && pass != staPass) useNetwork(ssid, pass);
      out->printf("ok wifi add '%s'\n", ssid.c_str());
    } else if (sub == "join" || sub == "try") {
      // try = join, but back to the old network when Venus OS is not heard on the new one within 5 minutes
      int t = arg.indexOf('\t');
      String ssid = t < 0 ? arg : arg.substring(0, t);
      String pass = t < 0 ? String() : arg.substring(t + 1);
      ssid.trim();
      if (!ssid.length() || ssid.length() > 32 || pass.length() > 63) { out->println("Usage: wifi join <name>[TAB<password>]"); return true; }
      if (t < 0 && knownIndex(ssid) >= 0) pass = knownPass[knownIndex(ssid)];
      prevSsid = staSsid; prevPass = staPass;
      prevKnown = knownIndex(ssid) >= 0; prevKnownPass = prevKnown ? knownPass[knownIndex(ssid)] : String();
      joinSsid = ssid; joinState = "trying"; joinMsg = "Connecting to '" + ssid + "'…"; joinTyped = t >= 0;
      staSsid = ssid; staPass = pass;
      saveWifiSetting("ssid", ssid); saveWifiSetting("pass", pass);
      bk = BackupState();
      rememberNetwork(ssid, pass);
      if (wifiMode != "van") { wifiMode = "van"; saveWifiSetting("mode", "van"); }
      staDirty = true;
      staReason = 0; joinAt = nonZero(millis());
      joinTry.on = false;
      if (sub == "try") wifi_tryStart(joinTry, millis());
      out->printf("ok joining '%s'\n", ssid.c_str());
    } else if (sub == "backup") {
      // wifi backup <name>[TAB<password>] | wifi backup -   the phone hotspot, used only while the van Wi-Fi is gone
      int t = arg.indexOf('\t');
      String ssid = t < 0 ? arg : arg.substring(0, t);
      String pass = t < 0 ? String() : arg.substring(t + 1);
      ssid.trim();
      if (ssid == "-") { ssid = ""; pass = ""; }
      if (ssid.length() > 32 || pass.length() > 63) { out->println("Usage: wifi backup <name>[TAB<password>] | wifi backup -"); return true; }
      if (ssid != bkSsid || pass != bkPass) {
        bkSsid = ssid; bkPass = pass;
        saveWifiSetting("bkssid", ssid); saveWifiSetting("bkpass", pass);
        if (bk.onBackup) staDirty = true;
      }
      out->printf("ok wifi backup '%s'\n", bkSsid.c_str());
    } else if (sub == "forget") {
      if (!forgetNetwork(arg)) { out->printf("'%s' is not a known network\n", arg.c_str()); return true; }
      if (arg == staSsid) { staSsid = ""; staPass = ""; saveWifiSetting("ssid", ""); saveWifiSetting("pass", ""); staDirty = true; }
      out->printf("ok forgot '%s'\n", arg.c_str());
    } else if (sub == "scan") {
      out->print(wifiScanJson(15));
    } else if (sub == "known") {
      for (uint8_t i = 0; i < MAX_KNOWN; i++)
        if (knownSsid[i].length()) out->printf("  %s%s\n", knownSsid[i].c_str(), knownSsid[i] == staSsid ? "   (selected)" : "");
    } else {
      out->println(infoJson());
    }
  } else if (cmd == "bt") {
    String a = rest; a.toLowerCase();
    if (a != "on" && a != "off") { out->printf("Bluetooth %s. bt on | off\n", btEnabled ? "on" : "off"); return true; }
    bool on = a == "on";
    if (!on && !staSsid.length()) { out->print("error bt: connect the board to a Wi-Fi network first"); return true; }
    if (on == btEnabled) { out->printf("ok bluetooth already %s", a.c_str()); return true; }
    prefs.begin("wifi", false); prefs.putBool("bt", on); prefs.end();
    dlog("Bluetooth switched %s: restarting", on ? "on" : "off");
    rebootAt = nonZero(millis() + 1500);
    out->printf("ok bluetooth %s, restarting", on ? "on" : "off");
  } else {
    return false;
  }
  return true;
}
