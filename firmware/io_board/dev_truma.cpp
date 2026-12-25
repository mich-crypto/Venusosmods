// Truma Combi with CP plus, on the LIN bus through the TJA1021 (RJ12 J8/J9: pin 3 LIN, 5 GND).
// The board answers like Truma's iNet box, so the CP plus accepts settings from it.
//
// Protocol: from the open-source iNet box projects, which recorded a real iNet box
// (written anew here, no code taken over):
//   inetbox.py              https://github.com/danielfett/inetbox.py
//   esphome-truma_inetbox   https://github.com/Fabian-Schmidt/esphome-truma_inetbox
//   WomoLIN                 https://github.com/muccc/WomoLIN
//
// LIN: 9600 baud, frame = break, sync 0x55, protected ID, 8 data bytes, checksum.
// The CP plus is the master; the iNet box (node address 0x03, identifier 17 46 00 1F) answers:
//   ID 0x18  "anything for me?" every few frames: FE = nothing, FF = please read my buffer
//   ID 0x3C  master request (LIN transport layer, single or multi-frame):
//              B2 read by identifier, B9 heartbeat, B0 assign node address,
//              BA "give me your buffer", BB "here is a status buffer" (heater, timer, clock, devices, ack)
//   ID 0x3D  slave response: the board's queued transport frames
//   ID 0x20/0x21/0x22  what the panel shows (set points, temperatures, supply voltage)
// A status buffer (after the SID): 10 header bytes (00 1F 00 1E 00 00 22 FF FF FF), 'T' 01,
// length, type, counter, checksum, payload. Heater status type 0x33 (20 bytes, little endian):
// room set, mode, el power, water set, el power, mix, mix, water now, room now, status, error lo/hi.
// The board answers type 0x32 (12 bytes: the first seven fields) to change the heater, 0x3C (17 bytes:
// the same seven, then active, start min/hour, stop min/hour) for the timer.
// Temperatures are (C + 273) * 10. Water set: 0 off, 40 eco, 60 hot, 200 boost. Mode: 0 off, 1 eco,
// 0x0A high, 0x0B boost. Energy mix: 1 gas, 2 electricity, 3 mix.
//
// First use: on the CP plus run Settings -> PR SET ("Init..."): the CP plus then finds the board
// as an iNet box. It can take up to a minute until the first status arrives.
//
// The LIN part runs in the serial port's receive callback (its own task, highest priority), so it
// answers within the frame even while loop() is busy. It never prints: events go to loop() through
// a small queue and are written to the debug log there.
#include "devices.h"
#include "truma_lin.h"
#include <driver/gpio.h>

// ------------------------------------------------------------------ what loop() works with
struct TrumaState {
  uint32_t lastFrame = 0;
  float roomC = NAN, waterC = NAN, roomSet = NAN;
  bool heating = false;
  String water = "off";
  uint16_t error = 0;
  char errClass = 'W';
  bool sim = false;
  String fan = "eco", energy = "gas";
  uint16_t elPower = 0;
  String op = "off";
  float volts = NAN;
  String vent = "";
  bool burnGas = false, burnEl = false;
  bool timerOn = false;
  String timerStart = "", timerStop = "", timerWater = "off";
  float timerRoom = NAN;
  String clock = "";
  bool wantPending = false;
  int8_t wantHeat = -1;
  float wantRoom = NAN;
  String wantWater, wantFan, wantEnergy;
  int wantPower = -1;
  int8_t wantTimer = -1;
  String wantTStart, wantTStop, wantTWater;
  float wantTRoom = NAN;
};
static TrumaState truma;
static uint32_t trumaSimSince = 0;
static bool answerOn = TRUMA_ANSWER;

// ------------------------------------------------------------------ LIN (UART task <-> loop)
// The protocol is in truma_lin.cpp; here: the serial port, the lock, and the loop() side.
static TrumaLin L;
static portMUX_TYPE linMux = portMUX_INITIALIZER_UNLOCKED;
static bool linLog = false;

// the serial calls take a mutex: never inside linMux
static void linOnReceive() {
  uint8_t buf[32], ans[9];
  while (true) {
    int n = 0;
    while (n < (int)sizeof(buf) && Serial1.available()) buf[n++] = Serial1.read();
    if (!n) break;
    for (int i = 0; i < n; i++) {
      portENTER_CRITICAL(&linMux);
      bool send = truma_lin_byte(L, buf[i], millis(), micros(), ans);
      portEXIT_CRITICAL(&linMux);
      if (send) Serial1.write(ans, 9);
    }
  }
}

static void linOnError(hardwareSerial_error_t e) {
  if (e != UART_BREAK_ERROR) return;
  portENTER_CRITICAL(&linMux);
  truma_lin_break(L, millis());
  portEXIT_CRITICAL(&linMux);
}

static uint16_t tempCode(float c) { return truma_temp_code(c); }
static float codeTemp(uint16_t v) { return truma_code_temp(v); }
static void put16(uint8_t *p, uint16_t v) { p[0] = v & 0xFF; p[1] = v >> 8; }

// ------------------------------------------------------------------ loop() side
static const char *waterName(uint16_t code) {
  int c = code ? (int)lroundf(code / 10.0f - 273.0f) : 0;
  return c == 0 ? "off" : c == 40 ? "eco" : c == 60 ? "hot" : c == 200 ? "boost" : "off";
}
static uint16_t waterCode(const String &w) {
  return w == "eco" ? tempCode(40) : w == "hot" ? tempCode(60) : w == "boost" ? tempCode(200) : 0;
}
static const char *energyName(uint8_t mix) { return mix == 2 ? "electricity" : mix == 3 ? "mix" : "gas"; }
static uint8_t energyCode(const String &e) { return e == "electricity" ? 2 : e == "mix" ? 3 : 1; }

// the heater's raw status -> truma.* (strings for the page and the Pi)
static void applyStatus() {
  TrumaHeaterRaw h; TrumaTimerRaw t; TrumaPanelRaw pr; int32_t clk; uint32_t lf;
  portENTER_CRITICAL(&linMux);
  h = L.heater; t = L.timer; pr = L.panel; clk = truma_lin_clock(L, millis()); lf = L.lastFrameMs;
  portEXIT_CRITICAL(&linMux);
  if (lf) truma.lastFrame = lf;
  if (h.have) {
    truma.roomC = codeTemp(h.roomNow);
    truma.waterC = codeTemp(h.waterNow);
    truma.heating = h.mode != 0 && h.roomSet != 0;
    truma.roomSet = h.roomSet ? codeTemp(h.roomSet) : truma.roomSet;
    truma.water = waterName(h.waterSet);
    truma.fan = h.mode == 0x0A || h.mode == 0x0B ? "high" : "eco";
    truma.energy = energyName(h.mixA);
    truma.elPower = h.elA;
    truma.error = h.errHi * 100 + h.errLo;
    truma.errClass = h.op == 1 ? 'W' : 'E';          // operating status 1 = warning (heater runs on)
    truma.op = h.op == 0 ? "off" : h.op == 1 ? "warning" : h.op == 4 ? (truma.heating || h.waterSet ? "starting" : "cooling down") : "on";   // 4 = start or cool-down
    if (truma.error && truma.errClass == 'E') truma.op = "error";
    bool work = h.op >= 5;
    truma.burnGas = work && h.mixA != 2;
    truma.burnEl = work && h.mixA >= 2 && h.elA > 0;
  }
  if (t.have) {
    truma.timerOn = t.active == 1;
    char b[6];
    snprintf(b, sizeof b, "%02u:%02u", t.startHour % 24, t.startMin % 60); truma.timerStart = b;
    snprintf(b, sizeof b, "%02u:%02u", t.stopHour % 24, t.stopMin % 60); truma.timerStop = b;
    truma.timerRoom = codeTemp(t.room);
    truma.timerWater = waterName(t.water);
  }
  if (pr.have22) truma.volts = pr.volts10 / 10.0f;
  if (pr.have20) {
    uint8_t v = pr.vent;
    truma.vent = v == 0 ? "Off" : v == 0xB ? "Eco" : v == 0xD ? "High" : v <= 10 ? "Vent " + String(v) : "";
  }
  if (clk >= 0) { char b[8]; snprintf(b, sizeof b, "%02u:%02u", (unsigned)(clk / 3600 % 24), (unsigned)(clk / 60 % 60)); truma.clock = b; }
}

static void clearWanted() {
  truma.wantHeat = -1; truma.wantRoom = NAN; truma.wantWater = ""; truma.wantFan = ""; truma.wantEnergy = "";
  truma.wantPower = -1; truma.wantTimer = -1; truma.wantTStart = ""; truma.wantTStop = ""; truma.wantTRoom = NAN;
  truma.wantTWater = ""; truma.wantPending = false;
}

// truma.want* -> update buffers for the CP plus (needs the heater's current status first)
static void prepareUpdates() {
  if (!truma.wantPending) return;
  TrumaHeaterRaw h; TrumaTimerRaw t;
  uint8_t waitH[12], waitT[17];
  portENTER_CRITICAL(&linMux);
  h = L.heater; t = L.timer;
  bool inFlight = L.updSent, hWait = L.heaterPending, tWait = L.timerPending;
  memcpy(waitH, L.heaterUpd, 12); memcpy(waitT, L.timerUpd, 17);
  portEXIT_CRITICAL(&linMux);
  if (inFlight || !h.have) return;                   // wait for the status / the CP plus's answer to the last one
  // a change still waiting to be fetched: build on it (the new one replaces it), not on the heater's status
  if (hWait) { h.roomSet = waitH[0] | (waitH[1] << 8); h.mode = waitH[2] | (waitH[3] << 8); h.elA = waitH[4] | (waitH[5] << 8);
               h.waterSet = waitH[6] | (waitH[7] << 8); h.mixA = waitH[10]; }
  if (tWait && t.have) { t.room = waitT[0] | (waitT[1] << 8); t.mode = waitT[2] | (waitT[3] << 8); t.water = waitT[6] | (waitT[7] << 8);
                         t.active = waitT[12]; t.startMin = waitT[13]; t.startHour = waitT[14]; t.stopMin = waitT[15]; t.stopHour = waitT[16]; }
  bool heaterChange = truma.wantHeat >= 0 || !isnan(truma.wantRoom) || truma.wantWater.length() || truma.wantFan.length() ||
                      truma.wantEnergy.length() || truma.wantPower >= 0;
  bool timerChange = truma.wantTimer >= 0 || truma.wantTStart.length() || truma.wantTStop.length() || !isnan(truma.wantTRoom) || truma.wantTWater.length();
  uint8_t hu[12], tu[17];
  if (heaterChange) {
    uint16_t room = h.roomSet, mode = h.mode, water = h.waterSet, el = h.elA;
    uint8_t mix = h.mixA;
    bool on = truma.wantHeat >= 0 ? truma.wantHeat == 1 : (mode != 0 && room != 0);
    float setC = !isnan(truma.wantRoom) ? truma.wantRoom : room ? codeTemp(room) : (isnan(truma.roomSet) ? 20.0f : truma.roomSet);
    if (on) {
      room = tempCode(constrain(setC, 5.0f, 30.0f));
      mode = truma_fan_mode(mode, truma.wantFan == "high" ? 2 : truma.wantFan == "eco" ? 1 : 0, setC, codeTemp(h.roomNow));
    } else {
      room = 0; mode = 0;
    }
    if (truma.wantWater.length()) water = waterCode(truma.wantWater);
    truma_energy(truma.wantEnergy.length() ? energyCode(truma.wantEnergy) : 0, truma.wantPower, mix, el);
    put16(hu, room); put16(hu + 2, mode); put16(hu + 4, el); put16(hu + 6, water); put16(hu + 8, el);
    hu[10] = mix; hu[11] = mix;
  }
  if (timerChange) {
    if (!t.have) return;                             // the CP plus sends the timer after init: wait for it
    uint16_t room = t.room, water = t.water;
    uint8_t active = t.active, sh = t.startHour, sm = t.startMin, eh = t.stopHour, em = t.stopMin;
    if (truma.wantTimer >= 0) active = truma.wantTimer;
    if (!isnan(truma.wantTRoom)) room = tempCode(truma.wantTRoom);
    if (truma.wantTWater.length()) water = waterCode(truma.wantTWater);
    if (truma.wantTStart.length()) { sh = truma.wantTStart.substring(0, 2).toInt(); sm = truma.wantTStart.substring(3).toInt(); }
    if (truma.wantTStop.length()) { eh = truma.wantTStop.substring(0, 2).toInt(); em = truma.wantTStop.substring(3).toInt(); }
    uint16_t mode = room ? (t.mode ? t.mode : 0x01) : 0;
    put16(tu, room); put16(tu + 2, mode); put16(tu + 4, t.elA); put16(tu + 6, water); put16(tu + 8, t.elA);
    tu[10] = t.mixA ? t.mixA : 1; tu[11] = tu[10];
    tu[12] = active; tu[13] = sm; tu[14] = sh; tu[15] = em; tu[16] = eh;   // 17 bytes: 7 fields, active, start, stop
  }
  uint32_t id = 0;
  portENTER_CRITICAL(&linMux);
  if (heaterChange) id = truma_lin_queue(L, 0x32, hu, millis());
  if (timerChange) id = truma_lin_queue(L, 0x3C, tu, millis());
  portEXIT_CRITICAL(&linMux);
  dlog("Truma: change %lu ready (%s%s)%s, waiting for the CP plus to fetch it", (unsigned long)id, heaterChange ? "heater" : "",
       timerChange ? (heaterChange ? " + timer" : "timer") : "", hWait || tWait ? ", replaces the waiting one" : "");
  clearWanted();
}

static void drainEvents() {
  while (true) {
    LinEvent e;
    portENTER_CRITICAL(&linMux);
    bool have = truma_lin_event(L, e);
    portEXIT_CRITICAL(&linMux);
    if (!have) break;
    switch (e.type) {
      case EV_REGISTERED: dlog("Truma: the CP plus asked for the iNet box: answering"); break;
      case EV_NAD: dlog("Truma: node address %02X -> %02X", e.a, e.b); break;
      case EV_INIT_ASKED: dlog("Truma: asked the CP plus for the full status (init)"); break;
      case EV_INIT_DONE: dlog("Truma: status received, the board can change settings now"); break;
      case EV_UPD_SENT: dlog("Truma: %s update fetched by the CP plus", e.a == 0x32 ? "heater" : e.a == 0x14 ? "clock" : "timer"); break;
      case EV_ACK_OK: dlog("Truma: the CP plus took the update"); break;
      case EV_ACK_FAIL: dlog("Truma: the CP plus REFUSED the update (code %u)", e.a); break;
      case EV_DEVICE: dlog("Truma: device %u of %u on the bus, type %02X", e.a + 1, e.b, e.c); break;
      case EV_REOFFER: dlog("Truma: no answer from the CP plus for 10 s: offering the change again"); break;
      case EV_ACK_NONE: dlog("Truma: the CP plus never answered the change: dropped (try again)"); break;
      case EV_CONFIRMED: dlog("Truma: the heater's status shows the change"); break;
      default: break;
    }
  }
}

static void logChangedFrames() {
  for (uint8_t id = 0; id < 64; id++) {
    LinFrame f;
    portENTER_CRITICAL(&linMux);
    f = L.frames[id]; L.frames[id].changed = false;
    portEXIT_CRITICAL(&linMux);
    if (!f.changed || !linLog) continue;
    char hex[3 * 8 + 1];
    for (uint8_t i = 0; i < f.len; i++) snprintf(hex + 3 * i, 4, "%02X ", f.data[i]);
    hex[3 * f.len] = 0;
    dlog("LIN %02X: %s(%s)", id, hex, f.enhanced ? "enh" : "cls");
  }
}

static String linJson() {
  String j = "{\"bytes\":" + String(L.bytes) + ",\"headers\":" + String(L.headers) + ",\"frames\":" + String(L.good) +
             ",\"bad\":" + String(L.badSum) + ",\"answers\":" + String(L.answers) + ",\"breaks\":" + String(L.breaks) +
             ",\"answer\":" + jb(answerOn) + ",\"registered\":" + jb(L.registeredAt && millis() - L.registeredAt < 120000) +
             ",\"init\":" + jb(L.initDone) + ",\"log\":" + jb(linLog) + ",\"ids\":[";
  bool first = true;
  for (uint8_t id = 0; id < 64; id++) {
    LinFrame f;
    portENTER_CRITICAL(&linMux);
    f = L.frames[id];
    portEXIT_CRITICAL(&linMux);
    if (!f.count) continue;
    if (!first) j += ',';
    first = false;
    String hex;
    for (uint8_t i = 0; i < f.len; i++) { char h[3]; snprintf(h, 3, "%02X", f.data[i]); hex += h; }
    j += "{\"id\":" + String(id) + ",\"d\":\"" + hex + "\",\"n\":" + String(f.count) + ",\"ago\":" + String((millis() - f.at) / 1000) + "}";
  }
  return j + "]}";
}
String truma_linJson() { return linJson(); }

// ------------------------------------------------------------------ response times (the pages' tool)
static TrumaTrace trHist[10];               // finished changes, newest first
static const char *trResult(uint8_t r) { return r == TR_OK ? "ok" : r == TR_REFUSED ? "refused" : r == TR_NO_ANSWER ? "none" : "wait"; }

static String traceJson(const TrumaTrace &t) {
  if (!t.id) return "null";
  String j = "{\"id\":" + String(t.id) + ",\"age\":" + String(millis() - t.startMs) + ",\"st\":[";
  for (uint8_t k = 0; k < TR_STEPS; k++) j += (k ? "," : "") + String(t.step[k]);
  return j + "],\"res\":\"" + trResult(t.result) + "\",\"code\":" + String(t.code) + ",\"offers\":" + String(t.offers) +
         ",\"merged\":" + String(t.merged) + "}";
}

static TrumaTrace traceNow() {
  TrumaTrace t;
  portENTER_CRITICAL(&linMux); t = L.trace; portEXIT_CRITICAL(&linMux);
  return t;
}

// keep the last finished ones: when a new change starts, the one before goes into the list
static void traceKeep() {
  static uint32_t seen = 0;
  TrumaTrace t = traceNow();
  if (!t.id || t.id == seen) return;
  seen = t.id;
  memmove(trHist + 1, trHist, sizeof trHist - sizeof trHist[0]);
  trHist[0] = t;
}
static void traceRefresh() {                 // the newest entry follows the running change
  TrumaTrace t = traceNow();
  if (t.id && trHist[0].id == t.id) trHist[0] = t;
}

static String pollJson() {
  TrumaPollStats p;
  portENTER_CRITICAL(&linMux); p = L.poll; portEXIT_CRITICAL(&linMux);
  uint32_t ago = p.lastPoll ? millis() - p.lastPoll : 0;
  return "{\"avg\":" + String(p.pollAvg) + ",\"max\":" + String(p.pollMax) + ",\"ba\":" + String(p.baAvg) +
         ",\"bamax\":" + String(p.baMax) + ",\"ago\":" + String(ago) +
         ",\"gap\":" + String(truma.lastFrame ? (long)(millis() - truma.lastFrame) : -1L) + "}";
}

// the simulated heater: a change takes ~1 s, with made-up steps, so the tool shows something
static void simTrace(bool start) {
  portENTER_CRITICAL(&linMux);
  TrumaTrace &t = L.trace;
  if (start) { uint32_t id = t.id + 1; memset(&t, 0, sizeof t); t.id = id; t.startMs = millis(); t.result = TR_WAIT; }
  else if (t.id && t.result == TR_WAIT) {
    uint32_t d = millis() - t.startMs;
    t.step[TR_ASKED] = d / 4 + 1; t.step[TR_FETCHED] = d / 2 + 1; t.step[TR_ACCEPTED] = d * 3 / 4 + 1; t.step[TR_CONFIRMED] = d;
    t.offers = 1; t.result = TR_OK;
  }
  portEXIT_CRITICAL(&linMux);
}

// ------------------------------------------------------------------ state, set, simulation
// heater off: the CP plus talks in bursts ~15 s apart, so "silent" only after a minute without a frame
#define TRUMA_SILENT_MS 60000
static String trumaLinState() {
  if (truma.sim) return "ok";
  if (!USE_TRUMA) return "off";
  if (!truma.lastFrame) return L.headers ? "LIN headers seen, no answers yet" : "no LIN data yet (check the RJ12 cable)";
  if (millis() - truma.lastFrame > TRUMA_SILENT_MS) return "LIN silent";
  if (!answerOn) return "ok (listening only: truma answer off)";
  if (!L.initDone) return L.registeredAt ? "ok, waiting for the heater's status" : "ok, not registered: run PR SET on the CP plus";
  return "ok";
}

String trumaJson() {
  String j = "truma {\"en\":" + String(USE_TRUMA ? 1 : 0) + ",\"lin\":\"" + trumaLinState() + "\"";
  j += ",\"ago\":" + String(truma.lastFrame ? (long)((millis() - truma.lastFrame) / 1000) : -1L);
  j += ",\"room\":" + jsonF(truma.roomC) + ",\"set\":" + jsonF(truma.roomSet) + ",\"heat\":" + String(truma.heating ? 1 : 0);
  j += ",\"water\":\"" + truma.water + "\",\"wt\":" + jsonF(truma.waterC) + ",\"err\":" + String(truma.error);
  j += ",\"ecls\":\"" + String(truma.errClass) + "\",\"sim\":" + String(truma.sim ? 1 : 0);
  j += ",\"fan\":\"" + truma.fan + "\",\"energy\":\"" + truma.energy + "\",\"elw\":" + String(truma.elPower);
  j += ",\"op\":\"" + truma.op + "\",\"v\":" + jsonF(truma.volts) + ",\"vent\":\"" + truma.vent + "\"";
  j += ",\"burn\":\"" + String(truma.burnGas ? (truma.burnEl ? "mix" : "gas") : truma.burnEl ? "el" : "") + "\"";
  j += ",\"tmr\":{\"on\":" + String(truma.timerOn ? 1 : 0) + ",\"start\":\"" + truma.timerStart + "\",\"stop\":\"" + truma.timerStop;
  j += "\",\"room\":" + jsonF(truma.timerRoom) + ",\"water\":\"" + truma.timerWater + "\"}";
  static const char *const clkRes[] = {"", "wait", "ok", "refused", "none"};
  j += ",\"clock\":\"" + truma.clock + "\",\"clkset\":\"" + clkRes[truma.sim ? CLK_NONE : L.clockRes] + "\"";
  bool pending;
  portENTER_CRITICAL(&linMux);
  pending = L.heaterPending || L.timerPending || L.updSent;
  portEXIT_CRITICAL(&linMux);
  j += ",\"pend\":" + String(truma.wantPending || pending ? 1 : 0);
  j += ",\"tr\":" + traceJson(traceNow()) + ",\"poll\":" + pollJson() + "}";
  return j;
}

static String trumaSet(String args) {
  args.trim();
  String okText;
  while (args.length()) {
    int sp = args.indexOf(' ');
    String kv = sp < 0 ? args : args.substring(0, sp);
    args = sp < 0 ? String() : args.substring(sp + 1);
    args.trim();
    int eq = kv.indexOf('=');
    String k = eq < 0 ? kv : kv.substring(0, eq), v = eq < 0 ? String() : kv.substring(eq + 1);
    k.toLowerCase(); v.toLowerCase();
    bool water = v == "off" || v == "eco" || v == "hot" || v == "boost";
    bool hhmm = v.length() == 5 && v[2] == ':' && v.substring(0, 2).toInt() < 24 && v.substring(3).toInt() < 60;
    if (k == "heat" && (v == "on" || v == "off")) truma.wantHeat = v == "on" ? 1 : 0;
    else if (k == "room" && v.toFloat() >= 5 && v.toFloat() <= 30) truma.wantRoom = round(v.toFloat());
    else if (k == "water" && water) truma.wantWater = v;
    else if (k == "fan" && (v == "eco" || v == "high")) truma.wantFan = v;
    else if (k == "energy" && (v == "gas" || v == "electricity" || v == "mix")) truma.wantEnergy = v;
    else if (k == "power" && (v == "0" || v == "900" || v == "1800")) truma.wantPower = v.toInt();
    else if (k == "timer" && (v == "on" || v == "off")) truma.wantTimer = v == "on" ? 1 : 0;
    else if (k == "tstart" && hhmm) truma.wantTStart = v;
    else if (k == "tstop" && hhmm) truma.wantTStop = v;
    else if (k == "troom" && v.toFloat() >= 5 && v.toFloat() <= 30) truma.wantTRoom = round(v.toFloat());
    else if (k == "twater" && water) truma.wantTWater = v;
    else return "error truma: " + kv + " (heat=on|off room=5..30 fan=eco|high water=off|eco|hot|boost energy=gas|electricity|mix power=0|900|1800 timer=on|off tstart=HH:MM tstop=HH:MM troom=5..30 twater=...)";
    okText += " " + k + "=" + v;
  }
  if (!okText.length()) return "truma set heat=on|off room=5..30 fan=eco|high water=off|eco|hot|boost energy=gas|electricity|mix power=0|900|1800 timer=on|off tstart=HH:MM tstop=HH:MM troom=5..30 twater=off|eco|hot|boost";
  truma.wantPending = true;
  if (truma.sim) simTrace(true);
#if USE_TRUMA
  if (!truma.sim) prepareUpdates();                  // ready for the CP plus's next poll, not in up to 0.5 s
#endif
  String note = truma.sim ? "" : !answerOn ? " (kept: answering is off, truma answer on)" : !L.initDone ? " (kept until the heater's status has arrived)" : "";
  return "ok truma" + okText + note;
}

static void trumaSimStep() {
  static uint32_t last = 0;
  uint32_t now = millis();
  if (now - last < 1000) return;
  float dt = (now - last) / 1000.0f;
  last = now;
  if (truma.wantPending && now - trumaSimSince > 1000) {
    if (truma.wantHeat >= 0) truma.heating = truma.wantHeat;
    if (!isnan(truma.wantRoom)) truma.roomSet = truma.wantRoom;
    if (truma.wantWater.length()) truma.water = truma.wantWater;
    if (truma.wantFan.length()) truma.fan = truma.wantFan;
    if (truma.wantEnergy.length()) truma.energy = truma.wantEnergy;
    if (truma.wantPower >= 0) truma.elPower = truma.wantPower;
    if (truma.wantTimer >= 0) truma.timerOn = truma.wantTimer;
    if (truma.wantTStart.length()) truma.timerStart = truma.wantTStart;
    if (truma.wantTStop.length()) truma.timerStop = truma.wantTStop;
    if (!isnan(truma.wantTRoom)) truma.timerRoom = truma.wantTRoom;
    if (truma.wantTWater.length()) truma.timerWater = truma.wantTWater;
    clearWanted();
    simTrace(false);
    if (truma.errClass == 'E' && truma.error) truma.heating = false;
  }
  if (truma.heating && truma.roomC < truma.roomSet) truma.roomC = min(truma.roomSet, truma.roomC + 0.05f * dt);
  else truma.roomC = max(8.0f, truma.roomC - 0.01f * dt);
  float wantWater = truma.water == "eco" ? 40 : truma.water == "hot" || truma.water == "boost" ? 60 : 15;
  float rate = truma.water == "boost" ? 0.3f : 0.1f;
  bool roomWork = truma.heating && truma.roomC < truma.roomSet - 0.1f;
  bool work = roomWork || truma.waterC < wantWater - 0.5f;
  truma.burnGas = work && truma.energy != "electricity";
  truma.burnEl = work && truma.energy != "gas" && truma.elPower > 0;
  truma.op = truma.error ? (truma.errClass == 'E' ? "error" : "warning") : (truma.heating || truma.water != "off") ? "on" : "off";
  truma.volts = 12.9f - (work ? 0.2f : 0.0f);
  truma.vent = truma.heating ? (truma.fan == "high" ? "High" : "Eco") : "Off";
  if (truma.fan == "high" && roomWork) truma.roomC = min(truma.roomSet, truma.roomC + 0.05f * dt);
  truma.waterC = truma.waterC < wantWater ? min(wantWater, truma.waterC + rate * dt) : max(wantWater, truma.waterC - 0.02f * dt);
  truma.lastFrame = now;
}

static String trumaSim(String a) {
  a.trim(); a.toLowerCase();
  if (a == "on") {
    truma.sim = true; trumaSimSince = millis();
    if (isnan(truma.roomC)) { truma.roomC = 12.0f; truma.waterC = 15.0f; truma.roomSet = 20.0f; truma.timerRoom = 18.0f;
                              truma.timerStart = "06:30"; truma.timerStop = "08:00"; }
    dlog("Truma simulation on");
    return "ok truma simulation on: a simulated heater answers (room warms to the set point)";
  }
  if (a == "off") { truma = TrumaState(); dlog("Truma simulation off"); return "ok truma simulation off"; }
  if (a.startsWith("err")) {
    String c = a.substring(3); c.trim(); c.toUpperCase();
    if (c == "0" || c == "") { truma.error = 0; return "ok truma code cleared"; }
    char cls = c[0] == 'E' ? 'E' : 'W';
    int n = (c[0] == 'E' || c[0] == 'W') ? c.substring(1).toInt() : c.toInt();
    if (n <= 0 || n > 999) return "truma sim err W42 | E112 | 0";
    truma.error = n; truma.errClass = cls;
    if (cls == 'E') truma.heating = false;
    return String("ok truma simulated code ") + cls + " " + n + " H";
  }
  return "truma sim on | off | err W42 | err E112 | err 0";
}

// ------------------------------------------------------------------ the device
void truma_begin() {
#if USE_TRUMA
  prefs.begin("truma", true);
  answerOn = prefs.getBool("answer", TRUMA_ANSWER);
  prefs.end();
  truma_lin_reset(L, answerOn);
  if (PIN_LIN_SLP >= 0) {
    pinMode(PIN_LIN_SLP, OUTPUT);
    digitalWrite(PIN_LIN_SLP, HIGH);        // TJA1021 normal mode
  }
  Serial1.setRxBufferSize(512);
  Serial1.begin(LIN_BAUD, SERIAL_8N1, PIN_LIN_RX, PIN_LIN_TX);
  gpio_pullup_en((gpio_num_t)PIN_LIN_RX);  // RXD is open drain on most transceiver modules
  Serial1.setRxFIFOFull(1);                 // every byte at once: the answer must start within the frame
  Serial1.setRxTimeout(1);
  Serial1.onReceiveError(linOnError);
  Serial1.onReceive(linOnReceive, false);
#endif
}

void truma_poll() {
  traceKeep();
  traceRefresh();
  if (truma.sim) { trumaSimStep(); return; }
#if USE_TRUMA
  static uint32_t last = 0;
  portENTER_CRITICAL(&linMux);
  truma_lin_tick(L, millis());
  portEXIT_CRITICAL(&linMux);
  drainEvents();
  if (millis() - last < 500) return;
  last = millis();
  applyStatus();
  prepareUpdates();
  logChangedFrames();
  // what the pages show (on/off, set point, water, fan, state, error, a change on its way): the Pi hears at once
  const TrumaHeaterRaw &h = L.heater;
  const uint32_t parts[] = {h.roomSet, h.mode, h.waterSet, h.op, h.errLo, h.errHi, h.elA,
                            L.heaterPending, L.timerPending, L.timer.active, L.clockRes, L.updSent, L.trace.id, L.trace.result,
                            L.trace.step[TR_ASKED] != 0, L.trace.step[TR_FETCHED] != 0, L.trace.step[TR_CONFIRMED] != 0};
  uint32_t sig = 2166136261u;
  for (uint32_t v : parts) sig = (sig ^ v) * 16777619u;
  static uint32_t lastSig = 0;
  if (sig != lastSig) { lastSig = sig; pi_notify(NOTIFY_WATER); }
#endif
}

String truma_json() { return trumaJson().substring(6); }

const char *truma_help() {
  return
    "Truma heater (LIN, RJ12; answers like an iNet box):\n"
    "  truma               heater status (JSON)\n"
    "  truma set heat=on|off room=5..30 fan=eco|high water=off|eco|hot|boost\n"
    "            energy=gas|electricity|mix power=0|900|1800 (Combi E), timer=on|off tstart=HH:MM\n"
    "            tstop=HH:MM troom=5..30 twater=off|eco|hot|boost\n"
    "  truma clock HH:MM[:SS]  set the CP plus's clock\n"
    "  truma lin           LIN frames seen on the bus (by frame ID)\n"
    "  truma trace         the last changes step by step (ms) and how often the CP plus asks\n"
    "  truma log on | off  write each new or changed LIN frame to the debug log\n"
    "  truma answer on | off   answer like an iNet box (off: only listen)\n"
    "  truma sim on|off    simulated heater;  truma sim err W42|E112|0\n"
    "  First use: CP plus Settings -> PR SET, so it finds the board as an iNet box.\n";
}

bool truma_cmd(const String &cmd, String &rest) {
  if (cmd != "truma") return false;
  if (rest.startsWith("set") && !used(P_TRUMA)) out->print("error truma: not used (use truma on)");
  else if (rest.startsWith("set")) { trumaSimSince = millis(); out->print(trumaSet(rest.substring(3))); }
  else if (rest.startsWith("clock")) {
    String a = rest.substring(5); a.trim();
    int h = -1, m = -1, s = 0, end = 0;
    int got = sscanf(a.c_str(), "%2d:%2d%n:%2d%n", &h, &m, &end, &s, &end);
    if (got < 2 || end != (int)a.length() || h < 0 || h > 23 || m < 0 || m > 59 || s < 0 || s > 59) out->print("error truma: clock HH:MM or HH:MM:SS");
    else if (!used(P_TRUMA)) out->print("error truma: not used (use truma on)");
    else if (truma.sim) { out->print("error truma: simulation is on"); }
    else if (!answerOn || !L.initDone) out->print("error truma: the CP plus is not connected (Control the heater, PR SET)");
    else {
      portENTER_CRITICAL(&linMux); truma_lin_set_clock(L, h * 3600UL + m * 60 + s, millis()); portEXIT_CRITICAL(&linMux);
      out->printf("ok truma clock %02d:%02d:%02d, waiting for the CP plus to fetch it", h, m, s);
    }
  }
  else if (rest.startsWith("sim")) out->print(trumaSim(rest.substring(3)));
  else if (rest == "trace") {
    String j = "trace {\"poll\":" + pollJson() + ",\"last\":[";
    bool first = true;
    for (const TrumaTrace &t : trHist) { if (!t.id) continue; j += (first ? "" : ",") + traceJson(t); first = false; }
    out->print(j + "]}");
  }
  else if (rest == "lin") {
    out->printf("LIN: %lu bytes, %lu breaks, %lu headers, %lu frames, %lu bad checksums, %lu answers sent; %s, %s, node %02X\n",
                (unsigned long)L.bytes, (unsigned long)L.breaks, (unsigned long)L.headers, (unsigned long)L.good,
                (unsigned long)L.badSum, (unsigned long)L.answers, answerOn ? "answering" : "listening only",
                L.initDone ? "status received" : "no status yet", L.nad);
    for (uint8_t id = 0; id < 64; id++) {
      LinFrame f;
      portENTER_CRITICAL(&linMux);
      f = L.frames[id];
      portEXIT_CRITICAL(&linMux);
      if (!f.count) continue;
      out->printf("  ID %02X  ", id);
      for (uint8_t i = 0; i < f.len; i++) out->printf("%02X ", f.data[i]);
      out->printf(" %s  %lu x, %lu s ago\n", f.enhanced ? "enh" : "cls", (unsigned long)f.count, (unsigned long)((millis() - f.at) / 1000));
    }
  } else if (rest.startsWith("log")) {
    String a = rest.substring(3); a.trim();
    if (a == "on" || a == "off") { linLog = a == "on"; out->printf("ok truma log %s", a.c_str()); }
    else out->print("truma log on | off");
  } else if (rest.startsWith("answer")) {
    String a = rest.substring(6); a.trim();
    if (a != "on" && a != "off") { out->printf("truma answer on | off   (now %s)", answerOn ? "on" : "off"); return true; }
    answerOn = a == "on";
    portENTER_CRITICAL(&linMux); L.answerOn = answerOn; portEXIT_CRITICAL(&linMux);
    prefs.begin("truma", false); prefs.putBool("answer", answerOn); prefs.end();
    out->printf("ok truma answer %s", a.c_str());
  } else out->print(trumaJson());
  return true;
}
