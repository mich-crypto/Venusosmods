# Venus OS integration (MQTT)

Both nodes publish plain MQTT to the broker running on Venus OS. Nothing goes to the cloud.

## 1. Enable the broker

On the GX / Raspberry Pi, turn on plaintext MQTT on LAN in Venus OS **Settings → Services**. The nodes then connect to `<venus-ip>:1883`; put that IP in `esphome/secrets.yaml` as `mqtt_broker`.

## 2. Topics

ESPHome publishes `<topic_prefix>/<component>/<object_id>/state`. The object id is the entity name in lowercase with spaces as `_`. Confirm the exact topics in the ESPHome logs, or with `mosquitto_sub -h <venus-ip> -t 'van/#' -v`.

**Air quality** (`van/van-air/…`)

| Topic | Payload |
|---|---|
| `sensor/co2/state` | ppm |
| `sensor/temperature/state` | °C |
| `sensor/humidity/state` | % |
| `light/glow/state` | JSON |
| `number/led_brightness/command` | 0–100 |

**Presence** (`van/van-presence/…`)

| Topic | Payload |
|---|---|
| `binary_sensor/presence/state` | ON / OFF |
| `binary_sensor/intrusion/state` | ON / OFF |
| `sensor/detection_distance/state` | cm |
| `switch/alarm_armed/command` | send `ON` / `OFF` to arm / disarm |

## 3. Getting the values into the Venus OS GUI

Venus OS only shows devices that exist on its D-Bus, so the plain MQTT topics need mapping. Two ways:

- **Node-RED (Venus OS Large):**
  - Subscribe to the topics.
  - Create virtual devices with the Victron nodes, e.g. a temperature sensor carrying temperature and humidity.
  - Use the presence/intrusion state to drive a notification, or a relay for a siren or light.
  - The Venus OS Large dashboard can show CO₂ and the alarm switch.
- **dbus-mqtt-devices** (community add-on): lets MQTT clients register themselves as D-Bus devices, e.g. temperature sensors. That route needs a small change in the ESPHome config to publish its registration message; follow the add-on's README.

Both routes depend on the Venus OS version: check the current docs for Node-RED's virtual devices and for the add-on before relying on either.

## Alarm logic

- **Arming:** "Alarm armed" is a switch on the node itself. It's remembered across reboots and can be set over MQTT.
- **Intrusion:** turns on when the node is armed and the radar sees someone. The LED turns red.
- **Response:** anything beyond that (notify, siren, lights) belongs in Node-RED.
