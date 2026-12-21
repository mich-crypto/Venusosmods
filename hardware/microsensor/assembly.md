# Assembly: sensor straight onto the ESP header

Each sensor's header is soldered **through the ESP32-C3's row A holes**. There's no carrier board and no jumper wires for the signals. The 2.5 mm plastic strip of the header is the spacer between the two boards. The sensor hangs out past the side of the ESP, clear of the ESP's chip antenna.

Technical drawings of both stacks are in [`drawings/sensor-stacks.html`](drawings/sensor-stacks.html). Open it in a browser.

## 0. Orientation check (do this first)

Hold the ESP **chip side up, USB-C pointing left**.

- **If the 5V · GND · 3V3 row is the one furthest from you:** the sensor goes on the **top** side (as drawn).
- **If it's the row nearest you:** solder the sensor onto the ESP's **underside** and mount the ESP chip side down. The sensor still faces up and still hangs outward, so nothing else changes.

## 1. Presence node: ESP32-C3 + LD2410C

![Presence node pinout](drawings/presence-pinout.png)

The holes are named here as they're **printed on the SuperMini**. Row A, from the USB-C end: `5V G 3.3 4 3 2 1 0`. The radar's header sits on holes **3.3 to 1**, clear of the USB end:

| ESP hole (printed) | Radar pin | How |
|---|---|---|
| 5V | VCC | short wire from the radar's top-side VCC solder joint |
| G | GND | short wire from the radar's top-side GND solder joint |
| 3.3 | (VCC pin) | **clipped flush with the plastic**, so the hole stays empty |
| 4 | (GND pin) | **clipped flush with the plastic**, so the hole stays empty |
| 3 | OUT | soldered through: optional instant-presence input (GPIO3) |
| 2 | RX | soldered through: ESP UART TX (GPIO2) |
| 1 | TX | soldered through: ESP UART RX (GPIO1) |

Steps:

1. **Clip VCC and GND** flush with the header's plastic strip. If they're longer, they can touch the 3.3 and 4 holes.
2. **Seat the radar:** push OUT, RX and TX through the ESP holes printed **3, 2 and 1** until the plastic sits flat on the ESP. Solder underneath.
3. **Wire power:** solder short wires from the radar's VCC and GND joints (antenna side) to the ESP's **5V** and **G** holes.
4. **Trim** the pin tails under the ESP to about 2 mm. They press into the slotted rail in the case.
5. **LED:**
   - 5V: through a **1N4148** to the 5V hole/wire, band towards the LED. No diode: take the **3.3 V** pad
     on the ESP's underside instead (a little dimmer; never 5 V straight, the 3.3 V data is then too low).
   - GND: to GND.
   - DIN: to the hole printed **7** (the other row, third from the USB end).
   - DOUT: leave empty.

Firmware: radar TX → GPIO1 (ESP RX), radar RX ← GPIO2 (ESP TX); the OUT pin is on GPIO3.

## 2. Air-quality node: ESP32-C3 + SCD40

The SCD40's 4 pins line up exactly with the ESP holes printed **G, 3.3, 4 and 3**:

| ESP hole (printed) | SCD40 |
|---|---|
| 5V | free: used for the LED's 5 V |
| G | GND |
| 3.3 | VCC |
| 4 | SCL (GPIO4) |
| 3 | SDA (GPIO3) |

Steps:

1. **Fit the header to the SCD40:** put the loose header through the SCD40 from below, with the **plastic underneath and the long pins pointing down**. Solder on top.
2. **Seat it on the ESP:** push the long pins through the ESP holes printed G, 3.3, 4 and 3 until the plastic sits flat on the ESP. Solder underneath, then trim the tails to about 2 mm.
3. **LED:**
   - 5V: through a **1N4148** from the **5V** hole, band towards the LED. No diode: the SCD40's **3.3** pin
     tail under the ESP instead (a little dimmer).
   - GND: to the **G** tail.
   - DIN: to the hole printed **7** (the other row, third from the USB end), as on the presence node.
     Firmware 1.0.13 and older drive the hole printed 1 instead.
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
