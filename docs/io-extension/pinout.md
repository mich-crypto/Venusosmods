# I/O board rev 0.5 – connector pinout

Pin numbers and nets from the KiCad project ([hardware/io-board](../../hardware/io-board/README.md)); wire colours of ST1 and ST2 **measured in the van**
([io-board.md](io-board.md)). A printable colour version is [pinout.html](io-board/pinout.html).

Plugs are shown **from the wire side, clip/latch on top**, left to right.

Where on the board: front edge = ST1, ST2, ST3, USB-C charging (J2), buttons, LEDs ·
left edge = J5, J11, J12 · right edge = J8, J9 (Truma), J10 (inputs) ·
back edge = J1 (USB-C programming) next to the ESP32.

---

## ST1 (J4) – EBL 119 cable · Molex Micro-Fit 3.0, 2 × 3 (43045-0600)

Wire side, clip on top:
```
 clip row:   [6 blue ] [5 brown] [4 pink  ]
 other row:  [3 white] [2 green] [1 yellow]
```

| Pin | Wire | Function | Idle / active | Board side | GPIO |
|---|---|---|---|---|---|
| 1 | yellow | EBL **OFF** button | 12 V / pulled to 0 V | photoMOS U6 pulls to GND for 300 ms; front button SW3 (toggle) | 36 (out, high = pulse) |
| 2 | green | EBL **ON** button | 12 V / pulled to 0 V | photoMOS U5 pulls to GND for 300 ms; front button SW3 (toggle) | 35 (out, high = pulse) |
| 3 | white | **"12 V on"** indicator | ≈ 2 V / 12 V | PC817 U7 (threshold ≈ 6 V) + green front LED D9 | 37 (in, low = on) |
| 4 | pink | **mains (230 V)** indicator | 0 V / ≈ 8 V | PC817 U8 (threshold ≈ 4 V) | 42 (in, low = mains) |
| 5 | brown | ground | 0 V | GND | – |
| 6 | blue | +12 V permanent | 12 V | F1 0.5 A → electronics supply; battery voltage divider | 10 (ADC) |

## ST2 (J6) – fresh water cable → pressure sensor + temperature probe · Micro-Fit 3.0, 1 × 6 (43650-0600)

Wire side, clip on top: `[6 –] [5 white] [4 brown] [3 green] [2 yellow] [1 grey]`

| Pin | Cable wire | Was (LT 100 rods) | Now | Tank plug hole → sensor wire | GPIO |
|---|---|---|---|---|---|
| 1 | grey | full rod | **temperature data** (DS18B20, 4.7 k pull-up, 100 Ω) | e → probe **yellow** | 5 |
| 2 | yellow | ¾ rod | **pressure signal** 0–3.3 V (10 k + 100 nF, 1 M) | f → QDY30A **yellow** | 4 (ADC) |
| 3 | green | ½ rod | **GND** (sensor + probe) | a → QDY30A **green** + probe **black** | – |
| 4 | brown | ¼ rod | **+5 V** sensor supply (F3 50 mA) | b → QDY30A **red** | – |
| 5 | white | base +12 V | **+3.3 V** probe supply (100 Ω) | c → probe **red** | – |
| 6 | – | – | spare (not connected) | d → – | – |

Tank plug, cable half (wire side, latch on top): top row white · brown · green, bottom row
yellow · grey · empty. The sensor half is the mirror image.

## ST3 (J7) – grey water rod sender · Micro-Fit 3.0, 1 × 5 (43650-0500)

Same five colours as the fresh water plug, **in reverse order**:
**5 grey · 4 yellow · 3 green · 2 brown · 1 white** (base at the same end as white on ST2).

| Pin | Colour | Rod | LT 100 measured, tank empty | With the board | Status |
|---|---|---|---|---|---|
| 1 | white | full | 0 V | rod 4 (10 kΩ + 100 nF, 100 kΩ pull-down, GPIO8) | likely |
| 2 | brown | ¾ | 0 V | rod 3 (GPIO7) | likely |
| 3 | green | ½ | 0 V | rod 2 (GPIO2) | likely |
| 4 | yellow | ¼ | 0 V | rod 1, lowest (GPIO1) | likely |
| 5 | grey | base (common) | **13 V** | common, pulsed through 1 kΩ (GPIO9) | measured |

To confirm the rod order: unplug the LT 100, put some water in the tank, measure resistance from
grey to each wire. Yellow (¼) gets wet first, white (full) last.

**The two tank plugs have the same colours: label them FRESH and GREY before unplugging.**

## J5 – power and CP plus supply · WAGO 2604-1104 push-in with lever, 5.0 mm, 4-way, 0.2–4 mm² (pins top to bottom on the board: AUX+, GND, CP+, GND)

| Pin | Silk | Function | Recommended wire |
|---|---|---|---|
| 1 | AUX+ | **12 V AUX in** (EBL "Spare 4", block 5 pin 4 +), 10 A fuse F2 on the board | red, 2.5 mm² |
| 2 | GND | ground for AUX (must be wired: the outputs' current returns here) | black, 2.5 mm² |
| 3 | CP+ | **12 V out to the Truma CP plus** supply (F6 1 A PTC) | the CP plus supply + (Truma red; check with a meter) |
| 4 | GND | ground for the CP plus | the CP plus supply − (check with a meter) |

## J11 / J12 – Output 1 / Output 2 · WAGO 2601-1103 push-in with lever, 3.5 mm, 3-way, 0.14–1.5 mm² (top to bottom: C, NO, NC)

| Pin | Silk | Function | Recommended wire |
|---|---|---|---|
| 1 | C | relay common – fed from 12 V AUX via 5 A fuse and link JP1/JP2 (remove the link for a dry contact) | red |
| 2 | NO | +12 V when the relay is on | e.g. to the load +, or wall switch A |
| 3 | NC | +12 V when the relay is off | wall switch B (two-way) |

Two-way light: NO → ON-ON wall switch tab A, NC → tab B, middle tab → lamp +, lamp − → GND.
Firmware: `out 1 mode twoway`.

## J10 – inputs · WAGO 2601-1104 push-in with lever, 3.5 mm, 4-way (top to bottom: IN3, IN2, IN1, COM)

| Pin | Silk | Function | GPIO |
|---|---|---|---|
| 1 | COM | common, tied to GND by solder jumper JP10 (open it for a floating common) | – |
| 2 | IN1 | **gas / CO alarm**: Karman 3Gas+ **white** "Alarm out" wire (12 V on alarm) | 11 (low = active) |
| 3 | IN2 | free input, 9–30 V = active (dry contact: between +12 V, e.g. CP+, and IN2) | 12 (low = active) |
| 4 | IN3 | free input, 9–30 V = active | 13 (low = active) |

## J8 / J9 – Truma CP plus (LIN in / out) · RJ12 6P6C (Connfly DS1133-S60), wired 1:1 in parallel

Measured on the CP plus's TIN socket, latch up, **pin 1 on the left** (the CP plus PCB marks pin 1).

| Pin | Measured | Function | On the board | Status |
|---|---|---|---|---|
| 1 | 0 V | not used here | J8 ↔ J9 straight through only | measured |
| 2 | 0 V | not used here | J8 ↔ J9 straight through only | measured |
| 3 | **10 V** | **LIN** (idles near 12 V, polling pulls the average down) | TJA1021 LIN, PESD1LIN | measured |
| 4 | **11.7 V** | 12 V line of the bus | J8 ↔ J9 straight through only | measured |
| 5 | 0 V | **GND** | ground | voltage measured; beep to van ground still to do |
| 6 | 0 V | not used here | J8 ↔ J9 straight through only | measured |

* CP plus in this van: HW 04.00, SW C 04.04.x, PCB *Truma X1 53503 V03.00 08/2015*. Only **one**
  RJ12 (TIN) is fitted and the heater uses it, so the board goes into the chain:
  CP plus → J8, J9 → heater, or a 1:1 splitter / Truma TIN distributor at the CP plus.
* Use **1:1 RJ12 cables** (Truma's own). Crossed telephone cables put LIN on pin 4.
* The CP plus's own supply is its red / red-black wires, fed from J5 pin 3.

---

## J5: power (pluggable terminal, 5.0 mm, 4-way)

| Pin | Function | Wire to |
|---|---|---|
| 1 | 12 V AUX + (10 A fuse, reverse-polarity protected) | EBL **Spare 4** + (block 5, pin 4) |
| 2 | GND | EBL Spare 4 − (block 5, pin 5) |
| 3 | CP plus 12 V + (1 A PTC) | CP plus red |
| 4 | GND | CP plus red/black |

---

## J11 / J12: Output 1 / Output 2 (pluggable terminal, 5.0 mm, 3-way)

| Pin | Function |
|---|---|
| 1 | C (common, fed from 12 V AUX through 5 A fuse; link JP1/JP2 removable for a dry contact) |
| 2 | NO → wall switch A (or the load's + without a wall switch) |
| 3 | NC → wall switch B |

Relay GPIOs: Output 1 = 38, Output 2 = 39. "Output on" current sense: 14 / 6.

---

## J10: inputs (pluggable terminal, 3.5 mm, 4-way)

9–30 V = on (optocoupler).

| Pin | Function | Used for |
|---|---|---|
| 1 | COM (tied to GND by JP10; open it for a floating common) | – |
| 2 | Input 1 (GPIO11) | Karman 3Gas+ white "Alarm out", 12 V on alarm (measured) |
| 3 | Input 2 (GPIO12) | free |
| 4 | Input 3 (GPIO13) | free |

---

## J3: expansion (RJ45) – not Ethernet

| Pin | Function |
|---|---|
| 1, 2 | +12 V (12 V AUX, 1 A PTC) |
| 3 / 6 | I²C data + / − (PCA9615, differential) |
| 4 / 5 | I²C clock + / − |
| 7 | interrupt (open drain, 10 kΩ pull-up, GPIO40) |
| 8 | GND |

## J1 / J2 – USB-C

| Connector | Edge | Function |
|---|---|---|
| J1 | back, next to the ESP32 | programming + serial log (ESP32 native USB, GPIO19 D− / GPIO20 D+); VBUS feeds +5 V through SS14 for bench work |
| J2 | front plate | tablet charging, IP6520 USB PD 20 W, switched by GPIO41; output voltage read on GPIO3 |

## Front edge controls and lights

| Ref | Part | Function |
|---|---|---|
| SW3 | Alps SKHHLQA010, right-angle | **12 V ON/OFF** (toggle) – pulses U5 or U6 depending on the white "12 V on" wire, works without the ESP32; wait ~15 s between presses |
| D9 | green LED 0603 | "12 V on" – lit straight from the white wire |
| D5 | SK6812MINI-HS RGB (GPIO48) | status: blue = Venus OS, green = own Wi-Fi, yellow = warning, fast red = gas alarm, red/green = update |
| SW1 / SW2 | TS-1187A (on the board) | RESET / BOOT (BOOT also = own Wi-Fi on for 30 min) |

## ESP32-S3 pin plan (firmware `pins.h`)

| GPIO | Net | Function | GPIO | Net | Function |
|---|---|---|---|---|---|
| 1 | GREY_ROD1 | grey ¼ rod (ADC) | 15 | SDA | I²C data |
| 2 | GREY_ROD2 | grey ½ rod (ADC) | 16 | SCL | I²C clock |
| 4 | FRESH_PRESSURE | pressure sensor (ADC) | 17 | LIN_RXD | LIN receive |
| 5 | FRESH_TEMP | DS18B20 | 18 | LIN_TXD | LIN transmit |
| 6 | OUT2_SENSE | load 2 on | 21 | LIN_SLP | LIN transceiver on |
| 7 | GREY_ROD3 | grey ¾ rod (ADC) | 35 | EBL_ON_DRV | EBL ON pulse |
| 8 | GREY_ROD4 | grey full rod (ADC) | 36 | EBL_OFF_DRV | EBL OFF pulse |
| 9 | GREY_COM_DRV | grey common | 37 | EBL_12V_SENSE | "12 V on" |
| 10 | VBAT_SENSE | battery voltage (ADC) | 38 | OUT1_DRV | relay 1 |
| 11 | IN1 | input 1 | 39 | OUT2_DRV | relay 2 |
| 12 | IN2 | input 2 | 40 | – | free |
| 13 | IN3 | input 3 | 41 | USB_PD_EN | USB charging on |
| 14 | OUT1_SENSE | load 1 on | 42 | EBL_MAINS_SENSE | mains present |
| 0 | BOOT | BOOT button | 47 | TILT_INT | LIS3DH INT1 |
| 3 | PD_VBUS_SENSE | USB charge output voltage (ADC) | | | |
| 19/20 | USB_DM/DP | USB-C J1 | 48 | LED_DATA | RGB LED |

Kept free: GPIO40, 45, 46. GPIO3 is a strapping pin only when the JTAG eFuses are set (not here), so it is used as an input. I²C addresses: LIS3DH 0x18, SHT40 0x44.

## Still to check in the van

1. ST3 rod order (water in the grey tank, resistance from grey to each wire).
2. Truma RJ12 pin 5: beep to van ground with the power off.
