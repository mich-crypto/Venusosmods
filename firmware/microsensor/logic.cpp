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
  if (in.ota) return (t / 250) % 2 ? scale(160, 0, 255, br) : scale(0, 200, 255, br);  // purple / cyan
  if (in.setup) {                                       // white "breathing", 3 s
    uint32_t p = t % 3000;
    uint32_t tri = p < 1500 ? p : 3000 - p;             // 0..1500..0
    uint16_t pct = (uint16_t)(5 + tri * 95 / 1500);
    return scale(255, 255, 255, (uint16_t)(br * pct / 100) + 1);
  }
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
    if (in.fault) return (t % 2000) < 150 ? scale(160, 0, 255, br) : off;
    if (in.exitDelay) return (t % 1000) < 500 ? scale(255, 90, 0, br) : off;   // orange: leaving time
    if (in.armed) {
      uint32_t p = t % 2000;                            // red flash, then blue flash when Venus Mods is there
      if (p < 150) return scale(255, 0, 0, br);
      if (in.connected && p >= 1000 && p < 1150) return scale(0, 0, 255, br);
      return off;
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
