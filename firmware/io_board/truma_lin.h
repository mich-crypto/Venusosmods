// Truma iNet box on the LIN bus: the protocol, without any Arduino code (so it can be tested
// on a PC: tests/firmware/test_truma_lin.cpp). dev_truma.cpp feeds it the bytes from the UART
// and sends what it answers. See dev_truma.cpp for the sources of the protocol.
#pragma once
#include <stdint.h>

#define TRUMA_NAD_DEFAULT 0x03
#define TRUMA_PID_ALIVE   0x18
#define TRUMA_PID_DIAG_M  0x3C
#define TRUMA_PID_DIAG_S  0x3D

struct LinFrame { uint8_t len; uint8_t data[8]; bool enhanced, changed; uint32_t count, at; };

// the heater's status as it sends it (raw codes)
struct TrumaHeaterRaw {
  bool have;
  uint16_t roomSet, mode, elA, waterSet, elB; uint8_t mixA, mixB;
  uint16_t waterNow, roomNow; uint8_t op, errLo, errHi;
};
struct TrumaTimerRaw {
  bool have;
  uint16_t room, mode, elA, water, elB; uint8_t mixA, mixB, active, startMin, startHour, stopMin, stopHour;
};
struct TrumaPanelRaw { bool have20, have22; uint8_t vent, volts10, display; };

enum : uint8_t { EV_REGISTERED = 1, EV_NAD, EV_INIT_ASKED, EV_INIT_DONE, EV_UPD_SENT, EV_ACK_OK, EV_ACK_FAIL, EV_DEVICE, EV_HEATER, EV_TIMER };
struct LinEvent { uint8_t type, a, b, c; };

struct TrumaLin {
  bool answerOn;
  // counters
  uint32_t bytes, headers, good, badSum, answers, breaks;
  uint32_t lastFrameMs;                 // 0 = never
  LinFrame frames[64];
  // what the heater reports
  TrumaHeaterRaw heater;
  TrumaTimerRaw timer;
  TrumaPanelRaw panel;
  int8_t clockH, clockM;
  // registration
  uint8_t nad, counter;
  bool initDone;
  uint32_t initAskAt, updAskAt, registeredAt;
  // updates waiting for the CP plus to fetch them
  uint8_t heaterUpd[12], timerUpd[17];
  bool heaterPending, timerPending, updSent;
  uint8_t updType;                      // the buffer type sent: 0x32 heater, 0x3C timer
  // transport frames waiting for ID 0x3D
  uint8_t txq[12][8];
  uint8_t txHead, txCount;
  // multi-frame request being received
  uint8_t mpdu[64];
  uint16_t mpduLen, mpduWant;
  uint8_t mpduNext;
  // byte state machine
  uint8_t st, curPid, curRaw, dataN, data[9];
  bool pidOk;
  uint32_t lastByteUs;
  // events for the log
  LinEvent events[16];
  uint8_t evHead, evCount;
};

void truma_lin_reset(TrumaLin &L, bool answerOn);
// one received byte; true: send ans[0..8] now (an answer to the header just received)
bool truma_lin_byte(TrumaLin &L, uint8_t b, uint32_t nowMs, uint32_t nowUs, uint8_t ans[9]);
// the UART saw a break
void truma_lin_break(TrumaLin &L, uint32_t nowMs);
bool truma_lin_event(TrumaLin &L, LinEvent &e);

uint8_t truma_pid(uint8_t id);                         // ID with its two parity bits
uint8_t truma_checksum(const uint8_t *d, int n, uint16_t start = 0);   // classic (start 0) or enhanced (start = PID)
uint16_t truma_temp_code(float c);                     // (C + 273) * 10
float truma_code_temp(uint16_t v);                     // NAN for "not set"
