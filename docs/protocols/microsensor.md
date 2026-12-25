# Micro sensor ↔ Pi: protocol contract

**Protocol 1.** The firmware is in `firmware/microsensor` (its own, not ESPHome). Any firmware that follows
this file works with Venus OS mods. Pi side: `microsensor_link.py` (pure helpers),
`microsensor.py` (driver), the micro sensor section of `web_ui.py`. Background and flows:
[../venus-os-mods/microsensor-handover.md](../venus-os-mods/microsensor-handover.md).

## Identity

- `id`: the last 3 bytes of the MAC address, as 6 lower-case hex digits (`a1b2c3`).
- `type`:

  | Type | Sensor |
  |---|---|
  | `air` | SCD40 (CO₂, temperature, humidity) |
  | `presence` | LD2410C radar |

  New types are added here first.

## 1. Hello (sensor → Pi, UDP broadcast, port 41900)

The sensor sends a hello every 10 s while unpaired, and every 60 s once paired:

```json
{"microsensor":1,"id":"a1b2c3","type":"air","name":"Van air","fw":"1.0.0","ip":"192.168.1.50","paired":false}
```

- `"microsensor"` is the protocol number.
- The Pi forgets a sensor after 120 s of silence.

## 2. Pairing (Pi → sensor)

`POST http://<sensor>/api/pair` with the body `token=<random key>&port=8088`.
- **2xx:** the sensor is paired and stores the key.
- **Anything else** (for example, already paired with another Pi): the Pi refuses to add the sensor.

## 3. Status (Pi → sensor, every 5 s)

`GET /api/status?pi=1&armed=0|1[&alt=<m>][&t=<Unix s>]` with the header `X-Token: <key>`.
- `armed` follows the van alarm.
- `alt` is the GPS altitude, used for CO₂ pressure compensation.
- `t` is the Pi's clock (mods 2.36.39+, only once it is set): firmware 1.0.18+ dates its history with it. Older
  firmware ignores it. The sensor also takes the time from the internet (SNTP) and from the page (`t=` there too);
  the best source wins: internet, then Venus OS, then the phone. `/api/status` shows `clock: {now, src}`.
- `net.join` (1.0.18+): the last join from the page, `{ssid, st: trying|ok|failed, msg}`.

The answer is JSON. The Pi reads exactly these fields (`microsensor_link.air_values`, `presence_values` and
`hist_sample`, tested in `tests/test_microsensor.py`):

```json
{"id":"a1b2c3","type":"air","name":"Van air","fw":"1.0.1",
 "air":{"ok":true,"co2":640,"t":21.4,"rh":48,"level":"good"}}
{"id":"d4e5f6","type":"presence","fw":"1.0.1",
 "radar":{"ok":true,"present":true,"moving":true,"mv_cm":180,"still":false,"st_cm":0},
 "alarm":{"armed":true,"intrusion":false,"state":"armed"}}
```

| Field | Meaning |
|---|---|
| `air.ok` | `false` while the SCD40 has no reading yet; the Pi then publishes nothing |
| `air.co2`, `air.t`, `air.rh` | CO₂ in ppm, °C, % |
| `air.level` | The CO₂ colour band; `bad` (red) drives the CO₂ alarm input |
| `radar.ok`, `radar.present` | The radar answers; someone is there |
| `radar.moving` / `radar.mv_cm`, `radar.still` / `radar.st_cm` | The distance of a moving or still target, in cm |
| `alarm.armed`, `alarm.intrusion` | The sensor's own alarm, following the van alarm |
| `alarm.state` | `disarmed` / `exit_delay` / `armed` / `intrusion` |
| `unused` | 1.0.21+: the parts set to *not used* in the settings (group *In use*): `co2`, `climate` (air), `presence`, `alarm` (presence). The Pi leaves them out of Venus OS; no `co2` event while CO₂ is not used, and the alarm never arms while it is not used |

A sensor that has not answered for 60 s is shown as disconnected (`/Connected = 0`).

### Homey without an app (firmware 1.0.23+)

With the *Homey address* setting filled in, the sensor pushes to the Homey Pro's built-in webhook (no Pi needed):
`GET http://<homey>/webhook?event=<e>&tag=<v>` (Homey Pro 2023 / mini) or
`GET http://<homey>/api/manager/logic/webhook/<e>?tag=<v>` (2016–2019, setting *Homey model*). `<e>` is the
*Event name* setting or the sensor's name, lower case with `_` (`logic.cpp` `homeySlug`), plus:

| Event | Tag | When |
|---|---|---|
| `_co2`, `_temperature`, `_humidity` | ppm, °C (1 decimal), % | air: every *Send values every* (60 s) |
| `_co2_alarm` | `on` / `off` | air: CO₂ into / out of red |
| `_presence` | `on` / `off` | presence: at once; `off` after 3 s without anyone |
| `_intrusion` | `on` / `off` | presence: the sensor's alarm goes off / ends |
| `_test` | `ok` | the `homey test` command (*Test Homey* button) |

Up to 3 tries per event, 5 s apart; up to 8 waiting. `/api/status` has
`homey: {on, event, queued, ok_ago_s, last, err}`.

### Other readers (Homey app)

`GET /api/status` without `pi=1` needs no key and changes nothing, so other systems can read a sensor that is
paired with the Pi. The Homey app (`integrations/homey/com.venusosmods.microsensor`, `lib/parse.js`) does this:
it finds the sensors through the mDNS service `_microsensor._tcp` (TXT `type`, `id`, `fw`) and reads `id`, `type`,
`name`, `fw`, `air.{ok,co2,t,rh,level}` and `radar.{ok,present,moving,mv_cm,still,st_cm}`. Keep the mDNS service and
these fields like the Pi's.

## 4. Events (sensor → Pi)

`POST http://<pi>:8088/api/microsensor` with the body fields `id`, `token`, `event` and `value`.

| `event` | When |
|---|---|
| `intrusion` | Radar sees someone while armed |
| `clear` | Intrusion over |
| `co2` | CO₂ crossed the red level |

No PIN: the request is checked against the sensor's key. Wrong keys count towards the login lock-out.

## 5. Commands and settings (Pi → sensor, `X-Token` once paired)

- **Commands:** `POST /api/cmd` with `c=<command>`. The commands are `arm`, `disarm`, `reboot`,
  `factory-reset`, `calibrate <s>`, `frc <ppm>`, `led on|off`, `led test` (1.0.13+: red, green, blue), `fwget <url>`, `github-check`,
  `github-install`, `unpair` and (firmware 1.0.5+) `backup` with the form fields `ssid` and `pass`: the backup
  network (the phone hotspot), joined only while the van Wi-Fi is out of range; an empty `ssid` removes it. The
  status then has `net.bk` (its name) and `net.on_bk` (on it now); the Pi sends it when `net.bk` differs from
  the hotspot on its Backup Wi-Fi page (`routes_wifi.py`). Older firmware has no `net.bk`: the Pi sends nothing.
- **Settings:** `GET|POST /api/config`. It is a schema with the types `i f b s p g e`; `e` is a choice whose
  options in `o` are written `key:Label|…`. The mods page builds its settings dialog from it, leaving out the
  `Wi-Fi` group and folding `Advanced`. A new setting therefore needs no change on the Pi.
- **Also:** `GET /api/wifiscan`, `POST /api/wifi` (`ssid`, `pass`; since 1.0.24 `add=1`: only
  remember it, `try=1`: join, and go back when Venus OS is not heard there within 5 minutes; `net.add` in the status tells
  that the sensor knows both), `POST /api/wifi/forget`, `GET /api/log`.
  - `GET /api/wifiscan` (1.0.19+) scans in the background: `202` while it scans (the first call starts it), then
    `200` with the list once, or `503` when it failed. Ask again every second. Before 1.0.19 it answered `200` at
    once, after a blocking scan.
- **History for the sensor's own page (firmware 1.0.10+):** `GET /api/history`, open like `/api/status`.
  Air: `{"up":s,"now":s,"step":900,"air":[[t,co2,temp,rh],…]}`, one 15-min average per point.
  Presence: `{"up":s,"now":s,"events":[[t,"seen"|"empty"|"intrusion"],…]}`, the last 120 changes; `empty` comes
  after 30 s without anyone and carries the time they left. The Pi does not read it: it keeps its own 7 days.
  - **1.0.18+:** `now` is the sensor's clock (Unix s), 0 while it has none. With a clock, `t` is a clock time; without
    one, seconds since the start (as `up`). 48 h of air points, kept in the NVS (`hist`) through a restart: saved
    at each new point, a minute after a presence change and before a planned restart. A stay still open at a
    restart ends at the last save.
  - **1.0.10 – 1.0.17:** no `now`, `t` in seconds since the start, 7 days in RAM only.

## 6. Firmware

- **Published files:**
  - `firmware/microsensor/bin/VERSION` and `firmware/microsensor/bin/microsensor.bin` on `master`.
  - The image must be an ESP32-C3 app image (checked by `microsensor_link.check_image`).
- **Update:**
  - The Pi serves the image once at `http://<pi>:8088/fw/<random>.bin`.
  - It then sends `fwget <url>` (again after a timeout, up to 3 times) and reads `/api/status` every 3 s until
    `fw` changes: `ota.state` is `downloading`, `installing <n> %` or `failed` (with `ota.err`); a `failed`
    download is asked again, up to 3 times.
  - **Firmware 1.0.16+** keeps answering `/api/status` while it downloads, so the Pi shows the percentage, and
    waits 30 s (was 8 s) before it calls a download stalled. Older firmware is silent until it restarts.
- **Rollback (firmware 1.0.3+):** a new image runs on trial for a minute; if it crashes or hangs before that, the
  bootloader starts the previous firmware again. The status reports it in `ota.rolled_back` and `ota.trial`
  (added fields; the Pi does not need them).

## Still to settle for the new firmware

- `air.level` values other than `bad`: the Pi only tests for `bad`. Write the full list here once the
  firmware fixes them.
- Whether the hello also carries `proto_min` for future protocol changes.
