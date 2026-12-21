# I/O board ↔ Pi: protocol contract

**Protocol 1.** The firmware is in `firmware/io_board` (version in `config.h` `FW_VERSION`, released images in
`firmware/bin`). On the Pi it is read by these drivers:
- `esp32_hydro_tank.py`: fresh and grey water, water temperature, the link;
- `truma_heater.py`: the Truma heater;
- `io_board.py`: the 12 V system, outputs, inputs, USB-C, tilt, climate and phone.

The board is the hardware in `hardware/io-board`. Rev 0.5 is ordered and frozen.

## Transports

The board offers the same data three ways. The Pi uses Wi-Fi when it can, and Bluetooth when it can't.

| Transport | What | Pi code |
|---|---|---|
| BLE advertisement | Tank level, volume, height, temperatures, grey rods; 16–19 bytes, company id `0xFFFF`, magic `VH`, protocol byte = 1 | `esp32_hydro_protocol.py` (format in its docstring), firmware `link_ble.cpp` `buildPayload()` |
| BLE GATT link | Commands as text: write `b'C' + command` to `5f6d0002-…`; the reply is notified on `5f6d0003-…` in chunks ending with EOT `0x04` | `ble_gatt.py`, UUIDs in `esp32_hydro_protocol.py` |
| Wi-Fi HTTP | The same commands and readings over the van Wi-Fi | `esp32_wifi_link.py` (same interface as the GATT client) |

## Wi-Fi HTTP API (firmware `link_wifi.cpp`)

| Request | Auth | Answer |
|---|---|---|
| `GET /api/status?pi=1` | none | Firmware `version`, `device_id`, `board` (`io` / `devkit`), PIN state, `mac`, `uptime_s`, Wi-Fi and BT state, fresh tank, `temps`, `truma`, `grey`. `pi=1` counts as a check-in by the Pi. |
| `GET /api/io?pi=1` | none | Same as the `io` command (below) |
| `POST /api/cmd?pi=1` body `c=<command>` | `X-Pin` header for commands that change something (firmware 5.1+) | The command's text answer |
| `GET /api/pins` | none | Pin map for the debug page |
| `GET /api/wifiscan` | none | Networks in range |
| `GET /api/dlog` | `X-Pin` | Debug log as text |
| `POST /update` | `X-Pin` | Firmware image, multipart field `fw` |

Without a PIN, a change answers `denied: PIN needed`. After too many wrong tries it answers
`denied: PIN locked after wrong tries, wait <n> s`.

## The `io` answer

The command `io` (and `GET /api/io`) returns one JSON object: `io <json>` over the link, plain JSON over HTTP.

```json
{"io":1,"fw":"5.8","board":"io",
 "power":{…},"ebl":{…},"fresh":{…},"water":{…},"grey":{…},"out":[…],"in":[…],
 "usb":{…},"tilt":{…},"climate":{…},"truma":{…},"lin":{…},"phone":{…}}
```

- `"io"` is the protocol number. A breaking change raises it (see [README.md](README.md)).
- Each section is written by one device file: `power` comes from `dev_power.cpp` `power_json()`, `truma` from
  `dev_truma.cpp`, and so on. The fields are defined there. A new field is added there and noted in the change
  log below.
- `io_board.parse()` reads it; `tests/test_io_board.py` holds samples.

## Commands

`help` on the board lists them all. Each device file answers its own (`<dev>_cmd`, help in `<dev>_help`):

| Group | Examples |
|---|---|
| General | `help`, `io`, `info`, `log`, `reboot`, `dlog [clear]` |
| Links | `wifi …`, `bt on\|off`, `fwget <url>`, `ota begin\|status\|end\|abort` |
| Devices | `ebl on`, `out 1 on`, `usb on`, `fresh`, `zero`, `sim 50%`, `grey`, `temp`, `vbat cal 12.80`, `tilt`, `truma …` |

## Firmware updates

- The Pi downloads the image from GitHub and checks it.
- It serves the image once at `http://<pi>:8088/fw/<random>.bin`.
- It sends `fwget <url>` over the link.
- The board downloads the image over Wi-Fi (firmware 4.1+).
- The micro sensors use the same pattern.

## Change log of the contract

| Firmware | Change |
|---|---|
| 2.7 | GATT link for check-in, Wi-Fi setting and short commands |
| 4.1 | `fwget`: firmware over Wi-Fi, started over the link |
| 5.0 | Board devices (`io` command, `io_board.py`) |
| 5.1 | PIN for changes (`auth <PIN>` on the link, `X-Pin` over HTTP) |
| 5.4 / 5.5 | Owner's phone over Bluetooth (`phone`) |
| 5.8 | `usb.state` (`charging` / `idle` / `blocked` / `off`), `usb.v`, `usb.block` |
| 5.12 | Backup network (the phone hotspot, joined only while the van Wi-Fi is out of range): command `wifi backup <name>[TAB<password>]` / `wifi backup -`; the `wifi` answer adds `bk` (its name, `""` = none) and `onbk` (1 = on it now), `/api/status` adds `on_backup` and shows the hotspot in `sta_ssid` while on it. The Pi sends the hotspot set on its Backup Wi-Fi page (`routes_wifi.py`) |
| 5.13 | Why joining a Wi-Fi failed: the `wifi` answer (`/api/info`) and `/api/status` add `sta_err` (text, `""` = none: "wrong password …", "network not found …", "… security …"); `/api/status` adds `joining` (true for 25 s after `wifi join` until connected). The Pi shows `sta_err` as `/Hydro/WifiError` |
| 5.22 | `/api/status` adds `fw_checked_s` (seconds since the last GitHub check, -1 = never). On a Wi-Fi with internet the board runs `fwcheck` by itself 20 s after joining, then every 6 h (30 min after a failed check) |
| 5.23 | `io.ebl` adds `keep` (keep 12 V on, default true) and `keep_paused` (after an `ebl off`). New command `ebl keep on|off` |
| 5.21 | Truma `poll` adds `gap` (ms since the last LIN frame, -1 = none yet). `lin` turns `LIN silent` only after 60 s without a frame (was 10 s: in standby the CP plus polls in bursts about 15 s apart). A change the CP plus fetched is offered again only after 30 s without its acknowledgement (was 10 s) |
| 5.20 | Truma response times: the `truma` answer adds `tr` (`id`, `age` ms, `st` [asked, fetched, accepted, confirmed] in ms after the change, `res` `wait`/`ok`/`refused`/`none`, `code`, `offers`, `merged`) and `poll` (`avg`, `max`, `ba`, `bamax` ms between the CP plus's polls / fetches, `ago`); new command `truma trace`. The board asks the CP plus to fetch on every poll while a change waits, a newer change replaces one not yet fetched (`merged`), and a change the CP plus never acknowledges is offered once more after 10 s, then dropped (`res` `none`) |
| 5.19 | Change notices: the board remembers the address of the last `?pi=1` request and, when an output, input, EBL state or the heater's status changes, sends one UDP packet to it: `vom-io io` to port 41236 (`io_board.py`), `vom-io water` to port 41237 (`esp32_hydro_tank.py`); at most one per 200 ms, only while the Pi talks to it over Wi-Fi. The packet carries no values: the Pi reads the board as usual. Two-way outputs report the asked state for 2 s after a flip (the load sense is settling) |
| 5.18 | No protocol change: the Tilt tab has a van picker that sends `tilt wheelbase <mm> <track mm>` |
| 5.17 | No protocol change: faster level smoothing (`EMA_ALPHA_CALM` 0.3, `EMA_ALPHA_SLOSH` 0.03) |
| 5.16 | Update from GitHub: command `fwcheck` (reads `firmware/bin/VERSION` over HTTPS) and `fwget latest` (the board's own `WEBPAGE-UPDATE-ONLY_…` file); `fwget` also takes `https://` addresses (checked against the built-in root certificates). `/api/status` adds `fw_latest` (newest version found, `""` = not checked), `fw_check` (`"checking"`, a reason it failed, or `""`), `fw_err` and `fw_busy` |
| 5.15 | No protocol change: after the CP plus acknowledges a heater or timer update, the `truma` answer shows the new settings at once (before: only after the CP plus's next status), and `pend` turns 0 with them; the board asks the CP plus to fetch an update every 1 s (was 5 s) |
| 5.14 | No protocol change: `GET /` is sent gzip-compressed (`Content-Encoding: gzip`, `web_page_gz.h` from `tools/gzip_page.py`); the page's Truma tab has the *Control the heater* switch (`truma answer on/off`, `lin.answer` / `lin.registered` in `/api/status`) |
| 5.11 | No change to the answer or the commands. The PIN lock is off again (`auth` is accepted and ignored, `pin set` declined) |
| 5.10 | `fw_ota`: `rolled_back` (the last update did not start and the previous firmware runs again), `trial` (a new firmware runs its first minute). The PIN lock is on again |
| – | Truma schedules run on the Pi (`routes_truma.py`), not in the firmware: the CP plus clock has no weekday. The Pi sends `truma set heat=on room=<n>` / `heat=off` at a schedule's edges. A firmware that sends `truma.sch` itself still wins on the dashboard |
