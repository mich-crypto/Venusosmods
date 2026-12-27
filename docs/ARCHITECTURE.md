# Architecture

How the parts of the Venus OS mods fit together: for anyone changing the code. Installing and using the mods is
in [GUIDE.md](venus-os-mods/GUIDE.md); the phone display in [DISPLAY.md](android-dashboard/README.md).

## Overview

```
 Bluetooth / Wi-Fi                     Raspberry Pi with Venus OS                          Phone / browser
┌──────────────────┐     ┌─────────────────────────────────────────────────────────┐   ┌──────────────────┐
│ Mopeka gas sensor│ BLE │ mopeka_venus.py     ─┐                                   │   │ settings page    │
│ Alpicool fridge  │ BLE │ fridge_venus.py     ─┤  one D-Bus service per device     │   │ (index.html)     │
│ I/O extension    │BLE/ │ esp32_hydro_tank.py ─┼─▶ com.victronenergy.tank / temp / │◀─▶│ dashboard        │
│ (ESP32, firmware │Wi-Fi│   + truma_heater.py  │  switch / digitalinput           │HTTP│ (dashboard.html) │
│  firmware/io_board)    │ io_board.py         ─┘          │                        │8088│ Van Display app  │
└──────────────────┘     │                                ▼                        │   │ (android/)       │
┌──────────────────┐     │ Venus OS (GUI, VRM, Modbus, MQTT) ◀── Victron devices   │   └──────────────────┘
│ Starlink dish    │gRPC │ web_ui.py: settings page, dashboard, Starlink, Telegram ─┘
└──────────────────┘     └─────────────────────────────────────────────────────────┘
```

* **Drivers** (one process each, daemontools services in `data/etc/init.d/<name>/`) turn sensor data into
  normal Victron D-Bus services, so Venus OS, VRM, Modbus-TCP and MQTT show them like Victron's own devices.
* **web_ui.py** is the only HTTP server (port 8088). It reads D-Bus for display, writes a fixed set of
  D-Bus paths for control, edits `config.ini`, starts and stops the driver services, and runs the Starlink
  and Telegram background jobs.
* **Pages**: `web/index.html` (settings, set-up, per-device tabs) and `web/dashboard.html` (the van display).
  Both are single files with inline CSS/JS and no external libraries, so they work without internet.
* **I/O extension firmware** (`firmware/io_board`, Arduino on an ESP32): fresh/grey water, water temperature,
  Truma over LIN, 12 V system, outputs, inputs, climate, tilt. Ready-made images in `firmware/bin`.
* **Van Display app** (`android/`): shows the dashboard full screen on a dedicated phone.
* **Micro sensors** (firmware `firmware/microsensor`, hardware `hardware/microsensor`): small Wi-Fi nodes for CO₂ and presence.
  How they are found, added, polled and updated: [venus-os-mods/microsensor-handover.md](venus-os-mods/microsensor-handover.md).

## Layers in the drivers

| Layer | Files | Rule |
|---|---|---|
| Parsers | `mopeka_std_parser.py`, `esp32_hydro_protocol.py`, `alpicool_protocol.py` | pure Python, bytes in, readings out; no D-Bus |
| Transport | `ble_scanner.py` (advertisements), `ble_gatt.py` (fridge, I/O extension link), `esp32_wifi_link.py` (the same link over Wi-Fi) | BlueZ over D-Bus in the GLib loop; no bleak, no threads |
| Devices | `venus_service.py` (`TankDevice`, `TemperatureDevice`, `SwitchDevice`, `DigitalInputDevice`, `BleDriver`) | one Victron D-Bus service each; mandatory paths, device instance from localsettings, timeouts |
| Drivers | `mopeka_venus.py`, `fridge_venus.py`, `esp32_hydro_tank.py` (+ `truma_heater.py`), `io_board.py` | connect a parser/transport to devices; one process per sensor, configured by a `config.ini` section |
| Page server | `web_ui.py`, `camera_store.py`, `config_tools.py`, `devices.py`, `rawlog.py`, `battery_debug.py`, `starlink*.py`, `netmon.py`, `notifier.py` | HTTP on GLib; all D-Bus reads come from a background poll (`poll_dumps`), so a page never waits on D-Bus |

## Files of the Venus OS mods (`data/`, copied to `/data` on the Pi)

```
shared_drivers/
  venus_service.py               shared layer: VenusDevice, TankDevice, TemperatureDevice, SwitchDevice, BleDriver
  ble_scanner.py                 passive BLE listener via BlueZ D-Bus (GLib loop, no bleak)
  ble_gatt.py                    BLE GATT client via BlueZ D-Bus (fridge, I/O extension link)
  esp32_wifi_link.py             the I/O extension link over Wi-Fi instead of Bluetooth (status, commands, firmware)
  mopeka_std_parser.py           decoder: Mopeka Standard advertisements
  esp32_hydro_protocol.py        decoder: I/O extension advertisement (shared spec with the firmware)
  alpicool_protocol.py           decoder: fridge frames
  mopeka_venus.py                driver: Mopeka -> tank
  esp32_hydro_tank.py            driver: I/O extension -> water tanks, temperature; check-ins, firmware updates
  truma_heater.py                Truma Combi through the I/O extension: Venus OS services, commands, codes, frost guard
  io_board.py                    driver: I/O board -> switch pane (12 V, outputs, USB), inputs, climate, tilt
  microsensor_link.py            micro sensors: UDP hello listener (port 41900) and pure helpers
  microsensor.py                 driver: all micro sensors (CO2 / presence over Wi-Fi) -> temperature, digital inputs
  fridge_venus.py                driver: fridge -> temperature per zone, controls
  web_ui.py                      mods page and dashboard server (port 8088), HTTP API
  web/index.html                 the mods page (set-up guide, device tabs, battery, Starlink, notifications, debug)
  web/dashboard.html             the dashboard (the Android dashboard shows it)
  camera_store.py                alarm camera photos from the display phone, armed switch, "Take photo"
  config_tools.py                config.ini parsing, validation and safe writing
  devices.py                     recognises Mopeka / fridge / I/O extensions in a Bluetooth scan
  rawlog.py                      rolling log of the raw sensor bytes (Debug tab)
  battery_debug.py               battery history for the graphs
  starlink.py, starlink_hub.py   Starlink dish status (gRPC-web), ping, speed tests, WAN IP, Telegram sending
  netmon.py                      energy, data use, outage and test bookkeeping (JSON store)
  notifier.py                    Telegram notifications: battery, alarms, geofence, frost, Orion XS
  diagnostics/                   read-only pre-flight check, fridge and Starlink probes
  config.ini.example, install.sh, uninstall.sh, update.sh
etc/init.d/<service>/run         daemontools services (+ log/run), linked into /service by install.sh
```

## Configuration

Everything is in `/data/shared_drivers/config.ini` (template: `data/shared_drivers/config.ini.example`;
fields, types and help texts: `config_tools.py`). Sections:

| Section | Used by |
|---|---|
| `[mopeka_standard]` (any name with `kind`/`mac` of a Mopeka) | `mopeka_venus.py` |
| `[esp32_hydro]` | `esp32_hydro_tank.py` (water, temperature, Truma: `heater = yes`) |
| `[io_board]` | `io_board.py` |
| `[fridge]` | `fridge_venus.py` |
| `[web]` | `web_ui.py`: `pin` (6 digits, the login; older installs: `password`), `port` (8088), `bind`, `open_firewall` |
| `[starlink]`, `[telegram]` | `web_ui.py` background jobs (optional) |

The page writes `config.ini` only through `config_tools` (validated, comments kept, written atomically).
Runtime data of the page (Starlink books, gas history, phone report) is in `data/shared_drivers/state/`.

## HTTP API (web_ui.py, port 8088)

Rules for every route:

* **Login**: HTTP Basic, the password part is the PIN (`[web] pin`). The pages send it as a header; 5 wrong
  tries per address lock for 5 minutes. Without a PIN the page is read-only.
* **Reading** (`GET /api/...`): needs the PIN when one is set. Public: `/`, `/dashboard` (`/d`), `/api/state`
  (overview values), `/unlock`, and the one-time firmware address `/fw/<token>.bin` for the I/O extension.
* **Changing** (`POST /api/...`): needs the PIN **and** the header `X-Requested-With: venussettings`
  (a website cannot send it, so no cross-site requests).
* Answers are JSON `{"ok": true, ...}` or `{"ok": false, "error": "..."}` with a 4xx/5xx status.
* Every answer has `Cache-Control: no-store`, `X-Content-Type-Options: nosniff` and a Content-Security-Policy
  that allows only the page itself (and OpenStreetMap tiles for the geofence map), and no framing.

| Area | Routes |
|---|---|
| Overview | `GET /api/state` (public), `GET /api/log?service=`, `POST /api/restart`, `POST /api/service` (enable/disable), `POST /api/reboot` |
| Set-up | `GET /api/setup`, `POST /api/scan_start`, `GET /api/scan`, `POST /api/device_add`, `POST /api/pair_reset` |
| Settings files | `GET/POST /api/driver_config`, `GET/POST /api/raw` (`driver` or `serialbattery` only), `GET/POST /api/serialbattery` |
| Dashboard | `GET /api/dashboard` (everything the display shows), `POST /api/dashboard_set` (only: MultiPlus mode and shore current limit, solar charger and DC-DC on/off, on/off outputs of other Venus OS switch services, GX relays set to manual; each value checked), `POST /api/phone` (the display phone's battery: the Pi switches the I/O board's USB socket to keep it at 40–80 %) |
| Fridge | `GET /api/fridge`, `POST /api/fridge_set` (power, eco, set points within the fridge's range) |
| Gas | `GET /api/mopeka_battery`, `GET /api/gas_history` |
| Fresh and grey water | `GET /api/tank_history?tank=fresh\|grey` |
| I/O board | `GET /api/ioboard`, `POST /api/ioboard_set` (ebl/out1/out2/usb on or off), `POST /api/ioboard_add` |
| I/O extension link | `POST/GET /api/sender_cmd` (a fixed set of commands, regex `SENDER_CMD`: Wi-Fi, Bluetooth, reboot, Truma), `POST/GET /api/sender_live`, `GET /api/wifi_networks`, `POST /api/sender_use_pi_wifi` |
| Firmware update | `GET /api/sender_fw`, `POST /api/sender_update`, `GET /api/sender_update_log`, `POST /api/sender_update_cancel` |
| Mods update | `GET /api/update_check`, `POST /api/update_run`, `GET /api/update_log` |
| Battery (serialbattery) | `GET /api/battery?window=&service=` (history for the graphs) |
| Starlink | `GET /api/starlink`, `GET /api/starlink_dashboard`, `GET /api/starlink_energy`, `GET /api/starlink_log`, `POST /api/starlink_test` |
| Notifications | `GET /api/notifications`, `POST /api/telegram_test` |
| Alarm (security) | `GET /api/security` (mode, armed, running alarm, iPhone seen, settings), `POST /api/fence_set` (`radius`: the alarm's geofence distance, `[security] fence_m`), `GET /api/geofence` (map: GPS, track, the spot where the alarm was armed), `POST /api/security` (`mode=off|on|auto`, `action=disarm|test`; switching off needs `code`, the disarm code, 5 wrong per 5 min per address), `POST /api/security_settings` (`phone_mac`, `phone_away_min`, `interval_s`, `trigger_movement`, `trigger_engine`, `webhook_hold_h`, `webhook=new|off`: written to `[security]`, applied at once), `GET|POST /api/presence` (`token`, `event=arrive|leave`: the iPhone's Shortcuts automations; checked against `[security] webhook_token` instead of the PIN, no CSRF header; wrong tokens throttled like passwords; "arrive" holds the iPhone present for `webhook_hold_h` or until "leave"), `GET|POST /api/phone_position` (`token` in the address, checked against `[security] track_token`, made with `track=new|off` in `security_settings`; body = OwnTracks JSON, or `lat`, `lon`; the last one is kept in `state/phone_position.json` and shown as `phone` in `/api/geofence`, only with the PIN; not used by the alarm). Logic in `security.py` (pure, `tests/test_security.py`); the iPhone search runs as `python3 security.py scan <MAC>` (ARP sweep of the Pi's /24) every 60 s; Telegram commands are read with `getUpdates` (every 20 s, 5 s while the alarm runs) |
| Alarm camera | `GET /api/camera` (armed, pending request, latest photos), `POST /api/camera_arm`, `POST /api/camera_request` ("Take photo"), `POST /api/camera_photo?reason=motion|request` (body: the JPEG from the phone; motion while armed also goes to Telegram), `GET /api/camera_image?id=` |
| Debug | `GET /api/rawlog`, `GET /api/rawlog_download`, `POST /api/rawlog_clear`, `POST /api/debug_start` (ping, traceroute, DNS, HTTP to a checked host or URL), `GET /api/debug_result` |

Programs started by the page (`svc`, `ping`, `curl`, the update script) always get a fixed argument list,
never a shell; services and files are only accepted from fixed lists.

## Dashboard data (`GET /api/dashboard`)

`dashboard_data()` in `web_ui.py` (pure, unit-tested) builds it from all Victron services:

| Key | From |
|---|---|
| `battery` | `com.victronenergy.system` `/Dc/Battery/*`, gaps filled from the first battery monitor |
| `sources` | solar chargers, DC-DC (Orion XS), alternator, chargers, MultiPlus with shore power; the EBL's mains from the I/O board |
| `multi` | the VE.Bus MultiPlus: `/Mode`, `/Ac/ActiveIn/CurrentLimit`, AC in/out power |
| `bms` | dbus-serialbattery: `/Voltages/Cell*`, min/max cell, `/Io/AllowTo*`, cycles |
| `temps`, `inside`, `outside` | temperature services (`/TemperatureType`); inside = I/O board climate or room; outside = outdoor (the gas bottle only as a last resort) |
| `tanks`, `truma` | tank services; the Truma state the water driver keeps in `/Hydro/Truma` |
| `switches`, `fridge`, `alarms` | the I/O board and fridge switch services (fridge zones with their ranges); digital inputs and `/Alarms/*` of every device |
| `vswitches` | on/off outputs of every other switch service (Venus OS switch pane) and the GX relays on "manual" (localsettings) |
| `bms.details` | everything dbus-serialbattery publishes, grouped (`bms_details()`) |
| `version` | the mods version: the dashboard reloads itself when it changes |
| `camera` | the alarm: armed, a pending "Take photo", the latest photo |
| `starlink`, `sun`, `phone` | the Starlink poller (online / asleep / offline), sunrise and sunset at the GPS position, the display phone's last report |

## Van Display app (`android/`)

Plain Java, no libraries. `MainActivity` is a full-screen WebView on `http://<pi>:8088/dashboard`, the home screen, and in lock-task mode when the app is the **device owner** (installed with
the QR code, `Kiosk.java`). It only loads pages of the Pi, and gives the dashboard a small
bridge (`window.VanApp`: battery level, sleep, sunrise/sunset, and for the alarm camera `setAlarm`, `snapshot`,
`setAuth`). `CameraWatch.java` runs the front camera only while the alarm is armed or for one photo, detects movement
on a 16 x 12 brightness grid and sends JPEGs to `POST /api/camera_photo`. `Updater.java` installs newer signed versions
from `android/release/latest.json` or `display-v*` GitHub releases. Details and release steps: [DISPLAY.md](android-dashboard/README.md).

## Tests

| What | Command | Needs |
|---|---|---|
| Unit tests (decoders, drivers with fake D-Bus, every API route, firmware protocol, install script) | `python3 -m unittest discover tests` | Python 3 only |
| Drivers and page on a real D-Bus with simulated sensors | `VELIB=/tmp/velib_python dbus-run-session -- python3 tests/integration_dbus.py` | dbus-python, PyGObject, velib_python |
| Mods page and both firmware pages in a browser, at 1280 and 390 px (60 checks) | `node tests/ui_smoke.mjs [screenshot dir]`: starts `tests/ui_server.py` (the real page on the unit tests' fake setup and the test van in `tests/fake_van.py`, real login) by itself | Playwright with Chromium |
| Truma LIN code on a PC | part of the unit tests (`tests/firmware/test_truma_lin.cpp`, built with g++) | g++ |
| Android app | `cd android && echo sdk.dir=$ANDROID_HOME > local.properties && gradle assembleRelease` | JDK 17+, Android SDK 35 |

## Design decisions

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
| Temperature | The tank `/Temperature` path is documented for Mopeka only, so the water temperature is optionally also published as its own `com.victronenergy.temperature` service. DS18B20: CRC is checked, 85 °C power-on values are rejected, and the value is dropped after 3 bad reads. |
| Shutdown | SIGTERM (`svc -d`) is handled: the fridge connection is closed cleanly. |
| Persistence | Services in `/data/etc/init.d`, linked into `/service` and re-linked at boot by `/data/rc.local`. |
| Config format | INI rather than JSON: it can have comments and is easier to edit with `nano` over SSH. Checked by the diagnostics (MAC format, unique services, value types). |
| Non-square tank | Height → litres table measured by filling in steps (stored in the I/O extension) or calculated from dimensions with `tools/tank_table.py`. |
| Bluetooth on the Pi | A GATT connection fails ("Busy") while any process scans, so the fridge driver pauses the other drivers' scanning for its few seconds of each read (`/tmp/venusosmods-ble-pause`). |

## Documentation

One folder per part in `docs/` (`venus-os-mods/`, `io-extension/`, `android-dashboard/`), each with a README as its
entry page, plus [OVERVIEW.md](OVERVIEW.md) and this file. `python3 tools/check_links.py` checks every relative link
and heading anchor in the Markdown and HTML documents. The PDFs are built from the documents:
`cd tools/pdf && npm install && npm run build` (the guide) and `npm run display-guide` (the Van Display set-up guide).

