# I/O board: schematic, parts and design review

The schematic of the board in [io-board-spec.md](io-board-spec.md), **rev 0.5** (the version
ordered on 2026-12-01). The seven sheets below are easy-to-read drawings of the circuit, grouped
by function, with real wires and the ESP32 GPIO named at every signal. They are drawn by
`tools/io_board_drawings.py` and checked against the KiCad netlist: every wire, ground and supply
names its net, and the script stops if KiCad disagrees or if any pin of any part is missing. Click
a sheet to zoom in, or open the SVG (`io-board/schematic/sheetN.svg`) to zoom without limit.

**PDFs to print or zoom:**
- [io-board-drawings.pdf](io-board-drawings.pdf): these seven drawings, one page per sheet.
- [io-board-schematic.pdf](io-board-schematic.pdf), the KiCad schematic itself: page 1 is the whole
sheet, pages 2–8 are the seven sections, one per A3 landscape page at 1:1 scale (each section in
two halves, left half on top). Vector, so it stays sharp and the text can be searched. The KiCad project is the source of truth:
[hardware/io-board](../../hardware/io-board/README.md).

## 3D view

| Board | Casing, lid off | Casing closed (front plate) |
|---|---|---|
| ![board](io-board/3d-board.png) | ![open](io-board/3d-case-open.png) | ![closed](io-board/3d-case-closed.png) |

Rev 0.5, rendered from the case model [hardware/io-board/case](../../hardware/io-board/case/README.md)
(board parts as blocks at their KiCad positions). Front: ST1 / ST2 / ST3 Micro-Fit plugs in the cable
chamber, USB-C J2 (carried to the plate by a panel extension), the 12 V on/off toggle button SW3 (push-rod),
light pipes for the "12 V on" and status LEDs, vent slots for the humidity sensor. Left side: J11 OUT1,
J12 OUT2, J5 power (WAGO). Right side: J10 inputs (WAGO), J8 / J9 Truma (RJ12). Back: programming USB-C J1,
RESET / BOOT through the lid. No RJ45 (removed in rev 0.5).

## Schematic sheets (rev 0.5)

1. [Power](io-board/schematic/sheet1.png): ST1 and 12 V AUX in, fuses, reverse-polarity MOSFET, OR-ing diodes, TVS, 12 → 5 V module, 3.3 V LDO, battery voltage
2. [ESP32-S3, USB-C programming, status LED](io-board/schematic/sheet2.png): module, USB-C J1 with ESD, reset/boot, SK6812 status LED
3. [EBL 119 (ST1) and the front plate on/off toggle button](io-board/schematic/sheet3.png): ON/OFF photoMOS U5/U6, "12 V on" and mains optocouplers, green front LED, toggle circuit SW3 + Q120–Q123
4. [Tanks](io-board/schematic/sheet4.png): ST2 fresh water (pressure sensor + probe), ST3 grey rods
5. [Outputs 1 and 2](io-board/schematic/sheet5.png): relays with current sense
6. [Truma LIN, CP plus 12 V, inputs](io-board/schematic/sheet6.png): TJA1021, RJ12 in/out, fused 12 V for the CP plus, 3 inputs
7. [USB-C charging port, tilt + humidity](io-board/schematic/sheet7.png): IP6520 20 W USB PD with output voltage sense, LIS3DH, SHT40

![Power](io-board/schematic/sheet1.png)
![ESP32-S3](io-board/schematic/sheet2.png)
![EBL 119 and toggle button](io-board/schematic/sheet3.png)
![Tanks](io-board/schematic/sheet4.png)
![Outputs](io-board/schematic/sheet5.png)
![Truma, CP plus 12 V, inputs](io-board/schematic/sheet6.png)
![USB-C charging, sensors](io-board/schematic/sheet7.png)

After a change in KiCad:
- `python3 tools/io_board_drawings.py` redraws the sheets and the drawings PDF, and fails if a
  drawing no longer matches the netlist (needs `kicad-cli`; node + Playwright for PNG and PDF).
- `python3 tools/schematic_pdf.py` exports the KiCad schematic PDFs (needs `kicad-cli`, poppler,
  pypdf).

## Main parts (rev 0.5)

| Ref | Part | What for |
|---|---|---|
| U3 | ESP32-S3-WROOM-1-N8 | controller, Wi-Fi, Bluetooth |
| U1 | Traco TSR 1-2450 | 12 → 5 V, 1 A |
| U2 | AP7361C-33E (SOT-223) | 5 → 3.3 V, 1 A |
| D1, D2 | SS34 | supply OR-ing, reverse polarity of the electronics supply |
| Q3, D13 | AOD4185 P-MOSFET, MMSZ5242B (12 V zener) | reverse-polarity protection of 12 V AUX |
| D14 / D4 | SMBJ15A / SMBJ18A | transient clamps on 12 V AUX / the 12 V system rail |
| F1 / F2 | 0.5 A 30 V PTC / 10 A Nano2 0453010 | ST1 supply / 12 V AUX |
| F3 | 50 mA PTC | +5 V to the pressure sensor |
| U5, U6 | AQY212EH photoMOS | EBL ON / OFF pulses (from the ESP32 or the toggle button) |
| SW3 | Alps SKHHLQA010, right-angle, on the front edge | **12 V on/off toggle**: one press = one ON or OFF pulse, chosen by the white "12 V on" wire; works with the ESP32 off; wait about 15 s between presses |
| Q120–Q123, D120, D121 | AO3401A, AO3400A × 2, 2N7002, 1N4148W | the toggle circuit behind SW3 (pulse timing and ON/OFF choice) |
| U7, U8, U71–U73 | PC817 | "12 V on", mains, inputs 1–3 |
| D9 | green LED 0603 | "12 V on" at the front edge, driven by the white wire |
| K1, K2 | Songle SRD-12VDC-SL-C, changeover, 10 A | Output 1, Output 2 |
| Q1, Q2 | AO3400A | relay drivers |
| U11, U21 / U12, U22 | INA180A3 / LMV331 | output current sense ("output on") |
| F4, F5 | 5 A Nano2 0453005 | Output 1, Output 2 |
| U60, D60, D61 | TJA1021T/20, PESD1LIN, SS14 | Truma LIN bus (slave, no master pull-up), ESD, VBAT feed |
| F6 | 1 A PTC | 12 V for the CP plus |
| U80, J2, F7 | Injoinic IP6520 (20 W USB PD), USB-C socket, 4 A Nano2 | tablet charging on the board |
| Q80, Q81 | AO3401A, 2N7002 | charger on/off (GPIO41) |
| U90 | LIS3DH | tilt |
| U91 | SHT40-AD1B | humidity + temperature |
| U4 | USBLC6-2SC6 | USB ESD (programming port) |
| D5 | SK6812MINI-HS | RGB status LED |
| J | ST1 Micro-Fit 2 × 3, ST2 / ST3 Micro-Fit 1 row, 2 × RJ12 Connfly DS1133-S60 (J8, J9), WAGO push-in terminals (J5 2604-1104, J11/J12 2601-1103, J10 2601-1104), USB-C J1 (programming) and J2 (charging) | connectors |

## Design review

Checked against the van measurements, the LT 100 / EBL manuals and the Truma community
projects. What is right, what to check, and what I recommend changing.

**Checked and correct**

* ST1 (EBL) colours, functions and plug position: measured in the van and matching the LT 100
  manual (6-5-4 over 3-2-1, wire side, clip on top).
* ST2 (fresh water): white carries the probe's 3.3 V, so a wrong plug into an LT 100 (12 V on
  white) never reaches the pressure sensor; the tank plug cable half is confirmed.
* The board can't be powered backwards (D1/D2 for the electronics, Q3 for 12 V AUX), transients
  are clamped (D4 on the 12 V system rail, D14 on 12 V AUX), every cable input has a series
  resistor and ESD protection.
* Heavy loads only on 12 V AUX (EBL Spare 4), so the LT 100's old battery sense line (ST1 blue)
  only feeds the electronics and stays an accurate voltage measurement.

**Truma LIN: to check before the layout**

* RJ12 **pin 3 = LIN, pin 5 = GND** comes from the inetbox.py project (Combi 4 + CP plus), not
  from Truma. Check with a meter: pin 3 idles near 12 V and flickers when the CP plus polls,
  pin 5 is 0 V to the van ground.
* **Use a 1:1 RJ12 cable.** Telephone-style RJ12 cables are often crossed: pin 3 then arrives on
  pin 4 and the board hears nothing. Simplest: use Truma's own TIN cable, or check with the meter
  at the board's socket.
* The CP plus must be "iNet ready" (the label on yours says it is).
* The board is a LIN **slave** (like the iNet box): no 1 kΩ master pull-up, the CP plus stays the
  master. That is how it is drawn.
* The CP plus has its **own 12 V supply** (red and red/black wires on its back), separate from
  the bus: the new fused **CP plus 12 V** terminal feeds it from Spare 4, so heating, frost guard
  and timer keep working with the EBL main switch off.

**Decisions**

1. **12 V on/off without the ESP32: done (rev 0.5: one toggle button).** The front button SW3
   switches the EBL on and off: each press gives one pulse through photoMOS U5 (ON) or U6 (OFF),
   chosen by the white "12 V on" wire, also with the ESP32 off (sheet 3). Wait about 15 s between
   presses; a press sooner does nothing. The ESP32 switches the EBL through the same photoMOS
   relays and sees every change on the "12 V on" wire.
2. **Relays: normal (non-latching), decided.** They drop for a moment when the ESP32 restarts.
3. **EBL Spare 4 fuse: to check in the van.** 12 V AUX can draw up to about 10 A (both outputs,
   20 W charging, CP plus); the board's F2 is 10 A.
4. **Grey water sensor:** a passive 5-rod probe on about 5 m of cable. Its wire colours from the
   datasheet are uncertain (two of ge/gr): find the common and each level with the beep test.
   The rod inputs use 10 kΩ series, 100 nF and 100 kΩ pull-down (sheet 4) for the long cable.
5. **RJ45 expansion removed in rev 0.5.** Expansions will be separate boards with their own connection.

**Next steps**

* Truma RJ12 measured: pin 3 ≈ 10 V (LIN), pin 4 11.7 V, 1/2/5/6 0 V (see io-board.md). Still to
  beep pin 5 to van ground.
* Rev 0.5 prototype ordered 2026-12-01; next is bring-up (ordered with [JLCPCB-ORDER.md](../../hardware/io-board/JLCPCB-ORDER.md), then [BENCH-TEST.md](../../hardware/io-board/BENCH-TEST.md)).
