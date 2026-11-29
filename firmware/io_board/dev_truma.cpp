// Truma Combi with CP plus, on the LIN bus through the TJA1021 (RJ12 J8/J9: pin 3 LIN, 5 GND).
//
// LIN layer (listening): UART1 at 9600 baud on GPIO17 (RXD). A frame on the bus is
//   break (>= 13 bit low: the UART reads it as a 0x00 byte) - sync 0x55 - protected ID - data - checksum
// The stream is cut at every 0x00 0x55 <ID with right parity>; the bytes up to the next header are
// the response (data + checksum), checked as classic (data only) or enhanced (with the ID) checksum.
// Every frame ID's last data is kept ("truma lin"); "truma log on" writes each new or changed frame
// to the debug log - step 1 of docs/truma.md (listen and log at the heater).
//
// Answering like an iNet box (steps 2-3) is NOT written: it needs the frames recorded at the real
// heater first. It goes into linAnswer(), with TRUMA_ANSWER 1. Until then "truma set" keeps the
// wanted settings (and "truma sim on" simulates a heater, as 4.17).
#include "devices.h"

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

// ------------------------------------------------------------------ LIN listener
struct LinFrame { uint8_t len; uint8_t data[8]; bool enhanced; uint32_t count, at; };
static LinFrame frames[64];                 // by frame ID (0..63)
static uint32_t linBytes = 0, linHeaders = 0, linGood = 0, linBadSum = 0;
static bool linLog = false;
static uint8_t buf[16];
static uint8_t bufN = 0;
static int16_t curId = -1;                  // frame ID of the header being collected, -1 = none
static uint8_t prev2 = 0xFF, prev1 = 0xFF;  // the two bytes before the current one

static bool parityOk(uint8_t pid) {
  uint8_t id = pid & 0x3F;
  uint8_t p0 = ((id >> 0) ^ (id >> 1) ^ (id >> 2) ^ (id >> 4)) & 1;
  uint8_t p1 = ~((id >> 1) ^ (id >> 3) ^ (id >> 4) ^ (id >> 5)) & 1;
  return (pid >> 6) == (p0 | (p1 << 1));
}

static uint8_t linChecksum(const uint8_t *d, uint8_t n, int16_t pid) {
  uint16_t s = pid >= 0 ? pid : 0;
  for (uint8_t i = 0; i < n; i++) { s += d[i]; if (s > 0xFF) s -= 0xFF; }
  return ~s & 0xFF;
}

static uint8_t pidOf(uint8_t id) {
  uint8_t p0 = ((id >> 0) ^ (id >> 1) ^ (id >> 2) ^ (id >> 4)) & 1;
  uint8_t p1 = ~((id >> 1) ^ (id >> 3) ^ (id >> 4) ^ (id >> 5)) & 1;
  return id | (p0 << 6) | (p1 << 7);
}

// the header of frame `id` has been seen; return true when this board answers it (TRUMA_ANSWER)
static bool linAnswer(uint8_t id) {
#if TRUMA_ANSWER
  // TODO (docs/truma.md step 2): the iNet box's answer frames, from the recordings at the heater.
#endif
  (void)id;
  return false;
}

// the bytes after a header, up to the next break: data + checksum
static void linFinish() {
  if (curId < 0) return;
  uint8_t id = curId;
  curId = -1;
  if (bufN < 2) return;                     // header without a response
  uint8_t n = bufN - 1;
  if (n > 8) n = 8;
  uint8_t sum = buf[n];
  bool classic = linChecksum(buf, n, -1) == sum, enhanced = linChecksum(buf, n, pidOf(id)) == sum;
  if (!classic && !enhanced) { linBadSum++; return; }
  linGood++;
  truma.lastFrame = nonZero(millis());
  LinFrame &f = frames[id];
  bool changed = f.len != n || memcmp(f.data, buf, n) != 0;
  f.len = n; memcpy(f.data, buf, n); f.enhanced = enhanced && !classic; f.count++; f.at = truma.lastFrame;
  if (linLog && changed) {
    char hex[3 * 8 + 1];
    for (uint8_t i = 0; i < n; i++) snprintf(hex + 3 * i, 4, "%02X ", buf[i]);
    hex[3 * n] = 0;
    dlog("LIN %02X: %s(%s)", id, hex, f.enhanced ? "enh" : "cls");
  }
}

static void linPoll() {
  while (Serial1.available()) {
    uint8_t b = Serial1.read();
    linBytes++;
    if (prev2 == 0x00 && prev1 == 0x55 && parityOk(b)) {   // break, sync, protected ID
      // the 0x00 and 0x55 were already counted as response bytes of the frame before: drop them
      if (curId >= 0 && bufN >= 2) bufN -= 2;
      linFinish();
      curId = b & 0x3F;
      bufN = 0;
      linHeaders++;
      linAnswer(curId);
    } else if (curId >= 0) {
      if (bufN < sizeof(buf)) buf[bufN++] = b;
      else curId = -1;                     // too long: not a frame
    }
    prev2 = prev1; prev1 = b;
  }
}

static String linJson() {
  String j = "{\"bytes\":" + String(linBytes) + ",\"headers\":" + String(linHeaders) + ",\"frames\":" + String(linGood) +
             ",\"bad\":" + String(linBadSum) + ",\"log\":" + jb(linLog) + ",\"ids\":[";
  bool first = true;
  for (uint8_t id = 0; id < 64; id++) {
    if (!frames[id].count) continue;
    if (!first) j += ',';
    first = false;
    String hex;
    for (uint8_t i = 0; i < frames[id].len; i++) { char h[3]; snprintf(h, 3, "%02X", frames[id].data[i]); hex += h; }
    j += "{\"id\":" + String(id) + ",\"d\":\"" + hex + "\",\"n\":" + String(frames[id].count) +
         ",\"ago\":" + String((millis() - frames[id].at) / 1000) + "}";
  }
  return j + "]}";
}

// ------------------------------------------------------------------ state, set, simulation (4.17)
static String trumaLinState() {
  if (truma.sim) return "ok";
  if (!USE_TRUMA) return "off";
  if (!truma.lastFrame) return linHeaders ? "LIN headers seen, no answers yet" : "no LIN data yet (check the RJ12 cable)";
  return millis() - truma.lastFrame < 10000 ? "ok" : "LIN silent";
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
  j += ",\"pend\":" + String(truma.wantPending ? 1 : 0) + "}";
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
  return "ok truma" + okText + (truma.sim || TRUMA_ANSWER ? "" : " (kept; answering the CP plus is not written yet: TRUMA_ANSWER 0)");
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
    truma.wantHeat = -1; truma.wantRoom = NAN; truma.wantWater = ""; truma.wantFan = ""; truma.wantEnergy = "";
    truma.wantPower = -1; truma.wantTimer = -1; truma.wantTStart = ""; truma.wantTStop = ""; truma.wantTRoom = NAN;
    truma.wantTWater = ""; truma.wantPending = false;
    if (truma.errClass == 'E' && truma.error) truma.heating = false;
  }
  float outside = 8.0f;
  if (truma.heating && truma.roomC < truma.roomSet) truma.roomC = min(truma.roomSet, truma.roomC + 0.05f * dt);
  else truma.roomC = max(outside, truma.roomC - 0.01f * dt);
  float wantWater = truma.water == "eco" ? 40 : truma.water == "hot" || truma.water == "boost" ? 60 : 15;
  float rate = truma.water == "boost" ? 0.3f : 0.1f;
  bool roomWork = truma.heating && truma.roomC < truma.roomSet - 0.1f;
  bool work = roomWork || truma.waterC < wantWater - 0.5f;
  bool el = truma.energy != "gas" && truma.elPower > 0;
  truma.burnGas = work && truma.energy != "electricity";
  truma.burnEl = work && el;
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
  pinMode(PIN_LIN_SLP, OUTPUT);
  digitalWrite(PIN_LIN_SLP, HIGH);          // TJA1021 normal mode
  Serial1.setRxBufferSize(1024);
  Serial1.begin(LIN_BAUD, SERIAL_8N1, PIN_LIN_RX, PIN_LIN_TX);
#endif
}

void truma_poll() {
#if USE_TRUMA
  linPoll();
#endif
  if (truma.sim) trumaSimStep();
}

String truma_json() { return trumaJson().substring(6); }

const char *truma_help() {
  return
    "Truma heater (LIN, RJ12):\n"
    "  truma               heater status (JSON)\n"
    "  truma lin           LIN frames seen on the bus (by frame ID)\n"
    "  truma log on | off  write each new or changed LIN frame to the debug log\n"
    "  truma set heat=on|off room=5..30 fan=eco|high water=off|eco|hot|boost\n"
    "            energy=gas|electricity|mix power=0|900|1800 (Combi E), timer=on|off tstart=HH:MM\n"
    "            tstop=HH:MM troom=5..30 twater=off|eco|hot|boost\n"
    "  truma sim on|off    simulated heater;  truma sim err W42|E112|0\n";
}

bool truma_cmd(const String &cmd, String &rest) {
  if (cmd != "truma") return false;
  if (rest.startsWith("set")) { trumaSimSince = millis(); out->print(trumaSet(rest.substring(3))); }
  else if (rest.startsWith("sim")) out->print(trumaSim(rest.substring(3)));
  else if (rest == "lin") {
    out->printf("LIN: %lu bytes, %lu headers, %lu frames with an answer, %lu bad checksums\n",
                (unsigned long)linBytes, (unsigned long)linHeaders, (unsigned long)linGood, (unsigned long)linBadSum);
    for (uint8_t id = 0; id < 64; id++) {
      if (!frames[id].count) continue;
      out->printf("  ID %02X  ", id);
      for (uint8_t i = 0; i < frames[id].len; i++) out->printf("%02X ", frames[id].data[i]);
      out->printf(" %s  %lu x, %lu s ago\n", frames[id].enhanced ? "enh" : "cls", (unsigned long)frames[id].count,
                  (unsigned long)((millis() - frames[id].at) / 1000));
    }
  } else if (rest.startsWith("log")) {
    String a = rest.substring(3); a.trim();
    if (a == "on" || a == "off") { linLog = a == "on"; out->printf("ok truma log %s", a.c_str()); }
    else out->print("truma log on | off");
  } else out->print(trumaJson());
  return true;
}

String truma_linJson() { return linJson(); }
