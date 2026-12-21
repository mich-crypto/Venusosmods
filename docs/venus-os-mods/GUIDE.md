# Step-by-step installation guide

## Quick start (most people stop here)

1. Open an SSH session to the Pi as `root` (Termius on an iPad works) and paste:

   ```sh
   wget -qO- https://raw.githubusercontent.com/mich-crypto/Venusosmods/master/get.sh | sh
   ```

2. It prints the address of the settings page and a 6-digit PIN. Open the address on your phone and press **Unlock**.
3. The **setup guide** opens by itself the first time (later: the *Setup guide* button at the top). Pick what you want to add:
   - **Gas bottle:** press the sensor's button, the guide finds it, press *Use this*, pick the bottle.
   - **Fridge:** switch the fridge on, the guide finds it, press *Use this*.
   - **Water tank:** the ESP32 sender is found the same way (build it with parts 2–4 below).
   - **Starlink** and **Battery (JK BMS)** are one step each.
4. Calibrate in the popup on the Gas or Water tab (*Calibrate*): press "empty" or "full" when the tank is, or move a slider
   to what the Mopeka app shows. No numbers to type.
5. *Where do I see it in Venus OS?* in the guide shows where each device appears on the Remote Console.

Run the same command again to update; your settings are kept. Everything below is the manual way and the reference
for building the water sensor.

This guide takes you from parts on the table to tanks and the fridge on your
Venus OS screen and in VRM. Work through it in order. Each part ends with a
check, so you know it works before moving on.

| Part | What | Time |
|---|---|---|
| 1 | Prepare Venus OS (root access, SSH, Bluetooth) | 15 min |
| 2 | Build and wire the ESP32 water sensor | 1–2 h |
| 3 | Upload the firmware to the ESP32 | 20 min |
| 4 | Calibrate the water tank | 30 min |
| 5 | Install the drivers on Venus OS | 20 min |
| 6 | Mopeka gas sensor | 10 min |
| 7 | Fridge | 10 min |
| 8 | Settings page in the browser | 5 min |
| 9 | Updates, troubleshooting, removal | – |

You need: the Raspberry Pi running Venus OS on the same network (Wi-Fi or
LAN) as a laptop, a USB-C **data** cable (some cables only charge), and
the parts from [wiring.md](../io-extension/wiring.md).

---

## Part 1 – Prepare Venus OS

1. Open the Remote Console: on the Pi's screen, or in a browser at
   `http://venus.local` (or the Pi's IP address).
2. **Enable superuser access.** In *Settings → General*:
   1. Set *Access level* to *User & Installer* (password `ZZZ`).
   2. Highlight *Access level* without opening it, then press and hold the
      **right arrow** key for 5 seconds. *Superuser* now appears.
   3. Choose *Superuser*, then *Set root password*.
   4. Turn on *SSH on LAN*.

   Menus differ slightly between Venus OS versions. Victron's
   "Venus OS: Root Access" documentation has the details for each.
3. **Bluetooth:** *Settings → Bluetooth* → enabled.
4. **Check:** on the laptop, open a terminal (Windows: PowerShell) and run:
   ```sh
   ssh root@venus.local
   ```
   If `venus.local` isn't found, use the IP address from *Settings →
   Ethernet / Wi-Fi*. You should get a `root@raspberrypi...:~#` prompt.
   Type `exit` to leave.

---

## Safety: PIN and network

> **For now the PIN is switched off** (mods 2.12, I/O extension firmware 5.2): the mods page, the dashboard and the
> I/O extension need no PIN. Anyone on the van network (and Tailscale) can change settings. `[web] login = yes` in
> `config.ini` brings the page login back; what follows describes the PIN when it is on.

* **One 6-digit PIN** protects everything: it is the login of the mods page (port 8088) and locks the
  I/O extension (switching, settings, calibration, firmware updates). Readings stay open. The
  installer prints it; change it on the mods page (*Unlocked ▾ → Change PIN*). The Pi sets the same
  PIN on the I/O extension by itself within 5 minutes. 5 wrong tries lock for 5 minutes.
* Forgot it: the PIN is in `config.ini` on the Pi (`[web] pin`). On the I/O extension, `pin clear`
  in the Serial Monitor over the USB cable removes it.
* **Not for the internet:** the page and the I/O extension speak plain HTTP and are meant for the van's
  own network. Never forward a router port to them; for remote access use VRM or Tailscale.
* Change the I/O extension's Wi-Fi password (default `watertank`) on its page, and keep the van Wi-Fi
  protected with a password of its own.

## Part 2 – The I/O extension (I/O board)

The **I/O extension** is the I/O board (`hardware/io-board`): it replaces the LT 100 panel and
reads the fresh water tank (pressure sensor on ST2), the grey water tank (rods on ST3), the water
temperature, switches the EBL 119 and two outputs, reads three inputs, the room climate and the
tilt, and talks to the Truma CP plus. Its own Wi-Fi is `IOextension-1`, its page
`http://192.168.4.1` or `watertank.local`.

**Soldering and wiring it in, step by step: [installation.md](../io-extension/installation.md).**
Connectors, pins and wire colours: [pinout.md](../io-extension/pinout.md). In short:

1. ST1 (EBL cable), ST2 (fresh water cable, now to the pressure sensor and the temperature
   probe), ST3 (grey water rods) plug in where the LT 100's plugs were.
2. J5 (WAGO push-in): 12 V AUX (EBL Spare 4) for the outputs and the USB charger; the CP plus 12 V.
3. Truma: an RJ12 cable from the CP plus chain to J8 or J9.
4. Don't put the pressure sensor in the tank yet; it's easier to test on the table.

**Check:** with the 12 V on, the status LED flashes dimly every 2 s.

---

## Part 3 – Upload the firmware to the I/O board

### 3.1 Install the Arduino IDE (once)

1. Download **Arduino IDE 2** from arduino.cc and install it.
2. *File → Preferences → Additional boards manager URLs*, add:
   ```
   https://espressif.github.io/arduino-esp32/package_esp32_index.json
   ```
3. *Tools → Board → Boards Manager*: search **esp32**, install
   **esp32 by Espressif Systems** version **3.3.x** (pick it in the version list; 2.0.17 works too, 4.0 does not yet).
4. *Tools → Manage Libraries*: install **OneWire** (Paul Stoffregen) and
   **DallasTemperature** (Miles Burton). Only needed with the DS18B20.

### 3.2 Open and configure the sketch

1. Download this repository (GitHub: *Code → Download ZIP*) and unzip it.
2. *File → Open* → `firmware/io_board/io_board.ino` (every device is its own tab).
3. Settings are in the **config.h** tab, pins in **pins.h** (from the board's netlist: leave them):
   * `SIGNAL_*`, `SENSOR_RANGE_MM`: the pressure sensor. The defaults are for the QDY30A 0–3.3 V,
     2 m range. From the datasheet: 1 m H₂O = 1000 mm, 10 kPa ≈ 1020 mm, 0.1 bar ≈ 1020 mm.
   * `DEVICE_ID`: leave at `1` unless you build a second board
   * The tank table: leave it. You calibrate later on the board's page, without editing code.

### 3.3 Board settings (*Tools* menu)

| Setting | Value |
|---|---|
| Board | **ESP32S3 Dev Module** |
| USB CDC On Boot | **Enabled** (otherwise you see no serial output) |
| Flash Size | **8MB** |
| PSRAM | **Disabled** |
| Partition Scheme | **8M with spiffs (3MB APP/1.5MB SPIFFS)** |
| Upload Speed | 921600 (use 115200 if uploads fail) |
| Port | the new COM / `/dev/ttyACM*` / `/dev/cu.usbmodem*` port |

The board's **USB-C programming socket** (J1) is the ESP32's own USB: with *USB CDC On Boot:
Enabled* the Serial Monitor works on it too.

### 3.4 Upload

1. Connect the board's programming USB-C, choose the port, click **Upload** (→).
2. If it hangs at `Connecting....`: hold the **BOOT** button (SW2), tap **RST** (SW1),
   release BOOT, and upload again. After uploading, tap **RST** once.

### 3.5 Check

*Tools → Serial Monitor*, **115200 baud**, line ending **Both NL & CR**.
You should see:
```
Tank: Wheel-arch tank 100 L, 38 points, 100.0 L, zero offset 0.0 mm
Advertising as VHT, MAC 34:85:18:xx:xx:xx
I/O board 5.8. Type 'help' for the commands.
```
* Type `status`: `signal` should be close to 0 V with the sensor in air (QDY30A 0–3.3 V).
* Dip the sensor into a bucket: `height` should rise by roughly the depth.
* `FAULT` = signal outside the fault limits: check wiring and the
  `SIGNAL_*` settings.
* `temps` lists the water probe (1) and the SHT40 on the board (2); `io` shows every device.

**Temperatures in Venus OS:** on the Pi's settings page, Water tab →
*Settings*, switch on *Publish temperature 1* / *2* and type their names. Each
then shows up as its own temperature sensor in Venus OS and VRM. (The names on
the I/O extension's page are for that page; Venus OS uses the names set on the Pi.)

Note the **MAC** for later (optional in config.ini).

### 3.6 The I/O extension's own Wi-Fi page (works without Venus OS)

The I/O extension has its own Wi-Fi network with a web page, for when the Pi is off
or Venus OS doesn't work. To save energy it is **not on all the time**
(firmware 2.7+). It switches on by itself:

* for the first **10 minutes after power-on**,
* for **30 minutes after pressing the BOOT button** on the ESP32,
* whenever **Venus OS is out of touch**: 2 minutes without a request over Wi-Fi, or
  15 minutes without a Bluetooth check-in when it only uses Bluetooth (the fallback:
  Venus OS down, Pi off, network broken) – firmware 4.13+,
* always, if *Sensor Wi-Fi* on the Venus OS page is set to *Own Wi-Fi always on*.

It never switches off while a phone is connected to it. The **green flash**
(every 2 s, dim) shows when its page is reachable.

**Sensor Wi-Fi** (Venus OS page → Water → Settings → Connection) is one switch:
*AP only* (own Wi-Fi always on), *Wi-Fi network* (joins your van Wi-Fi) or
*Bluetooth only* (saves energy, own Wi-Fi only as fallback). In detail:

| Switch position | What it does | Energy |
|---|---|---|
| **Bluetooth only** (default) | Pi and sensor talk over Bluetooth; the own Wi-Fi comes on only as above (power-on, BOOT button, Pi silent for 15 minutes) | lowest |
| **Wi-Fi network** | also joins one of its known networks; its page is then on the van network (link on the Water tab); own Wi-Fi only if neither the van Wi-Fi nor the Pi is there | medium |
| **AP only** | the own Wi-Fi "IOextension-1" is always on | highest |

Under *Wi-Fi network* both pages show the sensor's **known networks** (it
remembers up to 6 with their passwords): *Connect* joins one, ✕ forgets it.
*Scan for networks* lets the sensor look around; tap a network, type its
password, *Connect*, and it is known from then on. *Use the Pi's Wi-Fi* sends
the network the Pi is on, password included (it never passes the browser).

On the Venus OS page (sensor firmware 4.5+) every click goes to the sensor at
once over Bluetooth, in a few seconds: no *Save*, no driver restart. The own
page of the sensor (4.4+) has the same card. A phone that is only joined to the sensor's Wi-Fi doesn't keep it on; the
sensor's page must have been used in the last 10 minutes (firmware 3.7+). Its
page footer says why the Wi-Fi is on.

The Pi needs the **Sensor password** (the password of the I/O extension's own Wi-Fi,
default `watertank`) to change settings and update the firmware. If you change
the Wi-Fi password on the I/O extension's page, enter the same one there.

To use the page:

1. On your phone, join the Wi-Fi **IOextension-1** (password **watertank**).
   The phone may say "no internet": stay connected (*Use without internet*).
2. Most phones then open the page by themselves (like hotel Wi-Fi). If not,
   open **http://192.168.4.1** or **http://watertank.local** – type the
   `http://`, browsers otherwise try `https://`, which the I/O extension doesn't
   speak. Still nothing: switch mobile data off for a moment.

The page (firmware 4.5) shows at the top right a **breathing blue light**
(Bluetooth) with the time since Venus OS last checked in ("Venus OS 2 min";
red = no connection: Venus OS silent for 15 min, or not broadcasting) and a **Wi-Fi symbol** with the
network it is on, "AP on" or "off". Below: a drawing of the tank filling up,
litres, level, water height and sensor signal, with a small **→0** button
(tank empty: set zero). Then:

- **Tank**: pick which tank table is used. The built-in one is the wheel-arch
  tank (100 L). *Calibrate the tank* opens a window that explains the steps
  (Start with the tank empty, pour in known amounts and Record, then name it and
  *Save tank*); the result is a new tank in the list and is used right away.
  *Rename*/*Delete* work on saved tanks (up to 4).
- **Temperatures** with *Rename* per probe.
- **Wi-Fi settings**: *AP only / Wi-Fi network / Bluetooth only*. Under *Wi-Fi
  network* the **known networks** (up to 6, newest first): tap *Connect*, no
  password needed again; ✕ forgets one. *Scan for other networks*, tap one,
  type its password, *Connect*: it is then known. Plus *Hidden network* and the
  password of the own network.
- **Terminal**: send any serial command; *Show commands* lists them, a tap puts
  one in the input line.
- **Firmware update** (upload `WEBPAGE-UPDATE-ONLY_io_board.bin`;
  calibration and settings are kept).
- **Restart the sensor** (firmware 4.6, also `reboot` in the Terminal): back in
  about 10 s, settings and calibration are kept. The Venus OS page has the same
  button (*Restart sensor*) on the Water tab under Firmware; it goes over Bluetooth.

**Simulate a level (firmware 3.6+):** in the Terminal (or Serial Monitor):
`sim 50%` or `sim 300` (mm). The sensor broadcasts that level at once instead of
the sensor reading, to see how long Venus OS takes to show it. A red chip says
SIMULATION while it runs; `sim off` or 15 minutes ends it.

**Test mode:** *Test mode: fast reading* on the page (or `fast` in the Serial
Monitor) turns the smoothing off for 15 minutes: the level follows the signal
at once and the page updates 4 times a second. Handy on the bench with a
potentiometer on GPIO4 (outer legs 3V3 and GND, middle leg GPIO4; never 5 V).
It switches itself off after 15 minutes and at a restart.

**Status light:**

| Light | Meaning |
|---|---|
| **dim blue flash every 2 s** | Venus OS connected (over Wi-Fi, or Bluetooth) – normal operation (firmware 4.13+) |
| **dim green flash every 2 s** | own Wi-Fi (AP) "IOextension-1" up: join it to set the sensor up |
| **dim flash, blue and green taking turns** | Venus OS connected and the AP up (e.g. the first 10 minutes after power-on) |
| **dim red flash every 2 s** | error: sensor fault (check the wiring), or no Venus OS and no AP |
| **green and red, alternating fast (bright)** | new firmware is arriving from the Venus OS page; don't cut the power |
| off | still starting, or no power |

The Wi-Fi stays on (green) until the Pi has checked in over Bluetooth, which
needs I/O extension firmware 2.7+ and the current Pi software (the Bluetooth light on the
Water tab breathes blue), and always for the first 10 minutes after power-on.
`STATUS_LED_MAX` in `config.h` sets how bright it gets.

**Change the Wi-Fi password** on the page the first time. Name and password
defaults are in `config.h` (`AP_SSID_PREFIX`, `AP_PASSWORD_DEFAULT`); Wi-Fi mode *Off* keeps it off
except after pressing BOOT.

**Two calibrations, which one counts?** The I/O extension page calibrates the I/O extension
itself (what it broadcasts). The Pi's settings page can store its own table on
top; once it has one, Venus OS uses the Pi's table and only takes the water
height from the I/O extension. If you set a new *zero* on the I/O extension later, redo the
Pi's calibration too, or choose *Use the I/O extension's own table again* in its Calibrate popup.

### Does the I/O extension's Bluetooth work?

Check from both ends:

1. **The I/O extension:** its page (green light: join its Wi-Fi, or press BOOT) says
   *Bluetooth: broadcasting the level every 2 s*, how many devices are
   connected and when the Pi last checked in. In the Serial Monitor every
   status line ends with `ble=on` (`ble=OFF` = not broadcasting).
2. **Your phone:** the free app **nRF Connect** (iOS/Android) → *Scan*: a
   device **VHT** with manufacturer data `0xFFFF` must appear, updating every
   2 s. If it's there, the I/O extension is fine and the problem is on the Pi side.
3. **The Pi:** settings page → *Debug → Raw data → Water*: every received
   packet is listed. Overview: the driver `esp32_hydro` must be *running*. Its
   log over SSH: `tail -F /var/log/esp32_hydro/current | tai64nlocal`.

**Setting up a new or replacement sensor (like a Shelly)** (sensor 4.13): a new
sensor starts with Bluetooth and its own Wi-Fi (AP) on. The Pi finds it over
Bluetooth (setup guide, or the Water tab once the sensor ID matches); then *Settings →
Connection → Use the Pi's Wi-Fi* (or pick a network) sends the network over Bluetooth,
the sensor joins it, reports its address, and the Pi switches to Wi-Fi by itself.
From then on the sensor stops broadcasting on Bluetooth while Venus OS talks to it
over Wi-Fi; after 2 minutes without Venus OS, Bluetooth and the AP come back so it
can be reached again.

**Connection: Wi-Fi first, Bluetooth as fallback** (Pi 2.3.0, sensor 4.12): by
default (*Water → Settings → Connection to the sensor: Automatic*) the Pi learns the
sensor's address from its report and, when the sensor is on the same network,
reads it over Wi-Fi every 5 seconds: the level, every command, the live reading,
logs, the heater and firmware updates. When the sensor doesn't answer over Wi-Fi
for 15 seconds, Bluetooth takes over by itself, and Wi-Fi again as soon as it
answers. The status light on the Water tab says *Wi-Fi link* or *Bluetooth*.
*Wi-Fi network only* uses no Bluetooth at all; then *Switch the sensor's Bluetooth
off* gives Wi-Fi the whole radio (the sensor refuses "Bluetooth only" so it can't
cut itself off, and opens its own Wi-Fi if the Pi stops asking for 15 minutes).
*Sensor address* is optional (e.g. 192.168.0.110, best fixed in the router).

**Frost alarm** (Pi 2.5.0, on by default): while there is water in the tank (more
than 2 L) and the water temperature (probe 1) is 3 °C or lower, Venus OS shows an
alarm "… water 2.5 °C with 45 L – risk of freezing" (a digital input in alarm, so it
appears in the notifications and VRM like a bilge or smoke alarm). It clears 1 °C
above the limit. Limit, litres and probe: *Water → Settings → Frost alarm*.

**Grey water tank**: with the rod sender on ST3 of the
board, switch on *Water → Settings → Grey water tank*. It shows up in Venus OS as a
waste water tank (percent by the highest wet rod, litres with the tank size) and on
the Water tab with its rods; *Grey tank full alarm* raises an alarm when the top rod
(or the level you set) is reached.

**Truma codes in Venus OS**: a W code (warning) or E code (error) of the heater shows
as a warning or alarm in Venus OS, named with the code and its short meaning; the
Heater tab and the sensor's page show what to do. The full code list of the gas Combi
is built in.

**Truma heater (not yet tried at a heater)**: a Truma Combi with CP plus panel can be connected
to the I/O extension's ESP32 over its LIN bus, with a small transceiver chip. The
Pi side is ready: the **Heater** tab switches it on (*Settings → Truma heater: setup*). The
tab shows a dial thermostat (drag the ring or use − / +, the round button switches heating
on/off), the fan (Eco / High), hot water (off/eco/hot/boost) and the status; timer,
simulation, setup and the frost guard are folded away under **Settings** (gas Combi only); Venus OS gets the room temperature and the
controls on the switch pane. The LIN part of the I/O board firmware is written and tested on a PC with
recordings of real heaters, but not yet at a heater; wiring and first steps at the heater in [truma.md](../io-extension/truma.md). **Simulation**: the Heater tab (or
`truma sim on` on the sensor) starts a simulated heater, so Venus OS, VRM and both
pages can be tried without the heater; *Warning W 42* / *Error E 112* show how codes
appear. The sensor's own page has the same Heater card (power button, − / + set point,
hot water Off / Eco / Hot / Boost, codes), also on its own Wi-Fi.

**Water tab layout**: the tank level on top (litres, %, temperatures, tank drawing);
*Live reading*, *Firmware* and *Settings* are folded below and open with a tap
(Firmware opens by itself when an update is running or the link has trouble).

**Connection log, for long-term tests** (Water → Firmware → *Connection log*, or
Debug → Raw data → *Water link*): every Bluetooth exchange between the Pi and the
I/O extension, step by step (connect, services, what was sent without
passwords, the answer, how long it took, errors), gaps in the broadcasts, scan
restarts, and once an hour a summary (broadcasts received, gaps, check-ins
ok/failed). With sensor firmware 4.9 the Pi also collects the sensor's own log
at every check-in (lines marked `sensor`: connections, disconnects, password
checks, commands, Wi-Fi, updates, why it last restarted, times = time since the
sensor started). The log is kept across reboots in `/data/log/venusosmods/link.log`
(up to about 2 MB, then the older half is dropped). *Copy* takes what is shown,
*Download* the whole file. The sensor's own page has the same log under
*Debug log*, and `dlog` in its Terminal.

**The Pi hears nothing over Bluetooth until a reboot**: check the power supply first.
`dmesg | grep -iE "voltage|hci0"` on the Pi showing `Under-voltage detected!` and then
`Bluetooth: hci0: Frame reassembly failed` means the supply dips below about 4.63 V and
garbles the line between the Pi and its built-in Bluetooth chip; after that only a
reboot resets the chip. Use a proper supply (official Raspberry Pi adapter, or a 12→5 V
converter of 3 A or more set to 5.1–5.2 V) with a short, thick cable, and don't power
the I/O extension from the Pi's USB. The water driver records these kernel lines
in the Connection log the moment it stops hearing anything.

**Bluetooth scan stuck** (the log says "device not known to BlueZ" over and over
until a reboot): the water driver looks at all Bluetooth devices, not only the
sensor. If others (gas sensor, fridge, Victron, phones) are still heard, the sensor
is off or out of range and nothing is touched. Only when nothing at all has been
heard for 60 s does it restart its own scan (the other drivers keep theirs). It
switches the shared adapter off and on only after 3 minutes of total silence,
when no device is connected (e.g. the fridge), and at most once per 30 minutes
for all drivers together.

**"Connected" but a red Bluetooth light** on the Water tab ("the Pi can't connect to the sensor"): the
readings arrive (the sensor broadcasts, the Pi listens), but the short
connection for settings and updates fails. Sensor firmware 4.0 or newer fixes
dropped links with the Raspberry Pi's built-in Bluetooth; until it works the
sensor keeps its own Wi-Fi on as the fallback.

Nothing in 3. but the phone sees VHT: the Pi is out of range, its Bluetooth is
off (Venus OS: Settings → Bluetooth), or `device_id` in the Pi's settings
doesn't match `DEVICE_ID` in the firmware. From firmware 3.2 the I/O extension keeps
broadcasting while the Pi (or a phone) is connected to it.

### 3.7 Flashing from the browser (no Arduino IDE)

Ready-made files are in `firmware/bin/`. There are **two**, and the names
say where each one goes:

| File | Where |
|---|---|
| `FLASH-AT-0x0_io_board_full.bin` | USB, browser flasher, address **0x0** (bootloader + partition table + app) |
| `WEBPAGE-UPDATE-ONLY_io_board.bin` | the I/O extension's own page → *System → Firmware* (app only) |

No file needed for updates: when the I/O extension is on a Wi-Fi with internet, it checks GitHub by itself
(5.22) and its own page shows **Firmware 5.x available → Install** at the top of every tab (or *System → Firmware →
Check GitHub for an update*). Without internet, update it from Venus OS mods → Settings → Updates.

On a computer with **Chrome or Edge** (not an iPad/iPhone):

1. Open https://espressif.github.io/esptool-js/, plug in the board's programming USB-C, click
   *Connect* and choose the port. Won't connect: hold **BOOT**, tap **RST**,
   release BOOT, try again.
2. Click **Erase Flash** and wait until it's done.
3. Flash Address **0x0**, file **FLASH-AT-0x0_io_board_full.bin**,
   then *Program*.
4. Tap **RST**. The LED starts flashing (dim, every 2 s) after a few seconds.

These files use the defaults (QDY30A 0–3.3 V, 2 m, device id 1).

**Boot loop with `SHA-256 comparison failed` and `rst:0x7 (TG0WDT_SYS_RST)`**
in the serial monitor: the app-only file was flashed at 0x0, so there is no
bootloader. Erase the flash and flash the `FLASH-AT-0x0_…` file (steps 2–4).
The I/O extension's page refuses the `FLASH-AT-0x0_…` file the other way round.

---

## Part 4 – Calibrate the water tank

**Your wheel-arch tank:** the firmware already contains its filling chart,
calculated from the technical drawing ([tank-filling-chart.md](../io-extension/tank-filling-chart.md)).
Put the sensor at the bottom of the tank's leg, park level, empty the tank and
type `zero`. Then check with a few buckets as described in that chapter.

For any other tank, or to measure yours exactly, follow
[calibration.md](../io-extension/calibration.md). Short version, with the van level and the
tank empty:

```
zero
cal start
   (pour 10 L in, wait 30 s)
cal add 10
   (repeat until full)
cal save
```

No measuring container? Use the dimension calculator in calibration.md,
method B.

---

## Part 5 – Install the drivers on Venus OS

### 5.1 Copy the files

**From an iPad or phone (Termius or another SSH app), no computer needed:**
log in to the Pi and let it download the files from GitHub itself:
```sh
cd /tmp
wget -O vom.tar.gz https://github.com/mich-crypto/Venusosmods/archive/refs/heads/master.tar.gz
tar -xzf vom.tar.gz
cp -r Venusosmods-master/data/shared_drivers Venusosmods-master/data/etc /data/
rm -rf vom.tar.gz Venusosmods-master
```
The Pi needs internet access for this (it has it if VRM works). Then continue
with 5.2.

**From a computer**, in the folder where you unzipped the repository:

**macOS / Linux / Windows PowerShell:**
```sh
scp -r data/shared_drivers data/etc root@venus.local:/data/
```
On Windows you can also use **WinSCP** (SCP protocol, user `root`): copy
the folders `data/shared_drivers` and `data/etc` into `/data/` on the Pi.

### 5.2 Create the configuration

```sh
ssh root@venus.local
sh /data/shared_drivers/install.sh
```
The first run creates `/data/shared_drivers/config.ini` and stops.

### 5.3 Find your sensors

```sh
python3 /data/shared_drivers/diagnostics/test_venus_compatibility.py --scan 30
```
Press the Mopeka's sync button during the scan. The scan lists:
* `PASS Mopeka Standard  AA:BB:...` → the gas sensor is received. You don't
  need to note the MAC: the driver pairs with the sync button (Part 6)
* `PASS ESP32 tank id 1  ...` → the water sensor is received (MAC optional)
* `PASS Fridge candidate ...` → see Part 7

The upper part of the output checks the environment (Python, D-Bus,
velib_python, Bluetooth, config). Fix any **FAIL** before continuing.

### 5.4 Edit config.ini

```sh
nano /data/shared_drivers/config.ini
```
(`Ctrl+O`, `Enter` saves, `Ctrl+X` quits.) Set the fridge MAC, the bottle size and
`propane_ratio` for the Mopeka, and names. Every option is explained in the
file. Delete or ignore sections for sensors you don't have.

### 5.5 Enable the services

Only the ones you use:
```sh
sh /data/shared_drivers/install.sh mopeka_standard esp32_hydro fridge
```
This runs the diagnostics first and refuses to enable anything if one
reports FAIL. It links the services into `/service` and adds them to
`/data/rc.local` so they come back after reboots and Venus OS updates.

### 5.6 Check

* Remote Console: the **tanks** appear on the overview page and under
  *Device list*. The water temperature and fridge zones appear as
  temperature sensors in the *Device list*.
* Logs:
  ```sh
  tail -F /var/log/esp32_hydro/current | tai64nlocal
  ```
* Live D-Bus values: `dbus-spy` (arrow keys, `Enter` opens a service,
  `q` quits).
* **VRM:** after a few minutes, the tanks and temperatures appear on the VRM
  dashboard and in *Advanced* widgets. To rename a device, use its *Device*
  page on the GX; VRM picks the new name up.
* Reboot the Pi once (`reboot`) and check everything comes back.

---

## Part 6 – Mopeka gas sensor

**Pairing (no MAC needed):** leave `mac =` empty in config.ini. After
enabling the service, press the **sync button** on the Mopeka once, with the
bottle within Bluetooth range of the Pi. The log shows
`Paired with Mopeka AA:BB:...`, and the tank appears. The MAC is stored in
Venus OS settings, so it survives reboots and updates. Other Mopeka sensors
nearby (e.g. at a campsite) are ignored.
```sh
tail -F /var/log/mopeka_standard/current | tai64nlocal    # watch it pair
```
To pair a different sensor later:
```sh
dbus -y com.victronenergy.settings /Settings/Devices/mopeka_standard/Mac SetValue ''
svc -t /service/mopeka_standard          # then press sync on the new sensor
```

1. Put the sensor on the **centre** of the bottle's bottom, with plenty of
   coupling gel (or the supplied pad).
2. In `dbus-spy`, open `com.victronenergy.tank.mopeka_standard` and watch
   `/Mopeka/DistanceMm` and `/Mopeka/EchoQuality`.
   * EchoQuality stays low (<3) or the distance jumps around: re-seat the
     sensor, use more gel, clean the bottle bottom.
3. Note the distance with a nearly **empty** bottle → `empty_mm`, and with a
   freshly **filled** bottle → `full_mm`. Gas bottles are filled to about 80 %,
   so "full" is what a new bottle reads.
4. `propane_ratio`: 1.0 for pure propane (most of Northern Europe, and
   winter gas), around 0.3–0.4 for summer propane/butane mixes (e.g.
   southern Europe). This corrects the speed of sound in the liquid.
5. `capacity_l`: liquid volume, e.g. 11 kg ≈ 27 L, 5 kg ≈ 12 L.
6. To make the level match the Mopeka app at this moment, open the settings
   page → *Gas*, type the percentage the app shows next to *Right now the
   Mopeka app says* and press *Match it and save*. The page works out
   "Reading when full" from the current sensor reading and your bottle curve
   and saves it. Redo it right after a refill for the best accuracy.
   `svc -t /service/mopeka_standard` restarts the driver after changes.
7. **Gas level over time:** the *Gas* tab draws the bottle's level for the last
   24 hours, 7 days or 30 days (one point every 10 minutes, kept for about 4 weeks),
   and works out how many percent are used per day and how long the bottle lasts
   at that pace (a refill is left out of the count; it needs half a day of data).
8. **Sensor battery:** the *Gas* tab shows the sensor's battery charge and
   voltage, a graph of the voltage (recorded every 10 minutes) and a "low" mark
   when it falls to 20 %. With Telegram alerts switched on you get a message
   once (and again after 12 hours if it stays low). Change the limit with
   *Gas sensor battery alert at* on the Notifications tab.
9. The sensor's temperature is also published as its own temperature sensor,
   `com.victronenergy.temperature.mopeka_standard_temp` ("Gas bottle
   temperature", type outdoor), so it shows up with the other environment
   sensors in the *Device list* and on VRM. Turn it off with
   `temperature_service = no`, or change the type with `temperature_type`
   (battery, fridge, generic, room, outdoor, waterheater, freezer).

---

## Part 7 – Fridge (Hyckes and other Bluetooth compressor fridges)

Many 12 V compressor fridges use the same Bluetooth controller, the one the
"Alpicool / CAR FRIDGE FREEZER" app talks to. The driver reads the
temperatures of both zones, the set points, the supply voltage and the
eco/power state. It does **not** change any fridge settings.

Hyckes fridges use this controller (confirmed with a dual-zone Hyckes).
For another brand, or to check yours, test it first:

1. **Close the fridge app on your phone**, or switch off the phone's
   Bluetooth. The fridge accepts only one connection at a time.
2. On the Pi:
   ```sh
   python3 /data/shared_drivers/diagnostics/fridge_probe.py
   ```
   Look for `-> LIKELY FRIDGE` (names like `WT-0001`, `A1-...`, `AK1-...`).
   No candidate? Note the devices with the strongest signal while standing
   next to the fridge.
3. Test it:
   ```sh
   python3 /data/shared_drivers/diagnostics/fridge_probe.py AA:BB:CC:DD:EE:FF
   ```
   * `OK - this fridge speaks the Alpicool protocol` plus temperatures: put
     the MAC in `[fridge]` in config.ini and enable it with
     `install.sh fridge`.
   * `characteristics ... not found`: Hyckes uses a different controller.
     Keep the printed *GATT characteristics* list: with it (and ideally a
     Bluetooth capture from the phone app), the protocol module can be
     extended.

**Sharing with the phone app:** by default the Pi connects for about 2 s
every 60 s (`poll_interval`) and then disconnects, so the phone app can still
connect in between. While the phone app is connected, the Pi can't read the
fridge; after `timeout` seconds the zones show as disconnected and recover
automatically.

**Where the fridge shows up in the Remote Console**
* **Temperatures:** each zone is a temperature sensor ("Fridge", "Freezer").
  They appear with the other environment sensors (on the *Levels* page's
  environment view in the newer GUI) and in the *Device list*.
* **Controls:** the *switch pane* (the switches icon in the top bar) shows a
  "Fridge" card with *Fridge power*, *Fridge eco mode* and a set point
  control per zone. A change is sent right away: the Pi connects, sends the
  command, reads the status back, and the control shows what the fridge
  actually accepted. Set points stay within the fixed range of the
  manual (0…8 °C for the fridge, −20…−12 °C for the freezer).
* Set point ranges follow the manual of the dual-zone fridge: fridge 0…8 °C, freezer
  −20…−12 °C (a single-compartment model: −20…20 °C). The ranges and the names
  (Fridge, Freezer) are fixed in the driver and not settings.
* The controls are their own device, `com.victronenergy.switch.fridge_controls`
  (the pane only lists switch devices). It appears after the first successful
  read of the fridge, so give it a minute. It needs a Venus OS version that
  has the switch pane (v3.5x or newer with the new GUI). If the icon is
  missing, check the *Device list* for "Compressor fridge controls".
* **Controls on the settings page:** the *Fridge* tab has the same controls
  (power, eco mode, a slider with − and + per zone, limited to the range the
  fridge allows). It shows "The fridge confirmed." when the fridge has taken the
  change. They use the same path as the switch pane, so they work only when the
  controls device exists and the phone app is not connected to the fridge.
* Don't want controls in Venus OS? Set `control = no` in the `[fridge]`
  section.

---

## Part 8 – Settings page in the browser

Instead of editing `config.ini` in nano, you get a web page on the Pi. It
shows the water tank, gas bottle and fridge live, and it changes the settings
of the fridge, gas, water and the battery driver
([dbus-serialbattery](https://github.com/mr-manuel/venus-os_dbus-serialbattery),
for example the JK BMS) with proper fields, units and explanations. It is
made for a phone or iPad.

**Turn it on** (Termius is fine):
```sh
sh /data/shared_drivers/update.sh
sh /data/shared_drivers/install.sh web_ui
```
The installer prints a random 6-digit **PIN** and the address, for example
`http://192.168.1.50:8088`. The PIN is also in `config.ini` under `[web]` (`pin = …`)
if you forget it (older installs have `password = …` instead, which still works). Open the address in Safari and add it to the home screen.

**iPhone: one icon, in the van and away (Tailscale)**
1. Tailscale on the Pi and on the iPhone, both in the same tailnet. In the iPhone's Tailscale app, switch on
   *VPN On Demand* so it is always connected.
2. Mods page → Settings → **iPhone app** → *Open via Tailscale*, then Share ⬆ → *Add to Home Screen*. Tick
   "Remember" at the PIN once.
3. That icon works on the van Wi-Fi (Tailscale goes straight over the local network) and from anywhere else.

Prefer the MagicDNS name over the 100.x address? Set `tailscale_host = venus.tailXXXX.ts.net` under `[web]`.
The header says which way the page is connected (*Van Wi-Fi* or *Tailscale*). With no internet in the van at all,
Tailscale may not connect: then use *Open in the van* (a second icon, if you like).

**Backup Wi-Fi: the dashboard phone's hotspot while the van Wi-Fi is gone**

When the Starlink Wi-Fi disappears (switched off, broken), the dashboard phone switches on its hotspot, and the
Pi, the I/O extension and the micro sensors join it by themselves. When the Starlink Wi-Fi is back, the hotspot
goes off again and everything returns. Needs I/O extension 5.12, micro sensor 1.0.5 and Van Display 1.4.0.
1. On the phone, set the hotspot's name and password once (Android Settings → Hotspot).
2. Mods page → Settings → **Backup Wi-Fi**: the same name and password, Save. The Devices list shows ✓ for each
   device that has it.
3. Van Display → Settings → **Backup Wi-Fi** → *Allow* (Android's "Modify system settings" for the app), then
   *Test hotspot*. If the phone refuses it, the dashboard shows a big *Hotspot on* button when the van Wi-Fi is
   gone instead: one tap opens Android's hotspot switch.

The van Wi-Fi is learned: it is the network the Pi is on while it is not on the hotspot. The phone switches the
hotspot on after the van Wi-Fi has been gone for 90 s and off when the Pi has seen it again for a minute; a hotspot
you switched on by hand is left alone. Telegram tells you when the Pi moves to the hotspot and back.

**What is on the page**
* **Overview** – live values and the state of every driver (running, restarts,
  last log line). Anyone on your network can look; nobody can change anything
  without the PIN.
* **Fridge, Gas, Water** – one form per sensor. Bottle presets fill in volume
  and shape, *Use as empty* / *Use as full* copy the current sensor reading, a
  blank field means "use the default". Press *Save*, or *Save & restart driver*
  to apply it at once.
* **Battery** – three views for dbus-serialbattery (for example a JK BMS):
  * *Live & cells*: charge ring, voltage, current, power, temperatures, what the
    BMS allows, and a plain-language "What I notice" list (cells far apart,
    one cell always lowest, temperatures, current limits, alarms). Bar chart of
    every cell, graphs of current, charge, voltage, cell spread, every cell
    over time, each cell's difference from the average, temperatures and the
    current the BMS allows. Choose 15 min, 1 hour or 6 hours; touch or hover a
    graph for the exact values, tap a cell in the legend to hide it. The Pi
    records a point every 10 s while the settings page runs and keeps 6 hours
    in memory. Cell voltages need `BATTERY_CELL_DATA_FORMAT = 1` (the default).
  * *Limits & curves*: how the BMS is connected, the cell voltage limits as a
    picture (with the pack voltage for your cell count and where your cells
    are now), the main numbers, one graph per current limit curve (charge and
    discharge against cell voltage, temperature, MOSFET temperature and
    charge level, with a marker where you are now) and a table of everything
    you changed from the defaults.
  * *All settings*: every setting in groups, with search, switches, the default
    value, a *Reset to default* link and the original explanation under *About
    this setting*. Only the settings you change are written to its
    `config.ini`; the file with the defaults is never touched. Changes to
    Bluetooth BMS, the USB Bluetooth option or the CAN port need a reboot of
    the Pi (the page offers a *Reboot now* button).
* **Starlink** – modelled on the open-source Stardashy dashboard, with these views:
  * *Dashboard*: the last speed test (download, upload, latency and jitter, with
    the change since the previous test, bufferbloat grade and the Cloudflare
    server it used), your public IP, ping tiles with a history strip for
    Cloudflare, Google, Quad9 and the dish itself (add the Starlink gateway
    `100.64.0.1` to tell a dish problem from an internet problem), charts of the
    tests, and the data used in the billing cycle with an optional cap bar.
  * *Dish*: live downlink, uplink and PoP latency, alerts, obstruction, GPS,
    tilt, firmware, graphs and a statistics grid. A "throttled" badge shows when
    the dish reports that your speed is limited.
  * *Sky*: where the dish points (azimuth, elevation, tilt). Tracking which
    satellite serves you needs orbit data and a large calculation and is not
    included.
  * *Energy*: the dish's power draw now, today, this month and this year in kWh,
    a projection for the month, the cost if you set a price, and a bar chart per
    day. Counted from the dish's own per-second readings.
  * *Tests*: every speed test, failed ones included (never counted as 0 Mbps).
  * *Log*: availability, an outage timeline (red = the dish reported an outage
    and why, grey = the Pi could not reach the dish), the incident table and the
    history of your public IP address.
  * *Debug*: ping, traceroute, DNS lookup and an HTTP check run on the Pi.
  * *Settings*: the Starlink settings (speed test interval, ping targets,
    billing day, data cap, electricity price). The Telegram messages are on
    the **Notifications** tab.
  **In Venus OS:** the dish also appears as a device called *Starlink
  connection* (Device list, Levels page and VRM). There is no Starlink device
  type, so it is shown as a tank-type device whose *level* is the connection
  quality from 0 to 100 %: 85 and up excellent, 65 good, 40 fair, below that
  poor, 0 offline. The score starts at 100 and loses points for packet loss,
  blocked sky, high ping, a speed limit, a weak signal and dish alerts (an
  outage is 0). Speed, ping, loss and obstruction are available on D-Bus under
  `/Starlink/...`. Switch it off with *Show the dish in Venus OS* in the
  Starlink settings. It disappears when the dish has been unreachable for a minute.
  The Pi must reach the dish at `192.168.100.1` (check:
  `curl http://192.168.100.1/`). Speed tests are off until you press the button
  or set an interval: each moves about 33 MB, so 30 minutes is about 1.6 GB a
  day. Energy, data use, outages and test results are kept in
  `/data/shared_drivers/state/starlink.json`. Starlink does not publish the
  interface and this was not tested against a real dish by the author: if a
  view shows an error run
  `python3 /data/shared_drivers/diagnostics/starlink_probe.py` and send the
  output.
* **Alarm & geofence** – at the top the **alarm**: *Off*, *On* (armed until you
  switch it off) or *Auto* (armed while your iPhone has not been on the van Wi-Fi for
  10 minutes). The iPhone is found over **Bluetooth** by the I/O extension
  (firmware 5.4): *Settings and test → Pair the iPhone*, then on the iPhone
  *Settings → Bluetooth*, tap *Van alarm*, *Pair* (once; it works while the iPhone
  sleeps and costs it no battery). Optionally also its Wi-Fi address (*Settings →
  Wi-Fi → (i)* → *Wi-Fi address*, *Private Wi-Fi address* on *Fixed*), and/or
  **Shortcuts**: *Settings and test → Or: the iPhone tells the Pi (Shortcuts) →
  Make the link*, then on the iPhone *Shortcuts → Automation → + → Wi-Fi*, the van
  network, *When joining*, *Run immediately*, action *Get contents of URL* with the
  first link; a second automation *When leaving* with the second link. "Joined"
  counts as in the van for 12 h or until "left", also when the iPhone sleeps or is
  switched off. Any one of the three finding the iPhone is enough. While
  armed, movement in front of the dashboard phone, starting the engine (the Orion
  XS starts charging) or the van moving further than the geofence distance from
  where it was armed raises the alarm. Venus OS then shows the notification
  *"Alarm triggered: movement (camera)"* (or *movement (geofence)*, *Orion XS
  (engine started)*) from the device *Van alarm*, and every 30 s a photo and the position go to
  Telegram until you disarm it here or send **disarm** to the Telegram bot. Switching
  the alarm off here or on the dashboard asks for the **disarm code** (first 123456,
  change it under *Settings and test*). Telegram commands to the bot:
  `disarm`, `arm`, `auto`, `status`, `code` (tells you the disarm code; only from
  your own chat; no code needed). Give the bot's chat a loud
  sound on your phone. *Test the alarm* tries it all. Below that, the map with the camper and, while
  the alarm is armed, its **geofence**: a dashed circle around where the van was
  when the alarm was armed (red when the van is outside). The blue line is where the
  camper has been. The slider below sets the geofence distance (200 m by default;
  while armed it asks for the code). The map
  pictures come from OpenStreetMap through the browser of the device you look at
  the page with, so that device needs internet; without it the circle and the
  camper are still drawn on a plain background.
* **Notifications** – Telegram messages for the camper. Make a bot with
  @BotFather, paste its token, open the link the page shows to read your chat
  ID, save, and press *Send a test message*. You can switch each one on or off:
  lithium battery low (a warning and an alarm, 20 % and 10 % by default), any
  alarm or warning a Victron device shows (and when it clears), the gas sensor
  battery, **frost** (a warning
  when the forecast for the camper's position says it will freeze within 24 hours,
  and one when it has been below 0 °C for 2 hours; the temperature comes from a
  sensor set to *outdoor*, the gas sensor by default, else from the forecast
  service open-meteo.com; each of the two at most once a day, also across
  restarts of the page), and the Starlink
  messages (dish offline, packet loss, hardware alerts, new public IP, failed
  speed test). The page shows what is live now and the last messages sent.
* **Water → Live reading** – the real sensor voltage at GPIO4 and the height
  from it, without smoothing, about twice a second for 15 minutes (*Stop live
  reading* ends it earlier). The Pi stays connected over Bluetooth and switches
  the I/O extension's test mode on meanwhile. Needs I/O extension firmware 2.8+.
* **Water → Water tank** – at the top the **Bluetooth light** (breathes blue while the
  Pi reaches the sensor, red when not, with the time of the last contact), the
  sensor's **Wi-Fi** (network name, "AP on" or off) and, when the sensor is on the
  same network, a link to its own page.
* **Water → Firmware** – installed and latest version, **Check for update** and two ways to
  update (the old firmware stays if anything fails):
  * **Update over Bluetooth** (sensor firmware 4.2+): the water driver sends the
    file over the same connection as the live reading, in rounds of 40 small
    packets. After each round the sensor says how much it has, so a dropped
    connection or a refused packet only pauses it. A few minutes.
  * **Update over Wi-Fi** (4.1+): over Bluetooth the Pi only sends a short
    command; the sensor joins its Wi-Fi network (4.5+: the one it is set to under
    *Settings → Connection*) and downloads the file from the Pi in seconds.
  Older sensor firmware: update once on the sensor's own page.
* **Update** – the installed and the latest version, *Check now* and *Update
  now* (runs `update.sh`: downloads from GitHub, keeps config.ini, restarts the
  services; the page then reloads itself with the new version). The page checks for a new version by itself every few hours, also
  for new I/O extension firmware; when there is one, a banner on every tab says
  so (*Show update* / *Later*) and the Update tab gets a dot. The Update tab
  also has the I/O extension card.
* **Debug** – two views for troubleshooting. **Raw data**: what the sensors really send. *Gas* shows
  every Mopeka advertisement with its raw bytes (`data=`), the decoded
  distance, temperature, battery and echo quality, and the level that was
  published. *Fridge* shows what the Pi sends (`tx`) and receives (`rx`), the
  decoded status, and the last status payload byte by byte with the meaning of
  each byte (set points, ranges, temperatures, voltage). *Water* shows the
  ESP32 advertisements. The log lives in `/tmp/venusosmods-raw/` on the Pi, so
  it starts empty after a reboot and never wears the SD card. Use *Copy* to
  paste it into a message.
  **Files & logs**: the raw config files as a fallback, and the log of every
  service.

Each save keeps the previous file as `config.ini.bak` next to it.

**Safety**
* The page listens on the local network only: the installer opens port 8088
  in the Pi's firewall for 192.168.x.x, 10.x.x.x, 172.16–31.x.x and Tailscale
  addresses, not for the internet. Don't forward the port on your router.
* From outside the van, use Tailscale or an SSH tunnel
  (`ssh -L 8088:localhost:8088 root@<pi>`, then open `http://localhost:8088`).
* Change the port, switch the firewall rule off (`open_firewall = no`) or
  bind to the Pi itself (`bind = 127.0.0.1`) in the `[web]` section.
* Page not reachable? `tail -F /var/log/web_ui/current | tai64nlocal` and
  `python3 /data/shared_drivers/diagnostics/test_venus_compatibility.py`.

---

## Part 9 – Updates, troubleshooting, removal

### Updating the drivers
Your settings are not touched by an update: `config.ini` is not in the
download, and `update.sh` also keeps a copy as `config.ini.pre-update`. Saves
from the settings page keep the previous version as `config.ini.bak`.
On the Pi (from Termius too):
```sh
sh /data/shared_drivers/update.sh
```
It downloads the latest version from GitHub, copies it over the old files and
restarts the running services. `config.ini` is not overwritten (it isn't in
the repository).

### Venus OS firmware updates
Nothing to do: everything lives in `/data`, and `/data/rc.local` restores
the services at boot. Afterwards, run the diagnostics once to confirm.

### Troubleshooting

| Symptom | Check |
|---|---|
| Tank not shown | `svstat /service/<name>` should say `up`; read the log in `/var/log/<name>/current` |
| Service keeps restarting | run it by hand to see the error: `svc -d /service/<n>` then `python3 /data/shared_drivers/<driver>.py --section <n> --debug` |
| Tank shows "disconnected" | the sensor isn't heard: run `--scan 30`, check the range (metal lockers block Bluetooth) |
| Water level wrong | redo `zero` and the calibration; check the sensor lies flat and the vent tube is open |
| Water level slow while driving | intended (anti-slosh), settles once parked |
| Water level while filling | fill mode (firmware 4.16+): follows the hose within a few mm and updates every second |
| Mopeka level jumps | coupling gel, sensor position, `median_window = 9` |
| Fridge disconnected | phone app connected? Bluetooth range? `fridge_probe.py <MAC>` |
| Two devices with the same instance | *Settings → VRM online portal → VRM device instances* (Venus OS 3.x), or `device_instance` in config.ini |

Test without hardware: the `tests/` folder contains a simulation that runs
all drivers against a fake Bluetooth stack (see the README).

### Removing
```sh
sh /data/shared_drivers/uninstall.sh            # all services
sh /data/shared_drivers/uninstall.sh fridge     # just one
```
This stops the services and removes them from `/data/rc.local`. Delete
`/data/shared_drivers` and `/data/etc/init.d/<name>` to remove the files.
