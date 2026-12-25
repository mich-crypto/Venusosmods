# Ready-made firmware: I/O extension 5.29

Built from `firmware/io_board`, esp32 core 3.3.13, board *ESP32S3 Dev Module*, USB CDC On Boot
enabled, PSRAM disabled. Device id 1, own Wi-Fi `IOextension-1` / password `watertank`.
Two builds of the same firmware:

| Hardware | First flash over USB, address **0x0** | Updates (Venus OS page, or the board's own page) |
|---|---|---|
| **I/O board** (`hardware/io-board`), 8 MB flash, partitions *8M with spiffs* | `FLASH-AT-0x0_io_board_full.bin` | `WEBPAGE-UPDATE-ONLY_io_board.bin` |
| **ESP32-S3 dev board** (DevKitC or clone, for testing), 4 MB layout *Minimal SPIFFS (1.9MB APP with OTA)*: works on 4, 8 and 16 MB boards | `FLASH-AT-0x0_devboard_full.bin` | `WEBPAGE-UPDATE-ONLY_devboard.bin` |

`VERSION` is the version of these files; the Venus OS page compares it with the board's and picks the
right update file by itself (the board reports which hardware it is; firmware 4.x counts as a dev board).

* First flash in the browser: https://espressif.github.io/esptool-js/ (Chrome/Edge on a computer).
* Board's own page: join `IOextension-1` (or `Watertank-1` while it still runs 4.x), open
  http://192.168.4.1, *Firmware update* (System → Firmware in 5.0), upload the `WEBPAGE-UPDATE-ONLY_…` file.
* 5.29: Wi-Fi has its own tab; remembers networks from Venus OS, changes to another known one by itself, moves along with the Pi.
* 5.28: Wi-Fi: saved and nearby networks, and connecting / connected / wrong password right under the list.
* 5.27: no low-voltage protection on the board (the JK BMS does it); simpler Outputs, Inputs and 12 V tabs, no Battery tab; one ring on the Truma page after several taps; the level as a picture on the Tilt tab.
* 5.26: any input, output or sensor can be set to *not used* (System → Parts in use).
* 5.25: no Bluetooth link to Venus OS: the Pi reads the board over the Wi-Fi network only. Bluetooth stays for the iPhone.
* 5.24: the same on/off switch as Venus OS mods and the dashboard.
* 5.23: keep 12 V on: the board switches the EBL's 12 V system on after a start and when it went off (setting on the 12 V system tab).
* 5.22: the board checks GitHub for updates by itself when it is on a Wi-Fi with internet; a new version shows at the top of its page with an Install button.
* 5.21: the heater no longer seems to drop off the LIN bus while it is off (the CP plus talks only every ~15 s then); the Truma tab has one row each for Heater, Hot water and Fan, and the tapped button shows the progress with a ring.
* 5.20: the heater: each change is timed step by step (mods page → Heater → Settings → Response times); a change the CP plus never answers no longer blocks the next ones; the Truma tab has the same dial as Venus OS.
* 5.19: switches and the heater answer faster: the board tells Venus OS at once when an output, input or the heater changes. A light with a wall switch no longer turns back on when "off" is tapped twice.
* 5.18: Tilt tab: a van picker (Citroën Jumper / Fiat Ducato / Peugeot Boxer, 5.0 to 6.4 m) sets the wheelbase and track.
* 5.17: the fresh-water level follows faster: within about 1 s in calm water (was 2 s), about 8 s while the water moves (was 25 s).
* 5.16: updates itself from GitHub: System → Firmware → Check for update → Install (the board must be on a Wi-Fi with internet). The Truma tab's buttons show the heater's state and light up as soon as they are tapped.
* 5.15: Truma changes are quicker: the board asks the CP plus to fetch a change every second (was 5 s) and shows the new setting as soon as the CP plus takes it.
* 5.14: the page is sent compressed (13 kB), so it arrives whole over the board's own Wi-Fi; the Truma tab has the *Control the heater* switch (answer as an iNet box; off by default).
* 5.13 says why joining a Wi-Fi failed (wrong password, not found / 5 GHz, security) and shows its address at the top of its page.
* 5.12 joins the dashboard phone's hotspot while the van Wi-Fi is gone (Venus OS mods 2.36.0: Settings → Backup Wi-Fi).
* 5.11 has the PIN lock off (it was on only in 5.10) (`firmware/io_board/README.md`, "PIN"): no PIN is needed on the board's page,
  and the Pi connects without one.
* The dev-board build only uses GPIO4, 5, 6 (water), 1, 2, 7, 8, 9 (grey rods), 17, 18 (Truma LIN),
  48 (LED) and 0 (BOOT): wiring in `docs/io-extension/wiring.md` ("Testing on a dev board"). Never put the
  I/O board build on a dev board: it drives GPIO35-37, which are the PSRAM on N8R8 / N16R8 modules.
