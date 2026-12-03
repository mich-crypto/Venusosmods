# I/O board rev 0.5: installation manual

From the board as it comes from JLCPCB to a working board in place of the LT 100:

1. [Solder the through-hole parts](#part-1--solder-the-through-hole-parts) (14 parts, about an hour)
2. [Test on the desk and flash the firmware](#part-2--test-on-the-desk-and-flash-the-firmware)
3. [Wire it into the van](#part-3--wire-it-into-the-van), cable by cable
4. [Switch on and check](#part-4--switch-on-and-check)

Printable version: [io-board-installation.pdf](io-board-installation.pdf). Every pin in detail:
[pinout.md](pinout.md). The circuit: [io-board-schematic.md](io-board-schematic.md).

![Where every cable goes](io-board/install-wiring.png)

---

## What you need

**Parts**

* The board from JLCPCB, with all SMD parts already fitted.
* The 14 through-hole parts from LCSC (11 order lines): `hardware/io-board/fab/lcsc/io-board-lcsc-quick-order.txt`.
  A list of them is in [JLCPCB-ORDER.md, step 6](../../hardware/io-board/JLCPCB-ORDER.md#6-order-separately-at-lcsc-lcsccom-the-parts-you-solder).
* For the van:
    * 2 × 2.5 mm² wire (red and black) from the EBL to J5.
    * 2 × 1:1 RJ12 (6P6C) cables for the Truma. Use Truma's own cables, not crossed telephone cables.
    * Wire ferrules for stranded wire: 2.5 mm² for J5, 0.5–1.5 mm² for the others.
    * For the outputs: wire, and an ON-ON rocker if a light keeps its wall switch.
    * For the fresh water sensors: see [fresh-water-wiring.md](fresh-water-wiring.md).
    * For the first switch-on: an inline 5 A fuse.
* The casing, with a front plate, two light pipes and a short push-rod or cap for the button
  (3D-printed: [hardware/io-board/case](../../hardware/io-board/case/README.md), with the screws,
  light-pipe rod and USB-C panel extension it needs).

**Tools:** soldering iron with a medium chisel tip (2–3 mm), 0.7–1 mm solder, flux, a multimeter
with a beep (continuity) setting, wire strippers, a ferrule crimper, and a small flat screwdriver
for the WAGO levers. For the desk test you also need a current-limited bench supply (0–30 V) and a
USB-C power meter.

---

## Part 1 – Solder the through-hole parts

JLCPCB has fitted every small part. You solder the 14 large ones, marked orange:

![Who solders what](../../hardware/io-board/io-board-hand-solder.png)

**First look the board over:** no part missing or turned and no solder bridges, especially on the
tiny tilt sensor U90, the humidity sensor U91 and the charger chip U80. The links JP1/JP2
(2512 resistors) are already fitted; leave them unless you want a dry contact (Part 3, step 7).
Solder jumper JP10 is closed on the board; leave it closed.

**How to solder each part:** push it flat onto the board and solder **one** pin. Check that the
part sits flat and straight; if not, reheat that pin and press the part down. Then solder the
other pins. Pins on 12 V or GND (relays, J5, the WAGO terminals) sit in large copper areas: use
the larger tip and hold it 3–4 s, until the solder flows all round the pin and into the hole.

Work from low to tall parts:

| # | Part | Where | Orientation | Check |
|---|---|---|---|---|
| 1 | **C82** 100 µF 16 V polymer capacitor | front right, next to the humidity sensor | **+ lead (the longer one) into the square pad**; the stripe on the can marks − | stands straight, no lead touching the ground area |
| 2 | **SW3** right-angle button (Alps SKHHLQA010) | front edge, right of ST3 | fits one way only (two plastic pegs); the plunger points out over the front edge | sits flat, plunger square to the edge; 2 pins + 2 holding tabs soldered |
| 3 | **U1** TRACO TSR 1-2450 (12 → 5 V) | left, next to J5 | **pin 1 (marked on its side) into the square pad**, printed side towards J5 | upright |
| 4 | **J4** ST1, Micro-Fit 2 × 3 (EBL) | front edge | openings towards the front edge, pegs in their holes | flat; 6 pins + 2 tabs |
| 5 | **J6** ST2, Micro-Fit 1 × 6 (fresh water) | front edge | openings towards the front edge | flat; 6 pins + 2 tabs |
| 6 | **J7** ST3, Micro-Fit 1 × 5 (grey water) | front edge | openings towards the front edge | flat; 5 pins + 2 tabs |
| 7 | **J10** WAGO 2601-1104 (inputs) | right edge, top | wire openings towards the right edge, levers on top | **2 pins per pole**: solder all 8 |
| 8 | **J11, J12** WAGO 2601-1103 (outputs) | left edge | wire openings towards the left edge, levers on top | 6 pins each |
| 9 | **J5** WAGO 2604-1104 (power) | left edge, lower | wire openings towards the left edge, levers on top | 8 large pins: give them time |
| 10 | **J8, J9** RJ12 sockets (Truma) | right edge | they click into their holes; openings towards the right edge | flat; 6 pins + 2 shield tabs each |
| 11 | **K1, K2** relays (Songle SRD-12VDC-SL-C) | left, next to J11 / J12 | fit one way only (pin pattern) | flat; 5 pins each |

**When you are done:**

1. Cut the leads of C82 and U1 to about 1.5 mm, if they stick out further. Clean off the flux.
2. Hold the board against the light and look at every joint: each should be shiny and cone-shaped,
   with no bridges to the next pin.
3. **Unpowered**, measure with the meter on resistance from GND (for example the C82 − pad) to
   C1 (V12_SYS), D14 (V12_AUX), C80 (PD_12V), C9 (+5 V), C3 (+3.3 V) and the C82 + pad (PD_VBUS).
   Every one must read well above 1 kΩ. The reading may climb slowly while the capacitors charge.
   That is [bench test step 0](../../hardware/io-board/BENCH-TEST.md).

---

## Part 2 – Test on the desk and flash the firmware

Never take a new board straight to the van. On the desk:

1. **Flash the firmware.** Connect J1 (the USB-C at the back edge, next to the ESP32) to a
   computer. The board then runs from the USB 5 V; no 12 V is needed. Use Chrome or Edge to open
   https://espressif.github.io/esptool-js/, connect, and write `firmware/bin/FLASH-AT-0x0_io_board_full.bin`
   at address **0x0**. If it does not connect: hold BOOT, tap RESET, let go of BOOT, and try again.
   Details: [firmware/bin](../../firmware/bin/README.md).
2. Go through [BENCH-TEST.md](../../hardware/io-board/BENCH-TEST.md) with the current-limited
   bench supply, at least steps 1 (USB), 2 (ST1 12 V), 4 (J5 12 V, also reversed), 5 (relays),
   6 / 6b (EBL signals and the SW3 button) and 8–9 (USB charger with the power meter).
3. **Calibrate the battery reading at two voltages**, with the supply on ST1 (J4 pin 6 +,
   pin 5 −). In the board's page (Wi-Fi `IOextension-1`, http://192.168.4.1, Battery tab), or
   in the serial console:

        vbat cal 11.00      (supply at 11.0 V; enter what your meter shows)
        vbat cal 14.00      (supply at 14.0 V)

4. Settings you can make now:
    * `usb low 12.8`: the charger switches off below this battery voltage. 12.8 V suits a LiFePO4
     battery; use about 12.2 V for lead-acid.
    * `out 1 mode twoway` for an output that works with a wall switch (Part 3, step 7).
    * `in 1 name Gas alarm`.

---

## Part 3 – Wire it into the van

![Outputs and inputs](io-board/install-outputs.png)

**Before you start:** switch the EBL off with its main switch, and **pull the fuse of the EBL's
Spare 4 output**, which stays live with the main switch off. Spare 4 is on block 5, pins 4 (+) and
5 (−) (EBL manual 811.0421). The EBL cable ST1 carries 12 V all the time; it goes in last.

**WAGO terminals (J5, J10, J11, J12):** strip **9–11 mm** for J5 and **8–9 mm** for the others.
Push a solid wire or a ferrule straight in. For a bare stranded wire, lift the lever first, push the
wire in, then close the lever. Pull on each wire to check it holds. Leave about **20 cm of slack**
on every cable at the side edges (J5, J8–J12), so the casing can slide out.

### Step 1 – Take out the LT 100

1. **Label the two tank plugs FRESH and GREY before you unplug them.** They have the same wire colours.
2. Unplug ST1 (EBL), ST2 (fresh water) and ST3 (grey water) from the LT 100, and take it out.
3. With ST1 unplugged and the EBL main switch on, measure each ST1 wire to van ground:

   | Wire | Expect |
   |---|---|
   | blue | 12 V (battery, always) |
   | green, yellow | 12 V (the ON / OFF buttons, idle) |
   | white | about 2 V (12 V when the 12 V system is on) |
   | pink | 0 V (about 8 V on shore power) |
   | brown | ground |

   Switch the EBL main switch off again.

### Step 2 – Fresh water sensors (ST2)

Rewire the old fresh water cable at the tank to the pressure sensor and the temperature probe,
**by colour**: [fresh-water-wiring.md](fresh-water-wiring.md). Do its beep checks (step 4 there)
before you plug ST2 into the board.

| ST2 pin | Cable wire | At the tank |
|---|---|---|
| 1 | grey | temperature probe yellow (data) |
| 2 | yellow | QDY30A yellow (signal) |
| 3 | green | QDY30A green + probe black (GND) |
| 4 | brown | QDY30A red (+5 V) |
| 5 | white | probe red (+3.3 V) |
| 6 | – | not used |

### Step 3 – Grey water rods (ST3)

The plug fits ST3 unchanged. Grey is the common rod (measured 13 V on the LT 100). The rod order of
the other four is likely as below; confirm it with some water in the tank and a resistance meter
from grey to each wire (the lowest rod is wet first). If yours differs, swap the pins in the plug.

| ST3 pin | Wire | Rod |
|---|---|---|
| 5 | grey | common |
| 4 | yellow | ¼ (lowest) |
| 3 | green | ½ |
| 2 | brown | ¾ |
| 1 | white | full |

### Step 4 – 12 V AUX and the CP plus supply (J5)

| J5 pin | Silk | Wire | To |
|---|---|---|---|
| 1 | AUX+ | red, 2.5 mm² | EBL block 5 pin 4 (Spare 4 +) |
| 2 | GND | black, 2.5 mm² | EBL block 5 pin 5 (Spare 4 −) |
| 3 | CP+ | the CP plus's red supply wire | 12 V + for the Truma CP plus panel |
| 4 | GND | the CP plus's red/black supply wire | its 12 V − |

* J5 pin 2 **must** be wired: the output and charger current returns through it. The board
  checks this when the charger starts (a "ground" fault on the USB tab means a loose ground).
* Check the CP plus's supply wires with a meter before you move them. J5 pin 3 is fused at 1 A
  on the board, so the heater and its frost guard keep working with the EBL switched off.
* The EBL's Spare 4 fuse protects the wire to J5. The board has its own 10 A fuse behind J5.

### Step 5 – Truma CP plus (J8, J9)

* CP plus TIN socket → **J8** (1:1 RJ12 cable).
* **J9** → the heater, with a second 1:1 cable. If the heater was plugged into the CP plus's only
  RJ12 socket, the board now sits between them. Or use a Truma TIN distributor at the CP plus and
  run one cable to J8.
* RJ12 pin 3 = LIN, pin 5 = GND. J8 and J9 are wired 1:1, so it does not matter which is which.

### Step 6 – Inputs (J10)

| J10 pin | Silk | Wire |
|---|---|---|
| 2 | IN1 | Karman 3Gas+ white "Alarm out" (12 V on alarm) |
| 3 | IN2 | free: 9–30 V = on, e.g. +12 V through a switch or relay contact |
| 4 | IN3 | free, as IN2 |
| 1 | COM | leave free (JP10 connects it to GND) |

The alarm and any contact must share the van ground. On the board the poles run, top to
bottom, IN3, IN2, IN1, COM.

### Step 7 – Outputs (J11, J12)

C is fed on the board from 12 V AUX (5 A fuse), so only the load wires go to the board:

* **One load:** NO → load +, load − → van ground. Firmware: `out 1 mode direct`.
* **A light with its wall switch (two-way):** replace the round on/off rocker with an **ON-ON**
  rocker of the same size. Board NO → rocker tab A, NC → tab B, and the lamp wire stays on the
  middle tab. Firmware: `out 1 mode twoway`. Both the wall switch and the board toggle the light,
  and the board sees whether it is on.
* **Dry contact:** desolder JP1 (Output 1) or JP2 (Output 2), then use C and NO. At most
  5 A, 30 V DC.

On the board the poles run C, NO, NC from top to bottom.

### Step 8 – Front plate and casing

* Fit the light pipes for D9 (green "12 V on") and D5 (RGB status), and the push-rod or cap
  for SW3. Leave the vent slots in front of the humidity sensor open.
* Plug the tablet's USB-C cable into **J2** later, once the charger has been checked (Part 4).

### Step 9 – Last: ST1, then power

1. Plug **ST2** and **ST3** in.
2. Plug **ST1** (the EBL cable) in. The board starts at once from the blue wire, and the status
   LED starts flashing.
3. Put an **inline 5 A fuse** in the J5 + wire for the first switch-on, then refit the EBL's
   Spare 4 fuse.

---

## Part 4 – Switch on and check

| Check | Expect |
|---|---|
| Status LED D5 | one short dim flash every 2 s: blue = Venus OS in touch, green = the board's own Wi-Fi on |
| Press **SW3** | the EBL switches on: the green LED D9 lights. Wait 15 s and press again: off |
| Board page (Wi-Fi `IOextension-1`, http://192.168.4.1) | Battery about the EBL's reading; 12 V system on / off as switched |
| Fresh water tab | about 0 V signal and 0 L with an empty tank; water temperature reads. Run `zero` with the tank empty ([calibration.md](calibration.md)) |
| Grey water tab (`grey`) | every rod dry with an empty tank |
| Outputs | `out 1 on`: the load runs and "output on" shows; with a wall switch, both directions work |
| Inputs | the gas alarm's test button shows IN1 active |
| Truma tab (`truma lin`) | bytes and headers counting up; on the CP plus run Settings → PR SET so it finds the board ([truma.md](truma.md)) |
| USB tab | with a USB-C power meter on J2: 5 V, then 9 V with a PD device; "charging" and the same voltage on the page. Then plug in the tablet |
| Tilt (`tilt axes …`, `tilt level`) | set the axes to how the casing sits, then `tilt level` on level ground |

When everything works, slide the casing into the LT 100 opening, screw it down (the tilt sensor
needs it fixed), and swap the inline 5 A test fuse for a normal fuse if you no longer need it.
Then add the board in Venus OS: [GUIDE.md, part 5](../venus-os-mods/GUIDE.md#part-5--install-the-drivers-on-venus-os).

## All wires at a glance

| Board | Pin | Wire | Goes to |
|---|---|---|---|
| ST1 (J4) | 6 / 5 / 4 / 3 / 2 / 1 | blue / brown / pink / white / green / yellow | EBL cable (was the LT 100's): +12 V / GND / mains / "12 V on" / ON / OFF |
| ST2 (J6) | 1 / 2 / 3 / 4 / 5 | grey / yellow / green / brown / white | fresh water cable → probe data / QDY30A signal / GND / QDY30A +5 V / probe +3.3 V |
| ST3 (J7) | 5 / 4 / 3 / 2 / 1 | grey / yellow / green / brown / white | grey rods: common / ¼ / ½ / ¾ / full |
| J5 | 1 / 2 | red / black 2.5 mm² | EBL Spare 4 + / − (block 5 pins 4 / 5) |
| J5 | 3 / 4 | red / red-black | Truma CP plus supply + / − |
| J8 / J9 | RJ12 | 1:1 cables | CP plus TIN socket / heater |
| J10 | 2 (IN1) | white | Karman 3Gas+ "Alarm out" |
| J10 | 3, 4 (IN2, IN3) | – | free inputs, 9–30 V = on |
| J11 / J12 | 2 (NO), 3 (NC) | – | load +, or wall switch tabs A / B |
| J2 | USB-C | USB-C cable | tablet |
| J1 | USB-C | – | computer, on the desk only |
