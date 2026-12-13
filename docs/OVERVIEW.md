# How it works together

The project has three parts. Each is useful on its own, together they make the van's control centre:

| Part | What it is | Runs on |
|---|---|---|
| **[Venus OS mods](venus-os-mods/README.md)** | Drivers and a web server that bring the van's devices into Venus OS, plus the mods page and the dashboard | The Raspberry Pi with Venus OS |
| **[I/O extension](io-extension/README.md)** | A circuit board with an ESP32 that replaces the LT 100 panel: water tanks, 12 V system (EBL), Truma heater, outputs, inputs, climate, tilt | In the van, at the EBL and the Truma cable |
| **[Android dashboard](android-dashboard/README.md)** | The **Van Display** app: a phone hanging in the van that shows only the dashboard, sleeps at night and watches the van as an alarm camera | A phone (e.g. Redmi Note 10 Pro) |

The **Pi is the centre**: the I/O extension and the other sensors report to it, Venus OS makes normal Victron
devices out of them, and the phone (or any browser) shows and controls everything through the Pi.

```mermaid
flowchart LR
  subgraph van["In the van"]
    io["I/O extension<br/>(ESP32 board)<br/>water, EBL 12 V, Truma,<br/>outputs, inputs, climate"]
    mopeka["Mopeka<br/>gas sensor"]
    fridge["Compressor<br/>fridge"]
    victron["Victron devices<br/>MultiPlus, SmartSolar,<br/>Orion XS, JK BMS"]
    dish["Starlink Mini"]
  end
  subgraph pi["Raspberry Pi with Venus OS"]
    drivers["Venus OS mods<br/>drivers"]
    venus["Venus OS<br/>(D-Bus, GUI, VRM)"]
    web["Mods page and dashboard<br/>web_ui.py, port 8088"]
  end
  phone["Android dashboard<br/>Van Display app"]
  tg["Telegram<br/>(on your phone)"]
  gh["GitHub<br/>updates"]

  io -- "Bluetooth or Wi-Fi" --> drivers
  mopeka -- Bluetooth --> drivers
  fridge -- Bluetooth --> drivers
  drivers --> venus
  victron -- "VE.Direct / VE.Bus / USB" --> venus
  dish -- "Wi-Fi (status)" --> web
  venus <--> web
  web -- "Wi-Fi, port 8088" --> phone
  phone -- "photos, battery" --> web
  web -- "alarms, photos" --> tg
  gh -. "mods, firmware, app" .-> web
  gh -. "app updates" .-> phone
```

## What goes where

**A reading** (example: the fresh water tank)
1. The I/O extension measures the pressure at the bottom of the tank and turns it into litres (its own calibration).
2. It sends the reading to the Pi over Bluetooth (or Wi-Fi).
3. The water driver (`esp32_hydro_tank.py`) publishes it as a normal Venus OS tank: it shows in the Venus OS
   screen, on VRM, in Modbus/MQTT, and on the mods page and the dashboard.

**A switch** (example: the Truma "Comfort" button on the phone)
1. The dashboard on the phone sends the command to the Pi (`/api/sender_cmd`, with the mods page PIN).
2. The Pi passes it to the I/O extension, which talks to the Truma CP plus over the LIN bus.
3. The heater's new state comes back the same way; the dashboard shows it a few seconds later.

The same path works for the I/O board's outputs and the EBL, the fridge, and, for Victron devices, the Pi writes
the value to Venus OS itself (only a fixed list of controls: MultiPlus mode and shore limit, solar and Orion
on/off, switch-pane switches).

**An alarm** (example: movement in the van while the alarm is armed; *Auto* arms it while your iPhone is not on the
van Wi-Fi)
1. The phone's front camera sees movement and sends a photo to the Pi (or the Orion XS starts charging: the engine runs).
2. The Pi starts the alarm: every 30 s a photo and the position go to Telegram until you send **disarm** to the bot
   or switch it off on the mods page. Warnings of Victron devices, the gas alarm input, low tanks and
   Truma codes go to the dashboard's *Health* panel and, if switched on, to Telegram too.

## Network and access

* Everything talks over the **van Wi-Fi** (the Starlink Mini's router; it stays on while the dish sleeps). The
  sensors also work over Bluetooth, without Wi-Fi.
* The **mods page and the dashboard** are on the Pi at `http://<pi>:8088` and `/dashboard`. No PIN (since mods
  2.35.0 and I/O extension 5.11): anyone on the van network can look and change things. `[web] login = yes` turns the
  PIN login on.
* From far away: over **Tailscale** to the Pi (the firewall rule of the mods page lets its addresses in).

## Updates

| What | From | How |
|---|---|---|
| Venus OS mods (drivers, mods page, dashboard) | GitHub `master` | Mods page → Update tab (or `get.sh`); the dashboard on the phone reloads itself |
| I/O extension firmware | `firmware/bin` on GitHub | Mods page → Water tab → Update (over Bluetooth or Wi-Fi) |
| Van Display app | `android/release/latest.json` on GitHub | By itself every 6 hours, or app settings → Check for update |

## What you need for what

| You want | You need |
|---|---|
| Gas level, fridge temperatures in Venus OS | Venus OS mods only |
| Fresh/grey water, EBL, Truma, outputs, climate in Venus OS | Venus OS mods + I/O extension |
| A fixed screen in the van, alarm camera, phone battery care | + Android dashboard (Van Display app) |
| The dashboard on any phone or tablet now and then | Venus OS mods: open `http://<pi>:8088/dashboard` in a browser |

Technical details (code layers, HTTP API, tests): [ARCHITECTURE.md](ARCHITECTURE.md).
