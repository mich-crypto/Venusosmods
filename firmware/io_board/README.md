# I/O board firmware 5.29

Firmware for the **I/O extension**: the I/O board (`hardware/io-board`, ESP32-S3-WROOM-1-N8), **rev 0.5**. 5.8 follows rev 0.5: the RJ45 expansion
port is gone, the USB-C charger's output voltage is read (GPIO3) and the charger safety rules of
[BENCH-TEST.md](../../hardware/io-board/BENCH-TEST.md) are in `dev_usb.cpp`, and the battery reading
takes a 2-point calibration.
The only firmware in this repository; the ESP32 dev-board firmware (4.x) has been removed.

5.29: Wi-Fi is a tab of its own (a new board opens there). The board learns the networks Venus OS knows, joins
another known one when its own is out of range, and moves along when the Pi changes network (back after 5 minutes
without Venus OS). The iPhone Bluetooth switch is on this page; pins, console, LIN bus and simulation are under Debug.

5.28: Wi-Fi as on the micro sensor: Saved and Nearby lists (tap a saved network to connect, tap another for the
password), and under it what happens: connecting…, connected with the address, or "wrong password" (then the board
goes back to the network it was on and keeps the old saved password). `/api/status` adds `join`, `/api/wifiscan`
adds `o` (open) and `k` (saved), the `info` answer adds `jn`.

5.27: no low-voltage protection on the board any more (the JK BMS protects the battery): no battery LOW warning,
"keep 12 V on" no longer waits for 12.0 V, the USB charger no longer switches off at a low battery (`usb low` is gone).
Page: Outputs and Inputs as one list each (name, In use tick, settings next to it); 12 V one switch plus a start-up
tick; no Battery tab, no fresh-water Test card; input 1 is called "Input 1"; a warning before "Own Wi-Fi always".
Truma page: after several quick taps only the control tapped last carries the ring. Tilt tab: the level as a
picture (van seen from above, as on the dashboard).

5.26: every input, output and sensor can be set to *not used* (System → Parts in use, or `use <part> on|off`):
the board leaves it alone and Venus OS mods leaves it out of Venus OS, the pages and the alarms.

5.25: no Bluetooth link to Venus OS. The Pi reads the board over the Wi-Fi network only; the broadcast, the GATT
link and the Bluetooth update are gone. Wi-Fi modes are *Wi-Fi network* (default) and *Own Wi-Fi always*; a board
set to Bluetooth only or Off starts on the Wi-Fi network. Bluetooth stays on for the iPhone (alarm Auto mode).

5.24: one on/off switch, the same as on Venus OS mods and the dashboard, for the 12 V system, keep 12 V on, the
outputs, the USB-C socket and the Truma test switches (instead of On / Off buttons). Inside Venus OS mods (the Pi
relays the page) the file upload is hidden.

5.23: keep 12 V on (on by default). After a start the board switches the EBL's 12 V system on, and switches it on
again 15 s after it went off (front button, panel, power cut). "ebl off" pauses it until
"ebl on" or a restart; "ebl keep off" turns it off. `/api/status` `io.ebl` adds `keep` and `keep_paused`.

5.22: updates straight from GitHub, easy to find. On a Wi-Fi with internet the board checks GitHub by itself (20 s
after joining, then every 6 h); a newer version shows on every tab with an **Install** button. System → Firmware is
now the first card and says what to do when the board has no internet. `/api/status` adds `fw_checked_s`.

5.21: Truma in standby. With the heater off the CP plus talks only every ~15 s, so the board now says "LIN silent"
after 60 s without a frame (was 10 s: the link seemed to drop every 15 s) and waits 30 s for the CP plus to take a
change (was 10 s: it re-offered changes for nothing). `poll` adds `gap` (ms since the last frame). The Truma tab has
one row each for Heater (Off, 8°, 17°, 21°, 23°), Hot water and Fan, and All off; the tapped button shows the
progress with a ring instead of a step line.

5.20: Truma response times. Each heater change is traced (CP plus asked, fetched, took it, heater shows it) in the
`truma` answer (`tr`, `poll`) and `truma trace`. The board asks the CP plus on every poll, a newer change replaces
one not yet fetched, and a change the CP plus never acknowledges no longer blocks the next ones. The board's
Truma tab has the same dial, buttons and presets as the mods page and the dashboard.

5.19: the board tells the Pi at once (one UDP packet, `vom-io io` / `vom-io water`) when an output, input, EBL state
or the heater changes, so Venus OS shows it within about half a second. Two-way outputs (wall switch) show the asked
state for 2 s after a flip, so a repeated "off" no longer switches the light back on.

5.12: a backup network, the dashboard phone's hotspot (`wifi backup`, set by the Pi): when the van Wi-Fi has been
gone for 90 s and the hotspot is in range, the board joins it; it goes back when it sees the van Wi-Fi again
(`wifi_backup.h`, the same logic as the micro sensors, tested on the PC). Only in Wi-Fi mode `van`.

5.11: the PIN lock is off again (see "PIN"), and the board's page has less text: explanations sit behind a small
**i**. Nothing else changed: the `io` answer and every command stay the same.

5.10: the PIN lock is on again (see "PIN"), and a firmware update is kept only once it runs: after an update the
board runs the new firmware on trial for a minute; if it crashes or hangs before that, the bootloader starts the
previous firmware again (`ota_guard.h`). The `io` answer reports it in `fw_ota` (`rolled_back`, `trial`).

5.9: the board's own page (http://192.168.4.1) has the look of the Pi's dashboard and mods page (dark, rounded
panels, blue pill tabs and buttons). Only the page changed; the `io` answer and the commands are the same as 5.8.

## Tabs

Open `io_board.ino` in the Arduino IDE: every file below is a tab.

| Tab | What |
|---|---|
| `io_board.ino` | `setup()` / `loop()` only |
| `config.h` | settings (filter, thresholds, Wi-Fi name, intervals) |
| `pins.h` | pin plan of the board (`tests/test_firmware.py` checks it against the KiCad files) |
| `common.h`, `devices.h` | shared declarations; every device has `<name>_begin/_poll/_cmd/_json/_help` |
| `dev_power.cpp` | battery voltage (ST1 blue, 100 k / 22 k on GPIO10), `vbat cal` (1 or 2 points: gain and offset) |
| `dev_ebl.cpp` | EBL 119: ON/OFF pulses (GPIO35/36), "12 V on" and mains (GPIO37/42) |
| `dev_fresh.cpp` | fresh water: pressure sensor, filter, fill tracking, calibration, tanks |
| `dev_watertemp.cpp` | water temperature probe (DS18B20, GPIO5); temperature 2 is the SHT40 |
| `dev_grey.cpp` | grey water rods (GPIO9 common, GPIO1/2/7/8), pulsed both ways |
| `dev_outputs.cpp` | Output 1/2 relays (GPIO38/39), load sense (GPIO14/6), `direct` or `twoway` |
| `dev_inputs.cpp` | inputs 1–3 (GPIO11/12/13), name, active high/low |
| `dev_usb.cpp` | USB-C tablet charger: on/off (GPIO41), output voltage (GPIO3), off when hot (70 °C) or when the battery reading drops as it starts (J5 ground) |
| `dev_tilt.cpp` | LIS3DH: pitch, roll, mm to raise each wheel, movement |
| `dev_climate.cpp` | SHT40: temperature, humidity, dew point |
| `dev_truma.cpp` | Truma CP plus: answers like an iNet box (GPIO17/18/21), settings, simulation |
| `truma_lin.cpp` | the LIN / iNet box protocol itself, no Arduino code (tested on a PC: `tests/firmware`) |
| `dev_led.cpp` | status LED (GPIO48) |
| `link_ble.cpp` | Bluetooth broadcast ("VH" v1, 19 bytes, name "VHT") + GATT link + firmware over Bluetooth |
| `link_wifi.cpp` | Wi-Fi modes, web server, `fwget`, firmware upload |
| `cmd.cpp` | command dispatcher, `help`, `io` |
| `web_page.h` | the board's own page, **one tab per device** (Overview, Battery, 12 V system, Fresh water, Grey water, Outputs, Inputs, USB, Tilt, Climate, Truma, System) |
| `util.cpp` | debug log, JSON helpers |

## Two builds: I/O board and dev board

`BOARD_DEVKIT` in `config.h`: `0` = the I/O board, `1` = an ESP32-S3 dev board for testing (fresh
water, water temperature with 2 probes on GPIO5/6, grey rods with the ESP32's own pulls, Truma LIN on
GPIO17/18, the links). The board-only devices then do nothing and their tabs are hidden on the page.
With arduino-cli: `--build-property compiler.cpp.extra_flags=-DBOARD_DEVKIT=1`, Flash Size 4MB,
partition scheme *Minimal SPIFFS (1.9MB APP with OTA)*.

## Build (I/O board)

Arduino IDE or arduino-cli, **esp32 core 3.3.x**, board **ESP32S3 Dev Module**:
USB CDC On Boot *Enabled*, Flash Size *8MB*, PSRAM *Disabled*,
Partition Scheme *8M with spiffs (3MB APP/1.5MB SPIFFS)*. Libraries: OneWire, DallasTemperature.

```bash
arduino-cli compile --fqbn esp32:esp32:esp32s3:FlashSize=8M,PartitionScheme=default_8MB,CDCOnBoot=cdc,PSRAM=disabled firmware/io_board
```

Checked (5.10): compiles without errors with core 3.3.13 (1.47 MB of the 3 MB app slot, 59 kB RAM; the
only warnings come from the OneWire library, the core's gpio.h and one in `dev_phone.cpp`). The page was checked in a browser against made-up data (all tabs, no script errors).
**Not run on the board yet**: it has not been built.

## PIN

**Off** (`USE_PIN 0` in `config.h`): a stored PIN is ignored (it stays stored) and `pin set` is declined; everything
is open, as in 5.2 - 5.9. It was on only in 5.10. The Pi's mods page has no login either (`[web] login = no`, the
default again since mods 2.35.0). `USE_PIN 1` brings the lock below back.

A 6-digit PIN protects every change (switching, settings, calibration, firmware); readings stay
open. Wi-Fi: the `X-Pin` request header (the page asks once per browser tab; a website can't add the
header to a request it sends behind your back). Bluetooth: `auth <PIN>`. USB serial never asks:
`pin clear` there removes a forgotten PIN. 5 wrong tries lock it for 5 minutes.
The Pi's `[web] pin` is the same PIN: the Pi sets it on the board by itself (`pin set` at each
check-in, which the board only takes from someone who knows its current PIN, or while it has none).
Without a PIN the board is open, as before, and its page says so. Code: `pin.cpp`.

## Wi-Fi and Venus OS

* Own Wi-Fi: **IOextension-1** (password `watertank` until changed on the page), page at
  http://192.168.4.1 or http://watertank.local (the Pi falls back to that name).
* `esp32_hydro_tank.py` (tanks, water temperature, Truma) and `io_board.py` (everything else) talk
  to it over Wi-Fi or Bluetooth. `info` has `"io":1`; `io` (command) and `GET /api/io` return
  everything the devices report; `/api/status` has the tank fields plus `"io"`.
* The owner's iPhone (5.4, `dev_phone.cpp`): `phone pair` restarts into a pairing mode ("Van alarm" in the
  iPhone's Bluetooth settings) to learn the iPhone's identity key; then a passive scan (30 ms every 300 ms)
  recognises the iPhone's changing Bluetooth address. `io` → `"phone":{"paired","seen","rssi"}`.
* `GET /api/pins` (5.3): the pin plan of this build (GPIO, function, plug, type, level of the digital inputs);
  the page shows it under System → *Pins (GPIO)*.

## Commands

`io`, `vbat [cal <V> | cal reset]`, `ebl [on|off|toggle]`, `out [<n> on|off|toggle | mode direct|twoway | name <text>]`,
`in [<n> active high|low | name <text>]`, `usb [on|off | low <V> | reset]`, `tilt [level | axes <fwd> <left> | wheelbase <mm> [<track>]]`,
`climate [offset <C>]`, `truma lin`, `truma log on|off`, `truma answer on|off`. Plus the tank, Wi-Fi and update commands; `help` lists them all.

## Not done / to check at bring-up

* **Truma**: the board answers like Truma's iNet box (protocol from the open-source projects
  inetbox.py and esphome-truma_inetbox, written anew; tested on a PC with frames recorded on real
  heaters, `tests/firmware/test_truma_lin.cpp`). Not yet tried on the heater. First use: on the
  CP plus run Settings → PR SET so it finds the board. `truma lin` shows the bus; `truma answer off`
  makes the board only listen. Assumed but unchecked: the warning/error class of a code (status 1 =
  warning), and that the 3 ms gap rule ends a frame correctly on the real bus.
* Grey rods: threshold 1200 mV assumes the board's 1 k / 100 k network; check wet/dry values with `grey`.
* Tilt: set `tilt axes` to how the casing sits, then `tilt level` on level ground.
* Outputs: the load sense threshold (about 30 mA) comes from the parts values, not measured.
* USB charger limits (70 °C, 12.8 V for LiFePO4, 0.3 V ground drop) are from the design audit, not measured: check them at bench-test steps 9–11.
* Venus OS side: `data/shared_drivers/io_board.py` (switch pane, inputs, climate), the *I/O board* tab
  on the mods page, and the ready-made files in `firmware/bin` (`*_io_board*`).
