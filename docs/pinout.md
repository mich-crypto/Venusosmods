# Pinout: every plug, wire colour and function

All connections of the I/O board (the LT 100 replacement), with the wire colours in this van and
what was measured. Status column: **measured** = checked with a meter in the van, **likely** = from
photos or documents, still to confirm, **design** = set by the board.

Micro-Fit plugs are seen from the **wire side, clip on top**. Voltages are to van ground.
Details and background: [io-board.md](io-board.md), [fresh-water-wiring.md](fresh-water-wiring.md),
[truma.md](truma.md), [wiring.md](wiring.md).

![Pin layout of all connectors](io-board/pinout-all.png)

---

## ST1: EBL 119 cable (Micro-Fit 6-pin, 2 rows) – board J4

Clip row (left → right): **blue · brown · pink** (pins 6, 5, 4). Other row: **white · green ·
yellow** (pins 3, 2, 1).

| Pin | Colour | Function | Idle / off | Active / on | On the board | Status |
|---|---|---|---|---|---|---|
| 1 | yellow | OFF button | 12 V | pulled to 0 V | pulse to ground (GPIO36) | measured |
| 2 | green | ON button | 12 V | pulled to 0 V | pulse to ground (GPIO35) | measured |
| 3 | white | "12 V on" indicator | ≈ 2 V | 12 V | input, ≈ 6 V threshold (GPIO37), front LED | measured |
| 4 | pink | mains (230 V) present | 0 V | ≈ 8 V | input, ≈ 4 V threshold (GPIO42) | measured |
| 5 | brown | ground | 0 V | 0 V | supply − | measured |
| 6 | blue | +12 V permanent | 12 V | 12 V | supply +, battery voltage (GPIO10) | measured |

---

## ST2: fresh water tank (Micro-Fit 6-pin, 1 row) – board J6

Order left → right: **6 (empty) · 5 white · 4 brown · 3 green · 2 yellow · 1 grey**.

| Pin | Colour | With the LT 100 (rods) | LT 100 measured, tank empty | With the board | Tank plug hole → sensor wire | Status |
|---|---|---|---|---|---|---|
| 1 | grey | full rod | 0 V | temperature data (DS18B20, 4.7 kΩ to 3.3 V, GPIO5) | e → probe yellow | measured |
| 2 | yellow | ¾ rod | 0 V | pressure signal (10 kΩ + RC, GPIO4) | f → QDY30A yellow | measured |
| 3 | green | ½ rod | 0 V | GND (pressure sensor + probe) | a → QDY30A green + probe black | measured |
| 4 | brown | ¼ rod | 0 V | +5 V pressure sensor supply | b → QDY30A red | measured |
| 5 | white | base (+12 V) | **12 V** | +3.3 V probe supply | c → probe red | measured |
| 6 | – | not used | – | spare | d → – | design |

Tank plug, cable half (wire side, latch on top): top row white · brown · green, bottom row
yellow · grey · empty. The sensor half is its mirror image. Step by step:
[fresh-water-wiring.md](fresh-water-wiring.md).

---

## ST3: grey water tank (Micro-Fit 5-pin, 1 row) – board J7

Same five colours as the fresh water plug, **in reverse order**:
**5 grey · 4 yellow · 3 green · 2 brown · 1 white** (base at the same end as white on ST2).

| Pin | Colour | Rod | LT 100 measured, tank empty | With the board | Status |
|---|---|---|---|---|---|
| 1 | white | full | 0 V | rod 4 (10 kΩ + 100 nF, 100 kΩ pull-down, GPIO8) | likely |
| 2 | brown | ¾ | 0 V | rod 3 (GPIO7) | likely |
| 3 | green | ½ | 0 V | rod 2 (GPIO2) | likely |
| 4 | yellow | ¼ | 0 V | rod 1, lowest (GPIO1) | likely |
| 5 | grey | base (common) | **13 V** | common, pulsed through 1 kΩ (GPIO9) | measured |

To confirm the rod order: unplug the LT 100, put some water in the tank, measure resistance from
grey to each wire. Yellow (¼) gets wet first, white (full) last.

**The two tank plugs have the same colours: label them FRESH and GREY before unplugging.**

---

## Truma TIN bus (RJ12 6P6C) – board J8 (in) and J9 (out)

Measured on the CP plus's TIN socket, latch up, **pin 1 on the left** (the CP plus PCB marks pin 1).

| Pin | Measured | Function | On the board | Status |
|---|---|---|---|---|
| 1 | 0 V | not used here | J8 ↔ J9 straight through only | measured |
| 2 | 0 V | not used here | J8 ↔ J9 straight through only | measured |
| 3 | **10 V** | **LIN** (idles near 12 V, polling pulls the average down) | TJA1021 LIN, PESD1LIN | measured |
| 4 | **11.7 V** | 12 V line of the bus | J8 ↔ J9 straight through only | measured |
| 5 | 0 V | **GND** | ground | voltage measured; beep to van ground still to do |
| 6 | 0 V | not used here | J8 ↔ J9 straight through only | measured |

* CP plus in this van: HW 04.00, SW C 04.04.x, PCB *Truma X1 53503 V03.00 08/2015*. Only **one**
  RJ12 (TIN) is fitted and the heater uses it, so the board goes into the chain:
  CP plus → J8, J9 → heater, or a 1:1 splitter / Truma TIN distributor at the CP plus.
* Use **1:1 RJ12 cables** (Truma's own). Crossed telephone cables put LIN on pin 4.
* The CP plus's own supply is its red / red-black wires, fed from J5 pin 3.

---

## J5: power (pluggable terminal, 5.0 mm, 4-way)

| Pin | Function | Wire to |
|---|---|---|
| 1 | 12 V AUX + (10 A fuse, reverse-polarity protected) | EBL **Spare 4** + (block 5, pin 4) |
| 2 | GND | EBL Spare 4 − (block 5, pin 5) |
| 3 | CP plus 12 V + (1 A PTC) | CP plus red |
| 4 | GND | CP plus red/black |

---

## J11 / J12: Output 1 / Output 2 (pluggable terminal, 5.0 mm, 3-way)

| Pin | Function |
|---|---|
| 1 | C (common, fed from 12 V AUX through 5 A fuse; link JP1/JP2 removable for a dry contact) |
| 2 | NO → wall switch A (or the load's + without a wall switch) |
| 3 | NC → wall switch B |

Relay GPIOs: Output 1 = 38, Output 2 = 39. "Output on" current sense: 14 / 6.

---

## J10: inputs (pluggable terminal, 3.5 mm, 4-way)

9–30 V = on (optocoupler).

| Pin | Function | Used for |
|---|---|---|
| 1 | COM (tied to GND by JP10; open it for a floating common) | – |
| 2 | Input 1 (GPIO11) | Karman 3Gas+ white "Alarm out", 12 V on alarm (measured) |
| 3 | Input 2 (GPIO12) | free |
| 4 | Input 3 (GPIO13) | free |

---

## J3: expansion (RJ45) – not Ethernet

| Pin | Function |
|---|---|
| 1, 2 | +12 V (12 V AUX, 1 A PTC) |
| 3 / 6 | I²C data + / − (PCA9615, differential) |
| 4 / 5 | I²C clock + / − |
| 7 | interrupt (open drain, 10 kΩ pull-up, GPIO40) |
| 8 | GND |

---

## Other

| Connector | Function |
|---|---|
| J1 USB-C | programming and serial log (GPIO19/20) |
| J2 (2-pin header) | 1 = switched 12 V (4 A fuse, GPIO41 on/off), 2 = GND → 12 V → USB-C PD 30 W module |

## Still to check in the van

1. ST3 rod order (water in the grey tank, resistance from grey to each wire).
2. Truma RJ12 pin 5: beep to van ground with the power off.
