// Host test of firmware/io_board/wifi_reason.h
#include <cstdio>
#include <cstring>
#include "wifi_reason.h"

static int fails = 0;
#define CHECK(c) do { if (!(c)) { std::printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)

int main() {
  CHECK(wifi_reason_text(0) == nullptr);
  CHECK(wifi_reason_text(8) == nullptr);                         // we left (a new join, mode change)
  CHECK(std::strstr(wifi_reason_text(15), "wrong password"));
  CHECK(std::strstr(wifi_reason_text(202), "wrong password"));
  CHECK(std::strstr(wifi_reason_text(204), "wrong password"));
  CHECK(std::strstr(wifi_reason_text(201), "not found"));
  CHECK(std::strstr(wifi_reason_text(201), "5 GHz"));
  CHECK(std::strstr(wifi_reason_text(210), "security"));
  CHECK(std::strstr(wifi_reason_text(203), "refused"));
  std::printf(fails ? "%d failed\n" : "all passed\n", fails);
  return fails ? 1 : 0;
}
