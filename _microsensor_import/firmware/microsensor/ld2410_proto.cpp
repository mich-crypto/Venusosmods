#include "ld2410_proto.h"
#include <string.h>

static const uint8_t DATA_HEAD[4] = {0xF4, 0xF3, 0xF2, 0xF1}, DATA_TAIL[4] = {0xF8, 0xF7, 0xF6, 0xF5};
static const uint8_t CMD_HEAD[4] = {0xFD, 0xFC, 0xFB, 0xFA}, CMD_TAIL[4] = {0x04, 0x03, 0x02, 0x01};

static uint16_t u16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }

LdParser::Got LdParser::feed(uint8_t b) {
  if (pos < 4) {                                      // looking for a header
    if (pos == 0) {
      if (b == DATA_HEAD[0]) kind = 1; else if (b == CMD_HEAD[0]) kind = 2; else return NONE;
      buf[pos++] = b;
      return NONE;
    }
    const uint8_t *h = kind == 1 ? DATA_HEAD : CMD_HEAD;
    if (b == h[pos]) { buf[pos++] = b; return NONE; }
    pos = 0;
    return feed(b);                                   // may be the start of the next header
  }
  buf[pos++] = b;
  if (pos == 6) {
    uint16_t len = u16(buf + 4);
    if (len > sizeof(buf) - 10) { nErr++; pos = 0; return NONE; }
    need = 6 + len + 4;
  }
  if (pos >= 6 && pos == need) {
    Got g = finish();
    pos = 0;
    return g;
  }
  return NONE;
}

LdParser::Got LdParser::finish() {
  const uint8_t *tail = kind == 1 ? DATA_TAIL : CMD_TAIL;
  if (memcmp(buf + need - 4, tail, 4) != 0) { nErr++; return NONE; }
  const uint8_t *d = buf + 6;
  uint16_t len = need - 10;
  if (kind == 2) {
    if (len < 4) { nErr++; return NONE; }
    LdAck a;
    a.cmd = u16(d) & ~0x0100;
    a.status = u16(d + 2);
    a.len = (uint8_t)((size_t)(len - 4) > sizeof(a.data) ? sizeof(a.data) : (size_t)(len - 4));
    memcpy(a.data, d + 4, a.len);
    ak = a;
    nFrames++;
    return ACK;
  }
  // data frame: type, 0xAA, target, movingCm(2), movingE, stillCm(2), stillE, detectCm(2), [eng], 0x55, 0x00
  if (len < 13 || d[1] != 0xAA) { nErr++; return NONE; }
  LdReport r;
  r.target = d[2];
  r.movingCm = u16(d + 3);
  r.movingEnergy = d[5];
  r.stillCm = u16(d + 6);
  r.stillEnergy = d[8];
  r.detectCm = u16(d + 9);
  if (d[0] == 0x01 && len >= 13 + 2) {               // engineering mode
    uint8_t nm = d[11], ns = d[12];
    if (nm < LD_GATES && ns < LD_GATES && len >= (uint16_t)(13 + nm + 1 + ns + 1 + 2)) {
      r.engineering = true;
      r.maxMovingGate = nm; r.maxStillGate = ns;
      const uint8_t *p = d + 13;
      for (uint8_t i = 0; i <= nm; i++) r.gateMoving[i] = *p++;
      for (uint8_t i = 0; i <= ns; i++) r.gateStill[i] = *p++;
      if (p + 2 <= d + len - 2) { r.light = p[0]; r.outPin = p[1] != 0; }
    }
  }
  rep = r;
  nFrames++;
  return REPORT;
}

size_t ldCommand(uint8_t *out, uint16_t cmd, const uint8_t *value, size_t valueLen) {
  size_t n = 0;
  memcpy(out, CMD_HEAD, 4); n += 4;
  uint16_t len = (uint16_t)(2 + valueLen);
  out[n++] = len & 0xFF; out[n++] = len >> 8;
  out[n++] = cmd & 0xFF; out[n++] = cmd >> 8;
  if (valueLen) { memcpy(out + n, value, valueLen); n += valueLen; }
  memcpy(out + n, CMD_TAIL, 4); n += 4;
  return n;
}

static size_t put16(uint8_t *p, uint16_t v) { p[0] = v & 0xFF; p[1] = v >> 8; return 2; }
static size_t put32(uint8_t *p, uint32_t v) { for (int i = 0; i < 4; i++) p[i] = (v >> (8 * i)) & 0xFF; return 4; }

size_t ldEnableConfig(uint8_t *out) { uint8_t v[2] = {0x01, 0x00}; return ldCommand(out, 0x00FF, v, 2); }
size_t ldEndConfig(uint8_t *out) { return ldCommand(out, 0x00FE, nullptr, 0); }
size_t ldEngineering(uint8_t *out, bool on) { return ldCommand(out, on ? 0x0062 : 0x0063, nullptr, 0); }
size_t ldReadParams(uint8_t *out) { return ldCommand(out, 0x0061, nullptr, 0); }
size_t ldReadFirmware(uint8_t *out) { return ldCommand(out, 0x00A0, nullptr, 0); }
size_t ldRestart(uint8_t *out) { return ldCommand(out, 0x00A3, nullptr, 0); }
size_t ldFactoryReset(uint8_t *out) { return ldCommand(out, 0x00A2, nullptr, 0); }

size_t ldSetMaxGates(uint8_t *out, uint8_t moveGate, uint8_t stillGate, uint16_t noOneS) {
  uint8_t v[18]; size_t n = 0;
  n += put16(v + n, 0x0000); n += put32(v + n, moveGate);
  n += put16(v + n, 0x0001); n += put32(v + n, stillGate);
  n += put16(v + n, 0x0002); n += put32(v + n, noOneS);
  return ldCommand(out, 0x0060, v, n);
}

size_t ldSetGateSensitivity(uint8_t *out, uint16_t gate, uint8_t moving, uint8_t still) {
  uint8_t v[18]; size_t n = 0;
  n += put16(v + n, 0x0000); n += put32(v + n, gate);
  n += put16(v + n, 0x0001); n += put32(v + n, moving);
  n += put16(v + n, 0x0002); n += put32(v + n, still);
  return ldCommand(out, 0x0064, v, n);
}

size_t ldSetResolution(uint8_t *out, bool fine) { uint8_t v[2] = {(uint8_t)(fine ? 1 : 0), 0}; return ldCommand(out, 0x00AA, v, 2); }
size_t ldSetBluetooth(uint8_t *out, bool on) { uint8_t v[2] = {(uint8_t)(on ? 1 : 0), 0}; return ldCommand(out, 0x00A4, v, 2); }

LdParams ldParseParams(const LdAck &a) {
  LdParams p;
  // AA, max gate N, max moving gate, max still gate, moving[0..N], still[0..N], no-one time(2)
  if (a.cmd != 0x0061 || a.status != 0 || a.len < 4 || a.data[0] != 0xAA) return p;
  uint8_t n = a.data[1];
  if (n >= LD_GATES || a.len < (uint8_t)(4 + 2 * (n + 1) + 2)) return p;
  p.maxGate = n; p.maxMovingGate = a.data[2]; p.maxStillGate = a.data[3];
  for (uint8_t i = 0; i <= n; i++) { p.moving[i] = a.data[4 + i]; p.still[i] = a.data[5 + n + i]; }
  p.noOneS = u16(a.data + 4 + 2 * (n + 1));
  p.ok = true;
  return p;
}
