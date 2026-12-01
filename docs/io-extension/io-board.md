# I/O board: specification (planning)

> Full planning schematic, parts list, 3D view and design review: [io-board-schematic.md](io-board-schematic.md).
> **All pins, wire colours and functions on one page: [pinout.md](pinout.md).**

One printed circuit board that **replaces the LT 100 panel** and the hand-wired I/O extension
(ESP32-S3 dev board, buck converter, resistors). It switches the EBL 119, reads the fresh and grey
tanks, talks to the Truma CP plus, charges a tablet, and has 3 inputs, 2 outputs and a tilt
sensor. Firmware: `firmware/io_board` (5.1).

> **Status: rev 0.5, prototype ordered 2026-12-01** (KiCad project and fab files in [hardware/io-board](../../hardware/io-board/README.md)).
> These are the design notes written up to rev 0.4. What changed in rev 0.5: the RJ45 expansion
> port is gone (expansions will be separate boards with their own connection), USB-C charging
> (IP6520) is on the board, 4 layers, one front button toggles the EBL, WAGO push-in terminals.
> The current board in tables: [io-board-spec.md](io-board-spec.md); every plug: [pinout.md](pinout.md).

## Overview

| Block | What | Connection |
|---|---|---|
| ESP32-S3 | Module **ESP32-S3-WROOM-1-N8** (antenna on the module; plastic casing in the living area) | – |
| Power | From the EBL cable (ST1 blue + / brown −) for the electronics; **12 V AUX** for the outputs and the USB charging socket (10 A fuse, reverse-polarity MOSFET, TVS); two diodes pick the input with power | ST1 + J5 (pluggable) |
| **LT 100: EBL 119 on/off** | Short pulse to ground on ON (green) or OFF (yellow); reads "12 V on" (white) and mains (pink); battery voltage from the blue wire | **ST1**: Micro-Fit 6-pin, 2 rows |
| **LT 100: fresh water** | The existing fresh water cable, now connected to the **pressure sensor** (QDY30A 0–3.3 V) and the water temperature probe at the tank | **ST2**: Micro-Fit 6-pin, 1 row |
| **LT 100: grey water** | Rod sender, common + 4 rods | **ST3**: Micro-Fit 5-pin, 1 row |
| 12 V ON / OFF buttons + LED | Two right-angle push buttons on the board's **front edge**, reaching through the front plate, wired **straight to the EBL** (ST1 green / yellow) like the LT 100's buttons: they work even with the ESP32 off or being updated. Green right-angle LED driven straight by the "12 V on" wire | front edge |
| Truma CP plus | LIN bus (TJA1021), **in and out**: two RJ12 sockets in parallel, so the board sits in the Truma cable chain | 2 × RJ12 |
| USB-C programming | Flashing and serial log (ESP32 native USB), Boot and Reset buttons | USB-C |
| USB-C tablet | Charging socket on the front plate, **USB PD up to 30 W**: a ready-made 12 V → USB-C PD module on J2 (2-pin header), fed from 12 V AUX through F7 and switched by Q80; the board can switch it off | J2 → module in the front plate |
| 3 inputs | Optocoupler, **9–30 V = on**; the common (COM) is tied to GND by solder jumper JP10 (open it for a floating common). A dry contact is wired between +12 V (e.g. the CP+ terminal) and the input. What each input means is set later in the settings | J10 (pluggable) |
| Output 1, Output 2 | Relays with changeover contact, 5 A, C fed from 12 V AUX (5 A fuse each, a removable 2512 link JP1/JP2 for a dry contact); both two-way capable with a wall switch and with an "output on" current sense. Use decided per output (e.g. a light) | J11, J12 (pluggable) |
| CP plus 12 V | Fused 12 V out (1 A PTC, from 12 V AUX) for the Truma CP plus panel's own supply wires (red, red/black) | J5 (pluggable) |
| Tilt | Accelerometer LIS3DH: levelling, water tank slope correction, movement | on the board |
| Humidity + temperature | **SHT40** on the board (I²C), in the front plate area behind a vent slot, cut off from the warm parts by a slot in the board; replaces temperature probe 2 | on the board |
| **Expansion (RJ45)** | 12 V, ground and I²C for expansion boards (more inputs/outputs later), I²C as a differential pair (PCA9615) so the cable can be several metres | RJ45 |
| Status | RGB status LED SK6812MINI-HS at the front edge, seen through a 3 mm light pipe in the front plate | – |
| Removed (simplified) | CAN, MOSFET outputs, analog inputs, 8 inputs → 3, display power out, spare header, I/O expander and ADC chips, separate PRESSURE socket, temperature probe 2 | – |

## All connectors

Every plug seen from the wire side, clip on top:

![Pin layout of all connectors](io-board/pinout-all.png)

## Size and casing

The board sits **in place of the LT 100**: its casing slides in flat through the LT 100 opening
and lies in the space behind the panel; its front plate closes the opening and carries the 12 V
ON/OFF buttons and LED, the USB-C tablet socket and the status LED.

| | Size |
|---|---|
| LT 100 opening in the panel (measured from photos) | about 135 × 60 mm |
| Depth behind the panel (measured) | at least 150 mm |
| Casing outside | about **130 × 55 × 145 mm** |
| Board | **120 × 140 mm**, parts up to about 40 mm high |

![Placement plan](io-board/placement.png)

* Casing: plastic (Wi-Fi and Bluetooth), 3D-printed to fit the board: bottom tray with screw
  posts, a lid, the front plate, openings for the plugs.
* Fixed with two screws at the back or a flat bracket, so it can't move (the tilt sensor needs it).
* The LT 100 plugs (ST1, ST2, ST3), the programming USB-C, the 12 V ON/OFF buttons and the two
  LEDs are on the front edge, right behind the front plate (buttons and the green LED reach
  through holes in the plate, the status LED through a light pipe). Truma, expansion and the pluggable terminal blocks are on the side edges: slide the
  casing out to reach them, so leave about 20 cm of slack in those cables.

## ST1: EBL 119 cable (was to the LT 100) – measured

![ST1 pinout](io-board/ebl-lt100-st1.png)

| Pin | Wire | Function | Idle / off | Active / on | On the board |
|---|---|---|---|---|---|
| 6 | blue | +12 V permanent | 12 V | 12 V | supply + and battery voltage |
| 5 | brown | ground | 0 V | 0 V | supply − |
| 2 | green | ON button | 12 V | pulled to 0 V | pulse to ground |
| 1 | yellow | OFF button | 12 V | pulled to 0 V | pulse to ground |
| 3 | white | "12 V on" indicator | ≈ 2 V | 12 V | input, threshold ≈ 6 V; also the front LED |
| 4 | pink | mains (230 V) indicator | 0 V | ≈ 8 V | input, threshold ≈ 4 V |

Pin numbers from the LT 100 wiring diagram (Fig. 3: 1 OFF, 2 ON, 3 indicator, 4 mains,
5 − sensor, 6 + sensor); colours and functions measured in the van. Plug position confirmed in the van:
looking at the wire side with the clip on top, the clip row is **blue · brown · pink** (pins 6, 5, 4)
and the other row **white · green · yellow** (pins 3, 2, 1), left to right.

* The EBL needs a panel on ST1 to work; that is now the board.
* ON/OFF: optocoupler outputs to ground, pulse about 300 ms; the white wire confirms.
* The blue/brown lines have a 2.5 A self-resetting fuse in the EBL: they feed only the electronics
  (≈ 50 mA) and the voltage measurement. The relays and the USB charging socket use **12 V AUX**
  (EBL "Spare 4", unswitched, or the battery with its own fuse).
* EBL notes (manual 811.0421): heater, frost valve, fridge, step light and Spare 4 stay on when the
  main switch is off; below 10.5 V everything except the frost valve is cut.

## ST2: fresh water cable → pressure sensor

The existing fresh water cable (it went from the rod sender to the LT 100) is reused: at the
tank its wires are connected to the pressure sensor and the water temperature probe instead of
the rods; at the board it plugs into ST2. The board decides what each pin carries, so the white
wire (the LT 100's 12 V for the rods) now carries the sensor supply.

![Fresh water: board plug, cable and tank plug](io-board/fresh-water-cable.png)

| Pin* | Wire | Was (rods, LT 100) | Now (board) | Tank plug hole → sensor wire |
|---|---|---|---|---|
| 5 | white | Base, +12 V | **+3.3 V** temperature probe supply | c → probe red |
| 4 | brown | ¼ rod | **+5 V** pressure sensor supply | b → QDY30A red |
| 3 | green | ½ rod | **GND** (pressure sensor + temperature probe) | a → QDY30A green + probe black |
| 2 | yellow | ¾ rod | **pressure signal** (10 kΩ + RC to GPIO4) | f → QDY30A yellow |
| 1 | grey | Full rod | **temperature data** (DS18B20, 4.7 kΩ to 3.3 V, GPIO5) | e → probe yellow |
| 6 | – | not connected | spare | d → – |

\* ST2 order (wire side, clip on top, left to right): 6 · 5 white · 4 brown · 3 green · 2 yellow · 1 grey.
The assignment follows the sensor wiring at the tank plug; tank plug cable half (wire side,
latch on top, confirmed): top row white · brown · green, bottom row yellow · grey · empty.
Step-by-step guide: [fresh-water-wiring.md](fresh-water-wiring.md).

\* Pin numbers as on the LT 100's ST2 (grey 1 … white 5); confirm the pin-1 mark.

**Measured in the van (2026-11-30, LT 100 connected, tank empty), each wire to van ground:**
white **12 V**, brown, green, yellow, grey 0 V. This confirms white = base (+12 V from the LT 100).

* The cable has 5 wires, so the probe's ground is joined to the sensor's ground (QDY30A green)
  in the tank plug's sensor half and shares the green wire. Pin 6 on the board stays a spare.
* At the tank, the round 6-way plug's **sensor half** is re-wired (the rod probe comes out); the
  cable half and its colours stay. Its layout is the mirror image of the cable half.
* **5 V, not 12 V**, on the brown wire: the 0–3.3 V version of the QDY30A runs on 5 V (see
  [wiring.md](wiring.md)). If the cable is ever plugged into an LT 100 by mistake, its 12 V lands
  on white = the temperature probe only; the pressure sensor gets no 12 V.
* The pressure sensor's vent tube needs open air: make the joint at the tank in a small dry box
  (see the note on extending the sensor cable in [wiring.md](wiring.md)).
* The fresh tank is then measured in litres (pressure sensor); the 4-step rod reading is no longer
  used.

## ST3: grey water rods

Micro-Fit 5-pin, same plug as the LT 100's grey socket. The sensor is a passive rod probe (5
stainless rods in a 53 mm cap, up to 380 mm deep, about 5 m of cable): common (longest) rod plus
¼, ½, ¾ and full. Its wire colours (ge/gr, gn, br, ws) are not certain from the datasheet:
find the common and each level wire with the beep test before crimping.

**Measured in the van (2026-11-30, LT 100 connected, tank empty), each wire to van ground:**
grey **13 V**, yellow 0, green 0, brown 0, white 0. So **grey is the common** (base) here and
goes to ST3 **pin 5**. The other four read 0 V because every rod is dry. Which of yellow,
green, brown and white is ¼, ½, ¾ and full is still open: unplug the LT 100 and measure the
resistance from grey to each wire with some water in the tank (the lowest rod is wet first), or
beep each wire through to its rod. Note: the colours differ from the fresh water cable, where
white is the base.

**From photos of the LT 100's back:** both tank plugs carry the same five colours, in reverse
order (one plug grey · yellow · green · brown · white, the other white · brown · green · yellow ·
grey). The two measured bases (white on fresh, grey on grey water) sit at the **same end** of their
plugs, so the LT 100 uses one pin order for both. That gives, likely (confirm the rod order with
water):

| ST3 pin | Wire | Rod |
|---|---|---|
| 1 | white | full |
| 2 | brown | ¾ |
| 3 | green | ½ |
| 4 | yellow | ¼ |
| 5 | grey | base (common), 13 V on the LT 100 |

Same colours on both plugs: **label them (FRESH / GREY) before you unplug them.**

* Common rod driven from GPIO9 only during a short pulse (10–50 ms), never constant: no
  corrosion; 1 kΩ in series.
* Each level rod: **10 kΩ in series, 100 nF to GND and 100 kΩ pull-down** at the board (filter
  for the 5 m cable, ignores thin soap films), read on ADC1 (GPIO1, 2, 7, 8). Grey water conducts
  well, so 3.3 V is plenty.
* A wet rod above a dry one is reported as a fault (grease, a broken wire), see
  [wiring.md](wiring.md#grey-water-tank-rod-sender-5-wire-plug).

## Truma CP plus (LIN)

Two RJ12 sockets wired in parallel (pins straight through), like a Truma TIN distributor: one
cable from the CP plus in, the other out to the next device if there is one. **Pin 3 = LIN, pin 5
= GND** (from the inetbox.py project); use a 1:1 RJ12 cable.

**Measured at the TIN bus (2026-11-30), latch up, pins 1 → 6 left to right, to van ground:**
0 · 0 · **10 V** · **11.7 V** · 0 · 0. Pin numbering confirmed: on the CP plus TIN socket, latch up, pin 1 is on the left. Pin 3 at about 10 V fits LIN (idles near 12 V, the meter
averages the polling down). Pin 4 is a steady 12 V line; on the board pins 1, 2, 4 and 6 only pass
from J8 to J9 and touch nothing, so it does no harm. Still open: pin 5 = GND (power off, beep pin 5
to van ground; 1, 2 and 6 should stay silent). If the latch view was the mirrored one, LIN and the
12 V line swap; harmless too (the TJA1021 and D60 take 12 V on LIN), the board would just hear
nothing in `truma lin`.

**The CP plus in this van (photos, 2026-11-30):** label *Truma CP plus HW 04.00, SW C 04.04.x*, PCB
*Truma X1 53503 V03.00 08/2015*. It has **one** RJ12 socket fitted (marked TIN, pin 1 marked "1" on
the PCB next to its solder pins), and the heater cable is in it; the "CI Bus" footprint beside it
is empty. So the board goes **into the chain**: CP plus → J8, J9 → heater (two 1:1 RJ12 cables), or
a Truma TIN distributor / 1:1 RJ12 splitter at the CP plus with one cable on to J8. To settle the
pin numbers for good, measure on the socket's solder pins at the back of the CP plus PCB (cable in,
power on), counting from the pin marked "1". The CP plus
also needs its own 12 V supply: the board's fused **CP plus 12 V** terminal. The TJA1021
transceiver listens and answers like an iNet box (see [truma.md](truma.md)).

## Output 1 and Output 2: 2 relays, 5 A

Both relay commons are fed on the board from **12 V AUX**, each through its own 5 A fuse
(blade or polyfuse), so the NO and NC terminals carry switched +12 V and only the load's wire
goes to the board; the load's minus goes to ground. A removable 2512 link per relay (JP1/JP2, 1 mΩ) separates C from
the 12 V again, for a dry (potential-free) contact; C is still on a terminal for that.

**Output 1 and Output 2** are identical. Example with a light and its wall switch: the wall switch keeps
working, also when the board's software has stopped; relay and switch form a two-way (stairway)
circuit, fed from the board's side.

```
 12 V AUX ── fuse 5 A ── current sense ── relay 1 C
                                           NO ─────────── wall switch A
                                           NC ─────────── wall switch B
                                                          (ON-ON changeover)
                                                          wall switch C ──── lamp + ── lamp − ── GND
```

* The round on/off rocker is replaced by a round **ON-ON changeover rocker** of the same size
  (3 tabs): A and B to the board's NO and NC, the middle tab to the lamp. Two wires from the
  board to the switch, the lamp wire stays at the switch.
* **"Output on"** comes from a small current sensor on each relay's feed (shunt + comparator): when
  the lamp draws current it is on, whichever way the switch and the relay stand. No extra wire.
* **Decided: the outputs work with the EBL main switch off.** 12 V AUX is connected to the EBL's
  **Spare 4** output (block 5, pins 4 + / 5 −, fused in the EBL), which the main switch does not
  turn off. The EBL's low-voltage cut-off (below 10.5 V) still switches Spare 4 off, so a
  forgotten light can't drain the battery; the board warns before that from the battery voltage.
* Normal (non-latching) relays (decided): they drop for a moment if the ESP32 restarts.

Without a wall switch: the load's + on NO only.

## Inputs (3)

| Input | Use | Signal |
|---|---|---|
| 1 | Gas/CO alarm Karman 3Gas+ (white wire "Alarm out") | **12 V on alarm** (measured) |
| 2 | free, general on/off contact | either, by jumper |
| 3 | free, general on/off contact | either, by jumper |

Inputs 2 and 3 are plain on/off contacts: what they mean (name, alarm or just a status, active
high or low) is set later on the mods page, without changing the board. Examples: a smoke
detector with an alarm contact, ignition / D+, door, step out.

Mains present and "12 V on" come from ST1 and don't use these inputs.

## Expansion (RJ45)

For later boards with more inputs and outputs (they plug in with a normal network cable;
**not** Ethernet, don't plug it into a router).

| RJ45 pin | Signal |
|---|---|
| 1, 2 | +12 V (from 12 V AUX, fused 1 A) |
| 3 / 6 | I²C data + / − (PCA9615, differential) |
| 4 / 5 | I²C clock + / − |
| 7 | interrupt (open drain, 10 kΩ pull-up on this board, GPIO40) |
| 8 | GND |

Both differential pairs are terminated and biased on this board (620 Ω / 120 Ω / 620 Ω, NXP
PCA9615 datasheet Fig. 5); **each expansion board needs the same network at its PCA9615**.
Lines 3–7 have ESD protection (ESDA6V1-5SC6).

## Pin plan (ESP32-S3)

All functions fit on the ESP32's own pins; no I/O expander or ADC chip.

| Function | GPIO |
|---|---|
| Pressure sensor (ST2 yellow) | 4 |
| Temperature probe (water, ST2 grey) | 5 |
| Grey rods ST3: common / rods (lowest first) | 9 / 1, 2, 7, 8 |
| Leisure battery voltage (ST1 blue, divider) | 10 |
| I²C (tilt sensor, expansion) | 15, 16 |
| Tilt sensor interrupt (LIS3DH INT1, push-pull) | 47 |
| Expansion interrupt (RJ45 pin 7, open drain, 10 k pull-up) | 40 |
| Truma LIN RX / TX / SLP | 17 / 18 / 21 |
| Output 1 / Output 2 relay | 38 / 39 |
| Output 1 / 2 on (current sense) | 14 / 6 |
| Inputs 1 / 2 / 3 | 11 / 12 / 13 |
| EBL ON / OFF pulse | 35 / 36 |
| EBL "12 V on" / mains | 37 / 42 |
| USB tablet socket on/off | 41 |
| RGB status LED | 48 |
| USB-C programming | 19, 20 |
| Kept free | 0, 3, 45, 46 (strapping) |

I²C addresses: LIS3DH 0x18, SHT40 0x44; expansion boards use other addresses.

## Protection

* ST1 supply: 0.5 A PTC, series diode, TVS SMBJ18A on the 12 V system rail.
* 12 V AUX: 10 A Nano2 fuse, reverse-polarity P-MOSFET (AOD4185), TVS SMBJ15A (clamps
  below the 26 V of the current-sense amplifiers).
* Expansion RJ45: ESD array on the I²C pairs and the interrupt; USB-C: USBLC6; LIN: PESD1LIN.
* Sensor, rod and probe lines: series resistors and ESD protection.
* Relay coils: flyback diodes.
* Power use about 0.5 W idle (≈ 1 Ah/day from the leisure battery); each relay adds about
  0.4 W while on; a charging tablet up to 30 W.

## Firmware and pages (after the board)

* EBL: "12 V system" switch in Venus OS, on the mods page and on the tablet; mains present as a
  status; battery voltage.
* Tanks: fresh water in litres (pressure sensor), grey water from the rods.
* Inputs: gas/CO as a Venus OS alarm and notification; inputs 2 and 3 named and configured on the mods page (status, alarm or switch).
* Outputs: light and output 2 as switches in Venus OS (switch pane) and on the tablet.
* Humidity and temperature in the living area: Venus OS temperature service (with humidity), condensation warning.
* Tilt: levelling page (pitch, roll, how much to raise which wheel), water volume corrected for
  slope, "set level" calibration, movement alarm.

## Still open

* ST2 plug order: check once on the unplugged plug (wire side, clip on top); ST1 turned out mirrored
  compared with the first guess, so ST2 may be too.
* Parts list with order numbers, then one prototype before more (see the bring-up steps in the
  board's README).
