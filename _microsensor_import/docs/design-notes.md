# Design notes and history

How the design got here, so the reasons aren't lost.

1. **Started as one node:** ESP32-C3 + LD2410C + SCD40 + LED in a two-chamber 66 × 40 × 31.4 mm box, with Dupont jumpers between the modules (handover "v4").
2. **Split into one sensor per ESP.**
   - The SCD40 no longer shares a box with the radar.
   - Each stack is tiny and needs no wiring harness.
3. **Sensor soldered straight onto the ESP header**, no Dupont plugs. This works because `5V GND 3V3 IO4 IO3` are next to each other in row A:
   - The SCD40's `GND VCC SCL SDA` fits pins 2–5 exactly.
   - The radar's `VCC GND OUT RX TX` fits pins 1–5. But the radar then hung 3.5 mm past the USB end, which clashed with the plug and needed a stepped case wall.
4. **Radar moved to pins 3–7.**
   - The radar no longer hangs past the USB end, so any USB-C plug fits.
   - It still hangs about 1 mm past the far end, which is harmless.
   - Cost: VCC and GND are clipped and wired with two short wires.
   - OUT, RX and TX solder through and hold the radar.
5. **Cases:**
   - First attempt: plain boxes.
   - Then rounded cubes in the AirCube style, with the LED glowing through the top cap.
   - LED: started as a 5 mm PL9823, glued in the wall. Now a WS2812B module on a drop-in bridge, aimed at a cover that's thicker over the LED, for an even glow.
6. **JLC DFM review** flagged two problems, both fixed:
   - A vent slot through a rounded corner left a 0.13 mm sliver.
   - The cap lip was attached only through the posts.

   Since then every part is checked by ray-casting the whole surface for thickness and for being a single connected solid.

## Rules of thumb used

- **Walls:** ≥ 1.0 mm (JLC SLA minimum 0.8 mm, 1.5 mm optimal). Keep vent slots out of rounded corners.
- **Radar view:** nothing metal or PCB above the radar antenna. The radar sees through 1–2 mm of plastic without trouble.
- **Wi-Fi power:** `output_power: 8.5dB` cuts self-heating next to the SCD40 and RF trouble inside the small case.
- **LED data level:** a WS2812B on a full 5 V wants about 3.5 V for a data "high". The ESP gives 3.3 V, so a diode drops the LED supply to about 4.3 V.
