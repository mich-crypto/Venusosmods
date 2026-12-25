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

enum : uint8_t { EV_REGISTERED = 1, EV_NAD, EV_INIT_ASKED, EV_INIT_DONE, EV_UPD_SENT, EV_ACK_OK, EV_ACK_FAIL, EV_DEVICE, EV_HEATER, EV_TIMER,
                 EV_ACK_NONE, EV_REOFFER, EV_CONFIRMED };
struct LinEvent { uint8_t type, a, b, c; };

// One change on its way to the heater, step by step (ms since it was queued; 0 = not yet).
// The response-time tool on the pages shows these.
enum : uint8_t { TR_ASKED, TR_FETCHED, TR_ACCEPTED, TR_CONFIRMED, TR_STEPS };
enum : uint8_t { TR_WAIT, TR_OK, TR_REFUSED, TR_NO_ANSWER };
enum : uint8_t { CLK_NONE, CLK_WAIT, CLK_OK, CLK_REFUSED, CLK_NO_ANSWER };
struct TrumaTrace {
  uint32_t id, startMs, step[TR_STEPS];
  uint8_t result, code, offers, merged;   // merged: later changes that joined it before the CP plus fetched it
};
// How often the CP plus asks: the time between 0x18 polls and between "give me your buffer" requests.
struct TrumaPollStats { uint32_t lastPoll, pollAvg, pollMax, lastBa, baAvg, baMax; };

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
  int8_t clockH, clockM;                // the CP plus's clock as it last sent it (-1 = never), at clockAt
  uint8_t clockS, clockMode;
  uint32_t clockAt;
  // setting it: the time is put in when the CP plus fetches it, so waiting does not make it late
  bool clockPending;
  uint32_t clockSetS, clockSetAt;       // seconds of the day, and when that was
  uint8_t clockOffers, clockRes;        // CLK_*
  // registration
  uint8_t nad, counter;
  bool initDone;
  uint32_t initAskAt, updAskAt, registeredAt;
  // updates waiting for the CP plus to fetch them
  uint8_t heaterUpd[12], timerUpd[17];
  bool heaterPending, timerPending, updSent;
  uint8_t updType;                      // the buffer type sent: 0x32 heater, 0x3C timer, 0x14 clock
  uint32_t updSentAt;                   // when the CP plus fetched it (no answer for 10 s: offered again once)
  TrumaTrace trace;                     // the last change (id 0: none yet)
  TrumaPollStats poll;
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
// queue a heater (0x32, 12 bytes) or timer (0x3C, 17 bytes) update for the CP plus to fetch; a change that is
// still waiting is replaced (the trace keeps its start). Returns the trace id.
uint32_t truma_lin_queue(TrumaLin &L, uint8_t type, const uint8_t *buf, uint32_t nowMs);
// set the CP plus's clock (seconds of the day, now)
void truma_lin_set_clock(TrumaLin &L, uint32_t secOfDay, uint32_t nowMs);
// its clock now, in seconds of the day (what it last sent, counted on), or -1
int32_t truma_lin_clock(const TrumaLin &L, uint32_t nowMs);
// true while an update waits or is on its way (queued, or fetched and not yet answered)
bool truma_lin_busy(const TrumaLin &L);
// from loop(): an update the CP plus fetched but never answered is offered once more after 10 s, then dropped
void truma_lin_tick(TrumaLin &L, uint32_t nowMs);
#define TRUMA_ACK_TIMEOUT_MS 30000   // in standby the CP plus answers only in its next burst (~15 s)

uint8_t truma_pid(uint8_t id);                         // ID with its two parity bits
uint8_t truma_checksum(const uint8_t *d, int n, uint16_t start = 0);   // classic (start 0) or enhanced (start = PID)
uint16_t truma_temp_code(float c);                     // (C + 273) * 10
// what goes to the CP plus, as Truma's panel offers it:
// the fan level for a set point (fan: 0 = keep, 1 = eco, 2 = high). BOOST chosen on the panel stays as long as the panel
// would offer it (set point more than 10 C above the room), then it becomes high
uint16_t truma_fan_mode(uint16_t mode, uint8_t fan, float setC, float roomC);
// energy source and electric power together (mixWant 0 / powerWant -1 = not asked for): no "electricity with 0 W"
void truma_energy(uint8_t mixWant, int powerWant, uint8_t &mix, uint16_t &el);
float truma_code_temp(uint16_t v);                     // NAN for "not set"
