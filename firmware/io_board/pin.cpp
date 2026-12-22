// PIN: a 6-digit code that protects every command that changes something.
//   Readings stay open (status, io, info, ...). Everything else needs the PIN:
//     Wi-Fi:      the X-Pin header of the request (a website can't add it to a request it sends
//                 behind your back, so this also stops other pages in the browser)
//     Bluetooth:  "auth <PIN>"
//     USB serial: never asks (the cable is physical access): "pin clear" removes a forgotten PIN.
//   5 wrong PINs lock it for 5 minutes. Without a stored PIN everything is open (as before 5.0),
//   and the page and the Pi say so; the Pi's mods page sets the same PIN here by itself.
#include "devices.h"

#define PIN_LEN       6
#define PIN_MAX_FAILS 5
#define PIN_LOCK_MS   (5UL * 60UL * 1000UL)

bool cmdTrusted = true;               // the running command may change things
bool cmdSerial = true;                // ... and comes from the USB serial port
static String pinCode;                // "" = no PIN
static uint8_t fails = 0;
static uint32_t lockUntil = 0;
static portMUX_TYPE pinMux = portMUX_INITIALIZER_UNLOCKED;   // Bluetooth checks PINs in its own task

static bool wellFormed(const String &p) {
  if (p.length() != PIN_LEN) return false;
  for (size_t i = 0; i < p.length(); i++) if (p[i] < '0' || p[i] > '9') return false;
  return true;
}

void pin_begin() {
#if USE_PIN
  prefs.begin("sec", true);
  pinCode = prefs.getString("pin", "");
  prefs.end();
  if (pinCode.length() && !wellFormed(pinCode)) pinCode = "";
#else
  pinCode = "";                         // PIN off in this firmware: a stored PIN stays stored, but is not used
#endif
}

bool pin_set() { return pinCode.length() > 0; }

bool pin_locked() { return lockUntil && (int32_t)(lockUntil - millis()) > 0; }

uint32_t pin_lock_s() { return pin_locked() ? (lockUntil - millis()) / 1000 + 1 : 0; }

// true: the PIN is right. Wrong 6-digit tries count towards the lockout (anything else, e.g. the
// Wi-Fi password the Pi also sends at "auth", is just not a PIN and doesn't count).
bool pin_check(const String &candidate) {
  if (!pin_set()) return false;
  bool ok, locked, counted = false;
  portENTER_CRITICAL(&pinMux);
  locked = pin_locked();
  ok = !locked && candidate.length() == pinCode.length();
  if (!locked) {
    uint8_t diff = 0;                   // no early exit on the first wrong digit
    for (size_t i = 0; i < pinCode.length(); i++) diff |= (i < candidate.length() ? candidate[i] : 0) ^ pinCode[i];
    ok = ok && diff == 0;
    if (ok) fails = 0;
    else if (wellFormed(candidate)) {
      counted = true;
      if (++fails >= PIN_MAX_FAILS) { fails = 0; lockUntil = millis() + PIN_LOCK_MS; if (!lockUntil) lockUntil = 1; }
    }
  }
  bool nowLocked = pin_locked();
  portEXIT_CRITICAL(&pinMux);
  if (counted) dlog(nowLocked ? "wrong PIN: locked for 5 minutes" : "wrong PIN");
  return ok;
}

// what may run without the PIN: readings only
bool cmd_public(const String &cmd, const String &rest) {
  static const char *always[] = { "help", "?", "hb", "info", "io", "live", "status", "temps", "table", "fwcheck" };
  for (const char *c : always) if (cmd == c) return true;
  static const char *bare[] = { "tank", "grey", "truma", "out", "in", "ebl", "usb", "vbat", "tilt", "climate", "exp", "wifi", "pin", "phone", "use" };
  if (rest.length() == 0) for (const char *c : bare) if (cmd == c) return true;
  return cmd == "truma" && rest == "lin";
}

static bool savePin(const String &p) {
  prefs.begin("sec", false);
  bool ok = p.length() ? prefs.putString("pin", p) == p.length() : prefs.remove("pin") || true;
  prefs.end();
  if (ok) { portENTER_CRITICAL(&pinMux); pinCode = p; fails = 0; lockUntil = 0; portEXIT_CRITICAL(&pinMux); }
  return ok;
}

const char *pin_help() {
  return
    "PIN (protects every change; readings stay open):\n"
    "  pin                 is a PIN set?\n"
    "  pin set <6 digits>  set or change it (needs the current PIN)\n"
    "  pin clear           remove it (USB serial only: for a forgotten PIN)\n";
}

bool pin_cmd(const String &cmd, String &rest) {
  if (cmd != "pin") return false;
  String sub, arg; splitWord(rest, sub, arg);
  sub.toLowerCase();
  if (sub == "set") {
#if !USE_PIN
    out->print("ok pin off in this firmware (5.2): not used");   // the Pi still sends it at each check-in
    return true;
#endif
    if (!wellFormed(arg)) { out->print("error pin: 6 digits"); return true; }
    if (arg == pinCode) { out->print("ok pin unchanged"); return true; }
    bool had = pin_set();
    if (!savePin(arg)) { out->print("error pin: could not store it"); return true; }
    dlog("PIN %s", had ? "changed" : "set");
    out->print("ok pin set");
  } else if (sub == "clear") {
    if (!cmdSerial) { out->print("error pin: clear it over the USB cable (Serial Monitor)"); return true; }
    savePin("");
    dlog("PIN removed (USB)");
    out->print("ok pin removed: everyone on the Wi-Fi can change things again");
  } else {
    out->printf("PIN %s%s", !USE_PIN ? "off in this firmware" : pin_set() ? "set" : "NOT set: anyone on this Wi-Fi can change things",
                pin_locked() ? " (locked after wrong tries)" : "");
  }
  return true;
}
