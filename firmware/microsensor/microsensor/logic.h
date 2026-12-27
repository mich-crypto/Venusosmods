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
  bool pairing = false;       // adding an iPhone: blue breathing (both node types)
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
// Times are clock times (Unix seconds) once the sensor knows the time (internet, Venus OS or the phone), before
// that seconds since boot; rebase() turns those into clock times when the clock comes. Only clock times are
// saved (save/load: a byte image for the NVS), so the history survives a restart.
const uint32_t EPOCH_MIN = 1700000000;      // below: seconds since boot, not a clock time
inline bool isClock(uint32_t t) { return t >= EPOCH_MIN; }

struct AirPoint { uint32_t t; uint16_t co2; int16_t temp10; uint16_t rh10; uint16_t n; };   // t: slot start
class AirHistory {
 public:
  static const int N = 192;                 // 48 h
  static const uint32_t STEP = 900;         // one point per 15 min: the average of the readings in it
  static const int BYTES = 3 + N * 10;      // save(): version, count, then t co2 temp10 rh10 per point
  void add(uint32_t nowS, int co2, float temp, float rh);
  void rebase(uint32_t offset);             // boot-time points + offset, on the 15-min grid
  int save(uint8_t *b) const;               // clock-time points only; returns the length
  void load(const uint8_t *b, int len);     // replaces the content; a bad image leaves it empty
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
  static const int BYTES = 7 + N * 5;       // save(): version, count, saved-at, then t kind per event
  void update(uint32_t nowS, bool present, bool intrusion);
  void rebase(uint32_t offset);
  int save(uint8_t *b, uint32_t nowS) const;
  // load: a stay still open when it was saved ends at the save time (the sensor restarted); a new "seen"
  // follows if someone is still there
  void load(const uint8_t *b, int len);
  int size() const { return n; }
  const PresEvent &at(int i) const { return e[(first + i) % N]; }  // 0 = oldest
 private:
  void push(uint32_t t, PresKind k);
  PresEvent e[N];
  int first = 0, n = 0;
  bool shown = false, intr = false, leaving = false;
  uint32_t leftAt = 0;
};

// The clock's sources, best last. A source replaces the clock if it is as good or better, or there is none.
enum ClockSrc : uint8_t { CLK_NONE = 0, CLK_PHONE = 1, CLK_PI = 2, CLK_NET = 3 };
const char *clockSrcName(ClockSrc s);       // "" | "phone" | "Venus OS" | "internet"
bool clockTake(ClockSrc have, ClockSrc offered, uint32_t epoch);

// ------------------------------------------------------------------ Wi-Fi join result
// What a station disconnect reason (esp_wifi wifi_err_reason_t) means for the person joining.
enum WifiFail : uint8_t { WF_OTHER = 0, WF_PASSWORD = 1, WF_NOT_FOUND = 2, WF_WEAK = 3, WF_SECURITY = 4 };
WifiFail wifiFailKind(int reason);
const char *wifiFailText(WifiFail k);       // a sentence for the page

// ------------------------------------------------------------------ paired iPhones (Bluetooth identity key)
// An iPhone changes its Bluetooth address every ~15 min, but each address is made from the phone's identity
// key (IRK), which the phone hands over once when it pairs. With the IRK every new address can be checked:
// the low 24 bits are AES-128(IRK, top 24 bits) (Bluetooth Core spec, Vol 3 Part H 2.2.2, "ah").
// Byte orders as on the air: address and IRK LSB first (address[5] is the most significant byte).
void aes128Encrypt(const uint8_t key[16], const uint8_t in[16], uint8_t out[16]);   // FIPS-197, MSB first
bool isResolvableAddr(const uint8_t addr[6]);                // a random private address that can be resolved
bool rpaMatches(const uint8_t irkLsbFirst[16], const uint8_t addr[6]);

class AddrCache {                   // address -> which phone (or none), so each address costs one AES per phone
 public:
  static const int N = 32;
  bool find(const uint8_t addr[6], int8_t &who) const;
  void put(const uint8_t addr[6], int8_t who);
  void clear() { n = 0; next = 0; }
 private:
  struct E { uint8_t a[6]; int8_t who; };
  E e[N] = {};
  int n = 0, next = 0;
};
// Near, with 6 dB hysteresis: on at rssi >= threshold, off below threshold - 6 or when not heard for awayMs.
bool phoneNear(bool wasNear, uint32_t agoMs, uint32_t awayMs, int rssi, int threshold);
