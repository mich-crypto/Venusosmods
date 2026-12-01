# Venus OS mods: tank sensors and fridge for the camper van

Drivers that make devices Venus OS does not support show up as normal tanks
and temperature sensors in the Remote Console, on VRM, and on D-Bus (and so
on Modbus-TCP/MQTT):

| Device | D-Bus service(s) | Shown as |
|---|---|---|
| Mopeka Check **Standard / XL** (original, not Pro) | `com.victronenergy.tank.mopeka_standard` | LPG tank |
| **I/O extension** (the I/O board, `hardware/io-board`, firmware 5.1): fresh water (pressure sensor), grey tank rods, water temperature, Truma heater; 12 V system (EBL 119), Output 1/2, USB socket, inputs 1–3, room climate, tilt | `com.victronenergy.tank.esp32_hydro`, `.tank.esp32_hydro_grey`, `.temperature.esp32_hydro_temp`, `.switch.io_board`, `.digitalinput.io_board_*`, `.temperature.io_board_climate` (+ alarms, Truma switch) | tanks, temperatures, switch pane, alarms |
| 12 V compressor **fridge** with the Alpicool Bluetooth controller (confirmed with a Hyckes dual-zone fridge) | `com.victronenergy.temperature.fridge_zone1` / `_zone2` | fridge / freezer temperature |

## Install (one command)

Open an SSH session to the Pi as `root` (the Termius app on an iPad works) and paste:

```sh
wget -qO- https://raw.githubusercontent.com/mich-crypto/Venusosmods/master/get.sh | sh
```

It downloads the mods, checks the Pi, switches on the **settings page** and prints its address and
6-digit PIN. Open that address on your phone, press **Unlock** and follow the **setup guide**: it finds your
gas sensor, fridge and I/O extension over Bluetooth, adds them to Venus OS and tells you where to find them.
Run the same command again any time to update; your settings are kept.

### Dashboard for the phone

Open `http://<pi-address>:8088/dashboard` (or `/d`); the settings page has a **Dashboard** link at the top. Made for a phone
hanging in landscape (Redmi Note 10 Pro: 873 x 393), styled like the Venus OS display. Always on the left: battery,
charging current per source (solar, alternator, shore), inside, outside and fridge temperature, Starlink connection.

* **Home**: Truma with shortcuts (heating, Comfort, Night, Dishes = hot water eco), 230 V sockets on/off, health (warnings), the three tanks
* **Energy**: MultiPlus mode (On / Charger only / Inverter only / Off) and shore current limit, SmartSolar and
  Orion XS on/off (when Venus OS can switch them), JK BMS; tap it for every cell and value the BMS reports
* **Levels**: fresh, grey and LPG, and the temperatures
* **Heater**: a dial you turn with a finger, heating, hot water, fan, shortcuts (Comfort, Night, Warm up, Frost, Dishes, All off)
* **Fridge**: both zones with set points, power and eco
* **Switches**: I/O board outputs (12 V system, Output 1/2, USB = phone charging), every on/off switch of the
  Venus OS switch pane (relays, GX IO, smart switches), and the **alarm camera**: armed, the phone's front camera
  sends a photo to Telegram on movement; *Take photo* shows the van now (also over Tailscale)
* **Venus OS**: opens the full Venus OS screen; **Night**: black screen, a tap wakes it (nothing is switched)

Controls need the mods page PIN once (remembered on the phone). Switching something off that stops charging
or power asks first. Only these controls can be written (`/api/dashboard_set`), nothing else on D-Bus.
To try it without the van: `web/dashboard.html?demo`.

As a fixed display: the **Van Display** Android app makes a phone show only the dashboard, full screen, black at
night, battery kept at 40–80 % via the I/O board's USB socket, updates from GitHub: [docs/DISPLAY.md](docs/DISPLAY.md).

![Dashboard](docs/dashboard-landscape.png)

More: the [step-by-step guide](docs/GUIDE.md) (building the I/O extension, wiring, manual setup), also as a
printable **[PDF](docs/Venus-OS-Mods-Guide.pdf)**.

## Layout

```
data/                              -> copied to /data on the Pi
  shared_drivers/
    venus_service.py               shared layer: VenusDevice, TankDevice, TemperatureDevice, BleDriver
    ble_scanner.py                 passive BLE listener via BlueZ D-Bus (GLib loop, no bleak)
    ble_gatt.py                    BLE GATT client via BlueZ D-Bus (for the fridge)
    mopeka_std_parser.py           decoder: Mopeka Standard advertisements
    esp32_hydro_protocol.py        decoder: ESP32 advertisement (shared spec with the firmware)
    alpicool_protocol.py           decoder: fridge frames
    mopeka_venus.py                driver: Mopeka  -> tank
    esp32_hydro_tank.py            driver: ESP32   -> tank (+ temperature), Bluetooth check-in (Wi-Fi mode, firmware version)
    io_board.py                    driver: I/O board -> switch pane (12 V, outputs, USB), inputs, climate, tilt
    esp32_wifi_link.py             the I/O extension link over Wi-Fi instead of Bluetooth (status, commands, firmware)
    truma_heater.py                Truma Combi through the I/O extension: Venus OS services, commands, codes, frost guard
    fridge_venus.py                driver: fridge  -> temperature per zone
    web_ui.py + web/index.html     settings page on port 8088: setup guide, calibration popups, drivers, dbus-serialbattery
    web/dashboard.html             phone dashboard on /dashboard (landscape): battery, charging, tanks, Truma, MultiPlus, switches, Starlink
    devices.py                     recognises Mopeka / fridge / ESP32 I/O extensions in a Bluetooth scan
    rawlog.py                      rolling log of the raw sensor bytes (shown on the Debug tab)
    starlink_hub.py                polls the dish, ping, speed tests, WAN IP, Telegram sending
    notifier.py                    Telegram notifications: battery, alarms, geofence, frost, Orion XS
    netmon.py                      energy, data use, outage and test bookkeeping (JSON store)
    starlink.py                    Starlink dish status (gRPC-web, hand-made protobuf reader)
    battery_debug.py               battery history for the graphs (cells, current, temperatures)
    camera_store.py                alarm camera photos from the display phone, armed switch, "Take photo"
    config_tools.py                config.ini parsing, validation and safe writing for the page
    diagnostics/
      test_venus_compatibility.py  read-only pre-flight check, PASS/WARN/FAIL, optional BLE scan
      fridge_probe.py              does my fridge speak the supported protocol?
      starlink_probe.py            does the Starlink dish answer, and do we understand it?
    config.ini.example
    install.sh / uninstall.sh
  etc/init.d/<service>/run         daemontools services (+ log/run)
firmware/io_board/                 Arduino sketch for the I/O board (firmware 5.1, one tab per device)
firmware/bin/                      ready-made firmware for the browser flasher and the page's update
tools/tank_table.py                height->litres table from tank dimensions
tools/display_qr.py                set-up QR code for the Van Display app
android/                           Van Display app (dedicated phone for the dashboard), built by .github/workflows/display-app.yml
tools/tank_wheelarch.py            filling chart of the wheel-arch tank (docs/tank/tank-drawing.jpg)
docs/                              guide, wiring, calibration, ARCHITECTURE.md (components, HTTP API), DISPLAY.md
tests/                             unit tests + D-Bus integration test with simulated sensors
```

The layers are separate. Parsers (pure Python, no D-Bus) turn bytes into
readings. Devices publish one Victron D-Bus service each. Drivers connect
the two, one process per sensor. A new sensor type needs a parser and a
small driver; everything else is shared.

## Design decisions and review points

| Topic | How it is handled |
|---|---|
| Mopeka Standard | `mopeka-iot-ble` only decodes the Pro series. The Standard (company id 0x000D) decoder is a port of ESPHome's `mopeka_std_check`. |
| asyncio vs GLib | No bleak. BlueZ publishes advertisements and GATT on the system D-Bus, so everything runs in the GLib loop vedbus needs. No threads, no `pip install`, survives Venus OS updates. |
| Units | Config in litres. D-Bus `/Capacity` and `/Remaining` in m³ (60 L → 0.06), `/Level` in %. |
| Fluid types | Victron enum: 0 fuel, 1 fresh water, 2 waste water, 5 black water, 8 LPG, 11 raw water. |
| Metadata | velib_python `add_mandatory_paths` (Mgmt/*, DeviceInstance, ProductId, ProductName, Connected...), `/CustomName`, `/Status`. Each service is registered only after all its paths exist (`register=False` + `register()`). |
| Device instance | Stored in localsettings `/Settings/Devices/<id>/ClassAndVrmInstance`, which also resolves clashes. Stable across reboots, changeable in the GUI. |
| Several services | Each service has its own private D-Bus connection (vedbus object paths are per connection) and a unique, stable name from config. |
| velib path | Searched in `ext/velib_python`, `dbus-systemcalc-py` and `/opt/victronenergy/*/ext/velib_python`. The diagnostics report which one is used. |
| Sensor health | Per-device last-seen time. After `timeout`: `/Connected` = 0, `/Status` = disconnected, values set to invalid. Recovers on the next valid reading. Sensor faults show as `/Status` error, never as "empty". |
| Temperature | The tank `/Temperature` path is documented for Mopeka only, so the ESP32 water temperature is optionally also published as its own `com.victronenergy.temperature` service. DS18B20: CRC is checked, 85 °C power-on values are rejected, and the value is dropped after 3 bad reads. |
| Shutdown | SIGTERM (`svc -d`) is handled: the fridge connection is closed cleanly. |
| Persistence | Services in `/data/etc/init.d`, linked into `/service` and re-linked at boot by `/data/rc.local`. |
| Config format | INI rather than JSON: it can have comments and is easier to edit with `nano` over SSH. Checked by the diagnostics (MAC format, unique services, value types). |
| Non-square tank | Height→litres table measured by filling in steps (serial commands, stored in ESP32 flash) or calculated from dimensions with `tools/tank_table.py`. |

## Tests

```sh
python3 -m unittest discover tests -v
```
These test the decoders (including frames captured from real fridges) and the
driver logic with fake D-Bus objects, so they run on any PC.

`tests/integration_dbus.py` runs the real drivers with the real
velib_python on a private D-Bus. A fake BlueZ sends Mopeka/ESP32
advertisements and plays a dual-zone fridge over GATT, and the test checks
every published value plus the clean shutdown:
```sh
git clone https://github.com/victronenergy/velib_python /tmp/velib_python
VELIB=/tmp/velib_python dbus-run-session -- python3 tests/integration_dbus.py
```

The settings page in a real browser (65 checks, needs Playwright with Chromium), against the integration
test left running:
```sh
WEB_PORT=18088 KEEP_UI=600 VELIB=/tmp/velib_python dbus-run-session -- python3 tests/integration_dbus.py &
node tests/ui_smoke.mjs http://127.0.0.1:18088 pw-XYZ-123 /tmp/shots
```
All tests and how they fit together: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md#tests). Changes per
version: [CHANGELOG.md](CHANGELOG.md).

The firmware compiles warning-free on Arduino-ESP32 2.0.17 (Bluedroid) and
3.3.x (NimBLE).

Verified on the real installation (Venus OS 3.79, Raspberry Pi): the
diagnostics, Mopeka Standard decoding, and reading a Hyckes dual-zone fridge.
On the Pi's built-in Bluetooth, a GATT connection fails ("Busy") while any
process scans, so the fridge driver pauses the other drivers' scanning for
its few seconds of each read (`/tmp/venusosmods-ble-pause`). Still to verify:
the GUI/VRM display, and the ESP32 sender once it is built.
