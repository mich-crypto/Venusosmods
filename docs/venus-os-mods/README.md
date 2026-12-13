# Venus OS mods

Software for the Raspberry Pi with Venus OS. It makes devices that Venus OS does not support show up as normal
Victron tanks, temperatures, switches and alarms (in the Venus OS screen, on VRM, in Modbus-TCP and MQTT), and it
runs the **mods page** and the **dashboard** on port 8088.

How it fits with the I/O extension and the Android dashboard: [overview](../OVERVIEW.md).

## What it adds to Venus OS

| Device | Shown in Venus OS as | D-Bus service(s) |
|---|---|---|
| Mopeka Check **Standard / XL** gas sensor (original, not Pro) | LPG tank (+ bottle temperature) | `com.victronenergy.tank.mopeka_standard` |
| **I/O extension** ([its own page](../io-extension/README.md)): fresh water, grey water, water temperature, Truma heater, 12 V system (EBL 119), outputs, USB socket, inputs, room climate, tilt | tanks, temperatures, switch pane, digital inputs, alarms | `com.victronenergy.tank.esp32_hydro`, `.tank.esp32_hydro_grey`, `.temperature.esp32_hydro_temp`, `.switch.io_board`, `.digitalinput.io_board_*`, `.temperature.io_board_climate` (+ Truma) |
| 12 V compressor **fridge** with the Alpicool Bluetooth controller (confirmed: Hyckes dual-zone) | fridge / freezer temperature, controls on the switch pane | `com.victronenergy.temperature.fridge_zone1` / `_zone2`, a `com.victronenergy.switch` service for the controls |
| **Starlink** dish (optional) | connection level | `com.victronenergy.tank.starlink` |
| **Micro sensors** over Wi-Fi ([firmware](../../firmware/microsensor/README.md), [docs](../microsensor/README.md)): CO₂ / air quality (SCD40), presence (LD2410C radar) | temperature + humidity + CO₂, a presence input that can start the van alarm | `com.victronenergy.temperature.microsensor_<id>`, `.digitalinput.microsensor_<id>` |
| The van's **alarm** (mods page → Alarm & geofence) | an alarm input: "Alarm triggered: <reason>" | `com.victronenergy.digitalinput.van_alarm` |

## Install (one command)

Open an SSH session to the Pi as `root` (Termius on a phone or iPad works) and paste:

```sh
wget -qO- https://raw.githubusercontent.com/mich-crypto/Venusosmods/master/get.sh | sh
```

It downloads the mods, checks the Pi, switches on the mods page and prints its address and **6-digit PIN**. Open the
address on your phone, press **Unlock** and follow the **setup guide**: it finds the gas sensor, fridge and I/O
extension over Bluetooth, adds them to Venus OS and tells you where to find them. Run the same command again to
update (or use the Update tab); your settings are kept.

## The mods page (`http://<pi>:8088`)

All pages sit in a side panel on the left, in three groups. Each page opens on its **Info** screen (live data,
controls); where it has settings, they are on the **Settings** screen next to it.

* **Overview**: one card per device (battery, I/O extension, I/O extender, gas sensor, fridge, micro sensors,
  Starlink) with the values it delivers.
* **Systems** (what the van does, and only that function's settings):
  * **Fresh water:** level, graph; Settings: frost alarm, calibrate.
  * **Grey water:** level, graph; Settings: the tank and the rods' wet threshold in mV.
  * **Climate:** every temperature and humidity, with the device that measures it.
  * **Heater:** dial, presets, week schedule, frost guard; Settings: on/off, name, LIN bus log.
  * **Fridge control** and **Gas level** (with its graph).
  * **Starlink.**
  * **Battery:** Info shows live values and cells; Settings holds the charge control (limits, current curves) and
    all dbus-serialbattery settings.
  * **Alarm & geofence:** the alarm Off / Auto / On, Telegram `disarm`; Settings also has the tilt sensor's
    movement alarm.
  * **Inputs & outputs:** every output and input with its source (I/O extender or Venus OS); Settings: names.
* **Devices** (the hardware: connection, firmware, restart, logs, change or forget):
  * **I/O extension:** the ESP32 at the tanks.
  * **I/O extender:** the I/O board.
  * **Fridge** and **Gas sensor.**
  * **Micro sensors.**
  * **Venus OS mods:** the drivers.
  * **JK BMS:** what the BMS reports through Venus OS, how it is connected, and the dbus-serialbattery driver.
* **System**: Raspberry Pi (processor, temperature, memory, storage, power, status messages, reboot), Settings (PIN, login, the dashboard's Home style, setup guide, demo mode), Notifications (Telegram), Debug (raw data, ping, logs), Update (every device's
  firmware with its latest version, Venus OS mods, the I/O board firmware over Wi-Fi or Bluetooth, the micro sensors' firmware).

### Demo mode

**System → Settings → Demo mode** shows a whole simulated van: battery (JK BMS with cells), solar by the time of
day, Orion, MultiPlus, fresh, grey and gas tanks, fridge, I/O board, climate, Truma heater, micro sensor, GPS.
The mods page, the dashboard and the Van Display app (pointed at this Pi) all show the same values, and switches,
the heater set point, the MultiPlus mode and the fridge can be changed in the demo. Nothing is switched for real,
the alarm does not trigger, no Telegram messages are sent and no history is recorded. An orange **DEMO** chip in the
header shows it is on. It stays on after a restart (the file `state/demo`) until it is turned off again.

## The dashboard (`http://<pi>:8088/dashboard`)

Made for a phone hanging in landscape, styled like the Venus OS display: battery, charging, tanks, Truma,
MultiPlus, fridge, switches, BMS details, alarm camera. It works in any browser; as a fixed display use the
[Android dashboard](../android-dashboard/README.md).

## Documents

* **[Step-by-step guide](GUIDE.md)**: preparing Venus OS, installing, each device, the mods page, updates,
  troubleshooting. Also as a printable **[PDF](Venus-OS-Mods-Guide.pdf)** (with the I/O extension chapters).
* [Changelog](../../CHANGELOG.md): what changed in each version.
* [Architecture](../ARCHITECTURE.md): code layers, configuration, the HTTP API, tests.

## Status

Verified on the real installation (Venus OS 3.79, Raspberry Pi): the diagnostics, Mopeka Standard decoding, reading
a Hyckes dual-zone fridge, the dashboard on a Redmi Note 10 Pro. On the Pi's built-in Bluetooth a GATT connection
fails ("Busy") while any process scans, so the fridge driver pauses the other drivers' scanning for the few seconds
of each read (`/tmp/venusosmods-ble-pause`).
