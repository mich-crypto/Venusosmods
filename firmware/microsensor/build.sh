#!/bin/sh
# Build the firmware and put the files in firmware/bin/:
#   microsensor.bin                        update file (Venus Mods, GitHub, upload on the page)
#   FLASH-AT-0x0_microsensor_full.bin      first flash over USB (esptool-js, address 0x0)
#   VERSION                                read by Venus Mods and the sensor's "Check GitHub"
# Needs arduino-cli with the esp32 core 4.x (ARDUINO_CLI=/path/to/arduino-cli to use another one).
set -e
cd "$(dirname "$0")"
CLI=${ARDUINO_CLI:-arduino-cli}
FQBN="esp32:esp32:esp32c3:CDCOnBoot=cdc,FlashSize=4M,PartitionScheme=no_fs"
OUT=$(mktemp -d)
python3 tools/embed_page.py
g++ -std=c++17 -Wall -Wextra -Imicrosensor tests/test_logic.cpp microsensor/logic.cpp microsensor/ld2410_proto.cpp -o "$OUT/test_logic"
g++ -std=c++17 -Wall -Wextra -Imicrosensor ../../tests/firmware/test_wifi_backup.cpp -o "$OUT/test_wifi_backup"
"$OUT/test_wifi_backup"
"$OUT/test_logic"
"$CLI" compile --fqbn "$FQBN" --output-dir "$OUT" microsensor
VERSION=$(sed -n 's/^#define FW_VERSION "\(.*\)"/\1/p' microsensor/config.h)
cp "$OUT/microsensor.ino.bin" bin/microsensor.bin
cp "$OUT/microsensor.ino.merged.bin" bin/FLASH-AT-0x0_microsensor_full.bin
printf '%s\n' "$VERSION" > bin/VERSION
rm -rf "$OUT"
ls -l bin
echo "firmware $VERSION built"
