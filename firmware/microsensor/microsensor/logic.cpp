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
  if (in.pairing) {                                    // adding an iPhone: blue breathing, 1.6 s
    uint32_t p = t % 1600, ramp = p < 800 ? p : 1600 - p;          // 0..800
    uint16_t top = br < 40 ? 40 : br;                               // visible even with a dim LED setting
    return scale(0, 60, 255, 3 + (top - 3) * ramp / 800);
  }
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

// ------------------------------------------------------------------ paired iPhones
static const uint8_t SBOX[256] = {
  0x63,0x7c,0x77,0x7b,0xf2,0x6b,0x6f,0xc5,0x30,0x01,0x67,0x2b,0xfe,0xd7,0xab,0x76,0xca,0x82,0xc9,0x7d,0xfa,0x59,0x47,0xf0,0xad,0xd4,0xa2,0xaf,0x9c,0xa4,0x72,0xc0,
  0xb7,0xfd,0x93,0x26,0x36,0x3f,0xf7,0xcc,0x34,0xa5,0xe5,0xf1,0x71,0xd8,0x31,0x15,0x04,0xc7,0x23,0xc3,0x18,0x96,0x05,0x9a,0x07,0x12,0x80,0xe2,0xeb,0x27,0xb2,0x75,
  0x09,0x83,0x2c,0x1a,0x1b,0x6e,0x5a,0xa0,0x52,0x3b,0xd6,0xb3,0x29,0xe3,0x2f,0x84,0x53,0xd1,0x00,0xed,0x20,0xfc,0xb1,0x5b,0x6a,0xcb,0xbe,0x39,0x4a,0x4c,0x58,0xcf,
  0xd0,0xef,0xaa,0xfb,0x43,0x4d,0x33,0x85,0x45,0xf9,0x02,0x7f,0x50,0x3c,0x9f,0xa8,0x51,0xa3,0x40,0x8f,0x92,0x9d,0x38,0xf5,0xbc,0xb6,0xda,0x21,0x10,0xff,0xf3,0xd2,
  0xcd,0x0c,0x13,0xec,0x5f,0x97,0x44,0x17,0xc4,0xa7,0x7e,0x3d,0x64,0x5d,0x19,0x73,0x60,0x81,0x4f,0xdc,0x22,0x2a,0x90,0x88,0x46,0xee,0xb8,0x14,0xde,0x5e,0x0b,0xdb,
  0xe0,0x32,0x3a,0x0a,0x49,0x06,0x24,0x5c,0xc2,0xd3,0xac,0x62,0x91,0x95,0xe4,0x79,0xe7,0xc8,0x37,0x6d,0x8d,0xd5,0x4e,0xa9,0x6c,0x56,0xf4,0xea,0x65,0x7a,0xae,0x08,
  0xba,0x78,0x25,0x2e,0x1c,0xa6,0xb4,0xc6,0xe8,0xdd,0x74,0x1f,0x4b,0xbd,0x8b,0x8a,0x70,0x3e,0xb5,0x66,0x48,0x03,0xf6,0x0e,0x61,0x35,0x57,0xb9,0x86,0xc1,0x1d,0x9e,
  0xe1,0xf8,0x98,0x11,0x69,0xd9,0x8e,0x94,0x9b,0x1e,0x87,0xe9,0xce,0x55,0x28,0xdf,0x8c,0xa1,0x89,0x0d,0xbf,0xe6,0x42,0x68,0x41,0x99,0x2d,0x0f,0xb0,0x54,0xbb,0x16};

static inline uint8_t xt(uint8_t x) { return (uint8_t)((x << 1) ^ ((x & 0x80) ? 0x1b : 0)); }

void aes128Encrypt(const uint8_t key[16], const uint8_t in[16], uint8_t out[16]) {
  uint8_t rk[176];
  memcpy(rk, key, 16);
  uint8_t rcon = 1;
  for (int i = 16; i < 176; i += 4) {
    uint8_t t[4] = {rk[i - 4], rk[i - 3], rk[i - 2], rk[i - 1]};
    if (i % 16 == 0) {
      uint8_t u = t[0];
      t[0] = SBOX[t[1]] ^ rcon; t[1] = SBOX[t[2]]; t[2] = SBOX[t[3]]; t[3] = SBOX[u];
      rcon = xt(rcon);
    }
    for (int j = 0; j < 4; j++) rk[i + j] = rk[i - 16 + j] ^ t[j];
  }
  uint8_t s[16];
  for (int i = 0; i < 16; i++) s[i] = in[i] ^ rk[i];
  for (int r = 1; r <= 10; r++) {
    uint8_t t[16];
    for (int i = 0; i < 16; i++) t[i] = SBOX[s[(i + 4 * (i % 4)) % 16]];   // SubBytes + ShiftRows
    if (r < 10) {
      for (int c = 0; c < 4; c++) {                                         // MixColumns
        uint8_t *a = t + 4 * c, a0 = a[0], a1 = a[1], a2 = a[2], a3 = a[3], x = a0 ^ a1 ^ a2 ^ a3;
        a[0] ^= x ^ xt(a0 ^ a1); a[1] ^= x ^ xt(a1 ^ a2); a[2] ^= x ^ xt(a2 ^ a3); a[3] ^= x ^ xt(a3 ^ a0);
      }
    }
    for (int i = 0; i < 16; i++) s[i] = t[i] ^ rk[16 * r + i];
  }
  memcpy(out, s, 16);
}

bool isResolvableAddr(const uint8_t a[6]) { return (a[5] & 0xC0) == 0x40; }

bool rpaMatches(const uint8_t irk[16], const uint8_t a[6]) {
  if (!isResolvableAddr(a)) return false;
  uint8_t k[16], in[16] = {0}, out[16];
  for (int i = 0; i < 16; i++) k[i] = irk[15 - i];
  in[13] = a[5]; in[14] = a[4]; in[15] = a[3];
  aes128Encrypt(k, in, out);
  return out[13] == a[2] && out[14] == a[1] && out[15] == a[0];
}

bool AddrCache::find(const uint8_t a[6], int8_t &who) const {
  for (int i = 0; i < n; i++) if (!memcmp(e[i].a, a, 6)) { who = e[i].who; return true; }
  return false;
}

void AddrCache::put(const uint8_t a[6], int8_t who) {
  E &x = e[next];
  memcpy(x.a, a, 6); x.who = who;
  next = (next + 1) % N;
  if (n < N) n++;
}

bool phoneNear(bool wasNear, uint32_t agoMs, uint32_t awayMs, int rssi, int threshold) {
  if (agoMs > awayMs) return false;
  return wasNear ? rssi >= threshold - 6 : rssi >= threshold;
}
