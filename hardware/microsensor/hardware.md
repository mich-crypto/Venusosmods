# Hardware

## Bill of materials (per node)

| Part | Used in | Notes |
|---|---|---|
| ESP32-C3 SuperMini, 22.5 × 18 mm | both | bought as a 5-pack "not welded" (headers loose), AliExpress HNX DIY store. Native USB-C, 3.3 V logic, one 5V pin, one GND pin. |
| HLK-LD2410C 24 GHz radar, 22 × 16 mm | presence | 2 bought, AliExpress SZHJW store. 5-pin 2.54 mm header pre-soldered; the pins come out of the **back** (the antenna side only shows solder joints). The header runs along one **long (22 mm) edge**, about 1.4 mm in. With the antenna side facing you and the header on the left, the pins read `VCC GND OUT RX TX` from top to bottom. Lay the ESP beside it chip side up, USB-C at the top, and VCC lines up with the ESP's 3V3 hole and TX with IO1 (see [the pinout picture](drawings/presence-pinout.png)). Needs 5 V; the UART is 3.3 V logic at 256000 baud. |
| Sensirion SCD40 module (TENSTAR), purple, 13.4 × 10.5 mm | air quality | AliExpress TENSTAR 02 store. 4-pin header supplied loose. Pins: `GND VCC SCL SDA`. Board accepts 2.4–5.5 V; run it on 3V3 so the I²C pull-ups stay at 3.3 V. |
| WS2812B 5050 RGB module (purple, 4 round pads) | both | AliExpress SZHJW store, 20 pcs. About 13 × 9 mm assumed; measure yours. Pads: 5V, GND, DIN, DOUT. |
| 1N4148 diode | both | in series with the LED's 5 V: drops it to about 4.3 V, so the ESP's 3.3 V data signal is a reliable "high" for the WS2812B. |
| Thin silicone wire (e.g. 28–30 AWG) | both | 3 LED wires; 2 radar power wires on the presence node. |
| USB-C cable + 12 V → 5 V USB-C buck converter | both | van house battery → 5 V. Never feed 12 V into the ESP or the radar. |
| Printed case: base + top cap + LED bridge | both | see [enclosure.md](enclosure.md). |
| VHB tape | both | the cases have flat bottoms; no screw ears. |

## Schematic

Both nodes: [`drawings/microsensor-schematic.png`](drawings/microsensor-schematic.png) (source: `drawings/microsensor-schematic.svg`, drawn by `cad/scripts/schematic.py`).

![Microsensor schematic](drawings/microsensor-schematic.png)

## ESP32-C3 SuperMini pinout

Two rows of 8 pins, 2.54 mm pitch, rows 15.24 mm apart. Counting from the USB-C end:

| # | Row A | Row B |
|---|---|---|
| 1 | 5V | IO5 |
| 2 | GND | IO6 |
| 3 | 3V3 | IO7 |
| 4 | IO4 | IO8 (strapping) |
| 5 | IO3 | IO9 (strapping, BOOT) |
| 6 | IO2 (strapping) | IO10 |
| 7 | IO1 | IO20 |
| 8 | IO0 | IO21 |

Clone boards vary, so **check the silkscreen on yours.**

The key trick: **5V · GND · 3V3 · IO4 · IO3** sit next to each other in row A. That's what lets both sensors solder straight on without a carrier board.

## Power

- The 12 V house battery feeds a 12 → 5 V USB-C buck converter, which feeds the ESP's USB-C.
- The ESP's **5V pin is the USB 5 V passed straight through**. It powers the radar and the LED.
- The ESP's onboard regulator gives **3V3**, which powers the SCD40.
- Peak current:
  - ESP Wi-Fi transmit: about 300 mA.
  - SCD40 during a measurement: about 200 mA.
  - LED at low brightness: under 20 mA.
- A 1 A USB supply is plenty.

## Factory reset

The cube has no reset button reachable from outside. Plug the node in 5 times in a row, each time unplugging it
within 5 s; the LED flashes yellow from the second time and 3 times white when the reset is done. With the cap
off, holding BOOT (GPIO9) for 10 s does the same. See [../firmware/README.md](../../firmware/microsensor/README.md#factory-reset).
