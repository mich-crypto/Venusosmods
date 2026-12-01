# Bench test before the van (rev 0.5)

Bring a new board up on the desk, one block at a time, with a **current-limited** bench supply.
Nothing here can harm the van: the board only goes in after every step passed.

You need: bench supply 0–30 V with current limit, multimeter, USB-C power meter, a USB-C PD
trigger board or USB load tester, a 12 V 21 W car bulb (dummy load), a few 10 k–100 k resistors,
a potentiometer, a DS18B20, optional: an oscilloscope and a thermometer or thermal camera.

| Step | Do | Pass |
|---|---|---|
| 0 | Look the board over (solder bridges, C82 polarity, relays flat). Unpowered, measure the resistance from GND to V12_SYS (C1), V12_AUX (D14), PD_12V (C80), +5V (C9), +3V3 (C3), PD_VBUS (C82) | every one well above 1 kΩ (the meter may show a capacitor charging) |
| 1 | **USB only:** J1 to a PC through the USB meter | below 150 mA; +5V 4.6–4.7 V, +3V3 3.3 V; TSR-1 (U1) not warm (it gets 4.6 V on its output from USB – open check L3); flash a test firmware |
| 2 | **ST1 input:** supply 12.0 V, limit 100 mA, + to J4 pin 6, − to J4 pin 5 | 30–60 mA; +5V, +3V3 as above. Calibrate the battery reading at 11.0 V and 14.0 V (firmware, 2 points) |
| 3 | Reverse polarity on ST1, limit 50 mA | ≈ 0 mA (D1 blocks) |
| 4 | **J5 input:** 12 V, limit 200 mA, + to J5 pin 1, − to pin 2. Then reversed. Then ramp 12 → 15.0 V and down to 10.5 V | reversed ≈ 0 mA (Q3); no current jump up to 15.0 V (D14 starts near 16.7 V – do not go above 16 V); everything works at 10.5 V |
| 5 | **Relays:** switch K1, K2 from firmware, limit 500 mA; then the bulb on NO, limit 3 A | coil 30–40 mA each; the bulb lights; "output on" (GPIO14/6) reads on with the bulb, off without |
| 6 | **EBL signals, simulated:** 12 V through an LED + 1 kΩ to J4 pin 2 and another to pin 1. Pulse ON/OFF from firmware. 0 → 12 V on pin 3. 0 → 8 V on pin 4 | each LED lights for 300 ms with its pulse; green LED D9 and GPIO37 switch at ≈ 6 V; GPIO42 switches at ≈ 4 V |
| 6b | **Toggle button SW3** (same setup): pin 3 at 0 V, press SW3; then pin 3 to 12 V, wait 20 s, press again; then hold SW3 for 3 s | first press: only the pin 2 (ON) LED lights, about 0.3–0.75 s; second: only the pin 1 (OFF) LED; holding gives one blink only. A press within 15 s of changing pin 3 may give no blink |
| 7 | **Tanks, simulated:** 10–100 kΩ from GREY_COM (J7 pin 5) to each rod pin; potentiometer as pressure sensor (J6 pins 2/3/4); DS18B20 on J6 pins 1/3/5 | rod readings change with the resistor; pressure reading follows the pot; temperature reads |
| 8 | **Charger:** J5 12 V, limit 0.3 A, switch USB_PD_EN (GPIO41) on, nothing on J2 | J2 shows **0 V** until a device is attached; firmware `usb` says "idle", about 0 V |
| 9 | Limit 2.5 A. USB meter + load on J2: 5 V at 1, 2, 3 A; PD trigger at 9 V: 1 A, then 2.2 A | stable voltage; at J2 at least 4.75 V at 5 V 3 A; firmware `usb` says "charging" and its voltage is within 0.3 V of the meter; note input power vs output power (≈ 90 %) |
| 10 | **Heat:** 20 W for 30 min with the board in a closed cardboard box | U80 below 100 °C, L80 below 90 °C; compare the SHT40 reading with the charger off and on |
| 11 | **Hot plug and low battery:** switch 14.4 V onto J5 through a 2 m lead (scope on V12_AUX); charge at 9 V 2 A while lowering the supply to 10.5 V | spike below 24 V; the charger stays stable or the firmware switches it off at its limit |
| 12 | **Soak:** everything on for 2–4 h, still current-limited | no resets, nothing hot |
| 13 | **In the van, first time:** LT 100 unplugged, measure the ST1 plug against `docs/io-board.md` (blue 12 V, green/yellow 12 V idle, white ≈ 2 V, pink 0 V). Check the J5 plug with the meter: + on pin 1, − on pins 2/4, and continuity from J5 − to ST1 brown. Plug in ST1 only, test main switch ON/OFF. Then J5 through an inline 5 A fuse and watch the current while the charger starts | as measured before; no reading drop when the charger starts (see firmware rules) |

## Firmware rules the hardware relies on

| Rule | Why (rev 0.5 design audit) |
|---|---|
| Grey-tank common rod (GPIO9) only pulsed: ≤ 20 ms per reading, wait ≥ 5 ms before sampling, alternate polarity if possible, idle low | A11: no DC on the rods (corrosion); 10 kΩ/100 nF settle time |
| USB_PD_EN (GPIO41) off when the board is too warm (SHT40 or ESP32 internal temperature, e.g. above 70 °C) | A3: no airflow in the wall |
| USB_PD_EN off below a set battery voltage (this van: LiFePO4, 12.8 V), on again with hysteresis | A9: the charger would otherwise drain to the EBL's 10.5 V cut-off |
| Battery reading: 2-point calibration stored in flash; read it with the charger paused, or correct for its current | A8: divider tolerance, ADC, shared ground |
| Ground check: if the battery reading drops more than 0.3 V the moment the charger switches on, switch it off and warn | A2: a missing or loose J5 ground |
| EBL ON/OFF: pulse ≈ 300 ms, never both at once | as the LT 100 does |
