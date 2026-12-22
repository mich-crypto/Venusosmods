// Settings of the I/O board firmware. Pins are in pins.h (checked against hardware/io-board by tests/test_firmware.py).
#pragma once

#define FW_VERSION           "5.24"
// where "fwcheck" and "fwget latest" look for releases (firmware/bin: VERSION and the update files)
#define FW_RELEASE_URL       "https://raw.githubusercontent.com/mich-crypto/Venusosmods/master/firmware/bin/"

// Which hardware: 0 = the I/O board (hardware/io-board), 1 = an ESP32-S3 dev board (DevKitC or clone)
// for testing: fresh water level, water temperature (2 probes), grey rods, Truma LIN, links.
// The ready-made files in firmware/bin are built both ways (*_io_board*, *_devboard*).
#ifndef BOARD_DEVKIT
#define BOARD_DEVKIT         0
#endif
#define DEVICE_ID            1      // must match device_id in config.ini on the Pi

// ---------------------------------------------------------------- fresh water (pressure sensor, ST2)
// QDY30A 0-3.3 V on ST2 yellow; on the board 10 k in series and 1 M to GND (R21/R22),
// so the pin sees 1 M / 1.01 M of the sensor's voltage.
#define DIVIDER_RATIO        1.01f  // dev board: wire the same 10 k / 1 M (docs/io-extension/wiring.md)
#define SIGNAL_AT_ZERO       0.0f   // V at 0 pressure
#define SIGNAL_AT_FULL       3.3f   // V at full scale
#define SENSOR_RANGE_MM      2000.0f// full scale in mm of water (2 m H2O)
#define SIGNAL_FAULT_LOW     -1.0f  // the 1 M pull-down makes an open wire read 0 V = empty: can't tell
#define SIGNAL_FAULT_HIGH    3.05f  // above this: short / overpressure
#define ZERO_OFFSET_MM       0.0f
#define BUILTIN_TANK_NAME    "Wheel-arch tank 100 L"
#define MAX_TANKS            4      // measured tanks kept in flash besides the built-in one
#define MAX_POINTS           40

// filter
#define BURST_SAMPLES        31
#define SAMPLE_PERIOD_MS     250
// smoothing per sample (4 a second): calm water follows within about 1 s, moving water (driving) within about 8 s
#define EMA_ALPHA_CALM       0.3f   // was 0.15 (about 2 s) until 5.16
#define EMA_ALPHA_SLOSH      0.03f  // was 0.01 (about 25 s) until 5.16
#define SLOSH_ENTER_MM       6.0f
#define SLOSH_EXIT_MM        3.0f
#define ACTIVITY_ALPHA       0.05f
#define FILLTRACK_N          25
#define FILLTRACK_WIN_S      12
#define FILLTRACK_ENTER_MM   2.5f
#define FILLTRACK_EXIT_MM    0.8f
#define EMA_ALPHA_FILL       0.3f
#define TREND_PERIOD_MS      5000
#define TREND_SAMPLES        12
#define FILL_RATE_MM_MIN     5.0f
#define DRAIN_RATE_MM_MIN    5.0f
#define FAST_MODE_MS         (15UL * 60UL * 1000UL)
#define SIM_MS               (15UL * 60UL * 1000UL)

// ---------------------------------------------------------------- water temperature (DS18B20, ST2 grey)
#define TEMP_MAX_FAILS       3

// ---------------------------------------------------------------- grey water (rods, ST3)
// Board: common through 1 k (R30), each rod 100 k to GND (R4x), 10 k + 100 nF to the pin (R3x/C3x).
// Wet rod: about 3.2 V, dry: 0 V. The RC needs about 5 ms to settle.
#if BOARD_DEVKIT
#define GREY_THRESHOLD_MV    400    // dev board: rods straight on the pins, the ESP32's own pulls (~45 k)
#define GREY_NVS_KEY         "thr"  // the same setting as firmware 4.x
#else
#define GREY_THRESHOLD_MV    1200   // above this a rod counts as wet (about 170 k between the rods)
#define GREY_NVS_KEY         "thr5"
#endif
#define GREY_SETTLE_MS       8
#define GREY_PERIOD_MS       5000
#define GREY_CONFIRM         3

// ---------------------------------------------------------------- battery voltage (ST1 blue)
#define VBAT_RATIO           (122.0f / 22.0f)   // R1 100 k / R2 22 k
#define VBAT_LOW_V           11.8f              // warning (the EBL cuts at 10.5 V)
#define VBAT_PERIOD_MS       1000
#define USB_RATIO            (122.0f / 22.0f)   // R130 100 k / R131 22 k (charger output to GPIO3)
#define USB_LOW_V            12.8f              // charger off below this battery voltage ("usb low <V>"); LiFePO4 here
#define USB_LOW_HYST_V       0.4f               // and on again above USB_LOW_V + this
#define USB_HOT_C            70.0f              // charger off above this (SHT40 or ESP32 chip); on again 10 °C lower
#define USB_GROUND_DROP_V    0.3f               // battery reading drops this much as the charger starts: loose J5 ground

// ---------------------------------------------------------------- EBL 119
#define EBL_PULSE_MS         300    // ON / OFF pulse to ground, like the LT 100's buttons
#define EBL_CONFIRM_MS       2000   // the white wire must follow within this time
#define EBL_KEEP_START_MS    3000   // keep 12 V on: after a start, switch on this long after boot
#define EBL_KEEP_RETRY_MS    15000  // 12 V off this long: switch it on again
#define EBL_KEEP_TRIES       3      // ON pulses in a row that did nothing: then only every ...
#define EBL_KEEP_BACKOFF_MS  600000 // ... 10 minutes
#define EBL_KEEP_MIN_V       12.0f  // not below this battery voltage (the EBL cuts at 10.5 V on purpose)
#define DEBOUNCE_MS          50
// 5.19: change notices to the Pi (UDP) and the settle time of a two-way output after a flip
#define NOTIFY_PORT_IO       41236
#define NOTIFY_PORT_WATER    41237
#define NOTIFY_MIN_MS        200
#define TWOWAY_SETTLE_MS     2000

// ---------------------------------------------------------------- tilt (LIS3DH)
#define TILT_PERIOD_MS       100
#define WHEELBASE_MM         3450   // "tilt wheelbase <mm> [<track mm>]" changes it
#define TRACK_MM             1800
#define MOVE_THRESHOLD_MG    40     // change of acceleration that counts as movement
#define MOVE_HOLD_MS         60000  // "moving" stays this long after the last movement

// ---------------------------------------------------------------- climate (SHT40)
#define CLIMATE_PERIOD_MS    5000
#define CLIMATE_OFFSET_C     0.0f   // board self-heating; "climate offset <C>" changes it

// ---------------------------------------------------------------- Truma (LIN, TJA1021)
// PIN lock (5.1; on only in 5.10): 0 = off: a stored PIN is ignored (kept, so 1 brings it back) and "pin set" is
// declined; everything is open. The Pi's mods page has no login either ([web] login = no, the default).
#define USE_PIN              0
#define USE_TRUMA            1      // LIN on: listens to the CP plus (records frames)
#define TRUMA_ANSWER         0      // default of "truma answer": 1 = answer like an iNet box (truma_lin.cpp; off until
                                    // tried at a heater, switched on from the page's Truma tab)
#define LIN_BAUD             9600

// ---------------------------------------------------------------- Bluetooth
#define ADV_UPDATE_MS        2000
#define ADV_UPDATE_FILL_MS   500
#define ADV_INTERVAL_MS      500
#define ADV_NAME             "VHT"  // the Pi looks for this name
#define SERIAL_LOG           0      // status line every ADV_UPDATE_MS ("log" toggles it)

// ---------------------------------------------------------------- own Wi-Fi + page
#define AP_SSID_PREFIX       "IOextension-" // + DEVICE_ID -> "IOextension-1"
#define AP_PASSWORD_DEFAULT  "watertank"    // = sender_password default on the Pi
#define AP_CHANNEL           6
#define MDNS_NAME            "watertank"    // the Pi falls back to watertank.local
#define WIFI_MODE_DEFAULT    "auto"
#define PI_SILENT_MS         (15UL * 60UL * 1000UL)
#define PI_WIFI_SILENT_MS    (2UL * 60UL * 1000UL)
#define BOOT_AP_MS           (10UL * 60UL * 1000UL)
#define BUTTON_AP_MS         (30UL * 60UL * 1000UL)
#define AP_MIN_ON_MS         (2UL * 60UL * 1000UL)
#define WEB_IDLE_MS          (10UL * 60UL * 1000UL)
#define MAX_KNOWN            6

#define CPU_MHZ              80

// ---------------------------------------------------------------- status LED (SK6812MINI)
#define STATUS_LED_MAX       40
#define STATUS_LED_DIM       6
#define BLINK_PERIOD_MS      2000
#define BLINK_ON_MS          120
#define OTA_BLINK_MS         250
