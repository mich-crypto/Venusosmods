# Architecture

How the parts of the Venus OS mods fit together: for anyone changing the code. Installing and using the mods is
in [GUIDE.md](GUIDE.md); the phone display in [DISPLAY.md](DISPLAY.md).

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

## Layers in the drivers

| Layer | Files | Rule |
|---|---|---|
| Parsers | `mopeka_std_parser.py`, `esp32_hydro_protocol.py`, `alpicool_protocol.py` | pure Python, bytes in, readings out; no D-Bus |
| Transport | `ble_scanner.py` (advertisements), `ble_gatt.py` (fridge, I/O extension link), `esp32_wifi_link.py` (the same link over Wi-Fi) | BlueZ over D-Bus in the GLib loop; no bleak, no threads |
| Devices | `venus_service.py` (`TankDevice`, `TemperatureDevice`, `SwitchDevice`, `DigitalInputDevice`, `BleDriver`) | one Victron D-Bus service each; mandatory paths, device instance from localsettings, timeouts |
| Drivers | `mopeka_venus.py`, `fridge_venus.py`, `esp32_hydro_tank.py` (+ `truma_heater.py`), `io_board.py` | connect a parser/transport to devices; one process per sensor, configured by a `config.ini` section |
| Page server | `web_ui.py`, `camera_store.py`, `config_tools.py`, `devices.py`, `rawlog.py`, `battery_debug.py`, `starlink*.py`, `netmon.py`, `notifier.py` | HTTP on GLib; all D-Bus reads come from a background poll (`poll_dumps`), so a page never waits on D-Bus |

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
| I/O board | `GET /api/ioboard`, `POST /api/ioboard_set` (ebl/out1/out2/usb on or off), `POST /api/ioboard_add` |
| I/O extension link | `POST/GET /api/sender_cmd` (a fixed set of commands, regex `SENDER_CMD`: Wi-Fi, Bluetooth, reboot, Truma), `POST/GET /api/sender_live`, `GET /api/wifi_networks`, `POST /api/sender_use_pi_wifi` |
| Firmware update | `GET /api/sender_fw`, `POST /api/sender_update`, `GET /api/sender_update_log`, `POST /api/sender_update_cancel` |
| Mods update | `GET /api/update_check`, `POST /api/update_run`, `GET /api/update_log` |
| Battery (serialbattery) | `GET /api/battery?window=&service=` (history for the graphs) |
| Starlink | `GET /api/starlink`, `GET /api/starlink_dashboard`, `GET /api/starlink_energy`, `GET /api/starlink_log`, `POST /api/starlink_test` |
| Notifications | `GET /api/notifications`, `POST /api/telegram_test`, `GET /api/geofence`, `POST /api/fence_set`, `POST /api/fence_here` |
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

Plain Java, no libraries. `MainActivity` is a full-screen WebView on `http://<pi>:8088/dashboard` (or the
built-in demo page), the home screen, and in lock-task mode when the app is the **device owner** (installed with
the QR code, `Kiosk.java`). It only loads pages of the Pi and its own demo page, and gives the dashboard a small
bridge (`window.VanApp`: battery level, sleep, sunrise/sunset, and for the alarm camera `setAlarm`, `snapshot`,
`setAuth`). `CameraWatch.java` runs the front camera only while the alarm is armed or for one photo, detects movement
on a 16 x 12 brightness grid and sends JPEGs to `POST /api/camera_photo`. `Updater.java` installs newer signed versions
from `android/release/latest.json` or `display-v*` GitHub releases. Details and release steps: [DISPLAY.md](DISPLAY.md).

## Tests

| What | Command | Needs |
|---|---|---|
| Unit tests (decoders, drivers with fake D-Bus, every API route, firmware protocol, install script) | `python3 -m unittest discover tests` | Python 3 only |
| Drivers and page on a real D-Bus with simulated sensors | `VELIB=/tmp/velib_python dbus-run-session -- python3 tests/integration_dbus.py` | dbus-python, PyGObject, velib_python |
| Settings page in a browser (65 checks) | integration test with `WEB_PORT=18088 KEEP_UI=600`, then `node tests/ui_smoke.mjs http://127.0.0.1:18088 pw-XYZ-123 <screenshot dir>` | Playwright with Chromium |
| Truma LIN code on a PC | part of the unit tests (`tests/firmware/test_truma_lin.cpp`, built with g++) | g++ |
| Android app | `cd android && echo sdk.dir=$ANDROID_HOME > local.properties && gradle assembleRelease` | JDK 17+, Android SDK 35 |
