# I/O board rev 0.5 – specification

Source of truth: the KiCad project in [hardware/io-board](../../hardware/io-board/README.md). Values marked *datasheet* are from the part's datasheet, not measured on this board.
Firmware `firmware/io_board` (5.8) and the Venus OS driver `io_board.py` belong to this board; what is still
open is listed under Open items in the board's README. Soldering and wiring it in: [installation.md](installation.md).

## General

| Item | Value |
|---|---|
| Purpose | Replaces the LT 100 panel and the hand-wired I/O extension: EBL 119 control, fresh + grey tank, Truma CP plus, tablet charging, 3 inputs, 2 outputs, tilt, climate |
| PCB | 120 × 140 mm, 4 layers (inner: GND plane; charger output + GND), 1.6 mm FR-4, 1 oz copper, lead-free HASL (ENIG is the safer choice for the tiny sensors), one routed slot (SHT40 island) |
| Parts | 182 (168 SMD fitted by JLCPCB, 14 through-hole soldered by hand) |
| Parts height | up to about 40 mm |
| Casing | 126 × 55 × 167 mm + 150 × 75 mm front plate, 3D-printed plastic (Wi-Fi/Bluetooth), slides into the LT 100 opening (≈ 135 × 60 mm); [hardware/io-board/case](../../hardware/io-board/case/README.md) |
| Front plate | 12 V on/off toggle button (SW3, flush with the edge: the plate needs a short push-rod or cap), green "12 V on" LED, RGB status LED (light pipe), USB-C charging socket |
| Mains voltage on the board | none (the EBL "mains" wire is an ≈ 8 V indicator) |

## Controller

| Item | Value |
|---|---|
| Module | ESP32-S3-WROOM-1-**N8** (8 MB flash, no PSRAM – the R8 variants use GPIO35–37) |
| Radio | Wi-Fi 2.4 GHz, Bluetooth LE 5; PCB antenna at the back edge, no copper under it |
| Programming | USB-C J1 at the back edge (native USB, CDC serial 115200; powers the board from the PC, no 12 V needed), BOOT (SW2) and RESET (SW1) buttons next to it |
| Firmware | 5.8 (PIN lock off for now), Arduino-ESP32 core 3.3.x, OTA over Wi-Fi (`fwget`, `/update`) and Bluetooth |

## Power

| Item | Value |
|---|---|
| Electronics supply | ST1 pin 6 (blue, EBL +12 V permanent) → F1 0.5 A PTC → SS34 diode → V12_SYS |
| Second feed | 12 V AUX → SS34 diode → V12_SYS (the board runs from whichever has power) |
| 12 V AUX input | J5 pin 1, from the EBL "Spare 4" (unswitched) or the battery with its own fuse; F2 10 A Nano2, reverse-polarity P-MOSFET AOD4185, TVS SMBJ15A (clamps 24.4 V) |
| V12_SYS protection | TVS SMBJ18A (clamps 29.2 V, below C1 50 V and the TSR-1's 36 V) |
| 5 V | Traco TSR 1-2450 switching regulator (1 A *datasheet*) |
| 3.3 V | AP7361C-33E LDO (1 A *datasheet*), SOT-223 |
| Consumption | about 0.5 W idle (≈ 1 Ah/day at 12 V); + about 0.4 W per relay on; + the tablet charger |
| Battery measurement | ST1 blue, 100 k / 22 k divider → GPIO10, range 0–18 V, 1- or 2-point calibration (`vbat cal`) |

## Fuses

| Ref | Value | Protects |
|---|---|---|
| F1 | 0.5 A PTC 30 V | ST1 supply (electronics) |
| F2 | 10 A Nano2 0453010 (slow-blow) | 12 V AUX input |
| F3 | 50 mA PTC 15 V | +5 V to the pressure sensor (ST2) |
| F4, F5 | 5 A Nano2 0453005 (slow-blow) | Output 1, Output 2 |
| F6 | 1 A PTC 30 V | CP plus 12 V out (J5 pin 3) |
| F7 | 4 A Nano2 0451004 | USB-C charger |

## Functions

| Function | Specification |
|---|---|
| **EBL 119 ON / OFF** | Two photoMOS relays (AQY212EH, 60 V / 0.5 A *datasheet*) pull the green (ON) or yellow (OFF) line to GND for 300 ms. The front button SW3 toggles through the same photoMOS relays (one 0.3–0.75 s pulse per press, ON or OFF chosen by the white "12 V on" wire as it stood about 8 s earlier, so wait about 15 s between presses) and works with the ESP32 off |
| **EBL "12 V on"** | White wire, optocoupler PC817, threshold ≈ 6 V (4.7 V zener + LED); also drives the green front LED |
| **EBL mains** | Pink wire, optocoupler PC817, threshold ≈ 4 V (2.4 V zener + LED) |
| **Fresh water level** | Hydrostatic sensor QDY30A 0–3.3 V (5 V supply), 2 m H₂O range; input 10 k + 100 nF + 1 M, 12-bit ADC, median + adaptive filter, height → litres table (built-in or measured, up to 4 tanks) |
| **Water temperature** | DS18B20 on ST2, 4.7 k pull-up, 0.125 °C resolution, CRC checked |
| **Grey water level** | Rod sender, common + 4 rods; pulsed (20 ms every 5 s, polarity reversed after each pulse, no DC on the rods); each rod 10 k + 100 nF + 100 k; threshold 400 mV (adjustable) |
| **Outputs 1, 2** | Relay SRD-12VDC-SL-C, changeover (C / NO / NC), rated 10 A 28 VDC *datasheet*, used up to 5 A (fuse); C fed from 12 V AUX through the fuse and a removable 2512 link (JP1/JP2) – remove it for a dry contact |
| **"Load on" sense** | 0.05 Ω shunt + INA180A3 (×100) + LMV331 comparator per output: on above ≈ 30 mA, whichever way relay and wall switch stand; two-way (stairway) mode in the firmware |
| **Inputs 1–3** | Optocoupler PC817, **9–30 V = active**, ≈ 2.1 mA at 12 V; 1N4148W reverse protection; COM tied to GND by solder jumper JP10 (open it for a floating common). Input 1 = Karman 3Gas+ alarm (12 V on alarm) |
| **USB-C tablet charging** | Injoinic IP6520 on the board: USB PD 5 V 3 A / 9 V 2.22 A (20 W), PPS 3.3–11 V 2 A, QC up to 12 V 1.5 A *datasheet*; input from 12 V AUX (F7), switched by the ESP32 (Q80/Q81); output voltage read on GPIO3 (100 k / 22 k); the firmware switches it off when the board is hot, the battery low, or the battery reading drops as it starts (loose ground) |
| **CP plus 12 V** | Fused 12 V out (F6 1 A PTC) for the Truma CP plus panel's own supply |
| **Truma LIN** | TJA1021 transceiver, 9600 baud, two RJ12 sockets 1:1 in parallel (pin 3 LIN, pin 5 GND), PESD1LIN ESD; the firmware answers like Truma's iNet box (tested on a PC against recordings, not yet at a heater) |
| **Tilt** | LIS3DH, I²C 0x18, ±2 g high resolution, motion interrupt on GPIO47; pitch / roll ≈ 0.1°, wheel-raise numbers |
| **Climate** | SHT40, I²C 0x44, ±0.2 °C / ±1.8 %RH typical *datasheet*; behind a vent slot, thermally cut off by a routed slot; dew point and condensation flag |
| **Status LED** | SK6812MINI-HS RGB, fed at ≈ 4.3 V through a diode so 3.3 V data is enough |

## Protection summary

* ST1: PTC, series diode, TVS SMBJ18A.
* 12 V AUX: 10 A fuse, reverse-polarity MOSFET, TVS SMBJ15A.
* Sensor, rod and probe lines: series resistors and 5 V ESD diodes (D20, D21, D31–D34).
* USB-C programming: USBLC6-2SC6. USB-C charging: PESD5V0S1BA on CC1/CC2/D±. LIN: PESD1LIN.
* Relay coils: 1N4148W flyback diodes.

## Environment

| Item | Value |
|---|---|
| Operating temperature | limited by the casing and the parts; the parts used are rated −40…+85 °C *datasheets*; not tested on the board |
| Mounting | fixed with two screws or a bracket (the tilt sensor needs the board not to move) |
| Cable slack | about 20 cm on the side-edge cables (Truma, terminal blocks) so the casing can slide out |

## Open points

* Truma RJ12: pin 3 = LIN, pin 5 = GND from the inetbox.py project (accepted); use a 1:1 cable.
* ST2 plug order: check once on the unplugged plug (ST1 turned out mirrored to the first guess).
* Grey tank wire colours: not certain – find common and each rod with the beep test.
* Rev 0.5 charger checks at bring-up (inductor temperature, 12 V input at plug-in, SHT40 reading
  with the charger on): see [BENCH-TEST.md](../../hardware/io-board/BENCH-TEST.md).
