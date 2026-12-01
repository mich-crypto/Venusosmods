# Venus OS mods for the camper van

Everything in the van in one place: the gas bottle, the water tanks, the fridge, the Truma heater, the 12 V system
and the Victron devices, in **Venus OS**, on **VRM**, on a **dashboard** that hangs in the van, and with
**Telegram** alerts on your phone.

![Dashboard](docs/android-dashboard/dashboard-landscape.png)

## Three parts

| | Part | What it does | Runs on |
|---|---|---|---|
| 1 | **[Venus OS mods](docs/venus-os-mods/README.md)** | Brings the Mopeka gas sensor, the fridge, the I/O extension and Starlink into Venus OS as normal Victron devices; the **mods page** (set-up, settings, calibration, updates) and the **dashboard** | Raspberry Pi with Venus OS |
| 2 | **[I/O extension](docs/io-extension/README.md)** | An ESP32 board that replaces the LT 100 panel: fresh and grey water, the EBL 12 V system, the Truma heater (LIN), outputs, inputs, room climate, tilt | In the van, at the EBL |
| 3 | **[Android dashboard](docs/android-dashboard/README.md)** | The **Van Display** app: a phone that shows only the dashboard, sleeps at night, keeps its battery healthy and works as an **alarm camera** | A phone on the wall |

**How they work together:** the Pi is the centre. The I/O extension and the Bluetooth sensors report to it, Venus OS
turns them into Victron devices, and the phone (or any browser) shows and controls everything through the Pi.
Diagram, data flow, updates and "what do I need for what": **[docs/OVERVIEW.md](docs/OVERVIEW.md)**.

## Quick start

1. **Venus OS mods**: open an SSH session to the Pi as `root` and paste

   ```sh
   wget -qO- https://raw.githubusercontent.com/mich-crypto/Venusosmods/master/get.sh | sh
   ```

   It prints the address of the mods page and a 6-digit **PIN**. Open the address on your phone, press **Unlock** and
   follow the setup guide. Run it again (or use the Update tab) to update; your settings are kept.
2. **I/O extension** (optional): build or order the board, flash the firmware in the browser, add it on the mods page:
   [I/O extension](docs/io-extension/README.md).
3. **Android dashboard** (optional): factory reset a phone, tap the first screen 6 times, scan the QR code:
   [set-up guide (PDF)](docs/android-dashboard/Van-Display-Setup-Guide.pdf).

## Documentation

| Part | Start here | More |
|---|---|---|
| Venus OS mods | [README](docs/venus-os-mods/README.md) | [Step-by-step guide](docs/venus-os-mods/GUIDE.md) · [printable PDF](docs/venus-os-mods/Venus-OS-Mods-Guide.pdf) |
| I/O extension | [README](docs/io-extension/README.md) | [Board](docs/io-extension/io-board.md) · [schematic](docs/io-extension/io-board-schematic.md) · [wiring](docs/io-extension/wiring.md) · [calibration](docs/io-extension/calibration.md) · [Truma](docs/io-extension/truma.md) · [firmware](firmware/io_board/README.md) · [KiCad](hardware/io-board/README.md) |
| Android dashboard | [README](docs/android-dashboard/README.md) | [Set-up guide (PDF)](docs/android-dashboard/Van-Display-Setup-Guide.pdf) · [QR code](docs/android-dashboard/VanDisplay-setup-QR.png) |
| All together | [Overview](docs/OVERVIEW.md) | [Architecture, HTTP API, tests](docs/ARCHITECTURE.md) · [Changelog](CHANGELOG.md) |

## Repository

```
data/                  Venus OS mods: copied to /data on the Pi (drivers, mods page, dashboard, services)
firmware/              I/O extension: the Arduino sketch (io_board/) and ready-made firmware files (bin/)
hardware/io-board/     I/O extension: KiCad project, fabrication files, design review
android/               Android dashboard: the Van Display app, and release/ (signed app, QR code, latest.json)
docs/                  documentation, one folder per part, plus OVERVIEW.md and ARCHITECTURE.md
tools/                 tank tables, QR code, PDF builders, link checker
tests/                 unit tests, D-Bus integration test, browser test
```

Tests: `python3 -m unittest discover tests` (more in [ARCHITECTURE.md](docs/ARCHITECTURE.md#tests)).
