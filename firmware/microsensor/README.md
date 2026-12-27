# microsensor firmware

One Arduino sketch for both nodes. At boot it detects the sensor (LD2410C radar or SCD40) and runs as a
presence node or an air-quality node. Full spec list: [../docs/specs.md](../../docs/microsensor/specs.md).

```
microsensor/   the sketch (one .cpp per part: detect, radar, scd40, led, net, link, ota, settings)
web/page.html  the sensor's setup page (embedded into microsensor/web_page.h by tools/embed_page.py)
tests/         host unit tests (LED patterns, CO2 levels, alarm state machine, LD2410 frames, reset counter)
bin/           ready-made files: see bin/README.md
build.sh       tests + compile + copy to bin/
```

## Build

Needs `arduino-cli` with the esp32 core **4.x** (core 3.3 builds too, without "Install from GitHub"):

```bash
arduino-cli core install esp32:esp32
```

```bash
./firmware/microsensor/build.sh
```

Board settings: `esp32:esp32:esp32c3:CDCOnBoot=cdc,FlashSize=4M,PartitionScheme=no_fs` (two 2 MB app slots).
No extra libraries: the LD2410 and SCD40 drivers are part of the sketch.

To release: raise `FW_VERSION` in `microsensor/config.h`, run `build.sh`, commit `bin/` to `master`.
Venus Mods and "Check GitHub" read `bin/VERSION` from there.

## First flash (cable)

1. Plug the node into a computer with USB-C. Use Chrome or Edge and open https://espressif.github.io/esptool-js/.
2. **Connect** (if the port does not show: hold BOOT, tap RESET, let go of BOOT).
3. Flash `bin/FLASH-AT-0x0_microsensor_full.bin` at address **0x0**.
4. Unplug and plug in again.

Or with esptool: `esptool.py --chip esp32c3 write_flash 0x0 bin/FLASH-AT-0x0_microsensor_full.bin`

## Setup

1. After the first flash the LED flashes green every 2 s and the node opens a Wi-Fi called `microsensor-<ID>`.
2. Join it with a phone. The setup page opens by itself (otherwise open http://192.168.4.1).
3. **Wi-Fi** tab: choose the van's network, enter the password. The node joins it and shows its new address; the setup Wi-Fi goes off
   once the phone has not used the page for 3 min.
   The Wi-Fi tab also sets the AP: **Automatic** (comes back by itself when the van network is gone for
   5 min or Venus OS has not been heard for 10 min), **Always on** or **Off**.
4. Within about 10 s Venus Mods shows **New micro sensor found**. Press **Add**. The sensor is paired and
   appears in Venus Mods under **Micro sensors** and on the Venus OS D-Bus.

## iPhones nearby

The Status tab shows each added iPhone as **Here** or **Away · last seen …**. Setting them up is on the
**Settings** tab (**Phones**: Add iPhone, Rename, Remove), with under **History** the last 30 times a phone arrived or left (kept through restarts; updates and pairing don't log a
false "left").

**Adding a phone (once):** Settings → **Add iPhone** → **Start**. The sensor restarts into pairing mode (about 15 s), then
on the iPhone: **Settings → Bluetooth → Other Devices** → tap the sensor → **Pair**. The sensor restarts once
more and says *iPhone added*. Up to 4 phones; rename or remove them on the card.

**Testing it:** Settings → Phones → **Test** next to a phone opens a live view: signal bars, *Hearing it* or
*Not heard for 47 s*, and when it will show Away. Walk 30 m or more away with the phone, or switch Bluetooth off
in **Settings → Bluetooth**. Switching it off in **Control Center** only disconnects accessories: Bluetooth stays
on and the phone stays *Here*. After the last packet it takes **Gone after** (default 2 min) to show Away.

**The LED while adding:** it breathes **blue** from *Start* until the result (both restarts included).
3 red flashes: it didn't work. **3 blue flashes** after the restart back: the new phone is heard, all working.
No blue at all after *Start*: the sensor didn't go into pairing mode (wait a minute after an update and try again).

- An iPhone changes its Bluetooth address every ~15 min; pairing gives the sensor its identity key, so it
  recognises every new address. Other people's phones are never shown. The sensor only listens.
- Afterwards you can **Forget** the sensor in the iPhone's Bluetooth list: it still recognises the phone.
  (*Reset Network Settings* on the iPhone gives it a new key: add it again.)
- **Settings → Phones:** turn it off, **Here from** (default −85 dBm) and **Gone after** (default 2 min; a locked
  iPhone sends less often). With the Bluetooth switch off an iPhone may still send for Find My: *Away* needs the
  phone out of range.
- Bluetooth only runs while a phone is added, and goes off during updates (HTTPS needs the memory).
- Venus Mods doesn't show it yet: see `docs/microsensor/handover-phones.md`.

## Updates

- **Venus Mods:** Micro sensors → the sensor → Update. The Pi fetches `microsensor.bin` from GitHub, checks it
  and hands it to the node (`fwget`).
- **On the sensor's page:** System → Check GitHub → Install (direct HTTPS; needs internet on the van Wi-Fi).
- **Upload:** System → choose `microsensor.bin` → Upload.
- **Cable:** as the first flash. Settings stay unless you erase the flash.

## Factory reset

- Plug the node in 5 times in a row, each time unplugging it within 5 s. The LED flashes yellow from the
  second time; 3 white flashes mean the reset is done.
- Or hold BOOT for 10 s (cap off).
- Or System → Factory reset on the page, or the button in Venus Mods.

The reset erases Wi-Fi, the pairing with Venus Mods and all settings. The setup Wi-Fi comes back.

## Serial console

115200 baud over USB: `log`, `reboot`, `unpair`, `factory-reset`.

## Status

Compiles (about 72 % of a 2 MB app slot) and the host tests pass. **Not yet run on real hardware.**
