// Homey: pushes the readings to the Homey Pro's built-in webhook, so no app is needed on the Homey.
//   Homey Pro 2023 / mini:  GET http://<homey>/webhook?event=<event>&tag=<value>
//   Homey Pro 2016-2019:    GET http://<homey>/api/manager/logic/webhook/<event>?tag=<value>
// In Homey: a Flow "When Logic > Webhook event <event> received", the value in its Tag.
// Events, with <name> from the "Event name" setting or else the sensor's name ("Van air" -> van_air):
//   air:      <name>_co2 (ppm), <name>_temperature (°C), <name>_humidity (%) every "Send values every";
//             <name>_co2_alarm on|off at once when the CO2 goes into or out of red
//   presence: <name>_presence on|off at once (off after 3 s without anyone, so it doesn't flicker);
//             <name>_intrusion on|off when the sensor's alarm goes off / ends
//   both:     <name>_test from the "homey test" command
// Separate from Venus Mods: works with or without the Pi.
#include "common.h"
#include <HTTPClient.h>

struct HomeyEvent { String event, tag; uint8_t tries; uint32_t at; };
static HomeyEvent q[8];
static uint8_t queued = 0;
static String lastErr, lastSent, seenHost;
static uint32_t lastOk = 0, lastValues = 0, absentSince = 0;
static int present = -1, intrusion = -1, co2Bad = -1;

static String eventBase() {
  char b[25];
  homeySlug((cfg.homeyEvent.length() ? cfg.homeyEvent : cfg.name).c_str(), b, sizeof b);
  return b;
}

static void push(const char *what, const String &tag) {
  if (queued == sizeof(q) / sizeof(q[0])) { for (int i = 1; i < queued; i++) q[i - 1] = q[i]; queued--; }
  q[queued++] = {eventBase() + "_" + what, tag, 0, 0};
}

// one GET; true on 2xx
static bool send(const String &event, const String &tag) {
  char path[200];
  if (!homeyPath(cfg.homeyModel == "2019" ? 2019 : 2023, event.c_str(), tag.c_str(), path, sizeof path)) { lastErr = "event name too long"; return false; }
  HTTPClient http;
  http.setTimeout(1500);
  http.setConnectTimeout(1500);
  if (!http.begin("http://" + cfg.homeyHost + path)) { lastErr = "bad Homey address"; return false; }
  int code = http.GET();
  http.end();
  if (code >= 200 && code < 300) { lastOk = millis(); lastErr = ""; lastSent = event + "=" + tag; return true; }
  lastErr = code < 0 ? String("no answer from ") + cfg.homeyHost : "Homey answered HTTP " + String(code);
  if (code == 404) lastErr += " (check the Homey model setting)";
  return false;
}

static void sendOne() {
  HomeyEvent &e = q[0];
  if (e.at && millis() - e.at < 5000) return;       // wait between tries
  bool ok = send(e.event, e.tag);
  if (ok || ++e.tries >= 3) {
    if (!ok) dlog("Homey: '%s' not delivered: %s", e.event.c_str(), lastErr.c_str());
    for (int i = 1; i < queued; i++) q[i - 1] = q[i];
    queued--;
  } else {
    e.at = millis();
  }
}

void homey_poll() {
  if (!cfg.homeyHost.length()) { queued = 0; seenHost = ""; return; }
  if (cfg.homeyHost != seenHost) {                   // new address: send the current state again
    seenHost = cfg.homeyHost; present = intrusion = co2Bad = -1; lastValues = 0; lastErr = "";
  }
  if (!net_staUp() || ota_busy()) return;
  uint32_t now = millis();
  if (nodeType == NODE_PRESENCE) {
    bool p = radar_present();
    if (p) absentSince = 0; else if (!absentSince) absentSince = now ? now : 1;
    int want = p ? 1 : (present == 1 && now - absentSince < 3000) ? 1 : 0;
    if (want != present) { present = want; push("presence", want ? "on" : "off"); }
    int in = alarmSm.state() == PresenceAlarm::INTRUSION;
    if (in != intrusion) { if (intrusion != -1 || in) push("intrusion", in ? "on" : "off"); intrusion = in; }
  } else if (nodeType == NODE_AIR) {
    int c; float t, h;
    if (scd_reading(c, t, h)) {
      int bad = scd_level() == CO2_BAD;
      if (bad != co2Bad) { co2Bad = bad; push("co2_alarm", bad ? "on" : "off"); }
      if (!lastValues || now - lastValues >= (uint32_t)cfg.homeyEvery * 1000) {
        lastValues = now ? now : 1;
        push("co2", String(c));
        push("temperature", String(t, 1));
        push("humidity", String((int)lroundf(h)));
      }
    }
  }
  if (queued) sendOne();
}

String homey_test() {
  if (!cfg.homeyHost.length()) return "Set the Homey address first (Settings, Homey).";
  if (!net_staUp()) return "Not connected to the Wi-Fi.";
  return send(eventBase() + "_test", "ok") ? "" : lastErr;
}

String homey_json() {
  String j = "\"homey\":{\"on\":" + String(jb(cfg.homeyHost.length() > 0));
  j += ",\"event\":\"" + jsonEsc(eventBase()) + "\",\"queued\":" + String(queued);
  j += ",\"ok_ago_s\":" + String(lastOk ? (long)((millis() - lastOk) / 1000) : -1L);
  j += ",\"last\":\"" + jsonEsc(lastSent) + "\",\"err\":\"" + jsonEsc(lastErr) + "\"}";
  return j;
}
