# Ready-made firmware (ESP32-S3)

Built from `firmware/esp32_hydro_tank` with the sketch defaults: QDY30A 0–3.3 V, 2 m range, DS18B20 temperature probe 1 on GPIO5 and probe 2 on GPIO6, grey tank rod sender (common GPIO9, rods GPIO1, 2, 7, 8),
sender id 1, own Wi-Fi `Watertank-1` / `watertank`. Board *ESP32S3 Dev Module*, esp32 core 3.3.13,
USB CDC On Boot enabled, partition scheme *Minimal SPIFFS (1.9MB APP with OTA)*, 4 MB flash or more.

| File | Use it for |
|---|---|
| `FLASH-AT-0x0_esp32_hydro_tank_full.bin` | **First flash** in the browser: https://espressif.github.io/esptool-js/ (Chrome/Edge on a computer), address **0x0** |
| `WEBPAGE-UPDATE-ONLY_esp32_hydro_tank.bin` | **Updates**: from the Venus OS page (Water → Sender → *Update I/O extension firmware*, over Bluetooth, firmware 2.7+), or on the I/O extension's own page (Firmware update); keeps the calibration |
| `VERSION` | the version of these files; the Venus OS page compares it with the I/O extension's and shows when there is a newer one |

Different sensor or settings? Change the CONFIGURATION block and build with the Arduino IDE (docs/GUIDE.md, part 3).

## I/O board (hardware/io-board), firmware 5.0

Built from `firmware/io_board`: board *ESP32S3 Dev Module*, esp32 core 3.3.13, USB CDC On Boot enabled,
Flash Size 8MB, PSRAM disabled, partition scheme *8M with spiffs (3MB APP/1.5MB SPIFFS)*. Own Wi-Fi
`IOextension-1` / `watertank`.

| File | Use it for |
|---|---|
| `FLASH-AT-0x0_io_board_full.bin` | **First flash** over the board's USB-C (programming socket), address **0x0** |
| `WEBPAGE-UPDATE-ONLY_io_board.bin` | **Updates**: from the Venus OS page (it picks this file when the board reports firmware 5.0+), or on the board's own page (System → Firmware) |
| `VERSION_io_board` | the version of these files |

Do not put the 4.17 files on the I/O board: they do not know its devices (EBL, outputs, inputs, USB, tilt, climate).
