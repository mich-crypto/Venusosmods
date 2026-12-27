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

The Status tab shows each paired iPhone as **Here** or **Away**, with its signal and when it was last heard.

**Pairing (once per phone):** Status → **Pair iPhone**. The sensor restarts into pairing mode (the page is back in about 10 s); for 3 min the sensor shows up on the iPhone under
**Settings → Bluetooth → Other devices** (as a small remote control; it never sends anything to the phone).
Tap it → **Pair**. The sensor restarts once more into normal running and the page says *Paired: iPhone 1*; rename it there. Up to 4 phones.

- An iPhone changes its Bluetooth address every ~15 min. When it pairs it hands over its identity key (IRK),
  and with that the sensor recognises each new address (AES, as the Bluetooth spec does it). Other people's
  phones are never shown.
- After pairing the sensor only listens. The iPhone keeps it in its list as *Not connected* and shows
  *Connection Unsuccessful* when you tap it: tap (i) → **Forget This Device**; the sensor still recognises the phone. (A *Reset Network Settings* on the
  iPhone gives it a new key: pair again.)
- **Settings → Phones:** turn it off, **Here from** (default −85 dBm) and **Gone after** (default 2 min; a locked
  iPhone in a pocket sends less often).
- Bluetooth only runs while a phone is paired or pairing is open, and it goes off while the sensor talks to
  GitHub or installs an update (HTTPS needs the memory).

### Watches, tags and beacons (Add watch)

Devices with a **fixed** Bluetooth address (a Garmin watch, a key tag, a Ruuvi tag, an iBeacon) need no pairing:

1. Status → **Add watch**.
2. **Make it send.** A Garmin watch only sends while it is *not* connected to the phone: switch the iPhone's
   Bluetooth off (Settings → Bluetooth) for a minute. A tag: press its button.
3. **Hold it against the sensor.** Once one device stays much stronger than everything else (≥ −55 dBm and
   12 dB above the next, for 3 s) the page asks *Add fēnix 7?* → **Add** (or *Not this one*).

Up to 4 devices, shown with ⌚. "Show everything heard" lists the rest if the guided way doesn't find it.
In daily use a Garmin watch is silent while the phone is with it (the phone covers that); with the phone away
the watch looks for it and is heard.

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
