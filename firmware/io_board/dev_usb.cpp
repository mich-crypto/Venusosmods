// USB-C tablet socket: the 12 V -> USB-C PD module on J2, fed from 12 V AUX through F7 and
// switched by Q80 (P-MOSFET) / Q81. GPIO41 high = on. The setting is kept over a restart.
#include "devices.h"

static bool on = true;

static void apply() { digitalWrite(PIN_USB_EN, on ? HIGH : LOW); }

void usb_begin() {
  if (!HAS_BOARD_IO) return;
  prefs.begin("io", true);
  on = prefs.getBool("usb", true);
  prefs.end();
  pinMode(PIN_USB_EN, OUTPUT);
  apply();
}

void usb_poll() {}

String usb_json() { return "{\"on\":" + String(jb(on)) + "}"; }

const char *usb_help() {
  return
    "USB-C tablet socket:\n"
    "  usb [on | off]      switch the charging socket (kept over a restart)\n";
}

bool usb_cmd(const String &cmd, String &rest) {
  if (!HAS_BOARD_IO) {
    if (cmd == "usb") { out->println("Not on the dev board (BOARD_DEVKIT 1)."); return true; }
    return false;
  }
  if (cmd != "usb") return false;
  String a = rest; a.toLowerCase();
  if (a == "on" || a == "off") {
    on = a == "on";
    apply();
    prefs.begin("io", false); prefs.putBool("usb", on); prefs.end();
    dlog("USB socket %s", on ? "on" : "off");
    out->printf("ok usb %s", on ? "on" : "off");
  } else if (a.length()) {
    out->print("usb on | off");
  } else {
    out->printf("USB-C socket %s\n", on ? "on" : "off");
  }
  return true;
}
