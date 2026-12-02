# I/O board – KiCad project (rev 0.5, USB-C charging on board – prototype ordered 2026-12-01)

KiCad 10 project for the board described in [docs/io-extension/io-board-spec.md](../../docs/io-extension/io-board-spec.md) (specification) and
[docs/io-extension/pinout.md](../../docs/io-extension/pinout.md) (every plug and wire). Open `io-board.kicad_pro` in
**KiCad 10** (the files are saved by KiCad 10.0.8; KiCad 7–9 cannot open them).

**Ordered at JLCPCB on 2026-12-01** (one prototype). When it arrives: [BENCH-TEST.md](BENCH-TEST.md).
To order again: follow [JLCPCB-ORDER.md](JLCPCB-ORDER.md) step by step.

| File | What |
|---|---|
| `fab/io-board-gerbers.zip` | **Send this to the board maker:** Gerbers (4 copper layers, mask, paste, silkscreen, outline) and Excellon drill files (PTH and NPTH separate). Generated with KiCad 10.0.8 on 2026-11-30 |
| `fab/jlc/io-board-bom-jlc.csv`, `fab/jlc/io-board-cpl-jlc.csv` | **JLCPCB assembly files, SMD parts only:** BOM (62 lines: 30 basic, 32 extended, every one with an LCSC number) and placement list (168 parts) |
| `fab/lcsc/io-board-lcsc-bom.csv`, `fab/lcsc/io-board-lcsc-quick-order.txt` | **LCSC order of the hand-soldered parts:** BOM to upload in LCSC's BOM Tool, and the same as `part,qty` lines (one board + a spare SW3) |
| `fab/jlc/io-board-hand-solder.csv`, `io-board-hand-solder.png` | **The 14 through-hole parts you solder yourself** (11 lines, LCSC numbers to order them) and a picture of the board showing which they are |
| `io-board.kicad_pcb` | Board 120 × 140 mm, **4 layers** (top, In1 = GND plane, In2 = a few charger tracks + GND, bottom), **fully routed**: 0 unconnected, 0 DRC errors (see Checked) |
| `io-board.kicad_dru` | Custom design rule: 0.15 mm clearance inside the two USB-C sockets (their pad pitch) |
| `io-board.kicad_sch` | Schematic: 187 symbols (182 parts, the JP10 solder jumper, 4 net ties), grouped in 7 sections (power, ESP32, EBL, tanks, outputs, Truma + inputs, USB-C charging + sensors) |
| `io-board-schematic.pdf` | The schematic as PDF (whole sheet). A print version with one section per A3 page is [docs/io-extension/io-board-schematic.pdf](../../docs/io-extension/io-board-schematic.pdf); both are made by `python3 tools/schematic_pdf.py`. The easy-to-read drawings on the doc page ([io-board-drawings.pdf](../../docs/io-extension/io-board-drawings.pdf)) come from `python3 tools/io_board_drawings.py`, which checks them against the KiCad netlist |
| `JLCPCB-ORDER.md` | **How to order** board + assembly at JLCPCB, option by option |
| `io_board.kicad_sym`, `sym-lib-table` | Project symbols not in KiCad 10's library: PCA9615, IP6520, Q_PMOS_GDS |
| `io_board.pretty`, `fp-lib-table` | Project footprints: RJ12 Connfly DS1133-S60 (6P6C), SK6812MINI-HS, WAGO 2604-1104, ESP32-S3-WROOM-1 with 0.3 mm thermal vias |
| `BENCH-TEST.md` | **After delivery:** bring-up steps 0–13 on a current-limited supply, and the rules the firmware must follow |
| `ORDER-GUIDE.html` | The order steps as a printable checklist page |

**Order:** **4 layers**, 1.6 mm FR-4, 1 oz outer copper, **1 oz inner copper** (the charger's USB output runs on In2), min. track/gap 0.15 mm, min. drill 0.3 mm,
any solder mask colour, **ENIG** finish (flat pads for the LGA-16, DFN-4 and 0.5 mm parts),
one internal routed slot (1 mm, around the SHT40).


## Checked

All with KiCad 10.0.8 (`kicad-cli`), 2026-11-29:

* **DRC: 0 errors, 0 unconnected pads.** Warnings, all accepted: 129 × footprint differs from
  KiCad 10's library copy (the board keeps the footprints that were checked against the datasheets;
  KiCad 10 changed many library footprints slightly), 31 × silkscreen past the board edge
  (terminal blocks, RJ sockets, front-edge buttons and the ESP32 antenna overhang on purpose),
  7 × a track end that runs a little past its last junction (open stub, no function, harmless),
  5 × the small J5 pin names touch the D1/D4 outline, 1 × silkscreen over a pad (removed in the
  Gerbers), 1 × a copper sliver warning in a pour, 3 × library issues (3D model paths).
* **Schematic ↔ board (DRC with `--schematic-parity`):** every pad has the schematic's net. The
  entries KiCad lists are only naming (`/GND` in the schematic, `GND` on the board), the "Note"
  field that only the symbols carry, the 4 mounting holes (no symbol), the "exclude from BOM"
  flag of the net ties / solder jumper, and pins left open on purpose (USB SBU, D5 DOUT, J6 pin 6).
* **ERC (`kicad-cli sch erc`): 1 error, accepted:** U90 (LIS3DH) SDO/SA0 is tied to GND to set the
  I²C address 0x18 – correct per the datasheet, but KiCad's symbol calls the pin an output, so it
  "conflicts" with the GND power flag. 3 warnings: the 2N7002/AO3400A symbols differ slightly
  from KiCad 10's library copy.
* KiCad reads the schematic and exports the netlist (171 symbols); the only one-pin
  nets are pins left open on purpose.
* No footprints overlap; all inside the outline (the ESP32 antenna keep-out sits at the back edge).
* Silkscreen: only small reference designators (placed so none overlaps a pad or another text),
  a one-line pin legend above every WAGO terminal, poles listed top to bottom (J11 "OUT1: C NO NC",
  J12 "OUT2: C NO NC", J5 "AUX+ GND CP+ GND", J10 "IN3 IN2 IN1 COM"); part values are on the Fab layer only.
* Check once yourself in the KiCad 10 GUI: **Inspect → Design Rules Checker** and
  **Inspect → Electrical Rules Checker** should show the same as above.

## Before ordering

1. **Truma RJ12:** confirm pin 3 = LIN, pin 5 = GND with a meter; use a 1:1 cable.
2. **PCA9615 pinout:** checked against the NXP datasheet (Rev. 2, Table 3) and corrected (see below).
3. **Connector orientation:** all connectors open towards the edge they sit on (J5, J11, J12
   left; J8, J9, J10 right; J2, J4, J6, J7 front; J1 back). **J8/J9 (RJ12)** use a footprint derived from
   KiCad's RJ14 Connfly DS1133 (6 contacts instead of 4). **Checked** against the Connfly drawing
   C-DS1133-XXXXXX-D (LCSC C77859): third-angle projection, so the recommended layout is a top
   view and matches the footprint without mirroring; tab-up jack, pin 1 on the back row, LIN on
   pin 3. The pin-1 arrow and the 3D model path were corrected. Optional: hold a 1:1 printout
   against a real socket.
4. **Front plate parts:** the 12 V on/off button SW3 (Alps SKHHLQA010, right-angle; its plunger ends flush with the
   board edge, so the front plate needs a short printed push-rod or button cap; one button toggles, see below) sits behind a hole in the front plate; the green "12 V on"
   LED (0603) and the RGB status LED sit at the edge and need light pipes in the plate.
   **EBL toggle (rev 0.5):** One front button SW3 switches the EBL on and off (a toggle), without the ESP32: a press gives one pulse (about 0.3–0.75 s, however long the button is held) to the ON or the OFF photoMOS, whichever fits the state the white "12 V on" wire reports. Wait about 15 s between presses; a press sooner does nothing. Parts: Q120–Q123, R120–R125, C120/C121, D120/D121 (two new basic JLCPCB lines: 220 Ω and 10 µF 0603).
5. **USB-C tablet charging (new in rev 0.5):** on the board itself – J2 in the front plate, IP6520
   20 W USB PD charger, switched on and off by the ESP32 (Q80). The programming socket J1 sits at
   the back edge and works without 12 V. See "Rev 0.5" below. Test J2 with a USB-C power meter
   before plugging in the tablet.
6. **Tilt sensor:** order the **LIS3DH** (LGA-16 3 × 3, as on the board). The LIS2DH12 is LGA-12
   2 × 2 and does not fit this footprint.
7. **Stock:** JLCPCB stock was checked on 2026-11-29; the BOM upload
   shows any line that ran out. Every part is fitted. The RJ45 expansion port (J3, PCA9615 U92, its termination R94–R99, ESD array U93, F8, R92/R93) was removed in rev 0.5: expansions will be separate boards with their own connection.
8. **Through-hole parts: you solder them** (cheaper: no hand-soldering and extended-part fees at
   JLCPCB). Order the 11 lines of `fab/jlc/io-board-hand-solder.csv` from LCSC; the picture
   `io-board-hand-solder.png` shows where they go.
9. **Wire terminals:** WAGO push-in terminals with levers (wire straight in, lever to release): J5 2604-1104 (5 mm, 0.2–4 mm², 32 A IEC / 20 A UL), J11/J12 2601-1103 and J10 2601-1104 (3.5 mm, 0.14–1.5 mm² stranded, 2.5 mm² solid, 17.5 A IEC / 10 A UL); 2 solder pins per pole; wire-entry face flush with the board edge. No plugs to order.
10. Order one prototype first; bring it up with [BENCH-TEST.md](BENCH-TEST.md) before the van.

## Ordering at JLCPCB

Step by step, with every option: **[JLCPCB-ORDER.md](JLCPCB-ORDER.md)**. In short: upload
`fab/io-board-gerbers.zip` (4 layers, 1.6 mm, 1 oz, ENIG), 1 oz inner copper; switch on PCBA (top side, SMD only),
upload `fab/jlc/io-board-bom-jlc.csv` and `fab/jlc/io-board-cpl-jlc.csv`, check pin 1 / rotation
of every IC, diode, LED and connector in the placement preview, then pay.

## Rev 0.5: USB-C charging on the board, KiCad 10

**USB-C charging (J2, front plate):** the 12 V → USB-C PD module of rev 0.4 is replaced by a
charger on the board:

| Ref | Part (LCSC) | What |
|---|---|---|
| J2 | GCT USB4105 USB-C (C3020560) | charging socket, at the old J1 place in the front plate |
| U80 | Injoinic IP6520 (C2982925) | 20 W buck charger with USB PD / QC / Apple / BC1.2, CC and D+/D− to J2 |
| L80 | 22 µH IHLP-4040 (C845072) | buck inductor |
| C80, C81, C83 | 2 × 10 µF 50 V 1210, 100 nF | input (PD_12V) |
| C82, C84 | 100 µF 16 V polymer radial (C46550447), 100 nF | output (VBUS) |
| C85 | 2.2 µF | bootstrap (BST–SW) |
| R84, C86 | 2.2 Ω + 1 nF | snubber on the switch node |
| F7, Q80, Q81, R80–R83 | as rev 0.4 | 4 A fuse and the ESP32-controlled 12 V switch (USB_PD_EN, GPIO41) |
| R130, R131, C130 | new | GPIO3 reads the charger output (R130 100 k / R131 22 k / C130 100 nF, up to ~14 V): 0 V = nothing charging, 5 / 9 / 12 V = the level the device negotiated |

The charger block sits in the free area behind J7, between D14 (12 V AUX) and the humidity sensor
U91. U80 is turned so its switch pin, the inductor and C85 form a loop of a few mm; CC and D+/D−
run about 50 mm along the front to J2 (fine for these slow signals), VBUS on a wide track (about
50 mV drop at 3 A). The 12 V AUX trunk in the front-left corner is unchanged. Two GND vias sit in
U80's exposed pad.

**Programming socket J1** moved to the back edge next to the ESP32 (USB lines about 30 mm instead
of 160 mm); it powers the board from the PC's 5 V, so programming works without 12 V.

**Worth knowing:** the IP6520 and L80 together lose about 1.5 W at 20 W; L80 is about 9 mm from
the SHT40 (which has its own milled slot): at full charging power the humidity sensor may read a
little warm. L80's resistance (66 mΩ) is above the datasheet's suggestion (< 12 mΩ): about 0.3 W
more loss, accepted for a part JLCPCB stocks. There is no electrolytic on the 12 V input of the
charger (2 × 10 µF ceramic): on a long, hot-plugged 12 V lead the input can ring; the TVS D14
sits on 12 V AUX next to it.

**4 layers:** In1.Cu is a solid GND plane (every GND via and through-hole GND pin lands on it, so
no GND pour piece is cut off), In2.Cu carries part of the charger's VBUS run and is GND-filled
elsewhere. The copper keep-outs (ESP32 antenna, SHT40 slot) cover the inner layers too. The rev
0.4 routing on top and bottom is unchanged. Charger nets have their own class "Charger"
(1.0 mm, 0.2 mm clearance: up to 3 A at ≤ 20 V into 0.5/1.27 mm pitch pins) with pours along
VBUS.

**KiCad 10:** library renames (TJA1021T → TJA1021xT, TSR-1 → Converter_DCDC, ESP32 USB pin
names, USB-C shield pin S1 → SH), Device:Q_PMOS_GDS replaced by the project symbol, DRC/ERC through `kicad-cli`. Power flags no longer on +5V/+3V3 (U1/U2 drive them; KiCad 10's ERC counts a
flag there as a second driver), new flag on LED_VDD.


## Checked against datasheets

Pinouts read from the manufacturers' datasheets (NXP PCA9615 Rev. 2, Diodes AP7361C, AOS AO3401A,
TI INA180 SBOS741H, Omron G5LE, SK6812MINI-E Rev. 02) and from KiCad's library symbols.

**Fixed:**

| Part | Problem | Fix |
|---|---|---|
| U92 PCA9615 | Pins 2–9 were wrong: pin 5 (VSS) was on +3.3 V, SDA/SCL/EN and the differential pins swapped | Pinout per Table 3: 1 VDD(A), 2 SDA, 3 EN, 4 SCL, 5 VSS, 6 DSCLM, 7 DSCLP, 8 DSDAP, 9 DSDAM, 10 VDD(B) |
| U2 AP7361C-33E | "-33E" is the SOT223 package; the board had a SOT-89-3 footprint (the SOT89 version has 5 pins) | Footprint SOT-223-3 (tab = GND) |
| Q80 AO3401A | Gate rated ±12 V, but Q81 pulled it to GND: VGS = −12…−14.6 V | R83 100 k in series: VGS = −V/2 (≈ −7 V), RDS(on) < 60 mΩ at −4.5 V |
| D5 status LED | Value SK6812MINI-E (3.2 × 2.8, pin 1 VDD, 4 DIN) on the SK6812MINI footprint and pinout (3.5 × 3.5, pin 4 VDD) | Value SK6812MINI, to match footprint and pinout |
| D5 data level | SK6812MINI: VIH 3.4 V at VDD 5 V (datasheet); the ESP32 drives 3.3 V | LED fed through D6 (1N4148W): VDD ≈ 4.3 V, VIH ≈ 2.9 V (scales with VDD) |
| D4 TVS | SMBJ24CA clamps at 38.9 V, above C1 (35 V) and the TSR-1 input (36 V) | SMBJ18A (stand-off 18 V, clamps 29.2 V), band to V12_SYS |
| R50/R51 shunts | 0.05 Ω at 5 A = 1.25 W; a standard 2512 is 1 W | Value "0.05 2W" (2 W or 3 W metal strip 2512) |
| U90 | BOM said LIS2DH12, which does not fit (see 6.) | Value LIS3DH |

**Verified, no change:** INA180A3 (pinout A: 1 OUT, 2 GND, 3 IN+, 4 IN−, 5 VS; common mode up to
26 V), G5LE-1 (coil 2–5, COM 1, NO 3, NC 4; 8 A at 30 VDC against 5 A used), TJA1021T, USBLC6-2SC6,
SHT40, LMV331, AO3400A, TSR 1-2450 (KiCad symbols). No mains voltage on the board: the EBL "mains"
wire is an ≈ 8 V indicator, so no high-voltage clearances are needed.

**Still for you to check (not possible from here):**

* **Stock:** see Before ordering, 7.
* **Pressure sensor:** the ADC input has no divider, so it is for the 0–3.3 V sensor (QDY30A). A
  0.5–4.5 V sensor needs a divider at R21/R22.
* **AO3401A turn-off:** R80/R83 make Q80 switch slowly (100 k); fine for switching the charger on
  and off, not for PWM.

## Open items

The prototype was **ordered on 2026-12-01**. When it arrives:

* At bring-up ([BENCH-TEST.md](BENCH-TEST.md)): Truma RJ12 pin 3 = LIN and pin 5 = GND, the ST2 plug
  order, the grey tank rod wire colours (beep test).

The firmware (`firmware/io_board`, 5.1) was written for rev 0.4 and does not yet follow rev 0.5:

1. **RJ45 expansion port:** removed from the board, still in the firmware (`dev_expansion.cpp`,
   `PIN_EXP_INT`, the `exp` command, `"exp"` in `/api/io`) and in the driver (`/IoBoard/Expansion`).
   GPIO40 still carries the net `EXP_INT_MCU` on the board.
2. **Charger output voltage** on GPIO3 (`PD_VBUS_SENSE`, R130/R131) is not read yet.
3. **Charger safety rules** from [BENCH-TEST.md](BENCH-TEST.md) ("Firmware rules the hardware
   relies on") are not in `dev_usb.cpp`: off when the board is too hot, off below the low-battery
   voltage (with hysteresis), the ground check when the charger switches on, VBAT read with the
   charger paused.
4. **Battery calibration:** the bench test asks for a 2-point calibration (11.0 V and 14.0 V); the
   firmware has one factor (`vbat cal <V>`).

`tests/test_firmware.py` checks every pin in `pins.h` against the ESP32's nets in the KiCad files.

## History

Rev 0.2 to 0.4 (engineering review, the independent design audit `DESIGN-REVIEW.md`, the parts
JLCPCB stocks) and the Python scripts that generated the rev 0.4 schematic and board
(`tools/`, from `parts.py`) are in the git history: `git show b01b299:hardware/io-board/README.md`,
`git show b01b299:hardware/io-board/DESIGN-REVIEW.md`, `git ls-tree -r b01b299 hardware/io-board/tools`.
Rev 0.5 was edited in KiCad 10 directly; the scripts no longer match the board.
