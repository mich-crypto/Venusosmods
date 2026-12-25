# Micro sensors in Homey

There are two ways to do this. Both work next to Venus OS: the sensor stays paired with the Pi.

| | **Without an app** (firmware 1.0.23+) | **With the Homey app** |
|---|---|---|
| Install | Nothing on Homey: fill in Homey's address on the sensor | Once, from a computer with Athom's CLI ([guide](../../integrations/homey/com.venusosmods.microsensor/README.md)) |
| In Homey | Flows (and Logic variables, if you want them) | Real devices with CO₂, temperature, humidity, motion, distance; Insights graphs |
| Presence | At once (the sensor pushes) | Every 2 s (Homey reads) |
| Homey models | Homey Pro (2016–2019, 2023, mini) | Homey Pro |

## Without an app

The sensor sends its readings to Homey's built-in **webhook**. In Homey, Flows start from them.

### 1. On the sensor

1. Find your Homey's IP address: Homey app → **Settings → General**. Better still, give the Homey a fixed address in your router.
2. Open the sensor's page and go to **Settings → Homey**:
   - **Homey address:** the IP address, for example `192.168.1.20`.
   - **Homey model:** *Homey Pro 2023 / mini*, or *2016–2019* for an older Homey Pro.
   - **Event name:** leave it empty to use the sensor's name. *Van air* becomes `van_air`. Give each sensor its own name.
   - Air sensor only: **Send values every** sets how often it sends its readings (default 60 s).
3. Press **Test Homey** (on the main tab, next to *Test LED*). "Homey got the test event" means it works.

### 2. The events

Each event's value arrives in the Flow's **Tag**. For a sensor whose event name is `van_air`:

| Event | Tag | Sent |
|---|---|---|
| `van_air_co2` | CO₂ in ppm, e.g. `640` | every *Send values every* |
| `van_air_temperature` | °C, e.g. `21.4` | every *Send values every* |
| `van_air_humidity` | %, e.g. `48` | every *Send values every* |
| `van_air_co2_alarm` | `on` / `off` | at once, when the LED goes red / comes out of red |
| `bed_presence` | `on` / `off` | at once when someone comes; `off` 3 s after the last movement |
| `bed_intrusion` | `on` / `off` | when the sensor's alarm (armed from Venus OS) goes off / ends |
| `van_air_test` | `ok` | *Test Homey* |

### 3. Flows in Homey

**Light on when someone is in bed:**
- **When:** Logic → *Webhook event received*, event `bed_presence`.
- **And:** Logic → *Text is equal to*: Tag = `on`.
- **Then:** turn the light on.

Make a second Flow with `off` for turning it off again.

**Notify when the CO₂ goes red:**
- **When:** Logic → *Webhook event received*, event `van_air_co2_alarm`.
- **And:** Tag = `on`.
- **Then:** a push notification, "Open a window".

**Keep the values in Logic variables** (to show them, or use them in other Flows):
1. **Homey → Settings → Logic:** add the number variables `CO2`, `Temperature` and `Humidity`, and a yes/no variable `Someone in bed`.
2. Make a Flow:
   - **When:** *Webhook event received*, event `van_air_co2`.
   - **Then:** Logic → *Set CO2 to* and pick the **Tag**.
   - Do the same for temperature and humidity.
3. For presence, make a Flow:
   - **When:** `bed_presence`.
   - **And:** Tag = `on`.
   - **Then:** set `Someone in bed` to *yes*. Under **Else**, set it to *no*.

Tip: in an Advanced Flow you can do all of this in one Flow per sensor.

### If it doesn't arrive

The sensor's page shows the last result under **Details**. The raw status (`/api/status`) shows it in `homey.err`.

- **No answer from …:** the address is wrong, or Homey is on another network.
- **HTTP 404:** the wrong *Homey model* is set.
- **Nothing at all:** the sensor isn't on the van Wi-Fi, or the *Homey address* is empty.

## With the Homey app

See [integrations/homey](../../integrations/homey/com.venusosmods.microsensor/README.md).
