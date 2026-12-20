// Shared helpers and link state, used by every tab.
#pragma once
#include <Arduino.h>
#include <Preferences.h>
#include "config.h"
#include "pins.h"

extern Preferences prefs;

// Where command replies go: the serial port, or a web / Bluetooth reply text
extern Print *out;
class StringOut : public Print {
 public:
  String text;
  size_t write(uint8_t c) override { text += (char)c; return 1; }
};

// util.cpp
void dlogInit(bool keep);
void dlog(const char *fmt, ...);
void dlogClear();
uint16_t dlogLineCount();
String dlogText();
String dlogNew();
String dlogCmd(const String &c);
String jsonEsc(String v);
String jsonF(float v, int d = 1);
const char *jb(bool b);                         // "true" / "false"
float medianOf(float *v, size_t n);
void splitWord(const String &s, String &first, String &rest);   // "a b c" -> "a", "b c"
bool cleanName(String &name);                    // trims; false if empty, > 32 chars or with " \ or control chars
struct Debounce {                                // a digital input that has to stay put for DEBOUNCE_MS
  int8_t pin; bool state = false, cand = false; uint32_t since = 0;
  bool update(bool raw);                         // true when the state changed
};

// pin.cpp: the 6-digit PIN that protects every change
void pin_begin();
bool pin_set();
bool pin_locked();
uint32_t pin_lock_s();
bool pin_check(const String &candidate);
bool cmd_public(const String &cmd, const String &rest);
bool pin_cmd(const String &cmd, String &rest);
const char *pin_help();
extern bool cmdTrusted;                          // set by the caller before handleCommand()
extern bool cmdSerial;

// cmd.cpp
void handleCommand(String line);
void pollSerial();
extern bool serialLog;
extern uint32_t rebootAt;                        // restart once the answer has gone out

// link_ble.cpp
void ble_begin();
void ble_poll();
void ble_advertiseNow();                         // send the next broadcast right away
bool ble_cmd(const String &cmd, String &rest);
bool ble_otaActive();
void ble_otaAbort();
bool ble_advertising();
int ble_connections();
uint32_t ble_restarts();
String ble_mac();
void ble_pause(bool paused);                     // the Wi-Fi download needs the radio
extern bool btEnabled;

// link_wifi.cpp
extern String apPassword;                        // own Wi-Fi password, also the Bluetooth key
void wifi_loadSettings();                        // before ble_begin()
void wifi_begin();
void wifi_poll();
bool wifi_cmd(const String &cmd, String &rest);
bool wifi_apOn();
bool wifi_otaBusy();                             // page upload or fwget running
String infoJson();
extern uint32_t lastPiHeard, lastPiWifi, lastPiBt;
extern bool cmdFromWeb;
bool piRecent();
// 5.19: tell the Pi at once that something changed (it reads the board right away instead of on its next poll)
enum : uint8_t { NOTIFY_IO = 1, NOTIFY_WATER = 2 };
void pi_notify(uint8_t what);
bool piWifiRecent();
String staIp();
bool staConnected();

static inline bool otaBusy() { return ble_otaActive() || wifi_otaBusy() || rebootAt; }
static inline uint32_t nonZero(uint32_t t) { return t ? t : 1; }
