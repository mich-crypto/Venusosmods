// Truma iNet box on the LIN bus (no Arduino code). Protocol notes: dev_truma.cpp.
#include "truma_lin.h"
#include <math.h>
#include <string.h>

static const uint8_t IDENT[4] = { 0x17, 0x46, 0x00, 0x1F };   // supplier 0x4617 (Truma), function 0x1F00 (iNet box)
enum : uint8_t { ST_BREAK, ST_SYNC, ST_PID, ST_DATA };

uint8_t truma_pid(uint8_t id) {
  uint8_t p0 = ((id >> 0) ^ (id >> 1) ^ (id >> 2) ^ (id >> 4)) & 1;
  uint8_t p1 = ~((id >> 1) ^ (id >> 3) ^ (id >> 4) ^ (id >> 5)) & 1;
  return (id & 0x3F) | (p0 << 6) | (p1 << 7);
}

// 8-bit sum with the carry added back, inverted
uint8_t truma_checksum(const uint8_t *d, int n, uint16_t s) {
  for (int i = 0; i < n; i++) { s += d[i]; if (s >= 256) s -= 255; }
  return ~s & 0xFF;
}

uint16_t truma_temp_code(float c) { return (uint16_t)lroundf((c + 273.0f) * 10.0f); }
float truma_code_temp(uint16_t v) { return v == 0 || v == 0xAAA || v == 0xAAAA ? NAN : v / 10.0f - 273.0f; }

static uint16_t le16(const uint8_t *p) { return p[0] | (p[1] << 8); }

void truma_lin_reset(TrumaLin &L, bool answerOn) {
  memset(&L, 0, sizeof L);
  L.answerOn = answerOn;
  L.nad = TRUMA_NAD_DEFAULT;
  L.clockH = L.clockM = -1;
  L.initAskAt = L.updAskAt = 0xFFFFFFFF;     // "never": ask at the first chance
}

static void ev(TrumaLin &L, uint8_t t, uint8_t a = 0, uint8_t b = 0, uint8_t c = 0) {
  if (L.evCount >= 16) return;
  L.events[(L.evHead + L.evCount) % 16] = { t, a, b, c };
  L.evCount++;
}

bool truma_lin_event(TrumaLin &L, LinEvent &e) {
  if (!L.evCount) return false;
  e = L.events[L.evHead];
  L.evHead = (L.evHead + 1) % 16; L.evCount--;
  return true;
}

static void txPush(TrumaLin &L, const uint8_t *f) {
  if (L.txCount >= 12) return;
  memcpy(L.txq[(L.txHead + L.txCount) % 12], f, 8);
  L.txCount++;
}

// a transport-layer answer (SID with 0x40 already set): single frame up to 6 bytes, else first + consecutive
static void txMessage(TrumaLin &L, const uint8_t *a, uint16_t len) {
  uint8_t f[8];
  memset(f, 0xFF, 8);
  if (len <= 6) {
    f[0] = L.nad; f[1] = len;
    memcpy(f + 2, a, len);
    txPush(L, f);
    return;
  }
  f[0] = L.nad; f[1] = 0x10 | ((len >> 8) & 0x0F); f[2] = len & 0xFF;
  memcpy(f + 3, a, 5);
  txPush(L, f);
  uint16_t pos = 5;
  for (uint8_t k = 1; pos < len; k++) {
    memset(f, 0xFF, 8);
    f[0] = L.nad; f[1] = 0x20 | (k & 0x0F);
    for (uint8_t i = 0; i < 6 && pos < len; i++) f[2 + i] = a[pos++];
    txPush(L, f);
  }
}

// the answer to "BA": a status buffer of this type
static void sendBuffer(TrumaLin &L, const uint8_t *hdr10, uint8_t type, const uint8_t *payload, uint8_t plen) {
  uint8_t b[48];
  b[0] = 0xBA | 0x40;
  memcpy(b + 1, hdr10, 10);
  b[11] = 'T'; b[12] = 0x01; b[13] = plen; b[14] = type; b[15] = L.counter++; b[16] = 0;
  if (plen) memcpy(b + 17, payload, plen);
  b[16] = truma_checksum(b + 10, 7 + plen);
  txMessage(L, b, 17 + plen);
}

// the CP plus took an update: the status shows the new settings at once (its own status follows later)
static void applyTaken(TrumaLin &L) {
  const uint8_t *u = L.updType == 0x32 ? L.heaterUpd : L.timerUpd;
  if (L.updType == 0x32 && L.heater.have) {
    TrumaHeaterRaw &h = L.heater;
    h.roomSet = le16(u); h.mode = le16(u + 2); h.elA = le16(u + 4); h.waterSet = le16(u + 6); h.elB = le16(u + 8);
    h.mixA = u[10]; h.mixB = u[11];
    ev(L, EV_HEATER);
  } else if (L.updType == 0x3C && L.timer.have) {
    TrumaTimerRaw &t = L.timer;
    t.room = le16(u); t.mode = le16(u + 2); t.elA = le16(u + 4); t.water = le16(u + 6); t.elB = le16(u + 8);
    t.mixA = u[10]; t.mixB = u[11]; t.active = u[12]; t.startMin = u[13]; t.startHour = u[14]; t.stopMin = u[15]; t.stopHour = u[16];
    ev(L, EV_TIMER);
  }
}

static void handleBuffer(TrumaLin &L, const uint8_t *m, uint16_t len) {
  if (len < 11 || m[1] != 0x00 || m[2] != 0x1F || m[3] != 0x00) return;     // not a Truma / Alde buffer
  if (m[0] == 0xBA) {                                                     // "give me your buffer"
    if (!L.initDone) { sendBuffer(L, m + 1, 0x0A, nullptr, 0); ev(L, EV_INIT_ASKED); }
    else if (L.heaterPending) { sendBuffer(L, m + 1, 0x32, L.heaterUpd, 12); L.heaterPending = false; L.updSent = true; L.updType = 0x32; ev(L, EV_UPD_SENT, 0x32); }
    else if (L.timerPending) { sendBuffer(L, m + 1, 0x3C, L.timerUpd, 17); L.timerPending = false; L.updSent = true; L.updType = 0x3C; ev(L, EV_UPD_SENT, 0x3C); }
    return;
  }
  if (m[0] != 0xBB || len < 17 || m[11] != 'T' || m[12] != 0x01) return;
  uint8_t plen = m[13], type = m[14];
  if (17 + plen > len) return;
  const uint8_t ack[1] = { 0xBB | 0x40 };
  txMessage(L, ack, 1);                                                   // "received"
  const uint8_t *p = m + 17;
  if (type == 0x33 && plen >= 19) {                                       // heater status
    TrumaHeaterRaw &h = L.heater;
    h.roomSet = le16(p); h.mode = le16(p + 2); h.elA = le16(p + 4); h.waterSet = le16(p + 6); h.elB = le16(p + 8);
    h.mixA = p[10]; h.mixB = p[11]; h.waterNow = le16(p + 12); h.roomNow = le16(p + 14);
    h.op = p[16]; h.errLo = p[17]; h.errHi = p[18]; h.have = true;
    if (!L.initDone) { L.initDone = true; ev(L, EV_INIT_DONE); }
    ev(L, EV_HEATER);
  } else if (type == 0x3D && plen >= 24) {                                // timer
    TrumaTimerRaw &t = L.timer;
    t.room = le16(p); t.mode = le16(p + 2); t.elA = le16(p + 4); t.water = le16(p + 6); t.elB = le16(p + 8);
    t.mixA = p[10]; t.mixB = p[11]; t.active = p[19]; t.startMin = p[20]; t.startHour = p[21]; t.stopMin = p[22]; t.stopHour = p[23];
    t.have = true;
    ev(L, EV_TIMER);
  } else if (type == 0x15 && plen >= 2) {                                 // clock
    L.clockH = p[0]; L.clockM = p[1];
  } else if (type == 0x0B && plen >= 12) {                                // one frame per device on the bus
    ev(L, EV_DEVICE, p[1], p[0], p[7]);                                   // id, count, device type
    if (p[1] >= 1 && p[1] + 1 >= p[0] && !L.initDone) { L.initDone = true; ev(L, EV_INIT_DONE); }
  } else if (type == 0x0D && plen >= 1) {                                 // the answer to an update
    if (L.updSent) {
      L.updSent = false;
      ev(L, p[0] == 0 ? EV_ACK_OK : EV_ACK_FAIL, p[0]);
      if (p[0] == 0) applyTaken(L);                                       // show it now, not at the next status
    }
  }
}

static void handleDiag(TrumaLin &L, const uint8_t *d, uint32_t nowMs) {
  bool mine = d[0] == L.nad, bc = d[0] == 0x7F;
  if (!mine && !bc) return;
  uint8_t pci = d[1];
  if ((pci & 0xF0) == 0x00) {                                             // single frame
    L.mpduWant = 0;
    uint8_t len = pci & 0x0F, sid = d[2];
    uint8_t f[8];
    memset(f, 0xFF, 8);
    f[0] = L.nad;
    if (sid == 0xB2 && len == 6 && memcmp(d + 4, IDENT, 4) == 0) {        // read by identifier
      uint8_t id = d[3];
      if (id == 0x00) { f[1] = 6; f[2] = 0xF2; memcpy(f + 3, IDENT, 4); f[7] = 0x01; }   // product id + variant
      else if (id == 0x20) { f[1] = 6; f[2] = 0xF2; memcpy(f + 3, IDENT, 3); f[6] = 0; f[7] = 0; }   // shown on the CP plus
      else if (id == 0x22) { f[1] = 6; f[2] = 0xF2; memset(f + 3, 0, 5); }  // needed for init, content unknown
      else { f[1] = 3; f[2] = 0x7F; f[3] = 0xB2; f[4] = 0x12; }           // not supported
      txPush(L, f);
      if (!L.registeredAt) ev(L, EV_REGISTERED);
      L.registeredAt = nowMs ? nowMs : 1;
    } else if (sid == 0xB9 && mine && len >= 2) {                         // heartbeat
      f[1] = 2; f[2] = 0xF9; f[3] = 0x00;
      txPush(L, f);
      L.registeredAt = nowMs ? nowMs : 1;
    } else if (sid == 0xB0 && bc && len == 6 && memcmp(d + 3, IDENT, 4) == 0) {   // assign node address
      f[1] = 1; f[2] = 0xF0;
      txPush(L, f);                                                       // answered with the old address
      if (d[7] != L.nad) ev(L, EV_NAD, L.nad, d[7]);
      L.nad = d[7];
      L.registeredAt = nowMs ? nowMs : 1;
    }
  } else if ((pci & 0xF0) == 0x10) {                                      // first frame
    L.mpduWant = ((pci & 0x0F) << 8) | d[2];
    if (L.mpduWant > sizeof(L.mpdu) || L.mpduWant < 7) { L.mpduWant = 0; return; }
    memcpy(L.mpdu, d + 3, 5); L.mpduLen = 5; L.mpduNext = 1;
  } else if ((pci & 0xF0) == 0x20 && L.mpduWant) {                        // consecutive frame
    if ((pci & 0x0F) != (L.mpduNext & 0x0F)) { L.mpduWant = 0; return; }
    L.mpduNext++;
    for (uint8_t i = 2; i < 8 && L.mpduLen < L.mpduWant; i++) L.mpdu[L.mpduLen++] = d[i];
    if (L.mpduLen >= L.mpduWant) { handleBuffer(L, L.mpdu, L.mpduLen); L.mpduWant = 0; }
  }
}

static bool answer(TrumaLin &L, uint8_t pid, uint8_t *f, uint32_t nowMs) {
  if (pid == TRUMA_PID_ALIVE) {
    bool ask = L.txCount > 0;
    if (!L.initDone && (L.initAskAt == 0xFFFFFFFF || nowMs - L.initAskAt > 5000)) { L.initAskAt = nowMs; ask = true; }
    if (L.initDone && (L.heaterPending || L.timerPending) && (L.updAskAt == 0xFFFFFFFF || nowMs - L.updAskAt > 1000)) { L.updAskAt = nowMs; ask = true; }
    memset(f, 0xFF, 8);
    f[0] = ask ? 0xFF : 0xFE;
    f[8] = truma_checksum(f, 8, L.curRaw);                                // enhanced checksum
  } else if (pid == TRUMA_PID_DIAG_S && L.txCount) {
    memcpy(f, L.txq[L.txHead], 8);
    L.txHead = (L.txHead + 1) % 12; L.txCount--;
    f[8] = truma_checksum(f, 8);                                          // diagnostic frames: classic
  } else {
    return false;
  }
  L.answers++;
  return true;
}

static void endFrame(TrumaLin &L, uint32_t nowMs) {
  if (L.st != ST_DATA || !L.pidOk || L.dataN < 2) { L.dataN = 0; return; }
  uint8_t n = L.dataN - 1, cs = L.data[n];
  L.dataN = 0;
  bool classic = truma_checksum(L.data, n) == cs, enhanced = truma_checksum(L.data, n, L.curRaw) == cs;
  if (!classic && !enhanced) { L.badSum++; return; }
  L.good++;
  L.lastFrameMs = nowMs ? nowMs : 1;
  LinFrame &f = L.frames[L.curPid];
  if (f.len != n || memcmp(f.data, L.data, n)) f.changed = true;
  f.len = n; memcpy(f.data, L.data, n); f.enhanced = enhanced && !classic; f.count++; f.at = L.lastFrameMs;
  if (n != 8) return;
  if (L.curPid == TRUMA_PID_DIAG_M) handleDiag(L, L.data, nowMs);
  else if (L.curPid == 0x20) { L.panel.vent = L.data[5] >> 4; L.panel.have20 = true; }
  else if (L.curPid == 0x22) { L.panel.volts10 = L.data[0]; L.panel.display = L.data[1]; L.panel.have22 = true; }
}

bool truma_lin_byte(TrumaLin &L, uint8_t b, uint32_t nowMs, uint32_t nowUs, uint8_t ans[9]) {
  if (L.st == ST_DATA && nowUs - L.lastByteUs > 3000) { endFrame(L, nowMs); L.st = ST_BREAK; }   // a gap: the frame is over
  L.lastByteUs = nowUs;
  L.bytes++;
  switch (L.st) {
    case ST_BREAK: if (b == 0x00) L.st = ST_SYNC; else if (b == 0x55) L.st = ST_PID; break;
    case ST_SYNC:  if (b == 0x55) L.st = ST_PID; else if (b != 0x00) L.st = ST_BREAK; break;
    case ST_PID:
      L.curRaw = b; L.curPid = b & 0x3F; L.pidOk = truma_pid(L.curPid) == b; L.dataN = 0;
      L.st = ST_DATA;
      if (L.pidOk) { L.headers++; if (L.answerOn) return answer(L, L.curPid, ans, nowMs); }
      break;
    case ST_DATA:
      L.data[L.dataN++] = b;
      if (L.dataN >= 9) { endFrame(L, nowMs); L.st = ST_BREAK; }
      break;
  }
  return false;
}

void truma_lin_break(TrumaLin &L, uint32_t nowMs) {
  L.breaks++;
  endFrame(L, nowMs);
  L.st = ST_SYNC;                                                         // a 0x00 byte may follow the break
}
