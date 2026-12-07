# Venus OS integration (Venus Mods)

The micro sensors talk to **Venus Mods** on the Raspberry Pi / GX over the van's Wi-Fi. Nothing goes to the
cloud. (The older ESPHome + MQTT configs are kept in `legacy/esphome/` but are no longer maintained.)

## Adding a sensor

1. Set the sensor up on the van's Wi-Fi (see [../firmware/README.md](../../firmware/microsensor/README.md#setup)).
2. The sensor announces itself with a UDP broadcast on port 41900. Venus Mods opens that port in the firewall.
3. On the Venus Mods page a popup appears: **New micro sensor found**: type, firmware, IP. Give it a name and
   press **Add** (or **Ignore**). You can also add it later from the **Micro sensors** tab.
4. Venus Mods sends the sensor a pairing key, writes a `[microsensor_<id>]` section into `config.ini` and starts
   the `microsensor` service.

The Micro sensors tab shows live values, the LED colour, and buttons for settings, update, restart, factory
reset and remove. The sensor's own settings (thresholds, radar gates, …) can be changed from there.

## On the D-Bus

| Node | Service | Paths |
|---|---|---|
| Air | `com.victronenergy.temperature.microsensor_<id>` | `/Temperature`, `/Humidity`, `/CO2`, `/Microsensor/Level`, `/Microsensor/Firmware` |
| Air (optional) | `com.victronenergy.digitalinput.microsensor_<id>_co2` | type CO₂ alarm, `/Alarm` while the LED is red (`co2_notify = warning`, the default, or `alarm`) |
| Presence | `com.victronenergy.digitalinput.microsensor_<id>` | `/State` (presence), `/Microsensor/Distance`, `/Armed`, `/Intrusion`, `/AlarmState`, `/Firmware`; `/Alarm` on intrusion when `intrusion_alarm = yes` |

So the values show in the Venus OS device list, in VRM (temperature/humidity), and can be used in Node-RED
or for relay rules.

## Alarm

- The presence sensor follows the Venus Mods van alarm: armed and disarmed together, automatically.
- An intrusion is pushed to Venus Mods at once. With **Presence sensor** ticked under alarm triggers, the van
  alarm goes off (siren, Telegram message: "someone in the van (presence sensor)").
- Venus Mods also polls the sensor every few seconds, so an intrusion is caught even when the push is lost.
- CO₂ above "Red from" can send a Telegram message (at most once an hour).

## `config.ini` section

Written by the Add button; you rarely need to edit it.

```ini
[microsensor_a1b2c3]
type = air                 ; air | presence
custom_name = Living area
enabled = yes
token = …                  ; pairing key, set by Venus Mods
host =                     ; empty = the address the sensor announces
interval = 5               ; s between polls
timeout = 60               ; s without an answer before the D-Bus values go invalid
device_instance = 60
temperature_type = room    ; air only
co2_notify = warning       ; air only: no | warning | alarm
intrusion_alarm = no       ; presence only
```
