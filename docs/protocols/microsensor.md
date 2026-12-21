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

`GET /api/status?pi=1&armed=0|1[&alt=<m>]` with the header `X-Token: <key>`.
- `armed` follows the van alarm.
- `alt` is the GPS altitude, used for CO₂ pressure compensation.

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

A sensor that has not answered for 60 s is shown as disconnected (`/Connected = 0`).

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
- **Also:** `GET /api/wifiscan`, `POST /api/wifi`, `POST /api/wifi/forget`, `GET /api/log`.
- **History for the sensor's own page (firmware 1.0.10+):** `GET /api/history`, open like `/api/status`. Times are
  seconds since the sensor started (`up` is now on that clock); it is kept in RAM, so it starts again after a
  restart. Air: `{"up":s,"step":900,"air":[[t,co2,temp,rh],…]}`, one 15-min average per point, 7 days.
  Presence: `{"up":s,"events":[[t,"seen"|"empty"|"intrusion"],…]}`, the last 120 changes; `empty` comes after
  30 s without anyone and carries the time they left. The Pi does not read it: it keeps its own 7 days.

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
