# microsensor

Small, local-first sensors for the campervan. Each node is one ESP32-C3 SuperMini with **one** sensor soldered straight onto its header pins, in a small cube that glows. One firmware runs on both: it detects the sensor, sets itself up through its own Wi-Fi, and pairs with **Venus Mods** on the Venus OS Pi, which puts the values on the Venus OS D-Bus.

| Node | Sensor | What it does | LED |
|---|---|---|---|
| **Presence** | Hi-Link HLK-LD2410C 24 GHz mmWave radar | presence / intrusion alarm for the van alarm, distance and gate energy | off when disarmed; armed: red flash alternating with blue (connected to Venus Mods); intrusion: red strobe |
| **Air quality** | Sensirion SCD40 (TENSTAR module) | true NDIR CO₂, temperature, humidity | green < 800 ppm, orange 800–1200, red > 1200 (open a window) |

![Both cubes](renders/pair.png)

## Repo layout

```
firmware/     the unified Arduino firmware, its setup page, tests and ready-made bin files
legacy/       the earlier ESPHome configs (MQTT), no longer maintained
docs/         spec list per sensor, hardware, assembly, enclosure/printing, Venus OS integration, design notes
cad/stl/      print files (base, top cap, LED bridge for each node)
cad/scripts/  Python generator for the cases (manifold3d + trimesh) and the 3D-viewer builder
drawings/     technical drawings of the sensor-on-ESP stacks + interactive 3D viewer (open in a browser)
renders/      preview renders
```

## Quick start

1. **Buy the parts:** see [docs/hardware.md](docs/hardware.md).
2. **Solder the stacks:** the sensor header goes straight through the ESP's row A holes. See [docs/assembly.md](docs/assembly.md).
   - Check the board orientation first.
   - Clip the radar's VCC and GND pins flush before soldering.
3. **Flash:** flash `firmware/bin/FLASH-AT-0x0_microsensor_full.bin` at 0x0 over USB-C (esptool-js in Chrome/Edge).
   Then join the `microsensor-<ID>` Wi-Fi with a phone and pick the van's network. See [firmware/README.md](firmware/README.md).
   After that, updates go over Wi-Fi (Venus Mods or GitHub).
4. **Print the cases:** see [docs/enclosure.md](docs/enclosure.md).
   - The top caps are translucent resin; the bases and LED bridges are white.
   - Each part is one watertight piece, with no walls under 0.95 mm.
5. **Add it in Venus Mods:** a "New micro sensor found" popup appears; press Add. See [docs/venus-os.md](docs/venus-os.md).

All values, settings, LED states and defaults: [docs/specs.md](docs/specs.md).

## Status

| Item | Status |
|---|---|
| Firmware | Compiles (esp32 core 4.0), host tests pass. Not yet flashed on hardware. |
| ESPHome configs (legacy) | Pass `esphome config` (ESPHome 2026.11.2). Replaced by the firmware. |
| Case STLs | Revised after JLC3DP's DFM review (wall thickness and connections). |
| Things to measure when the parts arrive | SuperMini pin order and row orientation; radar header edge distance (1.5 mm assumed); SCD40 header edge (1.3 mm assumed); WS2812B board size (13 × 9 mm assumed). See [docs/assembly.md](docs/assembly.md#check-when-the-parts-arrive). |
