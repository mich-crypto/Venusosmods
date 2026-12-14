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

The page looks and works like a smart-home app (Homey style), in the look of the dashboard. Five sections: a rail
on the left on a laptop or tablet, a floating bar at the bottom on a phone. Every other page sits in one of them:
it has **‹ back** to its section and, where it has settings, a **⚙ Settings** button.

* **Home:** the dashboard's tiles: battery, water, heater (with − / +), inside, switches (switch right on the tile),
  fridge, gas, solar, Starlink, alarm. A tile opens its page:
  * **Fresh water:** level, graph; Settings: frost alarm, calibrate.
  * **Grey water:** level, graph; Settings: the tank and the rods' wet threshold in mV.
  * **Climate:** every temperature and humidity, with the device that measures it.
  * **Heater:** dial, presets, week schedule; Settings: on/off, name, LIN bus log.
  * **Fridge** and **Gas** (with its graph).
  * **Starlink.**
  * **Battery:** Info shows live values and cells; Settings is a guided setup of the charge control (your battery,
    charging, discharging, state of charge, Venus OS) with the recommended LiFePO4 voltages one tap away; the
    current curves and all other dbus-serialbattery settings are folded below.
  * **Alarm & geofence:** the alarm Off / Auto / On, Telegram `disarm`; Settings: what sets it off, the geofence.
  * **Switches & inputs:** every output and input with its source (I/O extension or Venus OS); Settings: names.
* **Devices:** one card per device with what it delivers (battery, I/O extension (tanks, switches, climate), gas sensor,
  fridge, micro sensors, Venus OS mods, the Android display). A card opens the device: connection, restart, logs,
  change or forget, its own settings.
* **Automations:** every "when … then …" in one list, switched on and off right there: heater schedules, frost
  guard, frost alarm, alarm, van moving, condensation, Telegram messages. **Your rules** adds your own: when a
  reading goes below or above a value (battery, solar, CO₂, temperatures, tanks, gas), an input, the van moving or
  a time of day, for at least N minutes, then switch an output, set the heater or send a Telegram message (and undo
  it when it is over). The Pi checks them every 30 seconds (`rules.py`, `state/rules.json`); not in demo mode.
* **History:** "How long can we stay?" (the battery tomorrow morning, the days left) and a day-by-day table of
  energy, water and gas (`usage_stats.py`, 90 days), then every graph together: battery, fresh and grey water,
  gas, the micro sensors (24 hours, 7 days, 30 days).
* **Home** also has the Outlook tile (the same answer) and System health: a silent device, a driver down or
  restarting, SD card, memory, temperature, voltage, weak micro sensors (`health.py`; Telegram after 5 minutes).
* **Settings:** Updates (every firmware, only here), Page and demo (PIN, login, the dashboard's Home style, setup
  guide, demo mode), Telegram, Raspberry Pi, Debug, and how to put the page on the iPhone's home screen.

### On the iPhone

Settings → **iPhone app** → *Open via Tailscale* (or *Open in the van*), then Share → **Add to Home Screen**. It
opens full screen with its own icon, like an app. Tick "Remember" at the PIN so it stays unlocked. The Tailscale
icon works both on the van Wi-Fi and away (Tailscale with *VPN On Demand* on the iPhone; see the GUIDE). Optional:
`[web] tailscale_host` for the MagicDNS name.

The pages show values and controls, not explanations: a setting's help is behind the small **i** next to its name.

### Demo mode

**Settings → Page and demo → Demo mode** shows a whole simulated van: battery (JK BMS with cells), solar by the time of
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
