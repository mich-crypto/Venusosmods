# microsensor

Small, local-first sensors for the campervan. Each node is one ESP32-C3 SuperMini with **one** sensor soldered straight onto its header pins, in a small cube that glows. They run ESPHome and publish over Wi-Fi/MQTT to Venus OS (Victron, Raspberry Pi).

| Node | Sensor | What it does | LED |
|---|---|---|---|
| **Presence** | Hi-Link HLK-LD2410C 24 GHz mmWave radar | presence / intrusion alarm, distance and gate energy | blue when the alarm is armed, red on intrusion |
| **Air quality** | Sensirion SCD40 (TENSTAR module) | true NDIR CO₂, temperature, humidity | green < 800 ppm, yellow 800–1200, red > 1200 |

![Both cubes](renders/pair.png)

## Repo layout

```
esphome/      ESPHome configs for both nodes (+ secrets.example.yaml)
docs/         hardware, assembly, enclosure/printing, Venus OS integration, design notes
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
3. **Flash:** copy `esphome/secrets.example.yaml` to `esphome/secrets.yaml`, then flash once over USB-C:
   ```
   esphome run esphome/presence-node.yaml
   esphome run esphome/air-quality-node.yaml
   ```
   After that, updates go over Wi-Fi.
4. **Print the cases:** see [docs/enclosure.md](docs/enclosure.md).
   - The top caps are translucent resin; the bases and LED bridges are white.
   - Each part is one watertight piece, with no walls under 0.95 mm.
5. **Connect to Venus OS:** see [docs/venus-os.md](docs/venus-os.md).

## Status

| Item | Status |
|---|---|
| ESPHome configs | Pass `esphome config` (ESPHome 2026.11.2). Not yet compiled or flashed on hardware. |
| Case STLs | Revised after JLC3DP's DFM review (wall thickness and connections). |
| Things to measure when the parts arrive | SuperMini pin order and row orientation; radar header edge distance (1.5 mm assumed); SCD40 header edge (1.3 mm assumed); WS2812B board size (13 × 9 mm assumed). See [docs/assembly.md](docs/assembly.md#check-when-the-parts-arrive). |
