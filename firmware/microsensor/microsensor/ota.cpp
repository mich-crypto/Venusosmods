// Firmware updates over Wi-Fi:
//   - from Venus Mods: the Pi downloads microsensor.bin from GitHub and sends "fwget http://<pi>/fw/<key>.bin"
//   - from GitHub directly: "Check GitHub" / "Install" on the page (HTTPS, Mozilla CA bundle; esp32 core 4)
//   - a file upload on the page (POST /update, net.cpp)
#include "common.h"
#include <WiFi.h>
#include <HTTPClient.h>
#include <HTTPUpdate.h>
#include <NetworkClientSecure.h>

static String fwUrl, ghLatest, lastError, state = "idle";
static bool fwPending = false, ghCheckPending = false, ghInstallPending = false, busy = false;
// 30 s without data before the download counts as stalled (the core's default is 8 s: too short on a weak van Wi-Fi)
static HTTPUpdate updater(30000);
static uint32_t ghChecked = 0;

bool ota_busy() { return busy; }

String ota_fwget(const String &url) {
  if (!url.startsWith("http://")) return "error fwget: needs an http:// address";
  if (!net_staUp()) return "error fwget: not connected to a Wi-Fi network";
  fwUrl = url; fwPending = true; lastError = "";
  return "ok fwget: downloading";
}

String ota_github(bool install) {
  if (!net_staUp()) return "Not connected to a Wi-Fi network with internet.";
  if (install) { ghInstallPending = true; lastError = ""; return "Downloading the latest firmware from GitHub ..."; }
  ghCheckPending = true;
  return "Checking GitHub ...";
}

static void onProgress(int done, int total) {
  static int lastPct = -1;
  int pct = total > 0 ? done * 100 / total : 0;
  if (pct / 10 != lastPct / 10) { lastPct = pct; state = "installing " + String(pct) + " %"; }
  led_poll();
  net_serveOnly();      // keep answering the Pi (status with the percentage) while the file comes in
}

static String errText() {
  switch (updater.getLastError()) {
    case UPDATE_ERROR_SPACE: case UPDATE_ERROR_SIZE: return "file too big for the update slot";
    case UPDATE_ERROR_MAGIC_BYTE: return "not a firmware file";
    case UPDATE_ERROR_MD5: return "file damaged (checksum)";
    case UPDATE_ERROR_STREAM: return "the download stalled (weak Wi-Fi?)";
    default: return updater.getLastErrorString();
  }
}

static void install(NetworkClient &client, const String &url) {
  busy = true;
  ble_pauseForNet(true);
  state = "downloading";
  dlog("update from %s", url.c_str());
  updater.rebootOnUpdate(true);
  hist_save();                         // it restarts by itself when done: keep the graph
  updater.setFollowRedirects(HTTPC_STRICT_FOLLOW_REDIRECTS);
  updater.onProgress(onProgress);
  t_httpUpdate_return r = updater.update(client, url);
  lastError = r == HTTP_UPDATE_NO_UPDATES ? "no file" : errText();
  dlog("update failed: %s", lastError.c_str());
  state = "failed";
  busy = false;
}

static bool secureClient(NetworkClientSecure &c) {
#if defined(ESP_ARDUINO_VERSION_MAJOR) && ESP_ARDUINO_VERSION_MAJOR >= 4
  c.useBuiltinCACertBundle();
  c.setTimeout(20);
  c.setHandshakeTimeout(15);       // default 120 s: a camp site's login page would stop the sensor that long
  return true;
#else
  (void)c;
  lastError = "GitHub needs a build with esp32 core 4 (update through Venus OS instead)";
  return false;
#endif
}

// Why a connection to GitHub failed, in words: name lookup, no clock (certificates need the date), TLS, memory.
static String ghWhy(NetworkClientSecure &c, int code) {
  String w = HTTPClient::errorToString(code);
  IPAddress ip;
  if (!WiFi.hostByName("raw.githubusercontent.com", ip)) return "GitHub: can't look up raw.githubusercontent.com (DNS; internet on this Wi-Fi?)";
  char buf[96] = "";
  if (c.lastError(buf, sizeof buf) != 0 && buf[0]) w += String(" (") + buf + ")";
  if (!clock_now()) w += "; the sensor has no clock yet";
  w += "; free " + String(ESP.getMaxAllocHeap() / 1024) + " kB";
  return "GitHub: " + w;
}

static void ghCheck() {
  ble_pauseForNet(false);
  NetworkClientSecure c;
  if (!secureClient(c)) return;
  HTTPClient http;
  http.setTimeout(15000);
  if (!http.begin(c, GH_VERSION)) { lastError = "GitHub: bad address"; return; }
  int code = http.GET();
  if (code == 200) {
    String v = http.getString();
    v.trim();
    if (v.length() && v.length() < 16 && isDigit(v[0])) { ghLatest = v; ghChecked = millis() ? millis() : 1; lastError = ""; }
    else lastError = "GitHub: unexpected VERSION file";
  } else {
    lastError = code < 0 ? ghWhy(c, code) : "GitHub: HTTP " + String(code);
  }
  http.end();
  dlog("GitHub: latest %s %s", ghLatest.c_str(), lastError.c_str());
}

void ota_poll() {
  if (fwPending) {
    fwPending = false;
    NetworkClient c;
    c.setTimeout(20);
    install(c, fwUrl);
  }
  if (ghCheckPending) { ghCheckPending = false; ghCheck(); }
  if (ghInstallPending) {
    ghInstallPending = false;
    NetworkClientSecure c;
    if (secureClient(c)) install(c, GH_IMAGE);
  }
}

String ota_json() {
  String j = "\"ota\":{\"state\":\"" + state + "\",\"err\":\"" + jsonEsc(lastError) + "\"";
  j += ",\"latest\":\"" + jsonEsc(ghLatest) + "\",\"newer\":" + jb(ghLatest.length() && versionCmp(ghLatest.c_str(), FW_VERSION) > 0);
  j += ",\"checked_s\":" + String(ghChecked ? (long)((millis() - ghChecked) / 1000) : -1L) + "," + ota_guard_json() + "}";
  return j;
}
