// Pin plan of the I/O board rev 0.5 (ESP32-S3-WROOM-1-N8), checked against the KiCad files in hardware/io-board by tests/test_firmware.py.
// Active levels from the circuit there.
#pragma once

#if !BOARD_DEVKIT
#define HAS_BOARD_IO      1    // EBL, outputs, inputs, USB, battery voltage, I2C sensors, expansion
#define PIN_ONEWIRE2      -1   // temperature 2 is the SHT40

// ST2 fresh water
#define PIN_PRESSURE      4    // FRESH_PRESSURE: 10 k + 100 nF, 1 M to GND (ADC1)
#define PIN_ONEWIRE       5    // FRESH_TEMP: DS18B20, 4.7 k to 3.3 V on the board

// ST3 grey water
#define PIN_GREY_COMMON   9    // GREY_COM_DRV: through 1 k to the common rod
#define GREY_PINS         { 1, 2, 7, 8 }   // GREY_ROD1..4, lowest first (ADC1)

// ST1 EBL 119
#define PIN_VBAT          10   // VBAT_SENSE: 100 k / 22 k divider from the blue wire (ADC1)
#define PIN_EBL_ON        35   // EBL_ON_DRV: high = photoMOS U5 pulls the green wire to GND
#define PIN_EBL_OFF       36   // EBL_OFF_DRV: high = photoMOS U6 pulls the yellow wire to GND
#define PIN_EBL_12V       37   // EBL_12V_SENSE: PC817, LOW = white wire "12 V on" high
#define PIN_EBL_MAINS     42   // EBL_MAINS_SENSE: PC817, LOW = pink wire (mains) high

// Inputs J10 (PC817, LOW = voltage on the input)
#define PIN_IN1           11
#define PIN_IN2           12
#define PIN_IN3           13

// Outputs J11/J12
#define PIN_OUT1_DRV      38   // high = relay K1 on (AO3400A)
#define PIN_OUT2_DRV      39   // high = relay K2 on
#define PIN_OUT1_SENSE    14   // LMV331 open drain, 10 k pull-up: HIGH = load current > ~30 mA
#define PIN_OUT2_SENSE    6

// USB-C tablet socket (PD module on J2)
#define PIN_USB_EN        41   // high = Q81/Q80 on = module powered

// I2C: LIS3DH 0x18, SHT40 0x44, expansion through PCA9615 (U92, not fitted in rev 0.4)
#define PIN_SDA           15
#define PIN_SCL           16
#define PIN_TILT_INT      47   // LIS3DH INT1, push-pull
#define PIN_EXP_INT       40   // RJ45 pin 7, open drain, 10 k pull-up: LOW = an expansion board asks

// Truma LIN (TJA1021)
#define PIN_LIN_RX        17   // RXD
#define PIN_LIN_TX        18   // TXD
#define PIN_LIN_SLP       21   // SLP_N: high = normal mode (100 k pull-down: asleep while the ESP32 starts)

// Status LED, buttons
#define PIN_LED           48   // SK6812MINI-HS
#define PIN_BOOT_BUTTON   0

#else   // ---------------------------------------------------------- ESP32-S3 dev board (testing)
// Only what a dev board has: fresh water, water temperature, grey rods, Truma LIN, LED, BOOT.
// GPIO35-37 are never used (octal PSRAM on N8R8 / N16R8 modules).
#define HAS_BOARD_IO      0
#define PIN_PRESSURE      4    // 10 k in series, 100 nF + 1 M to GND (docs/io-extension/wiring.md)
#define PIN_ONEWIRE       5    // temperature probe 1 (4.7 k to 3V3)
#define PIN_ONEWIRE2      6    // temperature probe 2 (4.7 k to 3V3)
#define PIN_GREY_COMMON   9
#define GREY_PINS         { 1, 2, 7, 8 }
#define PIN_LIN_RX        17   // TJA1020 / TJA1021 module RXD
#define PIN_LIN_TX        18   // TXD
#define PIN_LIN_SLP       -1   // SLP / EN tied to 3V3 on the module
#define PIN_LED           48   // DevKitC-1 v1.0 and most clones; v1.1: 38
#define PIN_BOOT_BUTTON   0
// not on a dev board: the devices using these do nothing
#define PIN_VBAT          -1
#define PIN_EBL_ON        -1
#define PIN_EBL_OFF       -1
#define PIN_EBL_12V       -1
#define PIN_EBL_MAINS     -1
#define PIN_IN1           -1
#define PIN_IN2           -1
#define PIN_IN3           -1
#define PIN_OUT1_DRV      -1
#define PIN_OUT2_DRV      -1
#define PIN_OUT1_SENSE    -1
#define PIN_OUT2_SENSE    -1
#define PIN_USB_EN        -1
#define PIN_SDA           -1
#define PIN_SCL           -1
#define PIN_TILT_INT      -1
#define PIN_EXP_INT       -1
#endif
