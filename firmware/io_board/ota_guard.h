// Keeps a new firmware only when it runs (5.10+). After an update the bootloader starts the new image
// "on trial": if it restarts before ota_guard_poll() has seen the main loop run for OTA_TRIAL_MS, or the
// loop hangs (the loop watchdog is on during the trial), the bootloader starts the previous firmware again.
// Include it once, from the .ino. The same file is in firmware/microsensor/microsensor.
#pragma once
#include <Arduino.h>
#include <esp_ota_ops.h>

#ifndef OTA_TRIAL_MS
#define OTA_TRIAL_MS 60000
#endif

// the core marks every image good at start unless this says "later"
extern "C" bool verifyRollbackLater() { return true; }

static bool otaTrial = false;        // this image runs on trial
static bool otaRolledBack = false;   // an update was refused: the previous firmware runs again

static void ota_guard_begin() {
  esp_ota_img_states_t st;
  const esp_partition_t *run = esp_ota_get_running_partition();
  otaTrial = run && esp_ota_get_state_partition(run, &st) == ESP_OK && st == ESP_OTA_IMG_PENDING_VERIFY;
  otaRolledBack = esp_ota_get_last_invalid_partition() != nullptr;
  if (otaTrial) enableLoopWDT();     // a hanging loop restarts the board, and so goes back
}

static void ota_guard_poll() {
  if (!otaTrial || millis() < OTA_TRIAL_MS) return;
  otaTrial = false;
  if (esp_ota_mark_app_valid_cancel_rollback() == ESP_OK) otaRolledBack = false;
  disableLoopWDT();
}

String ota_guard_json() {     // "rolled_back":…,"trial":… (no braces)
  return String("\"rolled_back\":") + (otaRolledBack ? "true" : "false") + ",\"trial\":" + (otaTrial ? "true" : "false");
}
