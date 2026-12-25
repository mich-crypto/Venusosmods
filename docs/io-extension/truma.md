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
Truma Combi ──LIN── CP plus panel ──LIN── TJA1021 ── ESP32 (I/O board) ──Wi-Fi── Pi (Venus OS)
                    (bus master)                      answers like Truma's iNet box
```

The CP plus is the master of a LIN bus (12 V, 9600 baud, one wire). Truma's own
*iNet box* is a slave on that bus; the CP plus shows it as an "iNet" device and then
accepts settings from it. The I/O board does the same. Community projects have
documented the protocol by listening to a real iNet box (for example the
`inetbox` projects for Python/ESPHome); the firmware part will follow them.

The heater itself is never touched directly: the CP plus stays the master, keeps its
own safety logic, and the panel shows every change made from Venus OS.

## Hardware

**On the I/O board (rev 0.5)** everything is on the board:

* **TJA1021** LIN transceiver (U60) as a slave like the iNet box: no 1 kΩ master pull-up, the CP
  plus stays the master. RXD → GPIO17, TXD → GPIO18, SLP → GPIO21; VBAT from the board's 12 V
  through a diode; PESD1LIN ESD diode on the LIN line.
* **Two RJ12 sockets J8 / J9** (6P6C, right edge), wired 1:1 in parallel like a Truma TIN
  distributor: CP plus → J8, J9 → the heater (or nothing). **Pin 3 = LIN, pin 5 = GND**; use 1:1
  RJ12 cables (Truma's own). Measured in this van: pin 3 ≈ 10 V, pin 4 11.7 V, others 0 V.
* **CP plus 12 V** from J5 pin 3 (+, 1 A PTC) and pin 4 (−) for the panel's own red and red/black
  supply wires, so heating and frost guard keep working with the EBL main switch off.
* Wiring step by step: [installation.md](installation.md#step-5--truma-cp-plus-j8-j9).

**On an ESP32-S3 dev board (testing):** a TJA1020 / TJA1021 module ("LIN transceiver breakout"):
RXD → GPIO17, TXD → GPIO18, SLP/EN → 3V3, LIN → RJ12 pin 3, GND → RJ12 pin 5 and the ESP32's GND,
VBAT → 12 V, no 1 kΩ master pull-up (see [wiring.md](wiring.md#testing-on-a-dev-board)).

## Commands (sensor)

| Command | Answer |
|---|---|
| `truma` | `truma {"en":0/1,"lin":"…","ago":s,"room":°C,"set":°C,"heat":0/1,"water":"off/eco/hot/boost","wt":°C,"err":code,"pend":0/1}` |
| `truma set heat=on room=21 fan=eco water=eco` | any of them; `ok truma …`. Kept until the LIN part sends it; a newer change replaces one the CP plus has not fetched yet. |
| `truma clock HH:MM[:SS]` | sets the CP plus's clock (`ok truma clock …`); then `clkset` in the `truma` answer: `wait`, `ok`, `refused`, `none` (5.29) |
| `truma trace` | `trace {"poll":{…},"last":[…]}`: the last 10 changes, step by step (5.20) |

`lin` says how far it is: `off` (module not built in), `no LIN data yet …`, `LIN silent`, `ok`.

## Venus OS

With *Heater → Truma heater: setup → Truma heater = yes* the water driver also asks the sensor
for `truma` at every check-in and publishes:

* **com.victronenergy.temperature** "Truma heater room": the room temperature measured
  by the heater (only when it really comes from the heater).
* **com.victronenergy.switch** "Truma heater" on the switch pane: *Heating* (on/off),
  *Room set point* (5–30 °C), *Hot water* (0 off, 1 eco, 2 hot, 3 boost).
* A change there, or on the mods page's **Heater** tab, goes to the sensor at once as
  one `truma set …` command over Wi-Fi.

**Frost guard** (Heater tab → Automations): when the heater's room temperature is
below the frost limit (default 5 °C) and the heating is off, the driver switches it
on at 2 °C above the limit, once per cold spell. It asks again every 5 minutes until the
heating is on; switched off by hand after that, it stays off.

## The LIN part (I/O board firmware)

On the I/O board (`firmware/io_board`) the LIN part is written: `truma_lin.cpp` answers the CP plus
like an iNet box (registration, status buffers, heater and timer updates), from the protocol the
open-source projects inetbox.py and esphome-truma_inetbox recorded on real heaters. It is tested on
a PC with those recordings (`tests/firmware/test_truma_lin.cpp`), **not yet at a heater**.

At the heater:

1. Plug the board into the CP plus's RJ12 chain (on a dev board: a TJA1020/1021 module on GPIO17/18,
   [wiring.md](wiring.md#testing-on-a-dev-board)). On the board's page, Truma tab: **Control the heater → On**
   (off by default: the board only listens; same as `truma answer on`). Then on the CP plus: Settings →
   **PR SET** ("Init…").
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
| Heating fan (heating_mode) | Eco, High (Truma's BOOST, chosen on the panel, shows as High) | `fan=eco` / `fan=high` |
| Hot water | off, eco 40 °C, hot 60 °C, boost | `water=eco` |
| Energy source (Combi E) | gas, electricity, mix | `energy=mix` |
| Electric power (Combi E) | 0, 900, 1800 W | `power=900` |
| Timer | on/off, start, stop, own room temp and hot water | `timer=on tstart=06:30 tstop=08:00 troom=19 twater=eco` |

Reported: room and water temperature, operating status (off / starting / cooling down / on / warning / error),
error code, supply voltage at the heater, which source is working (gas / electric), the
ventilation mode shown on the panel (Vent 1–10 can be read but not set over the bus), the
clock and the timer.

Rules of the CP plus: heating on/off, room temperature and fan are taken together (the
pages and the switch pane always send all three); energy and power together; a change is
taken over when the CP plus next asks (up to about a minute). All of this works now in the
simulation; the LIN part will map it onto the frames.

**Clock.** The Pi sets the CP plus's clock (Venus OS time zone) when it is more than 2 minutes off, at most every 30 minutes,
to the time of a web server's answer: without internet it is left alone, because a Pi can be hours behind after a restart. By hand: Heater page → *Set the time*.

### Checked against published sources (December 2026)

Compared with inetbox.py, esphome-truma_inetbox and the CP plus manual:

* **The same:** identity `17 46 00 1F`, node address 03, the 0x18 / 0x3C / 0x3D answers, both checksums, all message
  layouts (heater, timer, clock, devices, acknowledgement), temperature codes, hot water 40 / 60 / boost.
* **Panel rules followed:** BOOST for the fan only exists while the set point is more than 10 °C above the room: a BOOST
  chosen on the panel survives a new set point within that rule, else it becomes High. No electric power = gas.
  The fan level needs the heating on. Status 4 is "start or cool down".
* **Not certain:** the letter of code 41 (Truma lists "#41 electronics blocked" without one; shown as E), and 29 / 43 / 44, which
  are W in one manual and E in another. The CP plus's own display is right.

## Why a change takes a while, and how to see where

The CP plus is the LIN master: it decides when it fetches a change. The board asks it to on every poll (5.20),
but the CP plus may still take seconds to about a minute. Each change goes through these steps:

Pi sent it → I/O extension has it → CP plus asked (board answered "update ready") → CP plus fetched it →
CP plus took it (or refused it, with a code) → heater shows it (its next status has the new values).

* **One job on the Pi** (`truma_job.py`, `POST /api/truma`): the dashboard, the mods page and schedules send
  their changes there. Taps within 0.6 s go out as one `truma set …`. The Pi follows the change through the
  board's answers and publishes how far it got (`truma.want` in `/api/dashboard`, `truma_want` in
  `/api/state`). Every screen shows it on the control that was tapped: a ring runs around it while the change
  is on its way, it turns green with a ✓ when the heater has it, and it shakes when not (with one short message
  why). A change fails only when the board or the CP plus says no, or after 2 minutes.
* **Heater off = slow.** In standby the CP plus talks in bursts about 15 s apart, so a change takes 15 to 30 s;
  with the heater on it polls several times a second and a change takes 2 to 5 s. The board calls the bus
  "LIN silent" only after 60 s without a frame (5.21; the Pi rides through shorter gaps with any firmware) and
  waits 30 s for the CP plus to take a fetched change.
* **The board's trace** (5.20): the `truma` answer has `tr` (the last change: `id`, `age` ms, `st` = ms to
  asked / fetched / accepted / confirmed, `res` wait / ok / refused / none, `code`, `offers`, `merged`) and
  `poll` (average and slowest ms between the CP plus's polls and fetches). `truma trace` lists the last 10.
  When the CP plus fetches a change but never answers, the board offers it once more after 30 s (10 s before 5.21), then drops it
  (before 5.20 every later change waited behind it).
* **Response times** (mods page → Heater → Settings): the last 50 changes with a bar per step, the usual and
  slowest time per step, the CP plus's poll interval and the failures by step. *Measure now* re-sends the
  current settings and times them.

## Codes

The CP plus shows codes like **W 42 H** (W = warning: the heater keeps running and the
warning goes away by itself) or **E 517 H** (E = error: remove the cause, then
acknowledge on the CP plus). The full list for the **gas Combi** (4, 6, 4 E, 6 E) from the
troubleshooting guide of the Truma CP plus manual is built in (meanings: `BUILTIN_CODES` in
`truma_heater.py`; meanings and what to do: `TRUMA_CODES` on the settings page, `TCODES` on the
I/O board's own page; a test keeps all three lists equal):

* Venus OS gets the short meaning as the warning/alarm name.
* The Venus OS mods page and the sensor's page show the meaning, *What to do*, and for
  E codes how to acknowledge: press the knob (from standby twice); don't switch the
  CP plus off and on (15-minute lockout); no more than 4 resets in 15 minutes (E 607 H);
  a flashing code means a lockout is running.
* Codes outside the list are shown with their class and "contact Truma Service".

**Receiving the codes from the heater**: the CP plus sends the
error code as a number in its status to the iNet box (`error_code` in the inetbox projects:
byte[1] × 100 + byte[0]) together with the operating status (`WARNING`) and the display
status (error / fatal error). The letter is not sent separately; for the gas Combi every
number in the table belongs to one letter (W 42, E 517, …), so the Pi and the board's page add it from there
(unknown numbers: E when the panel reports an error, else W).
