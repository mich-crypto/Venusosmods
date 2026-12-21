# Assembly: sensor straight onto the ESP header

Each sensor's header is soldered **through the ESP32-C3's row A holes**. There's no carrier board and no jumper wires for the signals. The 2.5 mm plastic strip of the header is the spacer between the two boards. The sensor hangs out past the side of the ESP, clear of the ESP's chip antenna.

Technical drawings of both stacks are in [`drawings/sensor-stacks.html`](drawings/sensor-stacks.html). Open it in a browser.

## 0. Orientation check (do this first)

Hold the ESP **chip side up, USB-C pointing left**.

- **If the 5V · GND · 3V3 row is the one furthest from you:** the sensor goes on the **top** side (as drawn).
- **If it's the row nearest you:** solder the sensor onto the ESP's **underside** and mount the ESP chip side down. The sensor still faces up and still hangs outward, so nothing else changes.

## 1. Presence node: ESP32-C3 + LD2410C

![Presence node pinout](drawings/presence-pinout.png)

The radar's header sits on **ESP row A pins 3–7**, clear of the USB end:

| ESP row A | Radar pin | How |
|---|---|---|
| 1 · 5V | VCC | short wire from the radar's top-side VCC solder joint |
| 2 · GND | GND | short wire from the radar's top-side GND solder joint |
| 3 · 3V3 | (VCC pin) | **clipped flush with the plastic**, so the hole stays empty |
| 4 · IO4 | (GND pin) | **clipped flush with the plastic**, so the hole stays empty |
| 5 · IO3 | OUT | soldered through: optional instant-presence input |
| 6 · IO2 | RX | soldered through: ESP UART TX |
| 7 · IO1 | TX | soldered through: ESP UART RX |

Steps:

1. **Clip VCC and GND** flush with the header's plastic strip. If they're longer, they can touch the 3V3 and IO4 holes.
2. **Seat the radar:** push OUT, RX and TX through ESP holes 5, 6 and 7 until the plastic sits flat on the ESP. Solder underneath.
3. **Wire power:** solder short wires from the radar's VCC and GND joints (antenna side) to the ESP's 5V and GND holes.
4. **Trim** the pin tails under the ESP to about 2 mm. They press into the slotted rail in the case.
5. **LED:**
   - 5V: through a **1N4148** to the 5V hole/wire.
   - GND: to GND.
   - DIN: to **IO7** (row B, pin 3).
   - DOUT: leave empty.

Firmware: radar TX → GPIO1 (ESP RX), radar RX ← GPIO2 (ESP TX); the OUT pin is on GPIO3.

## 2. Air-quality node: ESP32-C3 + SCD40

The SCD40's 4 pins line up exactly with **ESP row A pins 2–5**:

| ESP row A | SCD40 |
|---|---|
| 1 · 5V | free: used for the LED's 5 V |
| 2 · GND | GND |
| 3 · 3V3 | VCC |
| 4 · IO4 | SCL |
| 5 · IO3 | SDA |

Steps:

1. **Fit the header to the SCD40:** put the loose header through the SCD40 from below, with the **plastic underneath and the long pins pointing down**. Solder on top.
2. **Seat it on the ESP:** push the long pins through ESP holes 2–5 until the plastic sits flat on the ESP. Solder underneath, then trim the tails to about 2 mm.
3. **LED:**
   - 5V: through a **1N4148** from the pin-1 (5V) hole.
   - GND: to the pin-2 tail.
   - DIN: to **IO1**.
   - DOUT: leave empty.
   - Glue the LED board into the pocket on the white LED bridge, LED facing up.

Firmware: SDA GPIO3, SCL GPIO4. The SCD40 sits next to the warm ESP, so set "Temperature offset" on the setup page against a reference thermometer (default 4.0 °C).

## 3. Into the case

1. **Seat the stack:** press the stack onto the two rails until the row A tails click into the slot.
2. **Fit the LED bridge:** drop the white LED bridge onto its two ledges. The LED wires go through the notch at the edge of the bridge.
3. **Close it:** push the top cap on. Posts inside the cap press on the ESP's bare edge and on the USB-C socket, so the stack can't lift.

## Check when the parts arrive

Checked from photos of the delivered parts (21 Dec 2026):

- **SuperMini:** pin order matches the table in [hardware.md](hardware.md). The underside has no parts, so it sits flat on the rails.
- **LD2410C:** the header is on a long edge, about 1.4 mm from it, in the order that fits ESP holes 3–7 with both boards face up. Pinout picture: [`drawings/presence-pinout.png`](drawings/presence-pinout.png).

Still to measure with calipers:

- **SuperMini:** the 15.24 mm row spacing.
- **LD2410C:** from the pin centres to the far edge of the radar. Under about 15.3 mm fits the case; about 14.5 mm is expected.
- **SCD40:** which edge the header goes on (10.5 or 13.4 mm side); header row about 1.3 mm from the edge.
- **WS2812B board:** about 13 × 9 × 1.6 mm, LED centred.
- **Rail slot:** 1.0 mm wide. If the tails are loose or tight, change it in `cad/scripts/cube.py` and regenerate.
