// Commands: from the Serial Monitor (115200 baud), the page (/api/cmd) and the Pi (Bluetooth or Wi-Fi).
// Each device answers its own commands (<name>_cmd); "help" lists them all.
#include "devices.h"

bool serialLog = SERIAL_LOG;
uint32_t rebootAt = 0;

typedef bool (*CmdFn)(const String &, String &);
static const CmdFn handlers[] = {
  pin_cmd, wifi_cmd, ble_cmd, use_cmd,
  power_cmd, ebl_cmd, fresh_cmd, watertemp_cmd, grey_cmd, outputs_cmd, inputs_cmd, usb_cmd,
  tilt_cmd, climate_cmd, truma_cmd, phone_cmd,
};
typedef const char *(*HelpFn)();
static const HelpFn helps[] = {
  pin_help, use_help, power_help, ebl_help, fresh_help, watertemp_help, grey_help, outputs_help, inputs_help, usb_help,
  tilt_help, climate_help, truma_help, phone_help,
};

String ioJson() {
  String j = "{\"io\":1,\"fw\":\"" FW_VERSION "\",\"board\":\"" + String(BOARD_DEVKIT ? "devkit" : "io") + "\"";
  j += ",\"fw_ota\":{" + ota_guard_json() + "}";
  j += ",\"unused\":" + use_unusedJson() + ",\"use\":" + use_json();
  j += ",\"power\":" + power_json();
  j += ",\"ebl\":" + ebl_json();
  j += ",\"fresh\":" + fresh_json();
  j += ",\"water\":" + watertemp_json();
  j += ",\"grey\":" + grey_json();
  j += ",\"out\":" + outputs_json();
  j += ",\"in\":" + inputs_json();
  j += ",\"usb\":" + usb_json();
  j += ",\"tilt\":" + tilt_json();
  j += ",\"climate\":" + climate_json();
  j += ",\"truma\":" + truma_json();
  j += ",\"lin\":" + truma_linJson();
  j += ",\"phone\":" + phone_json();
  return j + "}";
}

static void printHelp() {
  out->println(
    "I/O board " FW_VERSION " - commands (end with Enter):\n"
    "  help                this list\n"
    "  io                  everything the board reports, as JSON (the Pi asks for it)\n"
    "  info                firmware and Wi-Fi state as JSON\n"
    "  log                 toggle the periodic status line\n"
    "  reboot              restart (settings are kept)\n"
    "  dlog [clear]        debug log: links, updates, device events\n"
    "Links:\n"
    "  wifi                Wi-Fi state;  wifi mode auto | van | ap | off\n"
    "  wifi join <name>[TAB<password>] | wifi ssid <name> | wifi pass <text>\n"
    "  wifi known | wifi forget <name> | wifi scan\n"
    "  wifi backup <name>[TAB<password>] | wifi backup -   phone hotspot while the van Wi-Fi is gone\n"
    "  bt on | off         Bluetooth on/off (off: the Pi talks over Wi-Fi; restarts)\n"
    "  fwget <url>[\\t<wifi>\\t<password>]  download and install firmware over Wi-Fi (http or https)\n"
    "  fwget latest        install the newest release from GitHub (needs a Wi-Fi with internet)\n"
    "  fwcheck             ask GitHub for the newest version (shown on the page)\n"
    "  ota begin|status|end|abort   firmware over Bluetooth (used by the Pi)");
  for (HelpFn h : helps) {
    bool boardOnly = h != pin_help && h != use_help && h != fresh_help && h != watertemp_help && h != grey_help && h != truma_help && h != phone_help;
    if (HAS_BOARD_IO || !boardOnly) out->print(h());
  }
}

void handleCommand(String line) {
  line.trim();
  if (line.length() == 0) return;
  int sp = line.indexOf(' ');
  String cmd = sp < 0 ? line : line.substring(0, sp);
  String rest = sp < 0 ? String() : line.substring(sp + 1);
  rest.trim();
  cmd.toLowerCase();

  if (!cmdTrusted && !cmd_public(cmd, rest)) {
    out->print(pin_locked() ? "denied: PIN locked after wrong tries, wait " + String(pin_lock_s()) + " s" : String("denied: PIN needed"));
    return;
  }
  if (cmd == "help" || cmd == "?") { printHelp(); return; }
  if (cmd == "io") { out->print("io " + ioJson()); return; }
  if (cmd == "log") { serialLog = !serialLog; out->printf("Periodic log %s\n", serialLog ? "on" : "off"); return; }
  if (cmd == "dlog") {
    if (rest == "clear") { dlogClear(); out->print("ok log cleared"); }
    else if (rest == "new") out->print(dlogNew());
    else out->print(dlogText());
    return;
  }
  if (cmd == "reboot" || cmd == "restart") {
    if (wifi_otaBusy()) { out->print("error reboot: a firmware update is being written"); return; }
    ble_otaAbort();
    dlog("restart asked for");
    rebootAt = nonZero(millis() + 1500);
    out->print("ok rebooting: back in about 10 s");
    return;
  }
  for (CmdFn f : handlers) if (f(cmd, rest)) return;
  out->printf("Unknown command '%s' - type help\n", cmd.c_str());
}

void pollSerial() {
  static String buf;
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (buf.length()) { cmdTrusted = true; cmdSerial = true; handleCommand(buf); }   // the USB cable: trusted
      buf = "";
    }
    else if (buf.length() < 120) buf += c;
  }
  if (rebootAt && (int32_t)(millis() - rebootAt) >= 0) {
    Serial.println("Restarting.");
    delay(100);
    ESP.restart();
  }
}
