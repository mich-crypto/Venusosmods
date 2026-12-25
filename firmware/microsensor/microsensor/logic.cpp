#include <math.h>
#include "logic.h"
#include <string.h>

const char *nodeTypeName(NodeType t) {
  return t == NODE_PRESENCE ? "presence" : t == NODE_AIR ? "air" : "unknown";
}
NodeType nodeTypeFrom(const char *s) {
  if (!s) return NODE_UNKNOWN;
  if (!strcmp(s, "presence")) return NODE_PRESENCE;
  if (!strcmp(s, "air")) return NODE_AIR;
  return NODE_UNKNOWN;
}

Co2Level co2Level(int ppm, int warn, int bad, Co2Level prev, int hyst) {
  if (ppm <= 0) return CO2_NONE;
  if (bad < warn) bad = warn;
  Co2Level up = ppm >= bad ? CO2_BAD : ppm >= warn ? CO2_WARN : CO2_GOOD;
  if (prev == CO2_NONE || up >= prev) return up;
  // going down: only once below the threshold minus the hysteresis
  if (prev == CO2_BAD && ppm > bad - hyst) return CO2_BAD;
  if (prev >= CO2_WARN && ppm > warn - hyst) return up > CO2_WARN ? up : CO2_WARN;
  return up;
}

const char *co2LevelName(Co2Level l) {
  switch (l) { case CO2_GOOD: return "good"; case CO2_WARN: return "warn"; case CO2_BAD: return "bad"; default: return "none"; }
}

static Rgb scale(uint8_t r, uint8_t g, uint8_t b, uint16_t pct) {
  if (pct > 100) pct = 100;
  return Rgb{(uint8_t)(r * pct / 100), (uint8_t)(g * pct / 100), (uint8_t)(b * pct / 100)};
}

Rgb ledColor(const LedInputs &in) {
  const Rgb off{0, 0, 0};
  uint32_t t = in.now;
  uint8_t br = in.bright ? in.bright : 0;
  // the same signals as the I/O extension: update = red/green alternating every 250 ms,
  // AP on (not set up yet) = a short dim green flash every 2 s
  if (in.ota) return (t / 250) % 2 ? scale(0, 255, 0, br) : scale(255, 0, 0, br);
  if (in.setup) return (t % 2000) < 120 ? scale(0, 255, 0, br / 4 + 1) : off;
  if (in.type == NODE_AIR) {
    if (in.fault) return (t % 2000) < 150 ? scale(160, 0, 255, br) : off;      // purple blip: sensor not answering
    if (in.ledOff || in.co2 == CO2_NONE) return off;
    if (in.co2 == CO2_GOOD) return scale(0, 255, 0, br);
    if (in.co2 == CO2_WARN) return scale(255, 90, 0, br);   // orange
    // red: a short dip every 2 s, so "open a window" is noticed
    return (t % 2000) < 1800 ? scale(255, 0, 0, br) : scale(255, 0, 0, br / 4);
  }
  if (in.type == NODE_PRESENCE) {
    if (in.intrusion) return (t / 125) % 2 ? scale(255, 0, 0, 100) : off;      // fast strobe, full brightness
    // armed and connected to Venus OS: a red blip, then a blue blip, every 2 s. Anything else: off.
    if (in.armed && in.connected) {
      uint32_t p = t % 2000;
      if (p < 120) return scale(255, 0, 0, br);
      if (p >= 1000 && p < 1120) return scale(0, 0, 255, br);
    }
    return off;
  }
  return off;
}

uint8_t resetCountStep(uint8_t stored, bool powerOn, uint8_t needed, bool &reset) {
  reset = false;
  if (!powerOn) return 0;                     // a restart (update, crash, command) doesn't count
  uint8_t n = stored < 250 ? stored + 1 : stored;
  if (n >= needed) { reset = true; return 0; }
  return n;
}

// ------------------------------------------------------------------ presence alarm
const char *PresenceAlarm::name(State s) {
  switch (s) { case EXIT_DELAY: return "exit_delay"; case ARMED: return "armed"; case INTRUSION: return "intrusion"; default: return "disarmed"; }
}

void PresenceAlarm::setArmed(bool on, uint32_t now) {
  if (on == armed()) return;
  st = on ? EXIT_DELAY : DISARMED;
  since = now; seen = false; seenSince = 0; lastSeen = 0;
}

bool PresenceAlarm::detects(const RadarView &r, const AlarmSettings &s) const {
  bool mv = r.moving && r.movingCm >= s.minCm && r.movingCm <= s.maxCm;
  bool sv = s.stillCounts && r.still && r.stillCm >= s.minCm && r.stillCm <= s.maxCm;
  return mv || sv;
}

uint32_t PresenceAlarm::exitLeftMs(uint32_t now, const AlarmSettings &s) const {
  if (st != EXIT_DELAY) return 0;
  uint32_t gone = now - since;
  return gone >= s.exitDelayMs ? 0 : s.exitDelayMs - gone;
}

bool PresenceAlarm::update(const RadarView &r, uint32_t now, const AlarmSettings &s) {
  State before = st;
  bool d = detects(r, s);
  if (d) { if (!seen) seenSince = now; seen = true; lastSeen = now; }
  else seen = false;
  switch (st) {
    case DISARMED: break;
    case EXIT_DELAY:
      if (now - since >= s.exitDelayMs) { st = ARMED; since = now; seen = false; }
      break;
    case ARMED:
      if (seen && now - seenSince >= s.triggerMs) { st = INTRUSION; since = now; }
      break;
    case INTRUSION:
      if (!seen && now - lastSeen >= s.holdMs) { st = ARMED; since = now; }
      break;
  }
  return st != before;
}

int versionCmp(const char *a, const char *b) {
  while (*a || *b) {
    long x = 0, y = 0;
    while (*a >= '0' && *a <= '9') x = x * 10 + (*a++ - '0');
    while (*b >= '0' && *b <= '9') y = y * 10 + (*b++ - '0');
    if (x != y) return x < y ? -1 : 1;
    if (*a == '.') a++; else if (*a) break;
    if (*b == '.') b++; else if (*b) break;
  }
  return 0;
}

int pressureHpaAt(int altitudeM) {
  double p = 1013.25 * pow(1.0 - 2.25577e-5 * altitudeM, 5.25588);
  if (!(p >= 700.0)) p = 700.0;
  if (p > 1200.0) p = 1200.0;
  return (int)(p + 0.5);
}

// ------------------------------------------------------------------ history
void AirHistory::add(uint32_t nowS, int co2, float temp, float rh) {
  if (co2 <= 0) return;
  uint32_t slot = nowS / STEP * STEP;
  if (n && at(n - 1).t == slot) {
    AirPoint &q = p[(first + n - 1) % N];
    uint32_t k = q.n;
    q.co2 = (uint16_t)((q.co2 * k + co2 + (k + 1) / 2) / (k + 1));
    q.temp10 = (int16_t)lroundf((q.temp10 * (float)k + temp * 10.0f) / (k + 1));
    q.rh10 = (uint16_t)lroundf((q.rh10 * (float)k + rh * 10.0f) / (k + 1));
    q.n = k < 65535 ? k + 1 : k;
    return;
  }
  AirPoint q = {slot, (uint16_t)co2, (int16_t)lroundf(temp * 10.0f), (uint16_t)lroundf(rh * 10.0f), 1};
  if (n < N) p[(first + n++) % N] = q;
  else { p[first] = q; first = (first + 1) % N; }
}

void AirHistory::rebase(uint32_t offset) {
  for (int i = 0; i < n; i++) {
    AirPoint &q = p[(first + i) % N];
    if (!isClock(q.t)) q.t = (q.t + offset) / STEP * STEP;
  }
}

static void put16(uint8_t *&b, uint16_t v) { *b++ = v & 0xFF; *b++ = v >> 8; }
static void put32(uint8_t *&b, uint32_t v) { put16(b, v & 0xFFFF); put16(b, v >> 16); }
static uint16_t get16(const uint8_t *&b) { uint16_t v = b[0] | b[1] << 8; b += 2; return v; }
static uint32_t get32(const uint8_t *&b) { uint32_t lo = get16(b); return lo | (uint32_t)get16(b) << 16; }

int AirHistory::save(uint8_t *b) const {
  uint8_t *o = b + 3;
  int k = 0;
  for (int i = 0; i < n; i++) {
    const AirPoint &q = at(i);
    if (!isClock(q.t)) continue;
    put32(o, q.t); put16(o, q.co2); put16(o, (uint16_t)q.temp10); put16(o, q.rh10);
    k++;
  }
  b[0] = 1; b[1] = k & 0xFF; b[2] = k >> 8;
  return 3 + k * 10;
}

void AirHistory::load(const uint8_t *b, int len) {
  first = n = 0;
  if (len < 3 || b[0] != 1) return;
  int k = b[1] | b[2] << 8;
  if (k > N || len < 3 + k * 10) return;
  const uint8_t *i = b + 3;
  uint32_t prev = 0;
  for (int j = 0; j < k; j++) {
    AirPoint q;
    q.t = get32(i); q.co2 = get16(i); q.temp10 = (int16_t)get16(i); q.rh10 = get16(i); q.n = 1;
    if (!isClock(q.t) || q.t <= prev) continue;     // only clock times, in order
    prev = q.t;
    p[n++] = q;
  }
}

const char *presKindName(PresKind k) { return k == PRES_SEEN ? "seen" : k == PRES_INTRUSION ? "intrusion" : "empty"; }

void PresenceLog::push(uint32_t t, PresKind k) {
  PresEvent v = {t, k};
  if (n < N) e[(first + n++) % N] = v;
  else { e[first] = v; first = (first + 1) % N; }
}

void PresenceLog::update(uint32_t nowS, bool present, bool intrusion) {
  if (present) {
    leaving = false;
    if (!shown) { push(nowS, PRES_SEEN); shown = true; }
  } else if (shown) {
    if (!leaving) { leaving = true; leftAt = nowS; }
    else if (nowS - leftAt >= HOLD_S) { push(leftAt, PRES_EMPTY); shown = false; leaving = false; }
  }
  if (intrusion && !intr) push(nowS, PRES_INTRUSION);
  intr = intrusion;
}

void PresenceLog::rebase(uint32_t offset) {
  for (int i = 0; i < n; i++) { PresEvent &v = e[(first + i) % N]; if (!isClock(v.t)) v.t += offset; }
  if (leaving && !isClock(leftAt)) leftAt += offset;
}

int PresenceLog::save(uint8_t *b, uint32_t nowS) const {
  uint8_t *o = b + 7;
  int k = 0;
  for (int i = 0; i < n; i++) {
    const PresEvent &v = at(i);
    if (!isClock(v.t)) continue;
    put32(o, v.t); *o++ = v.kind;
    k++;
  }
  b[0] = 1; b[1] = k & 0xFF; b[2] = k >> 8;
  uint8_t *h = b + 3;
  put32(h, nowS);
  return 7 + k * 5;
}

void PresenceLog::load(const uint8_t *b, int len) {
  first = n = 0; shown = intr = leaving = false;
  if (len < 7 || b[0] != 1) return;
  int k = b[1] | b[2] << 8;
  if (k > N || len < 7 + k * 5) return;
  const uint8_t *i = b + 3;
  uint32_t savedAt = get32(i), prev = 0;
  bool open = false;
  for (int j = 0; j < k; j++) {
    uint32_t t = get32(i);
    uint8_t kind = *i++;
    if (!isClock(t) || t < prev || kind > PRES_INTRUSION) continue;
    prev = t;
    push(t, (PresKind)kind);
    if (kind == PRES_SEEN) open = true; else if (kind == PRES_EMPTY) open = false;
  }
  if (open) push(isClock(savedAt) && savedAt >= prev ? savedAt : prev, PRES_EMPTY);
}

// ------------------------------------------------------------------ clock
const char *clockSrcName(ClockSrc s) {
  return s == CLK_NET ? "internet" : s == CLK_PI ? "Venus OS" : s == CLK_PHONE ? "phone" : "";
}
bool clockTake(ClockSrc have, ClockSrc offered, uint32_t epoch) {
  return isClock(epoch) && offered != CLK_NONE && (have == CLK_NONE || offered >= have);
}

// ------------------------------------------------------------------ Wi-Fi join result
// esp_wifi_types.h: 2 AUTH_EXPIRE, 4 ASSOC_EXPIRE, 14 MIC_FAILURE, 15 4WAY_HANDSHAKE_TIMEOUT, 23 802_1X_AUTH_FAILED,
// 200 BEACON_TIMEOUT, 201 NO_AP_FOUND, 202 AUTH_FAIL, 203 ASSOC_FAIL, 204 HANDSHAKE_TIMEOUT, 205 CONNECTION_FAIL,
// 210 NO_AP_FOUND_W_COMPATIBLE_SECURITY, 211 NO_AP_FOUND_IN_AUTHMODE_THRESHOLD, 212 NO_AP_FOUND_IN_RSSI_THRESHOLD
WifiFail wifiFailKind(int reason) {
  switch (reason) {
    case 14: case 15: case 23: case 202: case 204: return WF_PASSWORD;
    case 201: return WF_NOT_FOUND;
    case 2: case 4: case 200: case 203: case 205: case 212: return WF_WEAK;
    case 210: case 211: return WF_SECURITY;
    default: return WF_OTHER;
  }
}
const char *wifiFailText(WifiFail k) {
  switch (k) {
    case WF_PASSWORD: return "The password is wrong.";
    case WF_NOT_FOUND: return "The network is not in range.";
    case WF_WEAK: return "The network does not answer: the signal is too weak.";
    case WF_SECURITY: return "The network uses a security the sensor can't (WPA3 only, or enterprise).";
    default: return "The sensor could not join.";
  }
}

// ------------------------------------------------------------------ Homey
void homeySlug(const char *name, char *out, size_t n) {
  if (!n) return;
  size_t k = 0, max = n - 1 < 24 ? n - 1 : 24;
  bool sep = false;
  for (const char *p = name ? name : ""; *p && k < max; p++) {
    char c = *p;
    if (c >= 'A' && c <= 'Z') c = (char)(c - 'A' + 'a');
    if ((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')) {
      if (sep && k && k < max - 1) out[k++] = '_';
      sep = false;
      out[k++] = c;
    } else {
      sep = true;                       // spaces, punctuation and UTF-8 bytes: one '_' between words
    }
  }
  out[k] = 0;
  if (!k) { strncpy(out, "microsensor", n - 1); out[n - 1] = 0; }
}

static bool urlPut(char *out, size_t n, size_t &k, const char *s, bool encode) {
  static const char HEX[] = "0123456789ABCDEF";
  for (; *s; s++) {
    unsigned char c = (unsigned char)*s;
    bool plain = !encode || (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') ||
                 c == '-' || c == '_' || c == '.' || c == '~';
    if (plain) { if (k + 1 >= n) return false; out[k++] = (char)c; }
    else { if (k + 3 >= n) return false; out[k++] = '%'; out[k++] = HEX[c >> 4]; out[k++] = HEX[c & 15]; }
  }
  out[k] = 0;
  return true;
}

bool homeyPath(int model, const char *event, const char *tag, char *out, size_t n) {
  size_t k = 0;
  if (!n) return false;
  out[0] = 0;
  bool ok = model == 2019
    ? urlPut(out, n, k, "/api/manager/logic/webhook/", false) && urlPut(out, n, k, event, true) && urlPut(out, n, k, "?tag=", false)
    : urlPut(out, n, k, "/webhook?event=", false) && urlPut(out, n, k, event, true) && urlPut(out, n, k, "&tag=", false);
  return ok && urlPut(out, n, k, tag ? tag : "", true);
}
