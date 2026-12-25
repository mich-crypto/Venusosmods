# Android dashboard

The van's control screen: the **dashboard** (a web page on the Pi, part of the [Venus OS mods](../venus-os-mods/README.md))
shown full screen on a phone that hangs in the van, by the **Van Display** app. How the parts fit together:
[overview](../OVERVIEW.md). Printable set-up guide with the QR code: **[Van-Display-Setup-Guide.pdf](Van-Display-Setup-Guide.pdf)**.

![Dashboard](dashboard-landscape.png)

## The dashboard

`http://<pi>:8088/dashboard` (or `/d`), in any browser too; the mods page has a **Dashboard** link at the top. Made for
a phone in landscape (Redmi Note 10 Pro: 873 x 393), styled like the Venus OS display. Home has a left column with the
battery, charging current per source (solar, alternator, shore), inside and outside temperature, humidity and Starlink;
the other pages use the full width. Switches react at once; if the Pi refuses, the screen goes back.

* **Home**: four tiles: **Battery** (SoC, battery current in A, and *solar x A* while the solar charger delivers),
  **Levels** (fresh, grey and gas in %), **Heater**, **Inside** (with outside). Top row: fridge, van level,
  **Venus OS** (the blue V), the **lock** (tap: arm the alarm; armed it is red and closed, tap + code: disarm) and
  night. Quick switches at the bottom: **230 V** (the MultiPlus inverter: On ↔ Charger only), Output 1, 12 V, *All ›*
* **Energy**: MultiPlus mode (On / Charger only / Inverter only / Off) and shore current limit; JK BMS with SOC,
  current, voltage, temperature, time to full and cells (*More info* shows every value the BMS reports); SmartSolar
  and Orion XS with an *Enable* switch; battery heater
* **Levels**: fresh, grey and LPG; inside (temperature, humidity, dew point); outside (from the Mopeka sensor)
* **Level**: the van seen from above with a bubble, pitch, roll and how far to raise a wheel (I/O board)
* **Heater**: a dial you turn with a finger, heating, hot water, fan, shortcuts (Comfort, Night, Warm up, Frost,
  Dishes, All off)
* **Fridge**: both zones with set points, power and eco
* **Switches**: MultiPlus 230 V, I/O board outputs (12 V system, Output 1/2, USB = phone charging), every on/off switch
  of the Venus OS switch pane (relays, GX IO, smart switches) and the inputs (I/O board and Venus OS digital inputs)
* **Venus OS**: opens the full Venus OS screen; **Night**: black screen, a tap wakes it (nothing is switched)

No PIN is needed while the login is off (`[web] login = no`, the default for now); with `login = yes` the controls
need the mods page PIN once (remembered on the phone). Switching something off that stops charging or power
asks first. The Pi only accepts a fixed list of controls (`/api/dashboard_set`), nothing else on D-Bus. After a Pi
update the dashboard reloads itself.

## The Van Display app

The **Van Display** app (`android/`) turns an Android phone into a fixed display for the van, the way Victron's
*Android GX WiFi Display* does for Venus OS: after a factory reset the phone runs only this app, full screen,
with no status bar, no navigation buttons and no home screen. It shows the dashboard of the Pi
(`http://<pi>:8088/dashboard`).

What it does on its own:

* **Always on** while it charges; after a reboot or power cut it starts straight into the dashboard.
* **Landscape**, the way you mounted it (front camera on the right or on the left).
* **Black screen at night**: after sunset (from the van's GPS on the Pi; 19:00 to 07:00 without GPS) and when the
  light sensor has seen darkness for 5 minutes. A touch or switching the lights on wakes it. The **Night**
  button on the dashboard makes it black at once; then only a touch wakes it (the lights are usually still on).
* **Phone battery kept between 40 and 80 %**: the phone reports its battery to the Pi every minute, and the Pi
  switches the I/O board's **USB socket** (plug the phone into it). If the phone stops reporting for 20 minutes,
  the Pi switches the socket on again, so the phone never runs flat.
* **Updates from GitHub**: every 6 hours it looks for a newer `display-v…` release of this repository and
  installs it without asking (Android only accepts it when it is signed with the same key).
* **Venus OS screen**: the Venus OS button on the dashboard opens the full Venus OS screen; a
  *‹ Dashboard* button (and 2 minutes without touching) brings the dashboard back.

**Power button (dedicated phone):** a short press turns the screen off and on; a long press opens Android's power menu
(Power off, Restart). Settings → Phone → **Restart phone** does the same from the app. If the phone hangs: hold power
+ volume up for 10–15 s.

**Driving view:** while the Orion XS charges (engine running) the dashboard shows only the battery %, the charging
current and the Orion's status, as large as fits (readable from about 2 m); the screen stays on, also at night (app 1.3.3+). A tap shows the normal
dashboard for 2 minutes. Off in the app: Settings → Screen → *While driving* → Normal dashboard.

**Home screen styles:** on the Pi's mods page, System → Settings → *Dashboard*: Classic, Brief, Energy flow,
Overview tiles or Battery. The app shows the chosen one within a few seconds; `dashboard?style=flow` previews one.


### Car radio (app 1.5, mods 2.38.0)

An Android car radio (e.g. a DUDU 7) shows a page with large buttons: heater On 21° / Off, hot water, van level with cm per
wheel, battery and tanks. The main 12 V switch is not on it. In any browser: `http://<pi>:8088/dashboard?view=car`.

With the app, choose *Car radio* at **Where is this screen?** when it starts for the first time. It is then an ordinary
app (`CarActivity`): it opens only by its icon, is no home screen, does not start by itself, and leaves the hotspot,
camera, brightness and the phone-charging socket alone. Back goes one page back, then to the radio. The cog opens the
app's settings. A dedicated phone (kiosk) does not offer the choice.

* The radio must be on the van Wi-Fi. Without it the page says so and the buttons are off.
* With the engine running (the Orion XS charges) *All pages* is hidden. The van level stays: you may be on the ramps.
* Until *Car radio* is chosen the app still counts as a home screen, so do the set-up in one go.

### Alarm camera (app 1.1 and newer)

While the alarm is **armed** (dashboard → Switches → *Alarm*: Off / Auto / On, or the mods page → *Geofence &
security*), the phone's front camera watches the van at low resolution. When enough of the picture changes twice in a
row (someone moving, a light switched on), it sends a photo to the Pi and the **alarm** starts (the engine being
started starts it too). Until it is disarmed, the phone sends a photo every 30 seconds and the Pi passes each one and
the position on to **Telegram** (set up on the mods page → Notifications). Stop it with **disarm** to the Telegram bot,
on the mods page, or on the dashboard: the **Alarm** button on the home screen arms and disarms it, always with the
code (also *Disarm (code)* on Switches) and the disarm code (first 123456; switching the alarm
off asks for it too). *Auto* arms by itself while your iPhone is
away from the van Wi-Fi. The Pi keeps the last 40 photos. When the alarm is off, the camera is off.

**Take photo** on the same page asks the phone for one photo now, armed or not: from the van, or from far away by
opening the dashboard over Tailscale (`http://<pi's Tailscale address>:8088/dashboard`). The photos need the mods
page PIN, also to look at them.

* Testing: the *Phone camera:* line on Switches shows the live movement level ("movement 2 % (alarm from 4 %)").
  Walk in front of the phone: it should jump above 4 %.
* In the dark the photos are dark: switching the light on is itself "movement".
* A photo upside down: app settings → *Alarm photos* → *Turned 180°*.
* As a dedicated device the app has the camera permission by itself; a phone set up otherwise asks once.
* Android shows a small green camera dot while the camera is on.

## Set up a phone (Redmi Note 10 Pro and others, Android 8 or newer)

This **erases the phone**.

1. Factory reset the phone (Settings → About phone → Factory reset).
2. On the very first screen (the language / "Hello" screen) **tap the same spot 6 times** quickly.
   A QR reader opens (it may first ask for Wi-Fi: choose the van's Wi-Fi).
3. Scan **`VanDisplay-setup-QR.png`** from the newest *Van Display* release on GitHub
   (Releases → `display-v…` → the QR image), shown on another screen or printed.
4. Android downloads the app and sets the phone up as a dedicated device. Accept the questions.
5. The app opens its **set-up**: press **Search for the Raspberry Pi** or type only the Pi's
   **IP address** (e.g. `192.168.1.20`, no port: the app always uses 8088), choose where the camera is, optionally set an app **PIN**, press **Save**.
6. With the PIN login on (`[web] login = yes`), the dashboard asks for the PIN of the mods page once (it is remembered).

On Xiaomi phones (MIUI/HyperOS): if the 6 taps do nothing, the build does not support QR set-up; use the
**fallback** below. Do not sign in to a Xiaomi or Google account during the set-up.

### Fallback: with a computer and a USB cable

1. Factory reset, skip every account, finish the set-up.
2. Settings → About phone → tap *MIUI version* 7 times; Additional settings → Developer options → **USB debugging** on
   (Xiaomi also wants *USB debugging (Security settings)*, which needs a Xiaomi account: sign in, switch it on,
   then **remove the account** again, otherwise the next step fails).
3. On the computer (Android platform tools): `adb install VanDisplay-x.y.z.apk` and
   `adb shell dpm set-device-owner io.github.michcrypto.vandisplay/.AdminReceiver`
4. Open the app once; it continues with step 5 above.

### MIUI settings for a clean screen

* Settings → Display → **Full screen display** → choose *Full screen gestures* and switch **Hide full screen
  indicator** on (no bar at the bottom at all).
* Settings → Battery → App battery saver → Van Display → **No restrictions**.

## Settings and the way out

Hold the **top left corner** of the dashboard for **5 seconds** (then the app PIN, if you set one); a short tap
there still works as the *‹ Home* button. The settings keep the phone position you chose (they no longer turn with
the phone), use dropdowns for every choice, and come in one column of cards; **Cancel** and **Save** sit in the
top bar, always in view:

* **Raspberry Pi (Venus OS)**: its **IP address** only, **Search for the Raspberry Pi** (finds it on the Wi-Fi) and **Test**. The dot shows
  *Connected · Venus OS at …* in blue, or *Not connected* in red.
* **Wi-Fi**: the current network, signal and IP. **Choose network** lists the networks nearby; tap one, type the
  password, and the phone connects (as a dedicated phone; otherwise it opens the Android Wi-Fi panel).
* **Screen**: phone position (camera right, camera left, turn with the phone) and black screen at night
  (never, very dark, dark, dusk; the current light reading is shown).
* **Alarm camera & PIN**: alarm photos as taken or turned 180°, app PIN.
* **Phone**: the app version and whether it is the dedicated phone (kiosk); **Check for update**, **Reload dashboard** (after a Pi update; Save does the same), **Android settings**
  (the home button brings the dashboard back) and **Factory phone**: ends the dedicated mode, so the home screen,
  status bar and lock screen come back (nothing is erased; then the app can be uninstalled).

## Releasing a new version (maintainer)

The app looks for updates in two places and takes the newest:

1. **`android/release/latest.json`** on `master`: `{"version": "1.0.1", "apk": "https://raw.githubusercontent.com/.../VanDisplay-1.0.1.apk"}`.
   Build the signed APK, put it in `android/release/`, update `latest.json`, merge to `master`.
   The set-up QR code (`android/release/VanDisplay-setup-QR.png`, also `docs/`) downloads `VanDisplay-1.0.0.apk` from there;
   keep that file, newer versions arrive as updates.
2. **GitHub releases** tagged `display-vX.Y.Z`:

```sh
echo 1.0.1 > android/VERSION   # commit and push to master; or: git tag display-v1.0.1 && git push origin display-v1.0.1
```

GitHub Actions (`.github/workflows/display-app.yml`) builds the app, signs it and creates the release with the
APK, a set-up QR code and `provisioning.json`. The phones pick it up within 6 hours.

The signing key is stored in the repository secrets `DISPLAY_KEYSTORE_B64` and `DISPLAY_KEYSTORE_PASSWORD`
(alias `vandisplay`). **Keep a copy of the keystore**: a phone only accepts updates signed with the key it was set
up with; with a new key every phone has to be set up again.

Build locally: `cd android && echo sdk.dir=$ANDROID_HOME > local.properties && gradle assembleRelease`
(unsigned without `DISPLAY_KEYSTORE`).
