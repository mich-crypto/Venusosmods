// HLK-LD2410C serial protocol, no Arduino code (tested on a PC).
//   data frame    F4 F3 F2 F1 | len(2, LE) | 01 (engineering) or 02 (basic), AA, ..., 55, 00 | F8 F7 F6 F5
//   command       FD FC FB FA | len(2, LE) | command word(2, LE) | value ... | 04 03 02 01
//   answer        same framing, command word | 0x0100, then status word (0 = ok)
#pragma once
#include <stdint.h>
#include <stddef.h>

#define LD_GATES 9                 // gates 0..8

struct LdReport {
  uint8_t target = 0;              // 0 none, 1 moving, 2 still, 3 both
  uint16_t movingCm = 0, stillCm = 0, detectCm = 0;
  uint8_t movingEnergy = 0, stillEnergy = 0;
  bool engineering = false;        // the per-gate energies below are valid
  uint8_t maxMovingGate = 0, maxStillGate = 0;
  uint8_t gateMoving[LD_GATES] = {0}, gateStill[LD_GATES] = {0};
  uint8_t light = 0;               // light sensor 0..255 (engineering mode)
  bool outPin = false;             // OUT pin level (engineering mode)
};

struct LdAck {
  uint16_t cmd = 0;                // the command answered (without 0x0100)
  uint16_t status = 0xFFFF;        // 0 = ok
  uint8_t data[40] = {0};          // the bytes after the status word
  uint8_t len = 0;
};

class LdParser {
 public:
  enum Got { NONE = 0, REPORT = 1, ACK = 2 };
  // Feed one byte; returns REPORT or ACK when a whole frame has been read (then see report() / ack()).
  Got feed(uint8_t b);
  const LdReport &report() const { return rep; }
  const LdAck &ack() const { return ak; }
  uint32_t frames() const { return nFrames; }
  uint32_t errors() const { return nErr; }
 private:
  uint8_t buf[64];
  uint16_t pos = 0, need = 0;
  uint8_t kind = 0;                // 1 data, 2 ack
  LdReport rep;
  LdAck ak;
  uint32_t nFrames = 0, nErr = 0;
  Got finish();
};

// Builders for the command frames; return the length written to out (needs 32 bytes).
size_t ldCommand(uint8_t *out, uint16_t cmd, const uint8_t *value, size_t valueLen);
size_t ldEnableConfig(uint8_t *out);                        // 0x00FF, needed before every other command
size_t ldEndConfig(uint8_t *out);                           // 0x00FE
size_t ldEngineering(uint8_t *out, bool on);                // 0x0062 / 0x0063
size_t ldReadParams(uint8_t *out);                          // 0x0061
size_t ldReadFirmware(uint8_t *out);                        // 0x00A0
size_t ldSetMaxGates(uint8_t *out, uint8_t moveGate, uint8_t stillGate, uint16_t noOneS);   // 0x0060
size_t ldSetGateSensitivity(uint8_t *out, uint16_t gate, uint8_t moving, uint8_t still);    // 0x0064, gate 0xFFFF = all
size_t ldSetResolution(uint8_t *out, bool fine);            // 0x00AA: 0.75 m (false) or 0.2 m (true) per gate
size_t ldSetBluetooth(uint8_t *out, bool on);               // 0x00A4
size_t ldRestart(uint8_t *out);                             // 0x00A3
size_t ldFactoryReset(uint8_t *out);                        // 0x00A2

// The answer to 0x0061 (read parameters)
struct LdParams {
  uint8_t maxGate = 8, maxMovingGate = 0, maxStillGate = 0;
  uint8_t moving[LD_GATES] = {0}, still[LD_GATES] = {0};
  uint16_t noOneS = 0;
  bool ok = false;
};
LdParams ldParseParams(const LdAck &a);
