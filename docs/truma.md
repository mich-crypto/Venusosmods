# Truma Combi heater (CP plus) – written, not yet tried at a heater

Goal: see and control a Truma Combi heater (gas or diesel, Combi 4/6, D/E variants)
with the **CP plus** panel from Venus OS, VRM and the Venus OS mods page, through the
**I/O extension's ESP32**. Status:

| Part | State |
|---|---|
| Wiring plan (below) | ready |
| Sensor firmware: heater state, `truma` / `truma set …` commands, Heater card on its page | ready (`USE_TRUMA 0` = off by default) |
| I/O board firmware: LIN bus (talking to the CP plus, `truma_lin.cpp`) | written and tested on a PC against recordings of real heaters; **not yet tried at a heater** |
| Pi driver: reads the heater at every check-in, Venus OS services, commands, frost guard | ready (setting *Truma heater* = yes) |
| Mods page: Heater tab (status, control, automations) | ready |
| Simulation (`truma sim on`, codes `truma sim err W42`) | ready: try Venus OS and both pages without the heater |
| Heating up before arrival (Telegram / geofence) | planned, after the LIN part |

## How it works

```
Truma Combi ──LIN── CP plus panel ──LIN── TJA1020 ── ESP32 (I/O extension) ──Bluetooth── Pi (Venus OS)
                    (bus master)                      answers like Truma's iNet box
```

The CP plus is the master of a LIN bus (12 V, 9600 baud, one wire). Truma's own
*iNet box* is a slave on that bus; the CP plus shows it as an "iNet" device and then
accepts settings from it. The ESP32 will do the same. Community projects have
documented the protocol by listening to a real iNet box (for example the
`inetbox` projects for Python/ESPHome); the firmware part will follow them.

The heater itself is never touched directly: the CP plus stays the master, keeps its
own safety logic, and the panel shows every change made from Venus OS.

## Hardware

* **LIN transceiver**: a TJA1020 or TJA1021 module (a few euros, "LIN transceiver
  breakout"). It turns the 12 V single-wire LIN bus into 3.3 V serial for the ESP32.
  * `RXD` → ESP32 **GPIO17** (`PIN_LIN_RX`)
  * `TXD` → ESP32 **GPIO18** (`PIN_LIN_TX`)
  * `SLP`/`EN` → 3V3 (or a GPIO, set `PIN_LIN_SLP`)
  * `LIN` → the bus wire, `VBAT` → 12 V, `GND` → GND (common with the ESP32)
  * As a slave the module needs **no** 1 kΩ master pull-up; leave it out.
* **Connection to the bus**: the CP plus has free RJ12 (6P6C) sockets marked for the
  iNet box / diagnosis. A short RJ12 cable or splitter gives LIN, 12 V and GND without
  cutting anything. Check the pin-out of your panel with a meter first (12 V on one
  pin, LIN idles near 12 V too).
* The ESP32 stays powered as now (5 V); only LIN and GND come from the heater side.
* **Cable length**: the I/O extension sits at the tank; LIN tolerates long wires
  (up to 40 m in cars), so a run from the CP plus to the wheel arch is fine.

## Commands (sensor)

| Command | Answer |
|---|---|
| `truma` | `truma {"en":0/1,"lin":"…","ago":s,"room":°C,"set":°C,"heat":0/1,"water":"off/eco/hot/boost","wt":°C,"err":code,"pend":0/1}` |
| `truma set heat=on room=21 water=eco` | any of the three; `ok truma …`. Kept until the LIN part sends it. |

`lin` says how far it is: `off` (module not built in), `no LIN data yet …`, `LIN silent`, `ok`.

## Venus OS

With *Heater → Truma heater: setup → Truma heater = yes* the water driver also asks the sensor
for `truma` at every check-in and publishes:

* **com.victronenergy.temperature** "Truma heater room": the room temperature measured
  by the heater (only when it really comes from the heater).
* **com.victronenergy.switch** "Truma heater" on the switch pane: *Heating* (on/off),
  *Room set point* (5–30 °C), *Hot water* (0 off, 1 eco, 2 hot, 3 boost).
* A change there, or on the mods page's **Heater** tab, goes to the sensor at once as
  one `truma set …` command over Bluetooth.

**Frost guard** (Heater tab → Automations): when the heater's room temperature is
below the frost limit (default 5 °C) and the heating is off, the driver switches it
on at 2 °C above the limit, once per cold spell.

## The LIN part (I/O board, firmware 5.0)

On the I/O board (`firmware/io_board`) the LIN part is written: `truma_lin.cpp` answers the CP plus
like an iNet box (registration, status buffers, heater and timer updates), from the protocol the
open-source projects inetbox.py and esphome-truma_inetbox recorded on real heaters. It is tested on
a PC with those recordings (`tests/firmware/test_truma_lin.cpp`), **not yet at a heater**.

At the heater:

1. Plug the board into the CP plus's RJ12 chain (on a dev board: a TJA1020/1021 module on GPIO17/18,
   [wiring.md](wiring.md#testing-on-a-dev-board)), then on the CP plus: Settings → **PR SET** ("Init…").
2. `truma lin` on the board's page (System → Console): headers and frames counted, "status received".
3. `truma` shows the room and water temperature; then try one setting (`truma set heat=on room=20`).
4. Something odd: `truma log on` writes every new frame to the debug log; `truma answer off` makes
   the board only listen again.

`truma sim on` still simulates a heater, to try Venus OS without one.

## Settings and status (what the CP plus exchanges with an iNet box)

From the open-source iNet box emulations (inetbox.py, esphome truma_inetbox; tested by their
authors on a Combi 4 with an "inet ready" CP plus):

| Setting | Values | Sensor command |
|---|---|---|
| Heating on/off + room temperature | off, 5–30 °C | `heat=on room=21` |
| Heating fan (heating_mode) | Eco, High (Truma "boost") | `fan=eco` / `fan=high` |
| Hot water | off, eco 40 °C, hot 60 °C, boost | `water=eco` |
| Energy source (Combi E) | gas, electricity, mix | `energy=mix` |
| Electric power (Combi E) | 0, 900, 1800 W | `power=900` |
| Timer | on/off, start, stop, own room temp and hot water | `timer=on tstart=06:30 tstop=08:00 troom=19 twater=eco` |

Reported: room and water temperature, operating status (off / starting / on / warning),
error code, supply voltage at the heater, which source is working (gas / electric), the
ventilation mode shown on the panel (Vent 1–10 can be read but not set over the bus), the
clock and the timer.

Rules of the CP plus: heating on/off, room temperature and fan are taken together (the
pages and the switch pane always send all three); energy and power together; a change is
taken over when the CP plus next asks (up to about a minute). All of this works now in the
simulation; the LIN part will map it onto the frames.

## Codes

The CP plus shows codes like **W 42 H** (W = warning: the heater keeps running and the
warning goes away by itself) or **E 517 H** (E = error: remove the cause, then
acknowledge on the CP plus). The full list for the **gas Combi** (4, 6, 4 E, 6 E) from the
troubleshooting guide of the Truma CP plus manual is built in (meanings: `BUILTIN_CODES` in
`truma_heater.py`; meanings and what to do: `TRUMA_CODES` on the settings page, `TCODES` on the
I/O board's own page; a test keeps the driver's and the settings page's lists equal):

* Venus OS gets the short meaning as the warning/alarm name.
* The Venus OS mods page and the sensor's page show the meaning, *What to do*, and for
  E codes how to acknowledge: press the knob (from standby twice); don't switch the
  CP plus off and on (15-minute lockout); no more than 4 resets in 15 minutes (E 607 H);
  a flashing code means a lockout is running.
* Codes outside the list are shown with their class and "contact Truma Service".

**Receiving the codes from the heater** (LIN part, still to do): the CP plus sends the
error code as a number in its status to the iNet box (`error_code` in the inetbox projects:
byte[1] × 100 + byte[0]) together with the operating status (`WARNING`) and the display
status (error / fatal error). The letter is not sent separately; for the gas Combi every
number in the table belongs to one letter (W 42, E 517, …), so the sensor adds it from there
(unknown numbers: E when the panel reports an error, else W). Until then the codes come
from the simulation only.
