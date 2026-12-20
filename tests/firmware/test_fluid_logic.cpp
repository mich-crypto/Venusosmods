// Host test of firmware/io_board/fluid_logic.h
#include <cstdio>
#include "fluid_logic.h"

static int fails = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

// a two-way output as dev_outputs.cpp drives it: flip the relay when what is shown differs from what is asked
struct TwoWay {
  bool relay = false, sense = true, want = true;   // light on through the wall switch
  uint32_t flipAt = 0, flips = 0;
  bool shown(uint32_t now) const { return twoway_shown(sense, want, flipAt, now, 2000); }
  void set(bool on, uint32_t now) {
    if (shown(now) != on) { relay = !relay; flipAt = now; flips++; }
    want = on;
  }
};

int main() {
  // "off" twice right after each other: one flip, and the output shows off while the sense still says on
  TwoWay o;
  o.set(false, 1000);
  CHECK(o.flips == 1);
  CHECK(o.shown(1100) == false);
  o.set(false, 1300);                 // sense not settled yet (still on): no second flip
  CHECK(o.flips == 1);
  o.sense = false;                    // the lamp is off now
  CHECK(o.shown(3500) == false);
  o.set(false, 3600);
  CHECK(o.flips == 1);
  // after the settle time the sense rules again (someone used the wall switch)
  o.sense = true;
  CHECK(o.shown(5000) == true);
  o.set(false, 5000);
  CHECK(o.flips == 2);
  // a never-flipped output shows the sense
  CHECK(twoway_shown(true, false, 0, 10, 2000) == true);
  // millis() wrap
  CHECK(twoway_shown(true, false, 0xFFFFFF00u, 0x100u, 2000) == false);

  // notices: at most one per 200 ms, flags gathered meanwhile go together
  NotifyGate g;
  CHECK(g.take(0, 200) == 0);
  g.ask(1);
  CHECK(g.take(5, 200) == 1);
  g.ask(1);
  CHECK(g.take(100, 200) == 0);
  g.ask(2);
  CHECK(g.take(150, 200) == 0);
  CHECK(g.take(205, 200) == 3);
  CHECK(g.take(500, 200) == 0);
  g.ask(2);
  CHECK(g.take(500, 200) == 2);

  std::printf(fails ? "%d failed\n" : "all passed\n", fails);
  return fails ? 1 : 0;
}
