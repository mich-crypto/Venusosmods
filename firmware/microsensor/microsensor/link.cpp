// Venus Mods link.
//   Not added yet: a UDP broadcast to port 41900 every 10 s, so Venus Mods shows "New micro sensor found".
//   Adding: Venus Mods POSTs /api/pair with a random key (token); from then on only that key may
//   arm / disarm and change settings without the page password. The node remembers the Pi's address.
//   Running: Venus Mods polls /api/status every few seconds (with the arm state); the node pushes
//   intrusions and CO2 level changes at once to http://<pi>:8088/api/microsensor.
#include "common.h"
#include <WiFi.h>
#include <WiFiUdp.h>
#include <HTTPClient.h>

static String token, piIp;
static int piPort = PI_PORT_DEFAULT;
static uint32_t lastPi = 0, lastHello = 0;
static WiFiUDP udp;

struct Event { String name, value; uint8_t tries; uint32_t at; };
static Event queue[6];
static uint8_t queued = 0;
static String lastPushErr;

bool link_paired() { return token.length() > 0; }
bool link_connected() { return link_paired() && lastPi && millis() - lastPi < PI_SILENT_MS; }
uint32_t link_silentMs() { return link_paired() ? millis() - lastPi : 0; }   // lastPi 0 = since power-on
bool link_tokenOk(const String &t) { return token.length() && t.length() == token.length() && t == token; }
static String piAddress() { return cfg.piHost.length() ? cfg.piHost : piIp; }

void link_begin() {
  prefs.begin("link", true);
  token = prefs.getString("token", "");
  piIp = prefs.getString("pi", "");
  piPort = prefs.getInt("port", PI_PORT_DEFAULT);
  prefs.end();
  // no udp.begin() here: lwIP only exists once net_begin() has started the Wi-Fi, and a socket opened
  // before that takes a lock that isn't there yet (assert in xQueueSemaphoreTake, boot loop). See link_poll.
}

void link_seen(const String &ip) {
  if (!lastPi || millis() - lastPi > PI_SILENT_MS) dlog("Venus Mods in touch (%s)", ip.c_str());
  lastPi = millis() ? millis() : 1;
  if (ip != piIp && ip.length()) {           // the Pi moved: follow it
    piIp = ip;
    prefs.begin("link", false); prefs.putString("pi", ip); prefs.end();
  }
}

String link_pair(const String &t, const String &ip, int port, const String &oldToken) {
  if (t.length() < 16 || t.length() > 64) return "token: 16-64 characters";
  for (size_t i = 0; i < t.length(); i++) if (!isHexadecimalDigit(t[i])) return "token: hex digits only";
  if (link_paired() && !link_tokenOk(oldToken) && !link_tokenOk(t))
    return "This sensor already belongs to another Venus OS. Remove it there, or factory reset the sensor.";
  token = t; piIp = ip; piPort = port > 0 && port < 65536 ? port : PI_PORT_DEFAULT;
  prefs.begin("link", false);
  prefs.putString("token", token); prefs.putString("pi", piIp); prefs.putInt("port", piPort);
  prefs.end();
  lastPi = millis() ? millis() : 1;
  dlog("added to Venus Mods at %s:%d", piIp.c_str(), piPort);
  return "";
}

void link_unpair() {
  token = ""; lastPi = 0;
  prefs.begin("link", false); prefs.clear(); prefs.end();
  if (nodeType == NODE_PRESENCE) alarm_setArmed(false, "removal from Venus Mods");
  dlog("removed from Venus Mods");
}

void link_event(const char *event, const String &value) {
  if (!link_paired()) return;
  if (queued == sizeof(queue) / sizeof(queue[0])) { for (int i = 1; i < queued; i++) queue[i - 1] = queue[i]; queued--; }
  queue[queued++] = {event, value, 0, 0};
}

static void hello() {
  String j = "{\"microsensor\":1,\"id\":\"" + nodeId + "\",\"type\":\"" + nodeTypeName(nodeType) + "\",\"name\":\"" + jsonEsc(cfg.name) + "\"";
  j += ",\"fw\":\"" FW_VERSION "\",\"ip\":\"" + net_ip() + "\",\"paired\":" + jb(link_paired()) + "}";
  udp.beginPacket(WiFi.broadcastIP(), HELLO_PORT);
  udp.print(j);
  udp.endPacket();
}

static void pushOne() {
  Event &e = queue[0];
  if (e.at && millis() - e.at < 2000) return;   // wait between tries
  String addr = piAddress();
  bool ok = false;
  if (addr.length()) {
    HTTPClient http;
    http.setTimeout(1500);
    http.setConnectTimeout(1500);
    if (http.begin("http://" + addr + ":" + String(piPort) + "/api/microsensor")) {
      http.addHeader("Content-Type", "application/x-www-form-urlencoded");
      String body = "id=" + nodeId + "&token=" + token + "&type=" + nodeTypeName(nodeType) + "&event=" + e.name + "&value=" + e.value;
      if (nodeType == NODE_AIR) body += "&co2=" + String(scd_co2());
      int code = http.POST(body);
      ok = code == 200;
      if (!ok) lastPushErr = "HTTP " + String(code);
      http.end();
    }
  } else {
    lastPushErr = "no Venus Mods address";
  }
  if (ok || ++e.tries >= 3) {
    if (!ok) dlog("push '%s' to Venus Mods failed: %s", e.name.c_str(), lastPushErr.c_str());
    for (int i = 1; i < queued; i++) queue[i - 1] = queue[i];
    queued--;
  } else {
    e.at = millis();
  }
}

void link_poll() {
  if (!net_staUp()) return;
  static bool udpOn = false;
  if (!udpOn) udpOn = udp.begin(HELLO_PORT);
  uint32_t every = link_paired() ? HELLO_PAIRED_MS : HELLO_UNPAIRED_MS;
  if (!lastHello || millis() - lastHello >= every) { lastHello = millis(); hello(); }
  while (udp.parsePacket()) udp.clear();      // nothing to receive: keep the socket clean
  if (queued && link_paired()) pushOne();
}

String link_json() {
  String j = "\"link\":{\"paired\":" + String(jb(link_paired())) + ",\"connected\":" + jb(link_connected());
  j += ",\"pi\":\"" + jsonEsc(piAddress()) + "\",\"port\":" + String(piPort);
  j += ",\"ago_s\":" + String(lastPi ? (long)((millis() - lastPi) / 1000) : -1L);
  j += ",\"push_err\":\"" + jsonEsc(lastPushErr) + "\"}";
  return j;
}
