# Spec list per sensor

One firmware (`firmware/microsensor/`) runs on both nodes. At boot it finds out which sensor is soldered on:
1. **Radar check:** GPIO1 is read with the internal pull-down on. If it reads high, the firmware listens for
   LD2410 frames at 256000 baud. Frames found: presence node.
2. **CO₂ check:** otherwise it probes I²C address 0x62 on SDA 3 / SCL 4. An answer: air node.
3. **Fallback:** if neither answers, the type found last time is used (kept in flash). On a first boot with
   no sensor, the node starts its setup Wi-Fi and the page says "no sensor found".

## Common to both nodes

| | |
|---|---|
| Board | ESP32-C3 SuperMini, 4 MB flash, two app slots of 2 MB each for OTA |
| Power | 5 V over USB-C (a 12 → 5 V buck from the house battery). Peaks at about 300 mA (Wi-Fi) + the sensor |
| Firmware | Arduino (esp32 core 3.3 or newer; core 4 is needed for "Install from GitHub"), version in `firmware/bin/VERSION` |
| Network | Wi-Fi 2.4 GHz, up to 3 remembered networks. mDNS `microsensor-<id>.local`, service `_microsensor._tcp` |
| AP | `microsensor-<ID>` (open, or WPA2 with the AP password), page at `http://192.168.4.1` (captive portal). Automatic: up on first boot, when Wi-Fi is not set, after 5 min without the van network, or when Venus OS has not polled for 10 min. Can be set to always on or off (Wi-Fi tab) |
| Venus Mods link | UDP "hello" broadcast on port 41900 (every 10 s unpaired, every 60 s paired). Pairing hands over a key; after that, changes need `X-Token`. The Pi polls `/api/status`; the node pushes events to `POST http://<pi>:8088/api/microsensor` |
| Updates | From Venus Mods (the Pi downloads from GitHub and hands the file over), "Check GitHub" on the sensor's page (HTTPS, direct), upload of `microsensor.bin` on the page, or a cable flash of `FLASH-AT-0x0_microsensor_full.bin` |
| Factory reset | Plug in 5 times, each time unplugging within 5 s (the LED flashes yellow for counts 2–4; 3 white flashes = reset); or hold BOOT 10 s (cap off); or the button on the page / in Venus Mods. Wipes Wi-Fi, pairing and settings |
| Setup and update LED | the same signals as the I/O extension: a short dim green flash every 2 s = AP on and no network set up yet; red/green alternating fast = update running. 3 white flashes = factory reset done |

### General settings (both nodes)

| Setting | Default | Range | Notes |
|---|---|---|---|
| Name | "" (uses the type + id) | 32 characters | shown in Venus Mods and Venus OS |
| LED brightness | 40 % | 0–100 % in 5 % steps | 0 = LED off |
| Page password | empty | 32 characters | changes on the page then need it; Venus Mods uses its own key |
| AP | Automatic | Automatic / Always on / Off | Automatic: on while no network is set up, when the network is gone for 5 min, or when Venus OS has not been heard for the time below. Off: only until a network is set up (a factory reset brings it back) |
| AP without Venus OS after | 10 min | 0–240 min (0 = never) | only once the sensor is added to Venus OS |
| AP password | empty (open) | 8–63 characters | |
| Venus OS address | empty = learned when paired | host or IP | |

---

## Air quality node: Sensirion SCD40

### Hardware

| | |
|---|---|
| Sensor | Sensirion SCD40 (photoacoustic NDIR CO₂), TENSTAR module, I²C address 0x62 |
| Pins | SDA GPIO3, SCL GPIO4, sensor on 3V3; WS2812B LED DIN on GPIO7 (firmware 1.0.14+; GPIO1 before) |
| CO₂ range | 400–2000 ppm specified; reads up to 40 000 ppm |
| CO₂ accuracy | ±(50 ppm + 5 % of the reading), 400–2000 ppm |
| Temperature | −10 to 60 °C, ±0.8 °C (15–35 °C). Corrected by the temperature offset, because the module and the ESP warm the cube |
| Humidity | 0–100 % RH, ±6 % RH |
| Interval | 30 s (low-power periodic mode: less self-heating), or 5 s with the setting *Measure every* (1.0.15+; the sensor runs warmer, so raise the temperature offset) |
| Current | about 3.2 mA average; peaks to about 200 mA |
| Warm-up | first reading after about 5 s; forced recalibration needs 3 min of running |

### Values

| Value | Page | Venus OS D-Bus (`com.victronenergy.temperature.microsensor_<id>`) |
|---|---|---|
| CO₂ (ppm) | big number + colour scale | `/CO2` |
| Temperature (°C) | yes | `/Temperature` |
| Humidity (% RH) | yes | `/Humidity` |
| Level (ok / warn / bad) | colour | `/Microsensor/Level` |
| Firmware | System tab | `/Microsensor/Firmware` |
| CO₂ alarm (optional, `co2_notify`) | | `com.victronenergy.digitalinput.microsensor_<id>_co2`, type "CO₂ alarm", `/Alarm` 1 or 2 while the LED is red |

### LED

| Colour | Means |
|---|---|
| green | CO₂ below "Orange from" (800 ppm) |
| orange | between 800 and 1200 ppm |
| red with a short dip every 2 s | above "Red from" (1200 ppm): open a window |
| purple blip | the sensor does not answer |

Levels change with 50 ppm hysteresis, so the colour does not flicker at a threshold.
The page and Venus Mods can switch the LED off (e.g. at night); the values keep coming.

The page's Status tab has graphs too: for the air node CO₂, temperature and humidity (24 h or 48 h, one
point per 15 min), for the presence node an activity list (from – to, intrusion alarms). The sensor keeps 48 h,
also through a restart (firmware 1.0.18+). It takes the time from the internet, from Venus OS or from the phone
that opens the page; without any of them it shows only what it saw since its start. The full week is in Venus
Mods under History.

Joining a Wi-Fi on the page shows the result: connected (with the address), the password is wrong, not in range,
or too weak. A wrong password for a network just typed in is not kept: the sensor goes back to its network.

### Settings

Altitude needs no setting: Venus OS sends the GPS altitude and the node sets the SCD40's pressure compensation from it.

| Setting | Default | Range | Notes |
|---|---|---|---|
| CO₂ LED on | yes | | |
| Orange from | 800 ppm | 400–5000, steps of 50 | |
| Red from | 1200 ppm | 400–5000, steps of 50 | |
| Temperature offset | 4.0 °C | 0–20 °C, 0.1 | subtracted inside the SCD40; compare with a thermometer |
| Measure every | 30 s | 30 s or 5 s | 5 s: faster CO₂ values, more self-heating |
| Self-calibration (ASC) | on | | takes the lowest value of each week as outside air. A parked, empty van fills with outside air through its vents, so no airing is needed. Switch off only if the van is lived in day and night without ventilation, then calibrate outside now and then |
| **Calibrate in outside air** (button) | | | forced recalibration to 420 ppm; put the sensor outside for 3 min first |

---

## Presence node: Hi-Link HLK-LD2410C

### Hardware

| | |
|---|---|
| Sensor | HLK-LD2410C, 24 GHz FMCW radar, detects moving and still people (breathing) |
| Pins | ESP RX GPIO1 ← radar TX, ESP TX GPIO2 → radar RX (256000 baud, 8N1), radar OUT → GPIO3; WS2812B DIN on GPIO7 |
| Power | 5 V, about 80 mA average |
| Range | 9 gates (0–8) of 0.75 m = up to 6 m |
| Field of view | about ±60° |
| Report rate | about 10 frames per second (engineering mode: with the energy per gate) |
| Radar firmware | read at boot, shown on the page |

### Values

| Value | Page | Venus OS D-Bus (`com.victronenergy.digitalinput.microsensor_<id>`) |
|---|---|---|
| Presence (someone there) | yes | `/State` 3 = on, 2 = off (generic input) |
| Moving / still target, distance and energy | yes | `/Microsensor/Distance` (m) |
| Where someone is | top-down view: range fan, ignored zones grey, an arc at the distance (blue moving, purple still) | |
| Energy per gate (moving and still) | bars with the thresholds (folded away) | |
| Light level, OUT pin | yes | |
| Alarm armed | yes | `/Microsensor/Armed` |
| Alarm state (disarmed / exit delay / armed / intrusion) | yes | `/Microsensor/AlarmState` |
| Intrusion | yes | `/Microsensor/Intrusion`; `/Alarm` 2 when `intrusion_alarm = yes` |

### Alarm

- **Who arms:** while the node is paired, Venus Mods arms and disarms it with the van alarm (the Pi sends
  `armed=1/0` every poll). An unpaired node can be armed from its own page.
- **Exit delay:** after arming, the node waits the exit delay (default 30 s) before it watches.
- **Trigger:** someone is seen for longer than "Trigger after" within the distance window. The node then pushes
  "intrusion" to the Pi at once; the Pi starts the van alarm (reason "someone in the van (presence sensor)",
  trigger `trigger_presence` in the alarm settings). The intrusion stays on for "Alarm hold" after the last movement.
- **Calibrate empty van** (button): with nobody inside, the node records the highest energy per gate for 60 s
  and sets each threshold 15 above it. That removes false alarms from the fridge, fans and the van itself.

### LED

| Pattern | Means |
|---|---|
| off | disarmed, or armed without contact to Venus OS |
| red blip, then blue blip, every 2 s | armed (exit delay included) and connected to Venus OS |
| fast red strobe | intrusion |

### Settings

| Setting | Default | Range | Notes |
|---|---|---|---|
| Range | 4.5 m | 1.5 / 2.25 / 3 / 3.75 / 4.5 / 6 m | sets the farthest gate for moving and still targets (radar command 0x0060) |
| Sensitivity | Normal | Low / Normal / High | adds +15 / 0 / −10 to every threshold before it goes to the radar |
| *Advanced:* Moving thresholds | 50,50,40,30,20,15,15,15,15 | 0–100 per 0.75 m | higher = less sensitive; set by **Calibrate empty van**; command 0x0064 |
| *Advanced:* Still thresholds | 0,0,40,40,30,30,20,20,20 | 0–100 per 0.75 m | gates 0 and 1 cannot see still targets |
| *Advanced:* Nobody after | 5 s | 0–600 s | radar's no-one timeout |
| *Advanced:* Radar Bluetooth | off | | the radar's own Bluetooth for HLKRadarTool; leave off, anyone nearby could change it |
| Exit delay | 30 s | 0–600 s | |
| Trigger after | 1000 ms | 100–10 000 ms | higher = fewer false alarms |
| Alarm hold | 60 s | 5–3600 s | |
| Still targets trigger | on | | off = only movement counts (fewer false alarms from curtains, fans) |
| Ignore closer than | 0 cm | 0–600 cm | e.g. a cupboard door next to the sensor |
| Ignore farther than | 600 cm | 50–600 cm | e.g. through a window or the door |

Radar settings are sent to the LD2410C when saved (config mode on, command, config mode off) and kept by the radar itself as well as in the ESP's flash.
