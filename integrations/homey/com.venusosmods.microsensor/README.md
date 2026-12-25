# Micro sensors in Homey

> Don't want to install an app? Since firmware 1.0.23 the sensors can push to Homey's built-in webhook
> instead: see [docs/microsensor/homey.md](../../../docs/microsensor/homey.md).

A Homey Pro app that adds the micro sensors (`firmware/microsensor`) as Homey devices:

| Device | Capabilities | Flow cards you get |
|---|---|---|
| **Air sensor (CO₂)** | CO₂ (ppm), temperature, humidity, CO₂ alarm | CO₂ / temperature / humidity changed or above/below; CO₂ alarm on/off |
| **Presence sensor** | Motion alarm (someone there, moving or sitting still), distance (cm) | Motion alarm on/off, "is there someone" condition |

The CO₂ alarm turns on when the sensor's own LED goes red, and back off when it drops out of the red band.
All values go into Homey Insights.

- **Finds the sensors by itself:** they announce themselves on the network (mDNS `_microsensor._tcp`), and Homey
  follows them when their IP address changes. When mDNS doesn't get through (some routers and mesh systems),
  add a sensor by its IP address instead.
- **Read-only:** Homey reads `GET /api/status`, which needs no key. The sensor stays paired with the Pi and nothing
  changes on it. Homey and the Pi can read it at the same time.
- **Read interval:** every 2 s for presence and every 30 s for air, by default. You can change both in the device's
  settings. A sensor that hasn't answered for 30 s shows as not reachable.
- **Needs:** a Homey Pro (2023 or Early 2019) on the same network as the sensors, and any micro sensor firmware.

## Install

Apps that aren't in the Homey App Store go onto a Homey Pro with Athom's command-line tool. You need a computer
(Windows, Mac or Linux) on any network, just for the install.

1. Install **Node.js** (the LTS version) from nodejs.org.
2. Open a terminal (on Windows: PowerShell) and install Athom's tool:
   ```
   npm install -g homey
   ```
3. Log in with your Homey account (a browser window opens):
   ```
   homey login
   ```
4. Get this folder: download the repository (GitHub → Code → Download ZIP, on the branch that has
   `integrations/homey`) and unzip it, or `git clone` it. Then go into the app folder:
   ```
   cd Venusosmods/integrations/homey/com.venusosmods.microsensor
   ```
5. If you have more than one Homey, choose which one: `homey select`.
6. Install it:
   ```
   homey app install
   ```
   That's it. The app stays installed, also after a Homey restart, and the computer isn't needed any more.
   (`homey app run` would only run it while the terminal stays open: use `install`.)

To update later, get the new folder and run `homey app install` again. Your devices and Flows stay.

## Add the sensors

In the Homey app: **Devices → + → Micro Sensor**, then **Air sensor (CO₂)** or **Presence sensor**.

- **Search the network** lists every sensor of that kind Homey has found. Tick the ones you want.
- **Add by address**: type the IP address shown on the sensor's page (Wi-Fi tab), or `microsensor-xxxxxx.local`.
  If you do, give the sensor a fixed IP address in your router, because Homey keeps using the one you typed.

The name comes from the sensor (its *Name* setting); rename it in Homey as you like.

## For developers

- `lib/parse.js`: pure helpers (status → capability values), tested in `test/parse.test.js` (`npm test`).
- `lib/SensorDriver.js`, `lib/SensorDevice.js`: shared by `drivers/air` and `drivers/presence`.
- The fields it reads are in `docs/protocols/microsensor.md` §3. Like the Pi, it relies on them staying.
- Check the app with `homey app validate --level publish`.
