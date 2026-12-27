# What works with what

Venus OS mods has four parts with their own version numbers:

| Part | Version lives in | Released as |
|---|---|---|
| Venus OS mods (Pi) | `VERSION` in `data/shared_drivers/web_ui.py`, [CHANGELOG.md](../CHANGELOG.md) | `update.sh` installs the `master` branch |
| Van Display app | The `display-v*` tag | GitHub release (`.github/workflows/display-app.yml`) |
| I/O board firmware | `FW_VERSION` in `firmware/io_board/config.h`, `firmware/bin/VERSION` | Images in `firmware/bin` |
| Micro sensor firmware | `FW_VERSION` in `firmware/microsensor/microsensor/config.h`, `firmware/microsensor/bin/VERSION` | Image in `firmware/microsensor/bin` |

The contracts between them are in [protocols/](protocols/README.md).

## Update order

Always: **Venus OS mods → I/O extension → micro sensors, one by one.** New mods work with older firmware, so nothing
stops working while the devices still wait; new firmware may need the new mods. **Update all** on Settings → Updates
does this by itself (`routes_updates.py`): the next one starts only when the one before runs its new version, a device
that is not connected is skipped, and the run stops when an update fails. The buttons per device keep the same order (the
server refuses one that is not next). The Van Display app shows the pages of the Pi and can be updated at any time.

So a firmware or protocol change only adds fields: new mods must keep working with older firmware.

## Features that need a minimum version

| Feature | Mods | I/O firmware | Micro sensor | App |
|---|---|---|---|---|
| Truma, tanks, outputs over Wi-Fi | 2.x | 5.0 | – | – |
| Changes protected by the PIN | 2.x | 5.1 | – | – |
| USB-C charger state | 2.x | 5.8 | – | – |
| Micro sensors | 2.20.0 | – | proto 1 | – |
| Dashboard Climate, weather, starter battery | 2.21.0 | – | – | Dashboard in WebView, any version |
| Truma schedules (dashboard Heater page, run by the Pi) | 2.21.0 | 5.1 (`truma set`) | – | – |
| System card, Devices dropdown | 2.21.0 | – | – | – |
| Micro sensor updates from this repository | 2.21.0 | – | firmware 1.0.1 | – |
| Micro sensor update followed to the end (log per sensor, retries, percentage) | 2.36.36 | – | 1.0.1 (percentage from 1.0.16) | – |
| Micro sensor clock from Venus OS (`t=`), the page's graphs kept through a restart | 2.36.39 | – | 1.0.18 (also internet, phone) | – |
| Settings page, Wi-Fi picker, factory phone | – | – | – | Next `display-v*` release |
| Output names set on the Pi (`ebl_name`, `out1_name` …) | 2.30.6 | 5.0 (names stay on the Pi) | – | – |
| Mods page reorganised (Systems / Devices, Battery charge control, JK BMS) | 2.31.0 | 5.0 | proto 1 | – |
| Login on by default, first PIN chosen on the page | 2.33.0 | 5.10 (PIN lock on again; 5.1+ takes the PIN) | – | – |
| Firmware rollback after a failed update | – | 5.10 (`fw_ota`) | firmware 1.0.3 | – |
| Previous mods version, backup and restore | 2.33.0 | – | – | – |
| Energy outlook, usage statistics, system health, your own rules | 2.34.0 | – | – | – |
| iPhone app via Tailscale, less text | 2.35.0 | 5.11 (page text) | firmware 1.0.4 (page text) | – |
| No PIN again (login off by default) | 2.35.0 | 5.11 (PIN lock off) | – | – |
| Backup Wi-Fi: the phone hotspot while the van Wi-Fi is gone | 2.36.0 | 5.12 (`wifi backup`, `bk`) | firmware 1.0.5 (`backup`, `net.bk`) | 1.4.0 (switches the hotspot) |
| Whether current flows through output 1 / 2 (Inputs & outputs, dashboard Switches) | 2.36.11 | 5.0 (`out[].load` in the `io` answer) | – | – |
| The I/O extension updates itself from GitHub (its own page: System → Firmware) | – | 5.16 (`fwcheck`, `fwget latest`) | – | – |
| The I/O extension checks GitHub by itself and shows a new version on every tab | – | 5.22 (`fw_checked_s`) | – | – |
| The I/O extension keeps the EBL's 12 V system on (after a start and when it went off) | – | 5.23 (`ebl keep`, `io.ebl.keep`) | – | – |
| Wi-Fi joining the same everywhere: saved and nearby networks, connecting / connected / wrong password under the list; Device pages card with links to every device | 2.37.4 | 5.28 (`join`, `jn`; older boards: no message, the rest works) | firmware 1.0.22 (page only) | – |
| Set the CP plus's clock (Heater page) | 2.38.0 | 5.29 (`truma clock`) | – | – |
| Car radio page: which wheel to raise, in cm per wheel (also on the Van level page) | 2.38.0 | 5.0 (`tilt.wheels`) | – | 1.5 for *Car radio* in the app; any browser with `?view=car` |
| Update all in a fixed order (mods, I/O extension, sensors one by one) | 2.38.0 | 5.0 (from 5.29 its page inside the mods leaves installing to Updates) | 1.0.1 | – |
| One Wi-Fi for the whole van: devices learn the networks of the Pi, come along to a new one, change to another known one by themselves | 2.38.0 | 5.29 (`wifi add`, `wifi try`, `wa`, hello; older boards stay on their network) | firmware 1.0.42 (`add`, `try`; older sensors stay) | – |
| Homey support removed again (it was only in 1.0.23); a sensor on 1.0.23 stops pushing to Homey once updated | – | – | firmware 1.0.24 | – |
| Find My trackers nearby (AirTag and Find My tags, Bluetooth, listen only) on the sensor's page; on by default, Settings → Trackers | – | – | firmware 1.0.25 | – |
| 1.0.41: page only: the phone lists are only rebuilt when they change (taps on Test / Rename / Remove were lost on phones). 1.0.40: page only: Test per phone (live signal bars, seconds since last heard, when it turns Away, how to test). 1.0.39: page only: phone setup (Add iPhone, Rename, Remove, History) moved to the Settings tab; Status keeps a small read-only row per phone. 1.0.38: LED breathes blue while adding an iPhone, 3 blue flashes when the new phone is first heard, red flashes on failure; `phones.pairing` stays −1 until the sensor really advertises, and a Bluetooth start failure ends pairing with `fail:`. 1.0.37: page only (Add iPhone popup drawn as an iPhone with the three screens to tap; slimmer radar view); no contract change. 1.0.36: phone history (`phones.log`, `now`, `up`): the last 30 arrived/left events, kept through restarts. 1.0.35: phones only (watches dropped), a simple Phones card with an Add iPhone popup; `phones.here`, `phone-ack`, `msg` as `ok:`/`fail:`; Venus Mods side still to do (docs/microsensor/handover-phones.md). 1.0.34: guided Add watch (finds the device held against the sensor; `learn.found`, `device-skip`). 1.0.33: Add device (watches, tags, beacons with a fixed address; `device-*` commands, `dev` and `learn` in `phones`). 1.0.32: the card shows what the last matched packet is (`phones.bt.last`, `id0`). 1.0.31: phones also matched by their identity address (from the bonds; `phones.bt.by_id`); pairing restarts wait out the 1-min update trial. 1.0.30: pairing starts Bluetooth after Wi-Fi (8 s) and logs each step. 1.0.29: pairing runs in its own restart; Bluetooth fully off for HTTPS; `phones.bt.free_kb`. 1.0.28: phones matched in any byte order, Bluetooth counters on the card (`phones.bt`). 1.0.27: GitHub errors say why (DNS, TLS, clock, memory). 1.0.26: Paired iPhones nearby instead of Find My tags (`phones` replaces `trk` in the status; the Pi reads neither); Bluetooth off while talking to GitHub | – | – | firmware 1.0.26 | – |
| No low-voltage protection on the I/O extension (the JK BMS protects the battery); names of outputs and inputs kept the same on the board, in Venus OS and in Venus OS mods | 2.37.3 | 5.27 (older boards work: their LOW warning is simply not shown) | – | – |
| Any input, output or sensor can be set to *not used*: left out of Venus OS, the pages and the alarms; names given on the I/O extension show in Venus OS | 2.37.2 | 5.26 (`use`, `unused`) | firmware 1.0.21 (`use_*` settings, `unused`) | – |
| No Bluetooth link between the I/O extension and Venus OS: the Pi reads it over the Wi-Fi network only, set up by its address | 2.37.0 | any on the van Wi-Fi (5.25 drops the broadcast, the GATT link and Bluetooth-only mode) | – | – |
| The I/O extension's own page inside Venus OS mods (Devices → I/O extension → Settings, relayed by the Pi) | 2.36.43 | any (upload hidden from 5.24) | – | – |
| Why the I/O extension could not join a Wi-Fi (Devices → I/O extension) | 2.36.7 | 5.13 (`sta_err` in `/api/info` and `/api/status`) | – | – |
| Truma: no false "LIN silent" while the heater is off; Heater / Hot water / Fan rows, ring on the tapped button | 2.36.30 (rides through gaps up to 60 s with any firmware) | 5.21 (60 s silence rule, 30 s acknowledgement wait, `poll.gap`) | – | – |
| Truma: one heater control on every screen, step line, Response times | 2.36.29 | 5.20 for the CP plus steps (`tr`, `poll`); older firmware: Pi and board steps only | – | – |
| Controls react at once, changes pushed to open pages (`/api/events`) | 2.36.19 | 5.19 for board changes within ~0.5 s (older: the next poll, 2 s) | – | – |

**Last check (mods 2.31.1):**
- I/O board 5.8: every `io` field `io_board.py` reads is written by the firmware (`power`, `ebl`, `out`, `in`, `usb`,
  `tilt`, `climate`, `phone`).
- The `truma` fields the heater page reads match `dev_truma.cpp`, including `truma set` with the presets' values.
- Micro sensor protocol 1: `air`, `radar` and `alarm` match `scd40.cpp`, `radar.cpp` and `logic.cpp`; its host
  tests pass.
- No firmware change is needed.

**Rule:** when the Pi sees an older firmware than a feature needs, it says "update the firmware" for that
feature. It does not hide the feature silently or show wrong values.
