# Micro sensors: handover for Venus OS mods development

For whoever works on the Venus OS mods software next. It covers how the micro sensors
(firmware in [`firmware/microsensor`](../../firmware/microsensor/README.md), hardware in `hardware/microsensor`) are built into Venus Mods: where the code
lives, how a sensor is found, added and polled, what goes to D-Bus, and what is still open. How to use them is in
the [GUIDE](GUIDE.md) and in [`docs/microsensor/specs.md`](../microsensor/specs.md).

## What a micro sensor is

An ESP32-C3 SuperMini with **one** sensor on the van Wi-Fi. One firmware runs on both kinds and finds out at boot
which sensor is fitted:

| Type | Sensor | In Venus OS |
|---|---|---|
| `air` | Sensirion SCD40: CO₂, temperature, humidity | `com.victronenergy.temperature.microsensor_<id>` (`/Temperature`, `/Humidity`, `/CO2`), plus a CO₂ alarm input `com.victronenergy.digitalinput.microsensor_<id>_co2` (type 8) |
| `presence` | HLK-LD2410C 24 GHz radar | `com.victronenergy.digitalinput.microsensor_<id>` (`/State`, `/Microsensor/Armed`, `/Microsensor/AlarmState`, `/Microsensor/Intrusion`, `/Microsensor/Distance`); can start the van alarm |

`<id>` is the last 3 bytes of the sensor's MAC address, as 6 hex digits.

## Files

| File | What it does |
|---|---|
| `data/shared_drivers/microsensor_link.py` | Pure helpers plus the UDP listener: parsing the hello, the "seen" table, section names, image check, version compare, D-Bus values from a status answer, 7-day history, curl argv. No D-Bus. |
| `data/shared_drivers/microsensor.py` | The driver: **one process for all** `[microsensor_<id>]` sections. It polls each sensor, publishes D-Bus, writes `state/microsensor_<id>.json` and the history, and forwards an intrusion. |
| `data/etc/init.d/microsensor/` | The daemontools service (`run`, `log/run`). It is started by *Add* and stays off until then. |
| `data/shared_drivers/web_ui.py` | Discovery (`on_microsensor_hello`), add/remove, commands, events from sensors, arm sync, firmware updates, the `/api/microsensor*` routes. Section starts at "micro sensors (microsensor_link.py)". |
| `data/shared_drivers/config_tools.py` | Schema for the `microsensor` section (`custom_name`, `type`, `host`, `co2_notify`, `intrusion_alarm`). |
| `data/shared_drivers/security.py` | Trigger `presence` ("someone in the van (presence sensor)"), switched by `[security] trigger_presence`. |
| `data/shared_drivers/web/index.html` | "New micro sensor found" popup, overview tiles (`msTile`), the Micro sensors tab (`tabSensors`, `msCard` with the ⋯ menu, `msChart`), the settings dialog (`msSettings`). |
| `tests/test_microsensor.py` | Helpers, web_ui flows (found, add, refused, intrusion, arm sync, CO₂ event, commands, firmware) and the driver. |

## How a sensor gets in

1. **Hello.** An unpaired sensor broadcasts UDP to port **41900** every 10 s, and a paired one every 60 s:
   `{"microsensor":1,"id":"a1b2c3","type":"air","name":"…","fw":"1.0.0","ip":"192.168.1.50","paired":false}`.
   `ms.Listener` (GLib io watch, started in `main()` of web_ui) feeds `ms.Seen`. It drops a sensor after 120 s
   of silence and saves the table to `state/microsensors_seen.json` for the driver. web_ui opens UDP 41900 in the
   firewall at start (`open_firewall`).
2. **Popup.** `/api/state` carries `microsensors_new` (seen, not configured, not ignored). The page shows
   **New micro sensor found** with *Ignore* / *Later* / *Add*. *Ignore* is kept in `localStorage` (`msIgnored`), per phone.
3. **Add** (`POST /api/microsensor_add`):
   - web_ui makes a random key (`ms.new_token()`) and POSTs `token=…&port=8088` to `http://<sensor>/api/pair`;
   - only if the sensor accepts, it writes `[microsensor_<id>]` (`type`, `token`, `custom_name`) to `config.ini`;
   - then it enables and restarts the `microsensor` service.

   A sensor that is already paired with another Pi refuses, and the page says so.
4. **Poll.** The driver GETs `http://<host>/api/status?pi=1&armed=0|1[&alt=<m>]` every `interval` s (default 5)
   with the header `X-Token: <token>`. It uses curl through `run_async`, so the GLib loop never blocks.
   - The host is `host` from the section, otherwise the address last announced.
   - `armed` and `alt` come from `state/microsensor_arm.json`, which web_ui writes (`ms_sync_arm`) whenever the
     van alarm changes and with the GPS altitude.
   - After `timeout` s (default 60) without an answer, the D-Bus service goes `/Connected = 0`.
5. **Push.** A sensor POSTs urgent events to `POST /api/microsensor` on the mods page (`id`, `token`,
   `event` = `intrusion` | `clear` | `co2`, `value`). This route needs **no PIN**: it is checked against the
   sensor's own key, and failures count towards the login lock-out (`note_failure`). The driver forwards
   intrusions it sees too, in case a push got lost.
6. **Remove** (`POST /api/microsensor_remove`) sends `unpair` to the sensor (best effort), deletes the section
   and `state/microsensor_<id>.json`, and disables the service when no section is left. The history file stays.

## Alarm

- Arming and disarming the van alarm (manually, auto-arm, geofence, Telegram) calls `ms_sync_arm()`. The armed
  flag travels with every poll, so the sensor follows the van alarm. While paired, it can't be armed from its own
  page.
- An `intrusion` event from a presence sensor calls `security.trigger('presence')`. If that trigger is on, the van
  alarm starts with the reason "someone in the van (presence sensor)". The Micro sensors tab warns when the trigger
  is off.

## Firmware updates

- `ms.FW_VERSION_URL` and `ms.FW_IMAGE_URL` point at `raw.githubusercontent.com/mich-crypto/Venusosmods/master/firmware/microsensor/bin/`
  (`VERSION`, `microsensor.bin`). The sensor's own "Check GitHub" uses the same branch (`GH_BASE` in the firmware's
  `config.h`).
- **Update** (per card, or all sensors at once):
  1. The Pi downloads the bin and checks it with `ms.check_image` (ESP image magic, chip byte = ESP32-C3).
  2. It serves the bin once at `http://<pi>:8088/fw/<random>.bin` for 10 minutes.
  3. It sends `fwget <url>` to the sensor (`/api/cmd`).

  This is the same pattern as the I/O extension.
- A card shows **Update x.y.z** when `ms.newer(latest, fw)` is true (the `update` flag in `/api/microsensors`).

## HTTP API (mods page)

| Route | Auth | Purpose |
|---|---|---|
| `GET /api/microsensors` | page | Configured sensors with status, found ones, firmware state, `armed`, `trigger` |
| `GET /api/microsensor_history?id=` | page | 7 days, one point per 15 min (`HIST_STEP_S`); CO₂ avg/max or presence/intrusion |
| `POST /api/microsensor_add` | PIN | Pair and write the section |
| `POST /api/microsensor_remove` | PIN | Unpair and delete |
| `POST /api/microsensor_cmd` | PIN | `what=config_get`, `c=<command>`, or settings, run in the background; the answer comes from `GET /api/microsensor_job` |
| `GET /api/microsensor_fw[?refresh=1]` | page | Latest version on GitHub |
| `POST /api/microsensor_update` | PIN | `id=<id>` or `id=all` |
| `POST /api/microsensor` | sensor key | Events pushed by a sensor |

## The sensor's own API (for reference)

`GET /api/status`, `GET|POST /api/config` (schema with types `i f b s p g e`; `e` = a choice, with the options in
`o` as `key:Label|…`), `GET /api/wifiscan`, `POST /api/wifi`, `POST /api/wifi/forget`, `POST /api/pair`,
`POST /api/cmd` (`arm`, `disarm`, `reboot`, `factory-reset`, `calibrate <s>`, `frc <ppm>`, `led on|off`, `fwget <url>`,
`github-check`, `github-install`, `unpair`) and `GET /api/log`. After pairing, changes need `X-Token`.
The settings dialog on the mods page builds itself from the schema. A new setting in the firmware appears there
without changes to Venus Mods; group `Wi-Fi` is left out and `Advanced` is folded.

## Design rules to keep

- **Same look and signals as the I/O extension**:
  - the sensor's page uses the I/O extension's CSS, pills, tabs and choice buttons;
  - the LED uses the same signals: AP on = a short dim green flash every 2 s, update = red/green alternating
    fast, blue = connected to Venus OS.

  Change both or neither.
- **Little text.** Cards show a value, a state and two buttons (Update when there is one, Settings); everything
  else goes in the ⋯ menu. Explanations go in confirm dialogs, not on the card.
- **"Venus OS"** is the name shown to users, not "Venus Mods". The sensor's setup Wi-Fi is called **AP**.
- **No settings that the Pi can supply.** Altitude comes from the GPS (`/Altitude`), and the arm state from the
  van alarm.
- **Helpers stay pure** in `microsensor_link.py`, with a test for each.

## Testing

```sh
python3 -m unittest discover tests            # 380 tests, including tests/test_microsensor.py
```

For the page without hardware:
- a fake sensor (a small HTTP server that answers `/api/status`, `/api/config`, `/api/pair` and `/api/cmd`, and
  sends a UDP hello to 41900);
- `tests/ui_smoke.mjs` with Playwright.

The firmware has its own host tests (`firmware/microsensor/build.sh`).

## Open points

- **Never tested on hardware.** Pairing, polling, pushes, the alarm trigger and the GitHub update have only run
  against fakes. Before relying on the alarm, test with real sensors:
  - add a sensor, arm the van, walk in, and check that the alarm starts;
  - take the Pi offline, and check that the sensor's AP comes up after 10 min;
  - run an update.
- **LED auto-brightness** was asked for. It needs a light sensor (a phototransistor on a free ADC pin, or a
  BH1750 on the air node's I²C). Nothing is decided yet.
- **History** is kept in `state/microsensor_<id>_hist.json` (7 days, written every 5 min). It is lost when the
  `state/` directory is wiped.
- **One process for all sensors.** One misbehaving sensor slows only its own poll (async curl), but a crash
  stops all of them. daemontools restarts the service.
