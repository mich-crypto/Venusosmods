# I/O extension

An ESP32 board for the van that **replaces the LT 100 panel** of the EBL 119 and connects everything Venus OS cannot
reach by itself. It reports to the Raspberry Pi over the van Wi-Fi (no Bluetooth link since firmware 5.25); the [Venus OS mods](../venus-os-mods/README.md)
turn its readings into normal Venus OS tanks, temperatures, switches and alarms. How the parts fit together:
[overview](../OVERVIEW.md).

| What | How |
|---|---|
| **Fresh water** in litres | Pressure sensor at the bottom of the tank (QDY30A), height → litres table for odd-shaped tanks, temperature probe |
| **Grey water** | The existing rod sender (4 levels) |
| **12 V system (EBL 119)** | On/off like the LT 100's buttons, "12 V on", mains present, battery voltage |
| **Truma Combi** (CP plus) | On the LIN bus like Truma's iNet box: heating, set point, hot water, fan, codes |
| Outputs, USB socket | 2 relays (e.g. a light, the water pump), USB-C charging socket (the display phone) |
| Inputs | 3 inputs (e.g. the gas alarm) |
| Climate, tilt | Room temperature and humidity, levelling and movement |
| Own web page | `IOextension-1` Wi-Fi, `http://192.168.4.1`: works without the Pi too |

**Not used:** any input, output or sensor you don't connect can be switched off under System → Parts in use
(firmware 5.26, or `use <part> off`). The board then leaves it alone, and Venus OS mods leaves it out of Venus OS,
the pages and the alarms. Names given to outputs and inputs on the board show in Venus OS mods.

**Status:** firmware **5.8** (rev 0.5: no expansion port, USB charger output voltage and safety rules, 2-point battery calibration; finds the owner's iPhone over Bluetooth for the alarm; the PIN lock is switched off for now; the board's page shows its GPIO pins under System → Pins). The board is at **rev 0.5**
(4 layers, USB-C charging on the board, prototype ordered 2026-12-01); the firmware also runs on an ESP32-S3 dev board for testing. The Truma LIN
part is written and tested on a PC against recordings of real heaters, not yet at a heater.

## Documents

**Building and connecting**
* [I/O board rev 0.5 specification](io-board-spec.md): the board in tables (power, controller, every block)
* [Pinout](pinout.md): every plug, wire colour and function, with what was measured in the van
  ([printable page](io-board/pinout.html))
* [Design notes](io-board.md): why each block is built the way it is, van measurements
* [Schematic (easy-to-read drawings + KiCad PDF), parts, 3D view](io-board-schematic.md)
* **[Installation manual](installation.md): what to solder, then every wire from the van to the board, step by step**
* [Wiring](wiring.md): the dev board for testing, and the LT 100 cables
* [Fresh water wiring](fresh-water-wiring.md): the pressure sensor in the existing fresh water cable
* KiCad project and fabrication files: [`hardware/io-board`](../../hardware/io-board/README.md)
* Ordering at JLCPCB: [JLCPCB-ORDER.md](../../hardware/io-board/JLCPCB-ORDER.md)
  ([checklist page](../../hardware/io-board/ORDER-GUIDE.html)); after delivery:
  [BENCH-TEST.md](../../hardware/io-board/BENCH-TEST.md)

**Firmware**
* [Firmware](../../firmware/io_board/README.md): the Arduino sketch, PIN, commands, Wi-Fi
* [Ready-made firmware files](../../firmware/bin/README.md): first flash in the browser, updates from the mods page
* Step by step: [guide parts 2–4](../venus-os-mods/GUIDE.md#part-2--the-io-extension-io-board) (build, flash, calibrate)

**Tanks and heater**
* [Calibrating the water tank](calibration.md) (odd-shaped tanks)
* [Filling chart of the wheel-arch tank](tank-filling-chart.md)
* [Truma Combi heater](truma.md): wiring, LIN, first steps at the heater, codes
