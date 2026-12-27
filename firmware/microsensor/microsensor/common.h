// Shared declarations of the microsensor firmware.
#pragma once
#include <Arduino.h>
#include <Preferences.h>
#include "config.h"
#include "logic.h"
#include "ld2410_proto.h"

// ------------------------------------------------------------------ util.cpp
extern Preferences prefs;
extern NodeType nodeType;          // what detection found (or the stored type, see detect.cpp)
extern String nodeId;              // last 6 hex digits of the MAC, lower case
extern String detectNote;          // how the sensor was found, for the page
extern uint32_t rebootAt;          // restart at this millis() (0 = no)
void dlog(const char *fmt, ...);
String dlogText();
String jsonEsc(const String &v);
String jsonF(float v, int decimals = 1);
const char *jb(bool b);
String hex32(uint32_t v);

// ------------------------------------------------------------------ settings.cpp
struct Settings {
  // general
  String name;                     // shown in Venus Mods / Venus OS
  int bright = LED_DEFAULT_BRIGHT; // LED %, 0..100
  String pagePass;                 // optional password for changes on the page
  String apPass;                   // optional WPA2 password for the own Wi-Fi (empty = open)
  String piHost;                   // fixed Venus OS address, empty = learned when pairing
  String wifiMode = "auto";        // own Wi-Fi: auto | on | off
  int apNoVenusMin = 10;           // auto: own Wi-Fi on after this long without Venus OS (0 = never)
  // air
  int co2Warn = 800, co2Bad = 1200;
  float tOffset = 4.0f;            // °C, the SCD40's self-heating plus the ESP's
  bool asc = true;                 // automatic self-calibration (needs fresh air once a week)
  String scdEvery = "30";          // SCD40: "30" low-power periodic (little self-heating) | "5" periodic
  bool ledOn = true;
  // in use (1.0.21): off = not used, left out of Venus OS, the pages and the alarms
  bool useCo2 = true, useClimate = true;      // air: CO2 (and its alarm); temperature and humidity
  bool usePresence = true, useAlarm = true;   // presence: someone there; the intrusion alarm
  // presence: radar
  String range = "6";              // farthest gate (0.75 m each), for moving and still targets
  String sens = "normal";          // low | normal | high: added to the thresholds (+15 / 0 / -10)
  int noOneS = 5;                  // radar: "nobody" only after this many seconds
  String moveSens = "50,50,40,30,20,15,15,15,15";
  String stillSens = "0,0,40,40,30,30,20,20,20";
  bool radarBt = false;            // the radar's own Bluetooth (HLKRadarTool app)
  // presence: alarm
  int exitDelayS = 30, triggerMs = 1000, holdS = 60;
  bool stillCounts = true;
  int minCm = 0, maxCm = 600;
  // paired iPhones nearby (Bluetooth, listen only; pairing once from the page)
  bool phOn = true;
  int phRssi = -85;                // "here" from this signal strength (dBm)
  int phAwayS = 120;               // "gone" after this long without hearing the phone (a locked iPhone sends less)
};
extern Settings cfg;
void settings_load();
void settings_save();
String settings_schemaJson();       // fields for the page, with values, ranges and help
// Apply a POSTed form (key=value pairs given by `get`). Returns "" or an error text.
String settings_apply(bool (*has)(const char *), String (*get)(const char *), bool &radarChanged, bool &scdChanged);
bool parseGates(const String &s, uint8_t out[LD_GATES]);
AlarmSettings alarmSettings();
void factoryReset();               // wipes everything and restarts

// ------------------------------------------------------------------ detect.cpp
NodeType detectSensor();

// ------------------------------------------------------------------ radar.cpp (presence)
void radar_begin();
void radar_poll();
void radar_applyConfig();          // writes the settings to the radar
void radar_calibrate(uint16_t seconds);
bool radar_fault();
String radar_json();
RadarView radar_view();
extern PresenceAlarm alarmSm;
void alarm_setArmed(bool on, const char *by);
bool alarm_poll();                 // true when the alarm state changed

// ------------------------------------------------------------------ scd40.cpp (air)
void scd_begin();
void scd_poll();
void scd_applyConfig();
String scd_frc(int ppm);           // forced recalibration, returns "" or error
bool scd_fault();
void scd_setAltitude(int metres);   // from Venus OS (GPS): pressure compensation
String scd_json();
Co2Level scd_level();
int scd_co2();

// ------------------------------------------------------------------ history.cpp (the page's graphs)
uint32_t uptimeS();
uint32_t clock_now();                           // Unix seconds, 0 = no clock yet
void clock_set(uint32_t epoch, ClockSrc src);   // internet (SNTP), Venus OS (t= in its poll) or the phone
String clock_json();                            // "clock":{...} for /api/status
void hist_begin();                              // after the sensor type is known: the saved history
void hist_save();                               // before a planned restart too
void hist_air(int co2, float temp, float rh);   // each SCD40 reading
void hist_poll();                               // once a second: clock, presence, saving
void hist_stream(void (*out)(const String &));  // GET /api/history, in pieces

// ------------------------------------------------------------------ led.cpp
void led_begin(int pin);
void led_poll();
void led_flash(uint8_t r, uint8_t g, uint8_t b, uint8_t times, uint16_t ms);   // blocking
Rgb led_now();
bool led_test();                  // red, green, blue; false: no LED pin (no sensor found at start)

// ------------------------------------------------------------------ net.cpp
void net_begin();
void net_poll();
bool net_setupMode();              // no network set up yet (white breathing)
bool net_apOn();
bool net_staUp();
String net_ip();
String net_json();

// ------------------------------------------------------------------ link.cpp (Venus Mods)
void link_begin();
void link_poll();
bool link_paired();
bool link_connected();             // Venus Mods polled recently
uint32_t link_silentMs();          // ms since Venus OS last polled (0 when not paired)
bool link_tokenOk(const String &t);
void link_seen(const String &ip);  // a poll from the Pi
String link_pair(const String &token, const String &ip, int port, const String &oldToken);
void link_unpair();
void link_event(const char *event, const String &value);   // pushed to Venus Mods at once
String link_json();

// ------------------------------------------------------------------ ble.cpp (paired iPhones nearby)
void ble_poll();
String ble_json();                 // "phones":{...} for /api/status
bool ble_anyHere();
bool ble_ledPairing();             // adding an iPhone: the LED breathes blue                // a paired iPhone is near
String ble_cmd(const String &word, const String &rest);   // phone-pair | phone-stop | phone-forget <i> | phone-name <i> <name>
void ble_pauseForNet(bool forUpdate);                     // Bluetooth off: HTTPS needs its memory

// ------------------------------------------------------------------ ota.cpp
void ota_poll();
bool ota_busy();
void net_serveOnly();                           // the web server alone (during an update)
String ota_fwget(const String &url);            // download from an http:// address (the Pi)
String ota_github(bool install);                // check (or install) the latest GitHub release
String ota_json();
String ota_guard_json();          // ota_guard.h: "rolled_back":…,"trial":…
