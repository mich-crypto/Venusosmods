// Pure rules for the quick-reaction path (5.19), shared with the host test tests/firmware/test_fluid_logic.cpp.
#pragma once
#include <stdint.h>

// A two-way output (wall switch in parallel) shows the load sense, but right after a flip the sense has not
// settled yet. For settleMs after the flip it shows what was asked for instead.
inline bool twoway_shown(bool sense, bool want, uint32_t flipAt, uint32_t now, uint32_t settleMs) {
  return (flipAt && now - flipAt < settleMs) ? want : sense;
}

// Change notices to the Pi: at most one per minMs; flags asked in between go out together with the next one.
struct NotifyGate {
  uint8_t pending = 0;
  uint32_t last = 0;
  bool sentOnce = false;
  void ask(uint8_t what) { pending |= what; }
  // the flags to send now (0 = nothing yet)
  uint8_t take(uint32_t now, uint32_t minMs) {
    if (!pending || (sentOnce && now - last < minMs)) return 0;
    uint8_t w = pending;
    pending = 0; last = now; sentOnce = true;
    return w;
  }
};
