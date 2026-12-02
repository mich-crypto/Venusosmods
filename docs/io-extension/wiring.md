# Sensors of the I/O extension

The I/O extension is the I/O board ([io-board.md](io-board.md)): connectors, pins and wire
colours are there. This page is about the sensors at the tanks: which to buy, how to check and
mount them. (The earlier hand-wired ESP32 build with a buck converter and a junction box has been
replaced by the board.)

## Pressure sensor: 0–3.3 V output (e.g. QDY30A 0–3.3 V)

The board reads a 3-wire voltage sensor with **5 V supply and 0–3.3 V output** on ST2, through
the existing fresh water cable ([fresh-water-wiring.md](fresh-water-wiring.md)). The QDY30A
datasheet is saved in [datasheets/](datasheets/QDY30A-water-level-transmitter.png).

```
 QDY30A                       board (ST2)
 red    (V+)  ─── brown ───── +5 V (50 mA polyfuse)
 green  (V-)  ─── green ───── GND
 yellow (out) ─── yellow ──── 10 kΩ ──┬── 100 nF ── GND
                                      ├── 1 MΩ ──── GND
                                      └── GPIO4
```
Firmware (`firmware/io_board/config.h`): `DIVIDER_RATIO 1.01f` (the 10 k / 1 M), `SIGNAL_AT_ZERO 0.0f`,
`SIGNAL_AT_FULL 3.3f`, `SENSOR_RANGE_MM 2000.0f` (the 2 m version), `SIGNAL_FAULT_HIGH 3.05f`.
Only change `SENSOR_RANGE_MM` if yours is not 2 m.

* **Test before connecting:** power the sensor alone (5 V) and measure yellow to green with a
  multimeter: about 0 V in air, rising by about 0.165 V per 10 cm when you lower it into a bucket
  or a pipe filled with water.
* **Why 10 kΩ:** a fault in the sensor could push the output towards its 5 V supply, above what
  the pin takes; the 10 kΩ limits the current. With the 1 MΩ pull-down it reads about 1 % low,
  which `DIVIDER_RATIO` and the calibration cancel out.
* **Resolution:** the ESP32 reads up to about 3.1 V, i.e. about 1.88 m of water with the 2 m
  sensor. A van tank of 30–50 cm uses a quarter of the range: about 0.6 mm of water per mV, which
  the firmware's median filter handles well. The datasheet's ±2 % F.S. zero drift (±40 mm) is
  long-term drift: run `zero` on an empty tank once or twice a year.
* **No broken-wire detection:** 0 V means "empty" and also "wire broken"; the 1 MΩ pull-down makes
  a broken signal wire read as empty instead of random values.
* **Vent tube:** the cable has a breather capillary. Keep its end open to air and dry (a small dry
  box at the tank, see [fresh-water-wiring.md](fresh-water-wiring.md)).

## Water temperature probe (DS18B20)

One waterproof DS18B20 at the tank, on ST2 (grey wire: data, white: +3.3 V, green: GND); the
4.7 kΩ pull-up is on the board. Temperature 2 in Venus OS is the SHT40 on the board (room climate).

* **Name:** press **Rename** on the board's page (Fresh water tab), or `name 1 Tank water`.
* **Drinking water:** the common "waterproof stainless" probes are not certified for potable water.
  Either buy one with a documented food-grade sleeve and cable, or put the probe in a dry pocket on
  the **outside** of the tank wall (clamped with thermal paste and insulated). That measures the
  water through the wall, a little slower, without touching it.

## Grey water tank (rod sender, 5-wire plug)

Most grey tanks have a rod sender: a common rod plus up to 4 level rods (¼, ½, ¾, full), on a
5-pin plug, which goes into ST3 where the LT 100 had it.

* **The van's tank display must not be connected as well:** the board drives the rods itself.
* **Finding the pins:** with the old display still connected and on, measure each pin to van
  ground: the one with 12 V all the time is the common. Then unplug the display and measure
  resistance (Ω) from the common to each other pin with the tank about half full: the wet rods
  show a value (a few kΩ up to ~50 kΩ), the dry ones nothing (OL). The lowest rod is wet first.
* **How it reads:** every 5 s the common rod gets 3.3 V through 1 kΩ for a few ms; each level rod
  reads about 3.2 V wet, 0 V dry (100 kΩ to GND, 10 kΩ + 100 nF to the pin). Then the current runs
  the other way for the same time, so the rods don't corrode the way they do with a display's
  constant 12 V. In between no current flows. A rod changes only after 3 equal readings in a row
  (15 s), so sloshing while driving doesn't make it jump.
* **Check it:** `grey` in the board's console (System tab) or the Grey water tab lists each rod's
  voltage and wet or dry. Threshold: `grey threshold 1200` (mV, kept after a restart).
* **Venus OS:** *Water → Settings → Grey water tank* on the Mods page (or `grey_tank = yes` in
  config.ini). The tank shows up as *waste water* with the level of the highest wet rod (equal
  steps, or your own with `grey_levels`), litres if you give the tank size, and an alarm when it is
  full (`grey_alarm_pct`, default 100 = the top rod is wet).
* A wet rod above a dry one shows as a fault: a dirty rod (grease, hair) or a broken wire. The
  level then follows the highest wet rod.

## Choosing and mounting the pressure sensor

* **Range:** pick one just above the tank height, e.g. 0–1 m H₂O (0–10 kPa) for a 40 cm tank. A
  0–5 m sensor would only use 8 % of its range, so you lose resolution. A 2 m sensor still works well.
* **Vented (gauge) sensor:** the cable has a small vent tube. Keep its end open to air and dry.
  Don't seal it with the cable gland.
* **Position:** flat on the bottom, as close to the **middle** of the tank as you can. On a slope
  the level at the centre hardly changes.
* **Drinking water:** stainless (316) body and a food-safe (e.g. FDA/KTW certified) cable, or mount
  the sensor outside the tank in a T-piece on the drain at the lowest point.
* **Through the lid:** most installs lower the probe through a cable gland (PG9/PG11) in the tank's
  inspection lid, so no new hole below the water line.

## Testing on a dev board

For testing without the I/O board, the same firmware runs on an ESP32-S3 dev board (DevKitC or clone):
`FLASH-AT-0x0_devboard_full.bin` / `WEBPAGE-UPDATE-ONLY_devboard.bin` in `firmware/bin`, or
`BOARD_DEVKIT 1` in `firmware/io_board/config.h`. It uses only these pins:

| What | GPIO | Wiring |
|---|---|---|
| Pressure sensor (QDY30A 0–3.3 V) | 4 | yellow → 10 kΩ → GPIO4, 100 nF and 1 MΩ from GPIO4 to GND; red to 5 V, green to GND |
| Temperature probe 1 / 2 (DS18B20) | 5 / 6 | data to the pin, 4.7 kΩ from the pin to 3V3; red to 3V3, black to GND |
| Grey rods: common / level 1–4 | 9 / 1, 2, 7, 8 | straight to the pins, no resistors (the ESP32's own pulls); the van's display unplugged |
| Truma LIN: RXD / TXD | 17 / 18 | a TJA1020 or TJA1021 module: RXD → 17, TXD → 18, SLP/EN → 3V3, LIN → RJ12 pin 3, GND → RJ12 pin 5 and ESP32 GND, VBAT → 12 V. No 1 kΩ master pull-up (the board is a slave). |
| Status LED | 48 | on the dev board (v1.1 boards have it on GPIO38: change `PIN_LED` in `pins.h`) |

Power the pressure sensor from a 5 V supply (not the ESP32's 3V3). The grey threshold on the dev
board is 400 mV (`grey threshold <mV>`), as with firmware 4.x. Truma: see [truma.md](truma.md)
("The LIN part") for the steps at the heater.
