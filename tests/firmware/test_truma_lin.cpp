// Tests of firmware/io_board/truma_lin.cpp on a PC (no ESP32 needed):
//   g++ -std=c++17 -I firmware/io_board tests/firmware/test_truma_lin.cpp firmware/io_board/truma_lin.cpp
// Run by tests/test_firmware.py. The CP plus side is played from frames recorded on real
// heaters (as published in the esphome-truma_inetbox project's notes).
#include "truma_lin.h"
#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <vector>

static int fails = 0;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

typedef std::vector<uint8_t> Bytes;
static TrumaLin L;
static uint32_t nowMs = 1000, nowUs = 1000000;

static Bytes hex(const char *s) {          // "BB.00.1F" or "BB 00 1F"
  Bytes b;
  auto nib = [](char c) { return c <= '9' ? c - '0' : (c | 0x20) - 'a' + 10; };
  while (*s) {
    if (isxdigit((unsigned char)s[0]) && isxdigit((unsigned char)s[1])) { b.push_back((uint8_t)(nib(s[0]) * 16 + nib(s[1]))); s += 2; }
    else s++;
  }
  return b;
}

static void tick(uint32_t ms) { nowMs += ms; nowUs += ms * 1000; }

// the master sends a header; returns what the board answered (empty: nothing)
static Bytes header(uint8_t id) {
  Bytes ans;
  uint8_t a[9];
  tick(10);
  truma_lin_break(L, nowMs);
  const uint8_t hdr[3] = { 0x00, 0x55, truma_pid(id) };
  for (uint8_t b : hdr) {
    nowUs += 1000;
    if (truma_lin_byte(L, b, nowMs, nowUs, a)) ans.assign(a, a + 9);
  }
  for (uint8_t b : ans) { nowUs += 1000; truma_lin_byte(L, b, nowMs, nowUs, a); }   // the transceiver echoes the answer
  return ans;
}

// a full frame from the master (header + 8 data bytes + checksum)
static void masterFrame(uint8_t id, const Bytes &d8) {
  CHECK(header(id).empty());
  uint8_t a[9];
  uint8_t cs = truma_checksum(d8.data(), 8, id == 0x3C ? 0 : truma_pid(id));
  for (uint8_t b : d8) { nowUs += 1000; truma_lin_byte(L, b, nowMs, nowUs, a); }
  nowUs += 1000; truma_lin_byte(L, cs, nowMs, nowUs, a);
}

// a transport-layer message from the master to node 0x03 (split into LIN frames)
static void masterMessage(const Bytes &m, uint8_t nadTo = 0x03) {
  size_t len = m.size();
  if (len <= 6) {
    Bytes f(8, 0xFF);
    f[0] = nadTo; f[1] = len;
    for (size_t i = 0; i < len; i++) f[2 + i] = m[i];
    masterFrame(0x3C, f);
    return;
  }
  Bytes f(8, 0xFF);
  f[0] = nadTo; f[1] = 0x10 | (len >> 8); f[2] = len & 0xFF;
  for (int i = 0; i < 5; i++) f[3 + i] = m[i];
  masterFrame(0x3C, f);
  size_t pos = 5;
  for (int k = 1; pos < len; k++) {
    Bytes c(8, 0xFF);
    c[0] = nadTo; c[1] = 0x20 | (k & 0x0F);
    for (int i = 0; i < 6 && pos < len; i++) c[2 + i] = m[pos++];
    masterFrame(0x3C, c);
  }
}

// the master polls 0x3D until the board has nothing more; returns the reassembled answer message
static Bytes slaveMessage() {
  Bytes msg;
  size_t want = 0;
  for (int i = 0; i < 20; i++) {
    Bytes a = header(0x3D);
    if (a.empty()) break;
    CHECK(a[8] == truma_checksum(a.data(), 8));             // classic checksum
    uint8_t pci = a[1];
    if ((pci & 0xF0) == 0x00) { msg.assign(a.begin() + 2, a.begin() + 2 + (pci & 0x0F)); want = msg.size(); }
    else if ((pci & 0xF0) == 0x10) { want = ((pci & 0x0F) << 8) | a[2]; msg.assign(a.begin() + 3, a.begin() + 8); }
    else { for (int k = 2; k < 8 && msg.size() < want; k++) msg.push_back(a[k]); }
    if (msg.size() >= want) break;
  }
  return msg;
}

static bool bufferChecksumOk(const Bytes &m) {             // a status buffer's own checksum (byte 16)
  Bytes c = m;
  c[16] = 0;
  return truma_checksum(c.data() + 10, (int)c.size() - 10) == m[16];
}

int main() {
  // ---- LIN basics: parity (LIN 2.x examples) and the checksum on recorded status buffers
  CHECK(truma_pid(0x00) == 0x80); CHECK(truma_pid(0x01) == 0xC1);
  CHECK(truma_pid(0x3C) == 0x3C); CHECK(truma_pid(0x3D) == 0x7D); CHECK(truma_pid(0x18) == 0xD8);
  const char *recorded[] = {
    "BB.00.1F.00.1E.00.00.22.FF.FF.FF.54.01.14.33.00.12.00.00.00.00.00.00.00.00.00.00.01.01.CC.0B.6C.0B.00.00.00.00",
    "BB.00.1F.00.1E.00.00.22.FF.FF.FF.54.01.0A.15.00.5B.0D.20.00.01.01.00.00.01.00.00",
    "BB.00.1F.00.1E.00.00.22.FF.FF.FF.54.01.0C.0B.00.79.02.00.01.00.50.00.00.04.03.02.AD.10",
    "BB.00.1F.00.1E.00.00.22.FF.FF.FF.54.01.0C.0B.00.27.02.01.01.00.40.03.22.02.00.01.00.00",
    "BB.00.1F.00.1E.00.00.22.FF.FF.FF.54.01.18.3D.00.1D.18.0B.01.00.00.00.00.00.00.00.01.01.00.00.00.00.00.00.00.01.00.08.00.09",
    "BB.00.1F.00.1E.00.00.22.FF.FF.FF.54.01.0A.17.00.0F.06.01.B4.0A.AA.0A.00.00.00.00",
  };
  for (const char *r : recorded) CHECK(bufferChecksumOk(hex(r)));

  truma_lin_reset(L, true);

  // ---- before registration: the board asks to be read (FF) at once, the answer has the enhanced checksum
  Bytes a = header(0x18);
  CHECK(a.size() == 9 && a[0] == 0xFF);
  CHECK(a[8] == truma_checksum(a.data(), 8, 0xD8));
  CHECK(header(0x18)[0] == 0xFE);                           // asked 10 ms ago: not again yet

  // ---- PR SET: read by identifier (broadcast), the board names itself as an iNet box
  masterMessage(hex("B2 00 17 46 00 1F"), 0x7F);
  CHECK(slaveMessage() == hex("F2 17 46 00 1F 01"));
  // assign node address 03 -> 03, heartbeat
  masterMessage(hex("B0 17 46 00 1F 03"), 0x7F);
  CHECK(slaveMessage() == hex("F0"));
  masterMessage(hex("B9 00 1F 00 00"));
  CHECK(slaveMessage() == hex("F9 00"));
  CHECK(L.registeredAt != 0);

  // ---- the CP plus asks for the board's buffer: before the status arrived that is the init request
  masterMessage(hex("BA.00.1F.00.1E.00.00.22.FF.FF.FF"));
  Bytes init = slaveMessage();
  CHECK(init.size() == 17);
  CHECK(init[0] == 0xFA && init[11] == 'T' && init[12] == 0x01 && init[13] == 0 && init[14] == 0x0A);
  CHECK(bufferChecksumOk(init));

  // ---- a recorded heater status arrives: parsed, acknowledged
  masterMessage(hex(recorded[0]));
  CHECK(slaveMessage() == hex("FB"));
  CHECK(L.initDone && L.heater.have);
  CHECK(L.heater.roomSet == 0 && L.heater.mode == 0);
  CHECK(fabsf(truma_code_temp(L.heater.waterNow) - 29.0f) < 0.05f);   // 0x0BCC
  CHECK(fabsf(truma_code_temp(L.heater.roomNow) - 19.4f) < 0.05f);    // 0x0B6C
  CHECK(L.heater.mixA == 1);
  // timer and clock
  masterMessage(hex(recorded[4]));
  CHECK(slaveMessage() == hex("FB"));
  CHECK(L.timer.have && L.timer.active == 1 && L.timer.startHour == 8 && L.timer.stopHour == 9);
  masterMessage(hex(recorded[1]));
  slaveMessage();
  CHECK(L.clockH == 0x0D && L.clockM == 0x20);

  // ---- an update: heating on at 21 C, eco, hot water eco
  uint8_t upd[12] = { 0 };
  uint16_t room = truma_temp_code(21), water = truma_temp_code(40);
  upd[0] = room & 0xFF; upd[1] = room >> 8; upd[2] = 0x01; upd[6] = water & 0xFF; upd[7] = water >> 8; upd[10] = 1; upd[11] = 1;
  memcpy(L.heaterUpd, upd, 12);
  L.heaterPending = true;
  L.updAskAt = 0xFFFFFFFF;
  CHECK(header(0x18)[0] == 0xFF);                           // "please read me"
  masterMessage(hex("BA.00.1F.00.1E.00.00.22.FF.FF.FF"));
  Bytes u = slaveMessage();
  CHECK(u.size() == 17 + 12);
  CHECK(u[0] == 0xFA && u[13] == 12 && u[14] == 0x32);
  CHECK(bufferChecksumOk(u));
  CHECK(memcmp(u.data() + 17, upd, 12) == 0);
  CHECK(!L.heaterPending && L.updSent);
  CHECK(header(0x18)[0] == 0xFE);                           // nothing left
  // the CP plus answers with an ack (type 0x0D, first byte 0 = taken)
  Bytes ok = hex("BB.00.1F.00.1E.00.00.22.FF.FF.FF.54.01.02.0D.01.00.00.00");
  ok[16] = truma_checksum(ok.data() + 10, (int)ok.size() - 10);
  masterMessage(ok);
  CHECK(slaveMessage() == hex("FB"));
  CHECK(!L.updSent);
  LinEvent e;
  bool acked = false, refused = false;
  while (truma_lin_event(L, e)) { acked |= e.type == EV_ACK_OK; refused |= e.type == EV_ACK_FAIL; }
  CHECK(acked && !refused);
  CHECK(L.heater.roomSet == room && L.heater.mode == 0x01 && L.heater.waterSet == water);   // shown at once
  // a recorded refusal (result 02 = invalid message)
  L.heaterPending = true; L.updAskAt = 0xFFFFFFFF;
  CHECK(header(0x18)[0] == 0xFF);
  masterMessage(hex("BA.00.1F.00.1E.00.00.22.FF.FF.FF"));
  CHECK(slaveMessage().size() == 29);
  masterMessage(hex("BB.00.1F.00.1E.00.00.22.FF.FF.FF.54.01.02.0D.01.98.02.00"));
  slaveMessage();
  acked = refused = false;
  while (truma_lin_event(L, e)) { acked |= e.type == EV_ACK_OK; refused |= e.type == EV_ACK_FAIL; }
  CHECK(refused && !acked);

  // ---- the response-time trace, asking at every poll, a later change joining a waiting one
  Bytes ack = hex("BB.00.1F.00.1E.00.00.22.FF.FF.FF.54.01.02.0D.01.00.00.00");
  ack[16] = truma_checksum(ack.data() + 10, (int)ack.size() - 10);
  while (truma_lin_event(L, e)) {}
  uint32_t id = truma_lin_queue(L, 0x32, upd, nowMs);
  CHECK(id == L.trace.id && L.trace.result == TR_WAIT && truma_lin_busy(L));
  CHECK(header(0x18)[0] == 0xFF);
  CHECK(L.trace.step[TR_ASKED] > 0);
  CHECK(header(0x18)[0] == 0xFF);                           // again at the very next poll (was: once a second)
  uint8_t upd2[12];
  memcpy(upd2, upd, 12);
  uint16_t room22 = truma_temp_code(22);
  upd2[0] = room22 & 0xFF; upd2[1] = room22 >> 8;
  CHECK(truma_lin_queue(L, 0x32, upd2, nowMs) == id);       // not fetched yet: replaces the waiting buffer
  CHECK(L.trace.merged == 1);
  tick(500);
  masterMessage(hex("BA.00.1F.00.1E.00.00.22.FF.FF.FF"));
  u = slaveMessage();
  CHECK(u.size() == 29 && memcmp(u.data() + 17, upd2, 12) == 0);   // the newest one goes
  CHECK(L.trace.step[TR_FETCHED] >= L.trace.step[TR_ASKED]);
  CHECK(header(0x18)[0] == 0xFE);
  masterMessage(ack);
  slaveMessage();
  CHECK(L.trace.result == TR_OK && L.trace.step[TR_ACCEPTED] && !L.trace.step[TR_CONFIRMED]);
  // the heater's status shows 22 C, mode eco, water eco: confirmed
  Bytes st = hex(recorded[0]);
  st[17] = room22 & 0xFF; st[18] = room22 >> 8; st[19] = 0x01; st[20] = 0;
  st[23] = water & 0xFF; st[24] = water >> 8;
  st[16] = 0; st[16] = truma_checksum(st.data() + 10, (int)st.size() - 10);
  masterMessage(st);
  slaveMessage();
  CHECK(L.trace.step[TR_CONFIRMED] > 0);
  CHECK(L.poll.pollAvg > 0 && L.poll.baAvg > 0);

  // ---- the CP plus fetches but never answers: offered once more after 10 s, then dropped (no hang)
  id = truma_lin_queue(L, 0x32, upd, nowMs);
  CHECK(id == L.trace.id);
  header(0x18);
  masterMessage(hex("BA.00.1F.00.1E.00.00.22.FF.FF.FF"));
  slaveMessage();
  CHECK(L.updSent && !L.heaterPending);
  truma_lin_tick(L, nowMs + 5000);
  CHECK(L.updSent);                                         // still waiting
  truma_lin_tick(L, nowMs + TRUMA_ACK_TIMEOUT_MS + 1);
  CHECK(!L.updSent && L.heaterPending);                     // offered again
  CHECK(header(0x18)[0] == 0xFF);
  masterMessage(hex("BA.00.1F.00.1E.00.00.22.FF.FF.FF"));
  CHECK(slaveMessage().size() == 29);
  CHECK(L.trace.offers == 2);
  tick(TRUMA_ACK_TIMEOUT_MS + 1);
  truma_lin_tick(L, nowMs);
  CHECK(!truma_lin_busy(L) && L.trace.result == TR_NO_ANSWER);
  bool none = false;
  while (truma_lin_event(L, e)) none |= e.type == EV_ACK_NONE;
  CHECK(none);
  CHECK(truma_lin_queue(L, 0x32, upd, nowMs) == id + 1);    // the next change goes through again
  CHECK(header(0x18)[0] == 0xFF);

  // ---- standby: the CP plus answers in its next burst, ~20 s later: taken on the first offer
  masterMessage(hex("BA.00.1F.00.1E.00.00.22.FF.FF.FF"));
  CHECK(slaveMessage().size() == 29 && L.updSent);
  tick(20000);
  truma_lin_tick(L, nowMs);
  CHECK(L.updSent && L.trace.offers == 1);                 // still waiting, not re-offered
  masterMessage(ok);
  CHECK(slaveMessage() == hex("FB"));
  CHECK(!truma_lin_busy(L) && L.trace.result == TR_OK && L.trace.offers == 1);
  while (truma_lin_event(L, e)) {}

  // ---- the clock: the time of the moment it is fetched, kept apart from the heater's trace
  uint32_t traceId = L.trace.id;
  truma_lin_set_clock(L, 23 * 3600 + 59 * 60 + 50, nowMs);
  CHECK(truma_lin_busy(L) && header(0x18)[0] == 0xFF);
  uint32_t before = nowMs;
  tick(20000);
  masterMessage(hex("BA.00.1F.00.1E.00.00.22.FF.FF.FF"));
  u = slaveMessage();
  CHECK(u.size() == 27 && u[13] == 10 && u[14] == 0x14 && bufferChecksumOk(u));
  uint32_t sec = u[17] * 3600 + u[18] * 60 + u[19], late = (nowMs - before) / 1000 - 10;
  CHECK(u[17] == 0 && u[18] == 0 && sec <= late && sec + 1 >= late);     // past midnight
  CHECK(u[20] == 1 && u[21] == 1 && u[23] == 0);                         // display bytes, 24 h kept
  masterMessage(ok);
  slaveMessage();
  CHECK(L.clockRes == CLK_OK && !truma_lin_busy(L) && L.trace.id == traceId);
  CHECK(truma_lin_clock(L, nowMs + 3600000) / 3600 == 1);                // counted on
  truma_lin_set_clock(L, 100, nowMs);                                    // never answered: twice, then given up
  for (int k = 0; k < 2; k++) {
    masterMessage(hex("BA.00.1F.00.1E.00.00.22.FF.FF.FF"));
    CHECK(slaveMessage().size() == 27);
    tick(TRUMA_ACK_TIMEOUT_MS + 1);
    truma_lin_tick(L, nowMs);
  }
  CHECK(L.clockRes == CLK_NO_ANSWER && !truma_lin_busy(L));
  while (truma_lin_event(L, e)) {}

  // ---- panel frames, bad checksums, listening only
  masterFrame(0x22, hex("80 F0 11 04 00 00 00 00"));
  CHECK(L.panel.have22 && L.panel.volts10 == 0x80);
  uint32_t bad = L.badSum;
  CHECK(header(0x21).empty());
  uint8_t x[9];
  for (int i = 0; i < 9; i++) { nowUs += 1000; truma_lin_byte(L, (uint8_t)i, nowMs, nowUs, x); }
  CHECK(L.badSum == bad + 1);
  L.answerOn = false;
  CHECK(header(0x18).empty());

  // ---- what goes to the CP plus
  CHECK(truma_fan_mode(0, 0, 21, 18) == 0x01);              // heating on without a level: eco
  CHECK(truma_fan_mode(0x0A, 0, 21, 18) == 0x0A && truma_fan_mode(0x0A, 1, 21, 18) == 0x01);
  CHECK(truma_fan_mode(0x01, 2, 21, 5) == 0x0A);
  CHECK(truma_fan_mode(0x0B, 2, 23, 5) == 0x0B);            // boost from the panel stays with another set point...
  CHECK(truma_fan_mode(0x0B, 0, 15, 5) == 0x0A);            // ...as long as the panel offers it
  CHECK(truma_fan_mode(0x0B, 1, 23, 5) == 0x01);
  uint8_t mix = 2; uint16_t el = 900;
  truma_energy(0, 0, mix, el);    CHECK(mix == 1 && el == 0);      // no electric power: gas
  truma_energy(0, 1800, mix, el); CHECK(mix == 3 && el == 1800);
  truma_energy(2, -1, mix, el);   CHECK(mix == 2 && el == 1800);
  truma_energy(1, 900, mix, el);  CHECK(mix == 1 && el == 0);
  truma_energy(3, 0, mix, el);    CHECK(mix == 3 && el == 900);
  mix = 0; truma_energy(0, -1, mix, el); CHECK(mix == 1 && el == 900);   // only the source is filled in

  printf(fails ? "%d FAILED\n" : "all Truma LIN tests passed\n", fails);
  return fails ? 1 : 0;
}
