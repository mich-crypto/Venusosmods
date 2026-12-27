# Micro sensor board, rev 1

A 66 × 40 mm two-layer carrier board for one micro sensor node. You order the bare PCB and solder all the parts yourself;
every part is through-hole. It takes 12 V from the boat (8–28 V works) and makes 5 V on the board.

The radar (LD2410C) and the CO₂ sensor (SCD40) both have a place, so one board design covers both node types: fit the
sensor you need. Fitting both at once needs a combined firmware node type, which doesn't exist yet.

![board](img/assembly-board.png)

| file | what |
|---|---|
| `fab/microsensor-board-gerbers.zip` | **upload this to JLCPCB** (Gerbers + drill files) |
| `microsensor-board.kicad_pcb` | the KiCad 9 board (open with the `fp-lib-table` and `microsensor.pretty` next to it) |
| `board_geometry.py` | every position, shared with the case script `../cad/scripts/board_case.py` |
| `build_board.py` | builds the board, the netlist, the routing import, GND pours and the fab files |
| `routes.ses` | the Freerouting result the build imports |
| `fab/drc-report.txt` | KiCad DRC: 0 errors, 0 unconnected; only cosmetic silkscreen warnings |

## Ordering at JLCPCB

Upload the zip and keep the defaults: 2 layers, 66 × 40 mm, 1.6 mm FR-4, HASL (lead-free if you like), any colour.
The board needs no assembly service, no stencil and no special options. Order 5 or 10.

## Circuit

```
J1 12V+ ─ F1 PTC 200 mA ─ D1 1N5819 (reverse polarity) ─┬─ C1 22µF/35V ─ U1 K7805-500R3 ─┬─ C2 22µF ─ D3 1N5817 ─ +5V
J1 GND ──────────────────────────────────────────────── GND                                  (D3 lets USB and 12 V both be plugged in)

+5V → ESP 5V pin, radar VCC, D2 1N4148 → LED VDD                ESP 3V3 → SCD40 VCC
radar TX → IO1   radar RX ← IO2   radar OUT → IO5            SCD40 SDA → IO3   SCL → IO4
IO7 → R1 330 Ω → LED DIN (D4 pin 4)       D4 VDD from +5V through D2 (so 3.3 V data is enough)
```

The ESP's PCB antenna sits over a copper-free area. Don't put a ground pour or tracks there if you edit the board.

## Parts per board

| ref | part | notes |
|---|---|---|
| J1 | screw terminal, 2-pin, 5.08 mm pitch | KF128 / DG301 type; wires enter from the case's left side |
| F1 | resettable fuse 200 mA (MF-R020 or similar), radial | |
| D1 | 1N5819 | band (K) toward C1 |
| D3 | 1N5817 (a 1N5819 works too) | band (K) toward the LED pads |
| D2 | 1N4148 | band (K) toward the LED pads |
| C1 | 22 µF 35 V electrolytic, 5 mm, 2 mm pitch, **max 11 mm tall** | + toward the left |
| C2 | 22 µF 16 V (or higher) electrolytic, 5 mm, 2 mm pitch, max 11 mm | + toward the left |
| U1 | MORNSUN K7805-500R3 (LCSC C19188491), or any 7805-pinout switching module ≤ 10.2 mm tall | pin 1 (Vin) on the square pad |
| R1 | 330 Ω ¼ W | |
| U2 | ESP32-C3 SuperMini, soldered flat on its two 8-pin headers | USB-C toward the board edge |
| U3 | HLK-LD2410C on its 5-pin header | presence node |
| U4 | SCD40 module, 4-pin (GND VCC SCL SDA) | air node. **Check your module's pin order against the silkscreen**: modules differ |
| D4 | **WS2812D-F5**: 5 mm through-hole addressable RGB LED (Worldsemi, LCSC C190565) | flat side to the "flat side" mark; the longest leg is 5V. Solder it with its rim about 1 mm above the board (8.6 mm LED, the cap's diffuser is just above). No wires, no glue |

Parts cost about $1.30–2.20 per board, plus the ESP and the sensor you already have.

## Assembly

1. **Nuts into the cap.** Turn the cap over and press an M3 nut into the hex pocket at the end of each of the 4 corner posts.
   ![step 1](img/assembly-step1.png)
2. **Board onto the base.** Screw the 12 V wires into the terminal, then lay the board on the base's 4 posts: USB-C to the
   front opening, the wires out through the slot on the left.
   ![step 2](img/assembly-step2.png)
3. **Cap on.** Lower it straight down; its lip goes inside the base wall.
   ![step 3](img/assembly-step3.png)
4. **Screws from below.** Turn it over and drive the 4 × M3×10 countersunk screws up into the nuts. Snug, not tight.
   ![step 4](img/assembly-step4.png)

How one corner is held (to scale):

![corner section](img/assembly-section.png)

![finished](img/assembly-closed.png)

## The case

The case for this board is `../cad/stl/board_case_base.stl` (white) and `../cad/stl/board_case_top.stl` (translucent,
so the LED shows through). It measures 70.6 × 46.6 × 19.9 mm. Print the cap upside down, on its top face.

You need **4 × M3×10 countersunk screws (DIN 965)** and **4 × M3 nuts (DIN 934)**. Press the nuts into the hex
pockets at the bottom of the cap's posts. Put the board on the base's standoffs, put the cap on, then drive the screws up
from below. They clamp the board between the base and the cap posts, and the heads sit flush, so the bottom stays flat
for VHB tape.

There are vents beside the SCD40 and the converter, a slot for the 12 V wires on the left, and the USB-C port is
reachable through the front.


## Firmware

The current firmware works on this board unchanged. Pins are the same as the hand-wired nodes, except radar OUT, which
moved from IO3 to IO5 so it can't clash with the SCD40's SDA. The firmware only reports OUT and never acts on it.

## Rebuilding

```
python3 build_board.py              # with routes.ses present: board + GND pours + fab/ files
rm routes.ses && python3 build_board.py   # after moving parts: writes microsensor-board.dsn
java -jar freerouting-2.1.0.jar -de microsensor-board.dsn -do routes.ses --gui.enabled=false
python3 build_board.py
python3 ../cad/scripts/board_case.py   # case STLs from the same geometry
```
