// Build settings and defaults. Everything here can stay as it is.
#pragma once

#define FW_VERSION "1.0.14"

// ---- GitHub: where "Check GitHub" on the sensor's page looks (public repository, raw files)
#define GH_BASE      "https://raw.githubusercontent.com/mich-crypto/Venusosmods/master/firmware/microsensor/bin/"
#define GH_VERSION   GH_BASE "VERSION"
#define GH_IMAGE     GH_BASE "microsensor.bin"

// ---- pins of the ESP32-C3 SuperMini (see docs/hardware.md); chosen at run time after detection
#define PIN_BOOT_BUTTON 9      // the BOOT button (only reachable with the cap off)
// presence node (HLK-LD2410C)
#define PRES_PIN_RX   1        // ESP RX  <- radar TX
#define PRES_PIN_TX   2        // ESP TX  -> radar RX (strapping pin: fine as an output)
#define PRES_PIN_OUT  3        // radar OUT (presence, high = someone there)
#define PRES_PIN_LED  7        // WS2812B DIN
#define PRES_BAUD     256000
// air-quality node (Sensirion SCD40)
#define AIR_PIN_SDA   3
#define AIR_PIN_SCL   4
#define AIR_PIN_LED   7        // WS2812B DIN (1.0.14+; before: GPIO1), the same hole as on the presence node
#define SCD40_ADDR    0x62

// ---- Wi-Fi
#define AP_PREFIX        "microsensor-"     // + last 4 hex digits of the MAC
#define AP_CHANNEL       6
#define WIFI_TX_POWER    WIFI_POWER_8_5dBm  // SuperMini clones: at full power the badly matched antenna
                                            // garbles the signal, so the own Wi-Fi is not seen and joining fails
#define MAX_KNOWN        3                  // remembered networks
#define STA_FAIL_AP_MS   (5UL * 60 * 1000)  // the own Wi-Fi comes back after 5 min without a network
#define WEB_IDLE_MS      (3UL * 60 * 1000)

// ---- Venus Mods link
#define HELLO_PORT       41900              // UDP broadcast "here I am"
#define HELLO_UNPAIRED_MS 10000
#define HELLO_PAIRED_MS   60000             // paired nodes still say hello: the Pi finds them after an IP change
#define PI_PORT_DEFAULT  8088
#define PI_SILENT_MS     30000              // no poll for 30 s = "not connected to Venus Mods"

// ---- factory reset
#define RESET_POWER_CYCLES 5                // power on this many times ...
#define RESET_WINDOW_MS    5000             // ... each time unplugging within 5 s
#define RESET_BUTTON_MS    10000            // or hold BOOT for 10 s

// ---- LED
#define LED_DEFAULT_BRIGHT 40               // %
