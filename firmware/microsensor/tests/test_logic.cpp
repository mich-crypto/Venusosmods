// PC tests of the firmware parts without Arduino code:
//   g++ -std=c++17 -I../microsensor test_logic.cpp ../microsensor/logic.cpp ../microsensor/ld2410_proto.cpp -o t && ./t
#include <cstdio>
#include <cstring>
#include <vector>
#include "logic.h"
#include "ld2410_proto.h"

static int fails = 0, checks = 0;
#define CHECK(c) do { checks++; if (!(c)) { fails++; std::printf("FAIL %s:%d  %s\n", __FILE__, __LINE__, #c); } } while (0)

static LdParser::Got feedAll(LdParser &p, const std::vector<uint8_t> &b) {
  LdParser::Got last = LdParser::NONE;
  for (uint8_t x : b) { LdParser::Got g = p.feed(x); if (g != LdParser::NONE) last = g; }
  return last;
}

static void testCo2() {
  CHECK(co2Level(0, 800, 1200, CO2_NONE) == CO2_NONE);
  CHECK(co2Level(500, 800, 1200, CO2_NONE) == CO2_GOOD);
  CHECK(co2Level(800, 800, 1200, CO2_GOOD) == CO2_WARN);
  CHECK(co2Level(1200, 800, 1200, CO2_WARN) == CO2_BAD);
  CHECK(co2Level(1180, 800, 1200, CO2_BAD) == CO2_BAD);      // hysteresis on the way down
  CHECK(co2Level(1140, 800, 1200, CO2_BAD) == CO2_WARN);
  CHECK(co2Level(780, 800, 1200, CO2_WARN) == CO2_WARN);
  CHECK(co2Level(740, 800, 1200, CO2_WARN) == CO2_GOOD);
  CHECK(co2Level(700, 800, 1200, CO2_BAD) == CO2_GOOD);      // a big drop goes straight down
  CHECK(co2Level(1000, 1000, 900, CO2_NONE) == CO2_BAD);     // red below orange: red starts at orange
  CHECK(!strcmp(co2LevelName(CO2_WARN), "warn"));
}

static void testLed() {
  LedInputs in;
  in.type = NODE_AIR; in.bright = 100; in.co2 = CO2_GOOD;
  CHECK((ledColor(in) == Rgb{0, 255, 0}));
  in.co2 = CO2_WARN;
  CHECK((ledColor(in) == Rgb{255, 90, 0}));
  in.co2 = CO2_BAD; in.now = 100;
  CHECK((ledColor(in) == Rgb{255, 0, 0}));
  in.ledOff = true;
  CHECK((ledColor(in) == Rgb{0, 0, 0}));
  in.ledOff = false; in.bright = 50; in.co2 = CO2_GOOD;
  CHECK((ledColor(in) == Rgb{0, 127, 0}));
  in.setup = true; in.now = 50;                             // AP on: short green flash ...
  CHECK((ledColor(in).g > 0 && ledColor(in).r == 0 && ledColor(in).b == 0));
  in.now = 500;
  CHECK((ledColor(in) == Rgb{0, 0, 0}));                     // ... then dark
  in.setup = false;

  LedInputs p;
  p.type = NODE_PRESENCE; p.bright = 100;
  p.now = 50;
  CHECK((ledColor(p) == Rgb{0, 0, 0}));                      // disarmed: dark
  p.armed = true;
  CHECK((ledColor(p) == Rgb{0, 0, 0}));                      // armed without Venus OS: dark
  p.connected = true;
  CHECK((ledColor(p) == Rgb{255, 0, 0}));                    // armed + connected: red blip ...
  p.now = 1050;
  CHECK((ledColor(p) == Rgb{0, 0, 255}));                    // ... then blue blip
  p.now = 500;
  CHECK((ledColor(p) == Rgb{0, 0, 0}));
  p.armed = false; p.now = 50;
  CHECK((ledColor(p) == Rgb{0, 0, 0}));                      // connected, disarmed: dark
  p.intrusion = true; p.bright = 10; p.now = 130;
  CHECK((ledColor(p) == Rgb{255, 0, 0}));                    // intrusion: full brightness strobe
  p.now = 260;
  CHECK((ledColor(p) == Rgb{0, 0, 0}));
  p.intrusion = false; p.exitDelay = true; p.armed = true; p.now = 1050; p.bright = 100;
  CHECK((ledColor(p) == Rgb{0, 0, 255}));                    // exit delay looks like armed
  p.ota = true; p.now = 100;
  CHECK((ledColor(p) == Rgb{255, 0, 0}));                    // update: red ...
  p.now = 300;
  CHECK((ledColor(p) == Rgb{0, 255, 0}));                    // ... green, like the I/O extension
  LedInputs u;
  CHECK((ledColor(u) == Rgb{0, 0, 0}));                      // unknown: dark
}

static void testReset() {
  bool r;
  uint8_t n = 0;
  for (int i = 1; i < 5; i++) { n = resetCountStep(n, true, 5, r); CHECK(n == i && !r); }
  n = resetCountStep(n, true, 5, r);
  CHECK(r && n == 0);
  n = resetCountStep(3, false, 5, r);                        // a software restart breaks the series
  CHECK(!r && n == 0);
}

static void testAlarm() {
  PresenceAlarm a;
  AlarmSettings s;
  s.exitDelayMs = 10000; s.triggerMs = 1000; s.holdMs = 5000;
  RadarView none, moving;
  moving.moving = true; moving.movingCm = 200;
  uint32_t t = 1000;
  a.update(moving, t, s);
  CHECK(a.state() == PresenceAlarm::DISARMED);
  a.setArmed(true, t);
  CHECK(a.state() == PresenceAlarm::EXIT_DELAY);
  CHECK(a.exitLeftMs(t + 4000, s) == 6000);
  a.update(moving, t + 5000, s);                             // walking out: no alarm
  CHECK(a.state() == PresenceAlarm::EXIT_DELAY);
  CHECK(a.update(none, t + 10000, s));
  CHECK(a.state() == PresenceAlarm::ARMED);
  a.update(moving, t + 20000, s);
  a.update(moving, t + 20500, s);
  CHECK(a.state() == PresenceAlarm::ARMED);                  // not yet: 0.5 s
  a.update(moving, t + 21000, s);
  CHECK(a.state() == PresenceAlarm::INTRUSION);
  a.update(none, t + 22000, s);
  a.update(none, t + 25000, s);
  CHECK(a.state() == PresenceAlarm::INTRUSION);              // held
  a.update(none, t + 26100, s);
  CHECK(a.state() == PresenceAlarm::ARMED);
  // a blip shorter than the trigger time doesn't count
  a.update(moving, t + 30000, s); a.update(none, t + 30500, s); a.update(moving, t + 31000, s); a.update(moving, t + 31500, s);
  CHECK(a.state() == PresenceAlarm::ARMED);
  // range filter and still targets
  RadarView far; far.moving = true; far.movingCm = 700;
  CHECK(!a.detects(far, s));
  RadarView still; still.still = true; still.stillCm = 100;
  CHECK(a.detects(still, s));
  s.stillCounts = false;
  CHECK(!a.detects(still, s));
  a.setArmed(false, t + 40000);
  CHECK(a.state() == PresenceAlarm::DISARMED);
}

static void testLdParser() {
  LdParser p;
  // basic report: moving target at 0x51 cm energy 0x3C, still 0x0033 cm energy 0x2C, detect 0x0051
  std::vector<uint8_t> basic = {0xF4, 0xF3, 0xF2, 0xF1, 0x0D, 0x00, 0x02, 0xAA, 0x03, 0x51, 0x00, 0x3C, 0x33, 0x00, 0x2C, 0x51, 0x00, 0x55, 0x00, 0xF8, 0xF7, 0xF6, 0xF5};
  std::vector<uint8_t> junk = {0x00, 0xF4, 0x12, 0xFD, 0xFC, 0x99};
  std::vector<uint8_t> all = junk;
  all.insert(all.end(), basic.begin(), basic.end());
  CHECK(feedAll(p, all) == LdParser::REPORT);
  CHECK(p.report().target == 3);
  CHECK(p.report().movingCm == 0x51 && p.report().movingEnergy == 0x3C);
  CHECK(p.report().stillCm == 0x33 && p.report().stillEnergy == 0x2C);
  CHECK(p.report().detectCm == 0x51);
  CHECK(!p.report().engineering);

  // engineering report (from the datasheet example, N = 8)
  std::vector<uint8_t> eng = {0xF4, 0xF3, 0xF2, 0xF1, 0x23, 0x00, 0x01, 0xAA, 0x03, 0x1E, 0x00, 0x3C, 0x00, 0x00, 0x39, 0x00, 0x00,
                              0x08, 0x08, 0x3C, 0x22, 0x05, 0x03, 0x03, 0x04, 0x03, 0x06, 0x05, 0x00, 0x00, 0x39, 0x10, 0x13,
                              0x06, 0x06, 0x08, 0x05, 0x99, 0x01, 0x55, 0x00, 0xF8, 0xF7, 0xF6, 0xF5};
  CHECK(feedAll(p, eng) == LdParser::REPORT);
  const LdReport &r = p.report();
  CHECK(r.engineering);
  CHECK(r.maxMovingGate == 8 && r.maxStillGate == 8);
  CHECK(r.gateMoving[0] == 0x3C && r.gateMoving[1] == 0x22 && r.gateMoving[8] == 0x05);
  CHECK(r.gateStill[0] == 0x00 && r.gateStill[2] == 0x39 && r.gateStill[8] == 0x05);
  CHECK(r.light == 0x99 && r.outPin);

  // a broken tail is dropped
  std::vector<uint8_t> bad = basic;
  bad[bad.size() - 1] = 0x00;
  uint32_t errs = p.errors();
  CHECK(feedAll(p, bad) == LdParser::NONE);
  CHECK(p.errors() == errs + 1);

  // command frames and the answer to "read parameters"
  uint8_t f[32];
  size_t n = ldEnableConfig(f);
  uint8_t want[] = {0xFD, 0xFC, 0xFB, 0xFA, 0x04, 0x00, 0xFF, 0x00, 0x01, 0x00, 0x04, 0x03, 0x02, 0x01};
  CHECK(n == sizeof(want) && !memcmp(f, want, n));
  n = ldSetMaxGates(f, 8, 8, 5);
  uint8_t want2[] = {0xFD, 0xFC, 0xFB, 0xFA, 0x14, 0x00, 0x60, 0x00, 0x00, 0x00, 0x08, 0x00, 0x00, 0x00, 0x01, 0x00, 0x08, 0x00, 0x00, 0x00, 0x02, 0x00, 0x05, 0x00, 0x00, 0x00, 0x04, 0x03, 0x02, 0x01};
  CHECK(n == sizeof(want2) && !memcmp(f, want2, n));
  n = ldSetGateSensitivity(f, 0xFFFF, 40, 40);
  CHECK(n == 30 && f[6] == 0x64 && f[10] == 0xFF && f[11] == 0xFF && f[16] == 40 && f[22] == 40);

  std::vector<uint8_t> params = {0xFD, 0xFC, 0xFB, 0xFA, 0x1C, 0x00, 0x61, 0x01, 0x00, 0x00, 0xAA, 0x08, 0x08, 0x08,
                                 0x14, 0x14, 0x14, 0x14, 0x14, 0x14, 0x14, 0x14, 0x14,
                                 0x19, 0x19, 0x19, 0x19, 0x19, 0x19, 0x19, 0x19, 0x19, 0x05, 0x00, 0x04, 0x03, 0x02, 0x01};
  CHECK(feedAll(p, params) == LdParser::ACK);
  CHECK(p.ack().cmd == 0x0061 && p.ack().status == 0);
  LdParams pp = ldParseParams(p.ack());
  CHECK(pp.ok && pp.maxGate == 8 && pp.maxMovingGate == 8 && pp.moving[0] == 0x14 && pp.still[8] == 0x19 && pp.noOneS == 5);
}

static void testVersion() {
  CHECK(versionCmp("1.0.0", "1.0.0") == 0);
  CHECK(versionCmp("1.0.1", "1.0.0") > 0);
  CHECK(versionCmp("1.2.10", "1.2.9") > 0);
  CHECK(versionCmp("1.2", "1.2.0") == 0);
  CHECK(versionCmp("0.9", "1.0") < 0);
  CHECK(versionCmp("2.0.0\n", "1.9.9") > 0);
}

static void testNames() {
  CHECK(nodeTypeFrom(nodeTypeName(NODE_AIR)) == NODE_AIR);
  CHECK(nodeTypeFrom("presence") == NODE_PRESENCE);
  CHECK(nodeTypeFrom("x") == NODE_UNKNOWN);
}

static void testPressure() {
  CHECK(pressureHpaAt(0) == 1013);
  CHECK(pressureHpaAt(1000) == 899);
  CHECK(pressureHpaAt(2500) == 747);
  CHECK(pressureHpaAt(9000) == 700);
  CHECK(pressureHpaAt(-500) == 1075);
}

static void testHistory() {
  static AirHistory h;
  h.add(1000, 800, 20.0f, 50.0f);
  h.add(1010, 1000, 22.0f, 51.0f);
  CHECK(h.size() == 1 && h.at(0).t == 900 && h.at(0).co2 == 900 && h.at(0).temp10 == 210 && h.at(0).rh10 == 505);
  h.add(1020, 0, 99.0f, 99.0f);                                   // no reading: nothing
  CHECK(h.at(0).n == 2);
  h.add(1800, 500, 19.0f, 40.0f);
  CHECK(h.size() == 2 && h.at(1).t == 1800);
  for (uint32_t i = 0; i < (uint32_t)AirHistory::N; i++) h.add(2700 + i * 900, 600, 20.0f, 50.0f);
  CHECK(h.size() == AirHistory::N && h.at(0).t == 2700);           // full: the oldest go

  static PresenceLog l;
  l.update(10, false, false);
  CHECK(l.size() == 0);
  l.update(20, true, false);
  CHECK(l.size() == 1 && l.at(0).kind == PRES_SEEN && l.at(0).t == 20);
  l.update(25, false, false); l.update(40, true, false); l.update(45, false, false);  // short gaps: still there
  l.update(60, false, false);
  CHECK(l.size() == 1);
  l.update(75, false, false);                                     // 30 s empty: left at 45
  CHECK(l.size() == 2 && l.at(1).kind == PRES_EMPTY && l.at(1).t == 45);
  l.update(80, true, true); l.update(81, true, true);              // one event per alarm
  CHECK(l.size() == 4 && l.at(3).kind == PRES_INTRUSION);
  for (int i = 0; i < 2 * PresenceLog::N; i++) l.update(200 + i, false, i % 2);   // an alarm every 2nd s
  CHECK(l.size() == PresenceLog::N);
  CHECK(!strcmp(presKindName(PRES_SEEN), "seen"));
}


static void testPersist() {
  const uint32_t T = 1766000000;                // a clock time (Dec 2025)
  static AirHistory a;
  a.add(100, 700, 20.0f, 50.0f);                // before the clock: seconds since boot
  CHECK(!isClock(a.at(0).t));
  static uint8_t buf[AirHistory::BYTES];
  CHECK(a.save(buf) == 3);                      // nothing with a clock time yet
  a.rebase(T);                                  // the clock came
  CHECK(a.at(0).t == (T + 0) / 900 * 900);
  a.add(T + 900, 800, 21.0f, 55.0f);
  CHECK(a.size() == 2);
  int len = a.save(buf);
  CHECK(len == 3 + 2 * 10);
  static AirHistory b;
  b.add(5, 500, 1.0f, 1.0f);
  b.load(buf, len);                             // after a restart
  CHECK(b.size() == 2 && b.at(1).co2 == 800 && b.at(1).temp10 == 210 && b.at(1).rh10 == 550 && b.at(0).t == a.at(0).t);
  b.add(50, 600, 20.0f, 50.0f);                 // new points before the clock: after the saved ones once rebased
  b.rebase(T + 7200);
  CHECK(b.size() == 3 && b.at(2).t > b.at(1).t);
  buf[0] = 9; b.load(buf, len); CHECK(b.size() == 0);   // bad image: empty, no crash
  b.load(buf, 2); CHECK(b.size() == 0);

  static PresenceLog l;
  l.update(10, true, false);                    // seen at boot second 10
  l.rebase(T);
  CHECK(l.at(0).t == T + 10);
  l.update(T + 20, true, false);
  static uint8_t pb[PresenceLog::BYTES];
  len = l.save(pb, T + 500);                    // saved while someone is there
  CHECK(len == 7 + 5);
  static PresenceLog m;
  m.load(pb, len);
  CHECK(m.size() == 2 && m.at(0).kind == PRES_SEEN && m.at(1).kind == PRES_EMPTY && m.at(1).t == T + 500);
  m.update(5, true, false);                     // still there after the restart: a new stay
  CHECK(m.size() == 3 && m.at(2).kind == PRES_SEEN);

  CHECK(clockTake(CLK_NONE, CLK_PHONE, T));
  CHECK(!clockTake(CLK_NET, CLK_PHONE, T) && clockTake(CLK_PHONE, CLK_NET, T) && clockTake(CLK_PI, CLK_PI, T));
  CHECK(!clockTake(CLK_NONE, CLK_PI, 1000));    // not a clock time
  CHECK(!strcmp(clockSrcName(CLK_NET), "internet"));

  CHECK(wifiFailKind(15) == WF_PASSWORD && wifiFailKind(202) == WF_PASSWORD && wifiFailKind(204) == WF_PASSWORD);
  CHECK(wifiFailKind(201) == WF_NOT_FOUND && wifiFailKind(200) == WF_WEAK && wifiFailKind(210) == WF_SECURITY);
  CHECK(wifiFailKind(8) == WF_OTHER);
  CHECK(strstr(wifiFailText(WF_PASSWORD), "password") != nullptr);
}

static void testTrackers() {
  uint8_t away[29] = {0x4C, 0x00, 0x12, 0x19, 0x10};          // Find My, away from its owner (25 bytes follow the length)
  uint8_t owner[6] = {0x4C, 0x00, 0x12, 0x02, 0x24, 0x00};     // its owner's iPhone near
  uint8_t phone[6] = {0x4C, 0x00, 0x10, 0x05, 0x01, 0x18};     // an iPhone's "nearby" message: not a tracker
  uint8_t other[6] = {0x75, 0x00, 0x12, 0x02, 0x00, 0x00};     // another company
  CHECK(findMyState(away, sizeof away) == FM_AWAY);
  CHECK(findMyState(owner, sizeof owner) == FM_OWNER);
  CHECK(findMyState(phone, sizeof phone) == FM_NONE);
  CHECK(findMyState(other, sizeof other) == FM_NONE);
  CHECK(findMyState(away, 10) == FM_NONE);                     // cut short
  CHECK(findMyState(nullptr, 0) == FM_NONE);
  CHECK(!strcmp(findMyName(FM_AWAY), "away from owner"));

  static TrackerTable t;
  CHECK(t.best(1000, 30000).count == 0);
  t.see(1, -80, FM_OWNER, 1000);
  t.see(2, -60, FM_AWAY, 2000);
  t.see(3, -70, FM_NONE, 2000);                                // not a tracker: ignored
  TrackerTable::Best b = t.best(3000, 30000);
  CHECK(b.count == 2 && b.rssi == -60 && b.st == FM_AWAY && b.agoMs == 1000);
  t.see(2, -100, FM_AWAY, 4000);                               // one weak packet: smoothed
  CHECK(t.best(4000, 30000).rssi == -70);
  CHECK(t.best(40000, 30000).count == 0);                      // all gone after 30 s
  for (uint32_t k = 10; k < 30; k++) t.see(k, -50, FM_AWAY, 50000 + k);   // more than N: oldest replaced
  CHECK(t.best(50100, 30000).count == TrackerTable::N);

  CHECK(trackerNear(false, true, -70, -75));
  CHECK(!trackerNear(false, true, -78, -75));
  CHECK(trackerNear(true, true, -79, -75));                    // hysteresis
  CHECK(!trackerNear(true, true, -82, -75));
  CHECK(!trackerNear(true, false, -50, -75));
  const uint8_t mac[6] = {1, 2, 3, 4, 5, 6};
  CHECK(fnv1a(mac, 6) == fnv1a(mac, 6) && fnv1a(mac, 6) != fnv1a(mac, 5));
}

int main() {
  testHistory(); testPersist(); testTrackers();
  testCo2(); testLed(); testReset(); testAlarm(); testLdParser(); testVersion(); testNames(); testPressure();
  std::printf("%d checks, %d failed\n", checks, fails);
  return fails ? 1 : 0;
}
