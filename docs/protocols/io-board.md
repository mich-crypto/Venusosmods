# I/O board ↔ Pi: protocol contract

**Protocol 1.** The firmware is in `firmware/io_board` (version in `config.h` `FW_VERSION`, released images in
`firmware/bin`). On the Pi it is read by these drivers:
- `esp32_hydro_tank.py`: fresh and grey water, water temperature, the link;
- `truma_heater.py`: the Truma heater;
- `io_board.py`: the 12 V system, outputs, inputs, USB-C, tilt, climate and phone.

The board is the hardware in `hardware/io-board`. Rev 0.5 is ordered and frozen.

## Transports

The Pi reads the board over the van Wi-Fi only (mods 2.37, firmware 5.25). The board must be on the same Wi-Fi as
the Pi (Wi-Fi mode `van`), or the Pi on the board's own network (`ap`).

| Transport | What | Pi code |
|---|---|---|
| Wi-Fi HTTP | Readings (`/api/status`, `/api/io`) and the commands as text (`POST /api/cmd`) | `esp32_wifi_link.py`, framing (`b'C' + command`, replies ended by EOT `0x04`) in `esp32_hydro_protocol.py` |

The Bluetooth broadcast (`VH`, company id `0xFFFF`) and the GATT link (`5f6d0001-…`) are gone. The board's Bluetooth
is only for the owner's iPhone (`phone`, `bt on|off`). A firmware before 5.25 still broadcasts; mods 2.37 ignores it.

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
- The water driver posts the image to the board's `POST /update` (the default), or sends `fwget <url>` and the board
  downloads it (firmware 4.1+). `ota begin|status|end|abort` (the Bluetooth update) answers an error from 5.25.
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
| 5.28 | Wi-Fi join feedback: `/api/status` adds `join` `{ssid, st, msg}` (`st`: `trying`, `ok`, `failed`; for 3 min after a `wifi join`); the `info` answer adds `jn` `{s, st, m}` (same, shorter keys); `/api/wifiscan` adds `o` (open network) and `k` (saved on the board). A typed password that is wrong is taken back: the board returns to the network it was on |
| 5.29 | Several networks: `wifi add <name>[TAB<password>]` remembers a network without joining it; `wifi try <name>[TAB<password>]` joins it and goes back to the previous one when Venus OS has not asked anything there for 5 minutes. When its network is out of range for 90 s the board joins the strongest other remembered one. The `info` answer adds `wa` (1: knows both commands). While on a Wi-Fi and not heard by Venus OS for 30 s it broadcasts `vom-io hello` every 15 s (UDP, port 41237, the water driver's notice port): the Pi takes the address when the one it has does not answer |
| 5.29 | Truma: `op` can be `cooling down` (was `starting`, with heating and hot water off). `truma set power=0` alone means gas; a BOOST fan chosen on the CP plus is kept with a new set point while the panel would offer it. New command `truma clock HH:MM[:SS]` sets the CP plus's clock; the `truma` answer adds `clkset` (`""`, `wait`, `ok`, `refused`, `none`), and `clock` runs on between the CP plus's own reports |
| 5.27 | No protocol change in fields: `power.low` is always `false` and `power.low_v` and `usb.low_v` are `null` (no low-voltage protection on the board: the JK BMS protects the battery); `usb low` only answers that it is no longer used; `usb.block` no longer says `low battery` |
| 5.26 | Parts in use: every input, output and sensor can be set to *not used* (command `use <part> on|off`, parts `ebl out1 out2 usb in1 in2 in3 fresh grey water climate tilt truma`). The `io` answer adds `unused` (list of part keys) and `use` (`[{k, l, used}]`); `/api/status` adds `unused`; `out[]`, `in[]`, `usb` and `ebl` add `used`. A part not used is not driven or read: its commands answer `error … not used`, an output is switched off, an input is never `active`, a sensor is not polled. The Pi leaves it out of Venus OS and the pages; the names of outputs and inputs (`out[].name`, `in[].name`) show in Venus OS |
| 5.25 | No Bluetooth link to the Pi: no `VH` broadcast, no GATT service, `ota …` answers an error. `wifi mode` takes `van` and `ap` (`auto` counts as `van`, `off` is refused); a saved `auto` or `off` starts as `van`. The AP fallback starts when the Pi is silent over Wi-Fi for 15 min. Fields kept with fixed values: `ble_adv` false, `ble_conn` 0, `ble_restarts` 0; `bt` and `mac` are the iPhone Bluetooth |
| 5.10 | `fw_ota`: `rolled_back` (the last update did not start and the previous firmware runs again), `trial` (a new firmware runs its first minute). The PIN lock is on again |
| – | Truma schedules run on the Pi (`routes_truma.py`), not in the firmware: the CP plus clock has no weekday. The Pi sends `truma set heat=on room=<n>` / `heat=off` at a schedule's edges. A firmware that sends `truma.sch` itself still wins on the dashboard |
