# Ready-made firmware: I/O extension 5.0

Built from `firmware/io_board` for the I/O board (`hardware/io-board`, ESP32-S3-WROOM-1-N8):
board *ESP32S3 Dev Module*, esp32 core 3.3.13, USB CDC On Boot enabled, Flash Size 8MB,
PSRAM disabled, partition scheme *8M with spiffs (3MB APP/1.5MB SPIFFS)*. Device id 1, own Wi-Fi
`IOextension-1` / password `watertank`.

| File | Use it for |
|---|---|
| `FLASH-AT-0x0_io_board_full.bin` | **First flash** over the board's USB-C programming socket, in the browser: https://espressif.github.io/esptool-js/ (Chrome/Edge on a computer), address **0x0** |
| `WEBPAGE-UPDATE-ONLY_io_board.bin` | **Updates**: from the Venus OS page (Water → Firmware), or on the board's own page (join `IOextension-1`, http://192.168.4.1, System → Firmware); keeps the settings and calibration |
| `VERSION` | the version of these files; the Venus OS page compares it with the board's |

Pins are the I/O board's (`firmware/io_board/pins.h`): do not use these files on a bare ESP32 dev board
(with PSRAM it may crash: GPIO35-37 are outputs here). Other settings: `firmware/io_board/config.h`.
