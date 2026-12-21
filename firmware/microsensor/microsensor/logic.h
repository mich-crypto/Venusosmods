// The node's decisions, with no Arduino code: CO2 colour, LED patterns, the factory-reset counter,
// the presence alarm. Tested on a PC (firmware/tests/test_logic.cpp).
#pragma once
#include <stdint.h>

enum NodeType : uint8_t { NODE_UNKNOWN = 0, NODE_PRESENCE = 1, NODE_AIR = 2 };
const char *nodeTypeName(NodeType t);            // "unknown" | "presence" | "air"
NodeType nodeTypeFrom(const char *s);

// ------------------------------------------------------------------ CO2 -> level
enum Co2Level : uint8_t { CO2_GOOD = 0, CO2_WARN = 1, CO2_BAD = 2, CO2_NONE = 255 };
// 0 green below warn, 1 orange from warn, 2 red from bad. `hyst` ppm hysteresis on the way down,
// so the LED doesn't flicker at a threshold.
Co2Level co2Level(int ppm, int warn, int bad, Co2Level prev, int hyst = 50);
const char *co2LevelName(Co2Level l);             // "good" | "warn" | "bad" | "none"

// ------------------------------------------------------------------ LED
struct Rgb { uint8_t r, g, b; bool operator==(const Rgb &o) const { return r == o.r && g == o.g && b == o.b; } };

struct LedInputs {
  NodeType type = NODE_UNKNOWN;
  uint32_t now = 0;           // ms
  uint8_t bright = 40;        // 0..100 %
  bool setup = false;         // own Wi-Fi on and no network set up yet: white breathing
  bool ota = false;           // firmware update running
  bool fault = false;         // sensor not answering
  // presence
  bool armed = false, exitDelay = false, intrusion = false, connected = false;
  // air
  Co2Level co2 = CO2_NONE;
  bool ledOff = false;        // air: LED switched off in the settings (night)
};
Rgb ledColor(const LedInputs &in);

// ------------------------------------------------------------------ factory reset by power cycles
// The stored count goes up at every power-on and is cleared once the node has run RESET_WINDOW_MS.
// Returns the new count to store; `reset` is set when it reached `needed`.
uint8_t resetCountStep(uint8_t stored, bool powerOn, uint8_t needed, bool &reset);

// ------------------------------------------------------------------ presence alarm
struct AlarmSettings {
  uint32_t exitDelayMs = 30000;   // after arming: time to leave the van
  uint32_t triggerMs = 1000;      // presence must last this long to count
  uint32_t holdMs = 60000;        // intrusion stays on this long after the last presence
  bool stillCounts = true;        // a still target (someone standing) also counts
  uint16_t minCm = 0, maxCm = 600; // targets outside this range are ignored
};

struct RadarView {                // what the radar sees now
  bool moving = false, still = false;
  uint16_t movingCm = 0, stillCm = 0;
};

class PresenceAlarm {
 public:
  enum State : uint8_t { DISARMED = 0, EXIT_DELAY = 1, ARMED = 2, INTRUSION = 3 };
  void setArmed(bool on, uint32_t now);
  // Call often. Returns true when the state changed.
  bool update(const RadarView &r, uint32_t now, const AlarmSettings &s);
  State state() const { return st; }
  bool armed() const { return st != DISARMED; }
  bool detects(const RadarView &r, const AlarmSettings &s) const;   // a target that counts?
  uint32_t exitLeftMs(uint32_t now, const AlarmSettings &s) const;
  static const char *name(State s);
 private:
  State st = DISARMED;
  uint32_t since = 0, seenSince = 0, lastSeen = 0;
  bool seen = false;
};

// ------------------------------------------------------------------ versions
// "1.2.10" vs "1.2.9": <0, 0, >0. Missing parts count as 0; anything after a non-digit is ignored.
int versionCmp(const char *a, const char *b);

// Standard-atmosphere air pressure in hPa at an altitude in metres (for the SCD40's pressure
// compensation), clamped to the sensor's 700-1200 hPa.
int pressureHpaAt(int altitudeM);

// ------------------------------------------------------------------ history for the sensor's own page
// Kept in RAM (gone after a restart; the Pi keeps its own). Times are seconds since boot: the sensor has no
// clock, the page turns them into clock times with the phone's.
struct AirPoint { uint32_t t; uint16_t co2; int16_t temp10; uint16_t rh10; uint16_t n; };   // t: slot start
class AirHistory {
 public:
  static const int N = 672;                 // 7 days
  static const uint32_t STEP = 900;         // one point per 15 min: the average of the readings in it
  void add(uint32_t nowS, int co2, float temp, float rh);
  int size() const { return n; }
  const AirPoint &at(int i) const { return p[(first + i) % N]; }   // 0 = oldest
 private:
  AirPoint p[N];
  int first = 0, n = 0;
};

// Presence: one event per change. "seen" at once; "empty" only after HOLD_S without anyone (dated when they
// left), so a short radar gap isn't a coming and going. Each new intrusion alarm is an event too.
enum PresKind : uint8_t { PRES_EMPTY = 0, PRES_SEEN = 1, PRES_INTRUSION = 2 };
struct PresEvent { uint32_t t; PresKind kind; };
const char *presKindName(PresKind k);       // "empty" | "seen" | "intrusion"
class PresenceLog {
 public:
  static const int N = 120;
  static const uint32_t HOLD_S = 30;
  void update(uint32_t nowS, bool present, bool intrusion);
  int size() const { return n; }
  const PresEvent &at(int i) const { return e[(first + i) % N]; }  // 0 = oldest
 private:
  void push(uint32_t t, PresKind k);
  PresEvent e[N];
  int first = 0, n = 0;
  bool shown = false, intr = false, leaving = false;
  uint32_t leftAt = 0;
};
