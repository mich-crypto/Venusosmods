# Micro sensors

Small, local-first sensors for the campervan. Each node is one ESP32-C3 SuperMini with **one** sensor soldered straight onto its header pins, in a small cube that glows. One firmware runs on both: it detects the sensor, sets itself up through its own Wi-Fi, and pairs with **Venus Mods** on the Venus OS Pi, which puts the values on the Venus OS D-Bus.

| Node | Sensor | What it does | LED |
|---|---|---|---|
| **Presence** | Hi-Link HLK-LD2410C 24 GHz mmWave radar | presence / intrusion alarm for the van alarm, distance and gate energy | armed and connected to Venus OS: red blip, then blue blip; intrusion: red strobe; otherwise off |
| **Air quality** | Sensirion SCD40 (TENSTAR module) | true NDIR CO₂, temperature, humidity | green < 800 ppm, orange 800–1200, red > 1200 (open a window) |

![Both cubes](../../hardware/microsensor/renders/pair.png)

## Where everything is

```
firmware/microsensor/    the unified Arduino firmware, its setup page, host tests and ready-made bin files
hardware/microsensor/    parts list, assembly, enclosure/printing, design notes, case CAD (cad/), drawings, renders
docs/microsensor/        this page, the spec list per sensor, the Venus OS integration
docs/protocols/microsensor.md   the contract between the sensor and the Pi
integrations/homey/      the Homey Pro app (optional: Homey also works without it, see docs/microsensor/homey.md)
hardware/microsensor/board/   the carrier PCB (12 V in, solder-it-yourself) and its bolted case
```

## Quick start

1. **Buy the parts:** see [docs/hardware.md](../../hardware/microsensor/hardware.md).
2. **Solder the stacks:** the sensor header goes straight through the ESP's row A holes. See [docs/assembly.md](../../hardware/microsensor/assembly.md).
   - Check the board orientation first.
   - Clip the radar's VCC and GND pins flush before soldering.
3. **Flash:** flash `firmware/microsensor/bin/FLASH-AT-0x0_microsensor_full.bin` at 0x0 over USB-C (esptool-js in Chrome/Edge).
   Then join the `microsensor-<ID>` Wi-Fi with a phone and pick the van's network. See [firmware/README.md](../../firmware/microsensor/README.md).
   After that, updates go over Wi-Fi (Venus Mods or GitHub).
4. **Print the cases:** see [docs/enclosure.md](../../hardware/microsensor/enclosure.md).
   - The top caps are translucent resin; the bases and LED bridges are white.
   - Each part is one watertight piece, with no walls under 0.95 mm.
5. **Add it in Venus Mods:** a "New micro sensor found" popup appears; press Add. See [docs/venus-os.md](venus-os.md).
6. **Optional, Homey Pro:** the sensors can also work in Homey (CO₂, temperature, humidity, presence), next to
   Venus OS: without an app (the sensor pushes to Homey's webhook, firmware 1.0.23+) or with the Homey app.
   See [homey.md](homey.md).

All values, settings, LED states and defaults: [docs/specs.md](specs.md).

## Status

| Item | Status |
|---|---|
| Firmware | Compiles (esp32 core 4.0), host tests pass. Not yet flashed on hardware. |
| ESPHome configs (legacy) | Pass `esphome config` (ESPHome 2026.11.2). Replaced by the firmware. |
| Case STLs | Revised after JLC3DP's DFM review (wall thickness and connections). |
| Things to measure when the parts arrive | SuperMini pin order and row orientation; radar header edge distance (1.5 mm assumed); SCD40 header edge (1.3 mm assumed); WS2812B board size (13 × 9 mm assumed). See [docs/assembly.md](../../hardware/microsensor/assembly.md#check-when-the-parts-arrive). |
