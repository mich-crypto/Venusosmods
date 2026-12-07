# Firmware files

| File | Use |
|---|---|
| `microsensor.bin` | updates: Venus Mods, "Check GitHub" on the sensor's page, or upload on the page |
| `FLASH-AT-0x0_microsensor_full.bin` | first flash over USB-C at address **0x0** (https://espressif.github.io/esptool-js/) |
| `VERSION` | the version of the files above; read by Venus Mods and by the sensor |

One file for both nodes: the firmware detects the sensor. See [../README.md](../README.md).
