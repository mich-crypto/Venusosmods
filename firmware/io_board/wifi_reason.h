// Why joining a Wi-Fi network failed, in words for the page: the ESP-IDF disconnect reason
// (wifi_err_reason_t). Pure, tested on the PC (tests/firmware/test_wifi_reason.cpp).
#pragma once
#include <stdint.h>

// 0 or our own leave: nothing to show (nullptr)
inline const char *wifi_reason_text(uint16_t r) {
  switch (r) {
    case 0: case 3: case 8: return nullptr;                      // none, or we left ourselves
    case 2: case 15: case 202: case 204:                         // auth expired, 4-way handshake, auth fail, handshake timeout
      return "wrong password (or the network uses WPA3 only: set it to WPA2/WPA3)";
    case 201: case 212:                                          // no AP found, too weak
      return "network not found: out of range, hidden, or 5 GHz only (the board has 2.4 GHz only)";
    case 210: case 211:                                          // no AP with a security the board can use
      return "the network's security is not supported: set it to WPA2 or WPA2/WPA3";
    case 200: return "signal lost (beacon timeout)";
    default: return "the network refused the board";
  }
}
