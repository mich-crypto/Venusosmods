# Changelog

The version is shown at the top of the settings page (`VERSION` in `data/shared_drivers/web_ui.py`).
The I/O extension firmware has its own version (`firmware/bin/VERSION`), the Van Display app too
(`android/release/latest.json`).

## 2.38.0 – 2026-12-27
- **Updates in the right order.** Settings → Updates has **Update all**: Venus OS mods, then the I/O extension, then the
  sensors one by one. The next starts only when the one before works again; it stops when one fails. The buttons per device
  keep the same order and never run two updates at once. An update and a Wi-Fi change wait for each other.
- **Safer on the road.** When a new Wi-Fi keeps the devices apart (many camp sites do), the Pi and the devices go back to
  the old one instead of losing each other. A Wi-Fi with a login page no longer stops the I/O extension or a sensor
  for up to two minutes. An update stops before changing anything when the disk is nearly full.
- **One Wi-Fi for the whole van** (Settings → Wi-Fi, was Connectivity). One list with every device, the network it
  is on and a link to its page; under it the saved and nearby networks, and *Other network…* for a hidden one.
  - *Take the other devices along* (on by default): the I/O extension and the micro sensors go to the new network
    first, then the Pi. A device that does not hear the Pi there within 5 minutes goes back by itself.
  - Every network you type in stays saved. Before, joining a second one by hand lost the password of the first.
  - A wrong password is not kept, and the Pi goes back to the network it was on.
  - The devices learn the networks the Pi knows, and pick another known one when theirs is out of range.
  - The I/O extension is found again when its address changes, also with an old address in `config.ini`.
  - Needs I/O extension 5.29 and micro sensor 1.0.42; older ones keep working, but do not come along.
- **Heater, checked against published Truma sources.** The communication was right; these were not:
  - A schedule or the frost guard whose change the heater did not take is sent again (a schedule could leave the heating on).
  - Changing the temperature no longer drops a BOOST fan chosen on the CP plus.
  - Codes get the letter of Truma's list, so a warning such as W 42 is never shown as an error. Codes 21 and 41 added.
  - "Cooling down" instead of "Starting" after switching off. The fan level asks for the heating to be on.
- **Van level follows within about 2 seconds** while its page is open (was up to 17), on the phone, tablet and in Venus OS.
- **The iPhone on the Alarm page:** in the van or away, how it was found, and when it came and left. Pairing over Bluetooth
  and the Shortcuts links are back under Alarm → Settings (before only on the I/O extension's own page, or nowhere).
- **The iPhone on the map** (Alarm page): position, distance from the camper and battery, sent by the free OwnTracks app
  over Tailscale. Off until you switch it on; only the last position is kept, on the Pi.
- **Car radio page** for an Android car radio: large buttons for the heater and hot water, the van level, battery and
  tanks. `http://<pi>:8088/dashboard?view=car` in its browser, or *Car radio* in the Van Display app (1.5).
- **Van level says how far to raise each wheel** (cm), and the bubble moves to the high side, also left and right (it went
  the wrong way). *Set as level* now works inside the Android app too.
- **The clock of the CP plus sets itself** when it is more than 2 minutes off (checked against the internet). Also by hand on the Heater page, or on the I/O extension's own page (needs I/O extension 5.29).
- **Fewer settings, each in one place.** Frost alarm and condensation: only under Automations. Calibrate: on the
  Fresh water page. Everything of the I/O extension: on its own page (Devices → I/O extension). PIN and Backup are
  one page; the Raspberry Pi page also has the drivers. Heater response times and the LIN bus log: under Debug.
  Starlink: the seldom-used settings are under Advanced. Raw setting names are gone from Energy.
- **Telegram**: the groups are closed and say how many are on; the setup steps go away once it is connected.
- **No alarm photo gets lost** when two arrive at the very end of the same second (one overwrote the other).
- Chart dates no longer overlap on a phone. Code and styles that nothing used are removed.

## Van Display 1.5.0 – 2026-12-27
- **Car radio** (needs mods 2.38.0): on an Android car radio choose *Car radio* at *Where is this screen?*. Large buttons
  for the heater and hot water, the van level, battery and tanks. It opens only by its icon, is no home screen and leaves
  the hotspot and camera alone. A phone on the wall works as before.

## Van Display 1.4.5 – 2026-12-22
- **Wi-Fi joins like the other devices** (on the dedicated phone): *Saved* networks with Connect and Forget,
  *Nearby* with a "saved" tag (tap a saved one: no password again), a *Show password* tick, and a line that says
  what happens: connecting…, connected, or **wrong password** (a wrong new password is forgotten and the phone goes
  back to the network it was on). A normal phone still opens Android's own Wi-Fi panel.

## 2.37.4 – 2026-12-22
- **Joining a Wi-Fi works the same everywhere** (I/O extension page, micro sensor page, Venus OS mods for the
  I/O extension and for the Pi itself): the saved networks, the networks nearby, tap one; a saved network connects
  without asking the password again. Right under the list it says what happens: connecting…, connected (with the
  address), or wrong password / not found. A wrong password on the I/O extension is taken back (firmware 5.28;
  micro sensor 1.0.22).
- **Settings → Connectivity: Device pages**: links to the Pi, the I/O extension (through the Pi and by its
  address) and every micro sensor, each opening in a new window.
- **Devices → I/O extension shows the board's own page**, as when you open it on the board (through the Pi, so
  also over Tailscale), with its address as a link. When the board does not answer it says so instead of a white
  frame. The *Live reading* card, the address field and the password field are gone (both are found by
  themselves).
- **Settings:** *Android display* is its own section (the dashboard's look); the PIN has its own small section; the
  setup guide is gone.
- **Home:** an *Alternator* tile (watts, amps) and a *Shore power* tile instead of "Charging · Orion XS …";
  the Switches & inputs tile has a Switches part and an Inputs part.
- **Telegram: what to send, one tick per kind**, grouped by where it comes from: the alarm, Victron devices,
  weather, the gas sensor (battery, silent), the fridge, the I/O extension, micro sensors (CO₂, silent), Wi-Fi
  (weak signal), the Pi, Starlink.

## 2.37.3 – 2026-12-22
- **Names of the I/O extension's outputs and inputs are the same everywhere.** Renamed on the board, in Venus OS
  mods (Settings → Inputs & outputs) or in the Venus OS GUI: the name goes to the other two. The settings page
  shows the name in use.
- **Parts set to "not used" stay out of the dashboard and the overviews**, also before the driver has restarted
  (outputs, inputs, van level, climate).
- **Dashboard → Van level: Set as level** button (the board's `tilt level`).
- **I/O extension page → Tilt: the level as a picture**, as on the dashboard (firmware 5.27).
- **No low-voltage protection on the I/O extension any more**: the JK BMS protects the battery (firmware 5.27).
- **I/O extension page, simpler (firmware 5.27):** Outputs and Inputs are one list each: the name (edit it in
  place), an *In use* tick and the settings next to it. 12 V system: one switch and a tick *Switch 12 V on at
  start-up*. No Battery tab (the voltage stays on the Overview), no Test card under Fresh water. Input 1 is
  called *Input 1* (no longer *Gas alarm*).
- **Switching the I/O extension to "AP only" asks first**: it then leaves the van Wi-Fi and the Pi loses it.
- **Heater: one ring at a time.** After several quick taps only the control tapped last shows the ring
  (dashboard, Venus OS mods, the I/O extension's page).

## 2.37.2 – 2026-12-22
- **Any input, output or sensor can be set to "not used".** On the I/O extension (firmware 5.26, its page:
  System → Parts in use) and on a micro sensor (firmware 1.0.21, settings group *In use*). A part that is not used
  is left out of Venus OS, the pages and the alarms; the board no longer drives or reads it. The drivers restart
  by themselves when the set changes.
- **Names given on the I/O extension show in Venus OS mods** (outputs and inputs). A rename in Venus OS stays until
  the name on the board changes again.

## 2.37.1 – 2026-12-22
- **Home: the Switches & inputs tile is whole again.** Since 2.36.43 it was squashed to the size of one on/off
  switch (it shared the switch's style name), so its switches and inputs spilled over Alarm, Starlink and System
  on the phone.

## 2.37.0 – 2026-12-22
- **No Bluetooth link between the I/O extension and Venus OS.** The Pi reads it over the Wi-Fi network only: the
  water driver and the I/O board driver no longer scan or connect over Bluetooth, and the firmware update goes
  over the network (under a minute). The setup guide asks for the I/O extension's address (empty: watertank.local)
  instead of a Bluetooth scan. Its Wi-Fi panel has *Wi-Fi network* and *AP only*; the Bluetooth switch is now only
  for the iPhone. Settings `connection`, `mac`, `device_id`, `wifi_mode`, `wifi_ssid`, `wifi_password` and
  `ble_interval` are no longer used.
- **Before you update:** the I/O extension must be on the same Wi-Fi as the Pi. A board set to *Bluetooth only*
  is reached through its own network (`IOextension-1`, password `watertank`, http://192.168.4.1): it starts
  15 minutes after it last heard from the Pi. Join it to the van Wi-Fi there (System → Wi-Fi).
- I/O extension firmware 5.25: no broadcast, no GATT link, no Bluetooth-only mode (see its README).

## 2.36.45 – 2026-12-22
- **Settings → Connectivity** (replaces Backup Wi-Fi): the Pi's network, the Wi-Fi networks in range with signal
  bars, Join (with a password) and Forget, the Venus OS access point as an on/off switch, the phone hotspot and the
  devices on Wi-Fi in one page. Forgetting the Pi's only way in is refused. New routes `GET`/`POST /api/network`.
- **Backup and iPhone app** are now rows in the Settings list, under Debug, each with a page of its own.

## 2.36.44 – 2026-12-22
- **Battery setup checks its numbers:** when the capacity differs from what the BMS reports, step 1 says so with a
  button to use the BMS's value; when the charge current is more than 1 × the capacity, step 2 warns.

## 2.36.43 – 2026-12-22
- **The I/O extension's own page inside Venus OS mods:** Devices → I/O extension → Settings shows the board's
  page, relayed by the Pi, so it also works over Tailscale and from the display. It uses the PIN you unlocked
  with. Firmware files are not uploaded through it: use Settings → Updates.
- **One on/off switch everywhere:** the same blue switch on the mods page, the dashboard (the Android display) and
  the pages of the I/O extension (5.24) and the micro sensors (1.0.20). Output and fridge switches replace the old
  On / Off buttons; the dashboard's switches are blue instead of green.

## 2.36.42 – 2026-12-22
- **The Mopeka log says why the sensor is not heard.** Every 5 minutes while it is silent: either the Pi's Bluetooth scan
  hears nothing at all, or other devices are heard and the sensor itself is silent, with its coin cell voltage
  (below 2.4 V: replace the CR2032).

## 2.36.41 – 2026-12-22
- **The gas bottle no longer drops to "not connected".** The Pi listens for the Mopeka in short bursts. A burst that
  did not hear it used to stop anyway, and after 15 minutes the bottle showed "not connected". Now the Pi keeps
  listening until it hears the sensor.
- **Devices shows the Mopeka once:** one "Mopeka" row with what it measures under it (Gas bottle · Outdoor), not
  two devices.
- **No more "The Pi gets too little voltage" warnings** on the System tile or in Telegram.
- **The PIN is asked once per device.** Unlocking keeps this phone or tablet unlocked for every page and every
  change, until you lock it again.

## 2.36.40 – 2026-12-22
- **"Van moving" only works while the van alarm is armed.** When the alarm is not armed, the tilt sensor no longer
  raises an alarm in Venus OS (on the screen and in VRM), so people moving inside the van do not set it off.
- **Friendlier notes after a save:** a tick and plain words, like "Condensation warning on" or "Condensation margin:
  2 °C", instead of "Saved (dew_warning = yes)". Tap the note to close it.

## 2.36.39 – 2026-12-21
- **The micro sensors get the time from Venus OS** with every poll, so their own page keeps its graphs through a
  restart (micro sensor 1.0.18).
- **Micro sensor 1.0.18:**
  - **Its graphs survive a restart.** The page keeps 48 h of CO₂, temperature and humidity, or the presence
    activity, in the sensor's memory. The time comes from the internet, from Venus OS or from the phone that opens
    the page.
  - **Joining a Wi-Fi says what happened:** connected (with the address), the password is wrong, the network is
    not in range, or the signal is too weak. A wrong password for a network just typed in is not remembered,
    and the sensor goes back to the network it had.
  - **Scanning works while the sensor tries to join a saved network that is out of range** (1.0.17).

## 2.36.38 – 2026-12-21
- **Fewer Telegram messages for alarms that come and go.** An alarm is sent once, and "back to normal" only after it
  has stayed away for 10 minutes. The same alarm again within 30 minutes stays quiet, also after a restart.
- **"Van moving" goes to Telegram only while the van alarm is armed.** The tilt sensor also feels people
  moving inside the van.
- **I/O extension 5.23 keeps the EBL's 12 V system on.** After a start the board switches the 12 V on, and switches
  it on again 15 s after it went off. It does not do this below 12.0 V battery. "12 V off" pauses it until "12 V on".
  The setting is on the board's 12 V system tab (on by default).

## 2.36.37 – 2026-12-21
- **The presence graph is redrawn:** a thin timeline with one rounded bar per time someone was there, a red mark per
  intrusion, and the days under it at the real midnights. The activity log below has one line per stay: the times,
  and how long on the right.

## 2.36.36 – 2026-12-21
- **Micro sensor updates are followed to the end.** Settings → Updates keeps its log up to date while the
  sensors update. Each sensor gets its own lines: downloading, installing with the percentage, restarting, and then
  "now on firmware 1.0.x" or the reason it failed. A sensor that does not answer the request is asked again, and a
  stalled download is started again (up to 3 times). While a sensor updates, its card says so instead of showing
  timeouts.
- **Micro sensor 1.0.16:** answers the Pi while it downloads (so the percentage shows) and waits 30 s instead of
  8 s before it calls a download stalled, for a weak van Wi-Fi.

## 2.36.35 – 2026-12-21
- **The mods page is arranged anew.**
  - **Home in sections:** Energy (battery, solar, Orion and other chargers, outlook), Climate, Levels (fresh water,
    grey water and gas, each its own tile), Switches & inputs, Alarm, Starlink and System.
  - **Alarm has its own place in the menu.** Its settings (triggers, geofence radius, movement alarm) have one
    **Save** at the bottom for everything.
  - **Devices shows only whether each device answers** (with firmware), no readings: the readings are on Home. The
    **Devices** chip at the top right lists them too, on hover with a mouse.
  - **Gas and Fridge have a Settings page** (the gear at the top).
  - **Automations in one column by topic:** Heater, Water, Climate, Messages (Telegram), Your rules.
- **The page no longer blinks on a phone or iPad.** A refresh now changes only the tiles whose values changed, instead
  of redrawing the whole page.

## 2.36.34 – 2026-12-21
- **History updates by itself.** While the page is open, a presence sensor's activity log refreshes every 15 s
  and the air graphs every 5 minutes; before, they stayed as they were when the page opened.
- Micro sensor firmware **1.0.12**: the sensor's own page refreshes its activity list every 5 s (it was once a
  minute) and keeps "– now" and the minutes running.

## 2.36.33 – 2026-12-21
- **The dashboard no longer flashes when it opens** (Tailscale, mobile data): it shows the last values at once and
  the fresh ones a moment later, instead of "Waiting for the Pi…" first. A refresh with nothing new no longer
  redraws the page.
- **I/O extension 5.22** checks GitHub for updates by itself when it is on a Wi-Fi with internet; a new version
  shows at the top of its own page with **Install**. System → Firmware is now the first card there.

## 2.36.32 – 2026-12-21
- **Micro sensor graphs on History.** An air sensor now shows CO₂ (with the 800 and 1200 ppm lines) and a second
  graph of temperature and humidity; tap or hover for the values. Both follow the 24 hours / 7 days choice.
- **Presence activity log.** Under the radar's strip, a list by day: when someone was there, from – to and for
  how long, and each intrusion alarm in red. The Pi logs every change it sees (it polls every few seconds) and
  keeps 7 days. The log starts with this update.

## 2.36.31 – 2026-12-21
- **Settings → Updates checks for a new Venus OS mods version each time it opens** (when the last check is more
  than 10 minutes old). Before, it asked only every 6 hours, so a new version could hide until *Check for updates*.

## 2.36.30 – 2026-12-21
- **No more "LIN dropped" while the heater is off.** In standby the CP plus talks only every ~15 s; the board
  called the bus silent after 10 s, so the heater flickered to *No data* and Venus OS warned about the LIN link.
  The Pi now rides through gaps up to 60 s (with any firmware), and I/O extension **5.21** waits 60 s too.
- **One row each:** **Heater** Off · 8° · 17° · 21° · 23°, **Hot water** Off · Eco 40° · Hot 60° · Boost,
  **Fan** Eco · High, and **All off**, on the dashboard, the mods page and the board's own page. The preset grid
  is gone.
- **No step text.** The button you tapped shows the progress: a ring runs around it while the heater takes the
  change, it turns green with a ✓ when it has it, and it shakes when not (with one short message why).
- With the heater off a change takes 15 to 30 s (the CP plus's standby rhythm); with it on, 2 to 5 s.
- **E 517** on the CP plus is the gas supply (bottle, valve, regulator), not the LIN link.

## 2.36.29 – 2026-12-21
- **One heater control on every screen.** The dashboard (and the Van Display app), the mods page's Heater tab and
  the I/O extension's own Truma tab have the same dial, buttons, presets and words. The set point is big in the
  middle of the dial with the room under it. Only the knob turns it (a finger elsewhere scrolls), and the change
  goes out when you let go. Under the dial: **[−] [⏻] [+]**.
- **The heater's lag is shown, not hidden.** The CP plus decides when it fetches a change (seconds to about a
  minute). The Pi now runs each change (taps within 0.6 s go out as one) and every screen shows the same step line
  with a bar: *Sent to the I/O extension… → Waiting for the CP plus · 12 s → CP plus took it → ✓ The heater has
  it*. No more "No answer" / "did not confirm" on single slow reads. A change fails only when the board or the
  CP plus says no, or after 2 minutes, and then says which step.
- **Response times** (Heater → Settings): the last 50 changes with a bar per step, the usual and slowest time
  per step, how often the CP plus polls, and failures by step. *Measure now* re-sends the current settings and
  times them.
- **I/O extension 5.20**: the CP plus steps in the trace; the board asks the CP plus on every poll (was once a
  second); a newer change replaces one not yet fetched; a change the CP plus never acknowledged blocked every
  later change, now it is offered once more and then dropped.

## 2.36.28 – 2026-12-20
- **Demo mode is gone** from the mods page, the dashboard and the Van Display app: every page shows only the real
  van. Settings → *Page and demo* is now *Login and dashboard*. The made-up van lives on only in the tests
  (`tests/fake_van.py`). The app no longer carries its own copy of the dashboard (the next app release); an app set
  to *Demo* asks for the Pi's address.

## 2.36.27 – 2026-12-20
- **Fixed: the Update button froze the page and never updated.** Before an update the page keeps a copy of the
  running version (for "Go back"). That copy also opened daemontools' named pipes in each service folder
  (`supervise/ok`, `supervise/control`), and opening one waits forever: the page hung before the update even
  started, until a reboot. The copy now skips them and copies only files, folders and links.

## 2.36.26 – 2026-12-20
- **get.sh really updates.** When the pre-flight check found a problem (Bluetooth off, two devices with one
  instance number), get.sh stopped after copying the new files and before restarting anything: the old version kept
  running until a reboot. On an update the check now only reports, the services restart anyway, and the last line
  says which version is installed.

## 2.36.25 – 2026-12-20
- **Updating with get.sh no longer needs a reboot.** It restarted only the settings page: the drivers (I/O extension,
  water, fridge, gas, micro sensors) kept running their old code until the next reboot. It now restarts every
  running driver too, like the Update button, and checks that the page answers again.

## 2.36.24 – 2026-12-20
- **A stuck page restarts by itself and says why.** "The server stopped responding" means the page server was
  running but stuck. If it stands still for 30 s (90 s while starting), it now writes where it is stuck into its log
  (`/var/log/web_ui/current`) and starts again, so no reboot is needed. `svc -1 /service/web_ui` writes the same at
  any moment.

## 2.36.23 – 2026-12-20
- **Settings → Updates is one list.** A row per device (Venus OS mods, I/O extension, each micro sensor), every
  row the same: installed version (→ the newer one), its state and one button, Update or Reinstall. One
  "Check for updates" checks them all. Micro sensors update one by one; the I/O extension takes Wi-Fi when it
  knows a network, else Bluetooth.

## 2.36.22 – 2026-12-20
- **Venus OS switches show on the dashboard's Switches page.** Smart switches such as Venus OS's own Shelly
  driver (Starlink, battery heating) gave their values only one way the page did not ask; it does now. Push
  buttons (momentary switches) of the switch pane show too.
- **iPhone home-screen app: the top is reachable again.** The page heading with Back sat under the clock and
  battery; it now stays below them and stays in view while scrolling.
- Inputs say "I/O extension" instead of "I/O board".

## 2.36.21 – 2026-12-20
- **The mods page no longer flashes every 5 seconds.** A refresh now changes only what changed, without the page
  fade, and never swaps a button while a finger is on it (such a tap used to get lost).
- **A progress bar instead of "sending…" text.** Every switch, heater, fridge and MultiPlus change shows a bar
  across the top (and under the heater dial): sent → accepted → confirmed, green when done, red when not.
- **Heater faster.** The heater's status comes with the I/O extension's status every 2 s (it was read once a minute),
  so a change on the CP plus panel shows within seconds, also with firmware 5.18. A command waiting behind a
  routine read goes right after it (was: up to 1 s later), and a change is read back every second.
- **Safer switching.** A switch command that can't reach the I/O extension within 15 s is dropped instead of
  being sent minutes later when the board is back.
- Open pages: a phone that went to sleep no longer blocks new pages from getting live updates.
- One name for the board on every page: "I/O extension".

## 2.36.20 – 2026-12-20
- **Updates download 0.4 MB instead of 24 MB.** The Pi now fetches only its own files (`dist/pi.tar.gz`, at the exact
  newest commit) instead of the whole repository with firmware images, hardware files and the Android app. An update
  over the van's mobile connection takes seconds again. The whole repository is still the fallback. The log notes
  how long the download took.

## 2.36.19 – 2026-12-20
- **Every control reacts at once and stays.** Switches, relays, the MultiPlus, solar, fridge, alarm and heater show
  the new state the moment they are tapped and keep it until the device reports it, then "✓". No more flipping back
  to the old state; if the device never takes it within 20 s the real state comes back with "did not change".
- **Changes show up by themselves.** Open pages are told at once when a switch, tank, heater, fridge or the
  MultiPlus changes (a wall switch, the CP plus panel), instead of on the next refresh.
- **Faster page server.** Switching no longer waits for Venus OS: the page answers at once, and what changed is
  read again every 0.5 s for a while. Requests slower than 0.3 s are noted in the page's log.
- **I/O extension 5.19:** tells the Pi at once when something changes; a light with a wall switch no longer turns
  back on when "off" is tapped twice. The Pi takes a command while the board is being read right after, not 2 s later.
- **Update button:** answers at once and follows the update's log even if the first answer gets lost.

## 2.36.18 – 2026-12-20
- **Heater: scrolling no longer turns the dial.** Only a finger that starts on the ring turns it; in the middle or
  beside it the page scrolls as usual (Home dashboard and the mods page Heater tab).
- **Heater: every tap shows at once.** The dial and buttons take the new value right away with "sending to the
  heater…", which stays until the heater reports it, then "✓". A tap while a change is on its way is no longer
  ignored: it goes next. The page checks every 1.5 s until the heater has it (was 5 s).
- Buttons on the heater pages give visible feedback when pressed.

## 2.36.17 – 2026-12-20
- **After an update the page checks that it answers again.** If it doesn't within 45 s, the update restarts it (up
  to 3 times) instead of leaving it for a reboot. What it saw (service state, the page's last log lines) goes into
  the update log.
- **The last 3 update logs are kept** in `/data/shared_drivers/state/` (`update.log`, `.1`, `.2`), also over a
  reboot. The page's own log notes how long its start took.
- Works from the update after this one: install this version over SSH
  (`wget -qO- https://raw.githubusercontent.com/mich-crypto/Venusosmods/master/get.sh | sh`).

## 2.36.16 – 2026-12-20
- **Pages load quickly again.** Since 2.36.12 Home could stay on "Loading…" and every page was slow: each refresh
  read the tanks and waited for the answer, also from the Starlink service the page server publishes itself, which
  can't answer while it waits (2 s every time). Tank levels are now read every 2 s in the background.

## 2.36.15 – 2026-12-20
- **The login can be switched off on the page.** Settings → Page and demo → Page login: after *Unlock*, next to
  *Change PIN*, *Turn the login off* (before only by editing config.ini).

## 2.36.14 – 2026-12-20
- **Settings → Updates shows the new I/O extension version right after its update.** The Firmware card kept the
  old "Installed" number until the page was reloaded; it now redraws when the update is done and follows the
  board like the device tabs do.

## I/O extension 5.18 – 2026-12-20
- **Tilt: pick the van.** The Tilt tab (Mounting and van) has a list: Citroën Jumper / Fiat Ducato / Peugeot Boxer
  5.0 m (L1, wheelbase 3000 mm), 5.4 m (L2, 3450 mm), 6.0 m and 6.4 m (L3 / L4, 4035 mm). It sets the wheelbase
  and track the "raise each wheel by" values use. Other vans: type the wheelbase and track below it.

## 2.36.13 – 2026-12-20
- **An update no longer leaves drivers switched off.** The update switches each service off and on again; if it
  was interrupted in between, that service stayed off until a reboot. At its end the update now starts anything
  that is not running and writes the state of each service into its log.
- **The update log survives a reboot** (`/data/shared_drivers/state/update.log`, was in `/tmp`), so a stuck
  update can be looked at afterwards. The page runs a copy of the update script, as the script replaces itself.

## I/O extension 5.17 – 2026-12-20
- **The fresh-water level follows faster.** In calm water within about 1 s (was 2 s); while the water moves, for
  example when driving or while water is used, within about 8 s (was 25 s). The level can move a little more
  while driving.

## 2.36.12 – 2026-12-20
- **Tank levels on the dashboard follow faster.** The Pi reads the I/O extension every 2 s over Wi-Fi (was 5 s,
  still every second while filling), and the dashboard gets the tank values fresh at each refresh instead of from
  the 5 s cache. A change now shows within about 5 s plus the board's own smoothing (about 6 s in calm water).

## 2.36.11 – 2026-12-20 (I/O extension 5.16)
- **Outputs show whether current flows** (Inputs & outputs, and the dashboard's Switches): "current flows" or
  "no current". The I/O board tells only that (over about 30 mA), it has no amp meter.
- **I/O extension 5.16 updates itself from GitHub.** On its own page: System → Firmware → *Check for update*, then
  *Install*. The board needs to be on a Wi-Fi with internet; it checks GitHub's certificate.
- **Bluetooth on the Pi no longer stays off.** When no Bluetooth device had been heard for 3 minutes, the mods
  switch the adapter off and on again. If it did not come back on (or a driver restarted in those 2 seconds), it
  stayed off. Now the next check switches it on again. Bluetooth switched off in Venus OS stays off.
- **I/O extension 5.16: the Truma buttons react.** Heating on/off and hot water show the heater's state, light up
  as soon as they are tapped and pulse until the CP plus has taken the change.

## 2.36.10 – 2026-12-20 (I/O extension 5.15)
- **Truma changes show up faster.** After a change the Pi reads the heater back every 2 s until the CP plus has
  taken it (before: after 3 s and 25 s, then once a minute). Over Wi-Fi to the I/O extension only.
- **I/O extension 5.15:** it asks the CP plus to fetch a change every second (was every 5 s) and shows the new
  setting as soon as the CP plus confirms it, instead of waiting for the CP plus's next status.

## 2.36.9 – 2026-12-20
- **The mods page no longer stays on "Loading…"** (seen after an update). A Victron service that gave the page
  nothing was asked again, value by value with 2 s waits, for every page and every dashboard refresh; the page
  server answers one request at a time, so it stayed busy. Now such a service is skipped for 30 s, and one that
  doesn't answer at all is not asked for its other values. A page that gets no answer within 30 s says so and
  tries again.

## 2.36.8 – 2026-12-20 (I/O extension 5.14)
- **Truma: the switch to control the heater is on the page.** The I/O extension only listens to the CP plus until
  *Control the heater* is on (its page, Truma tab; before only the console command `truma answer on`). The tab
  then says the next step: on the CP plus, Settings → PR SET → Init. The mods page's Heater tab says the same
  instead of "listening only".
- **I/O extension 5.14: its page arrives whole.** The board sends its page compressed (13 kB instead of 41 kB).
  Over a weak link to the board's own Wi-Fi the page could arrive cut off: it showed, but nothing reacted to a
  tap (its script is at the end). If that still happens, the page says so at the top: reload it.

## 2.36.7 – 2026-12-20 (I/O extension 5.13)
- **I/O extension 5.13: the Wi-Fi says why joining failed** ("wrong password", "network not found: out of range,
  hidden, or 5 GHz only", "security not supported"), has a *show* tickbox next to the password, says "Joining …"
  right after *Join*, and shows its **address at the top of its page** (a link) once it is on a network.
- The mods page shows the I/O extension's Wi-Fi problem under Devices → I/O extension.

## 2.36.6 – 2026-12-16
- **Update now (and every other "Are you sure?") asks in the page.** It used the browser's own question box, which
  iPhone Safari can stop showing: then the tap did nothing at all. The update also shows "Starting the update…"
  right away.

## Van Display 1.4.4 – 2026-12-14
- While the hotspot is on, the status line says how the phone will notice the van Wi-Fi is back: *Pi watches the
  van Wi-Fi* (the Pi on the hotspot reports it), *phone scans*, or *test off in N min* (the hotspot goes off for a
  minute to look).

## Van Display 1.4.3 – 2026-12-14
- **The hotspot now goes on by itself** about 1½ minutes after the Wi-Fi is gone. Before, it waited until the Pi
  confirmed a saved backup Wi-Fi, and without that it never went on.
- The status line shows the hotspot: on since when, or off with the last try and Android's answer, and whether the
  app may switch it.
- *Send to the Pi* is gone again: the hotspot's name and password are entered on the mods page (Settings →
  Backup Wi-Fi). The status line says when the Pi has none.

## Van Display 1.4.2 – 2026-12-14
- **The backup hotspot is set up on the phone:** app Settings → Backup Wi-Fi has the hotspot's name and password and
  *Send to the Pi* (Android does not let an app read them, so they are typed once). The Pi passes them to the
  I/O extension and the micro sensors. The mods page's Settings → Backup Wi-Fi still works the same.
  (Removed in 1.4.3.)
- 1.4.1: the hotspot works without the van Wi-Fi's name (no location permission needed); a status line on the
  screen (Wi-Fi, Pi, backup hotspot); no text selection on the waiting screen, its Settings button stays.

## 2.36.5 – 2026-12-14
- **Bluetooth: less scanning, more room for VictronConnect.** The Pi has one Bluetooth radio, and the drivers kept it
  scanning all the time, which can get in the way of VictronConnect connecting straight to the Pi. Now:
  - the I/O extension (connection *Automatic*) stops scanning while it answers over Wi-Fi, and scans again as
    soon as Bluetooth takes over;
  - the fridge scans only for 12 s before each reading (and before a change you make);
  - the gas sensor scans 75 s every 5 minutes (`scan_every`, `scan_window`; `scan_every = 0` scans all the time);
  - a driver that is not scanning never switches the Bluetooth adapter off and on.

## 2.36.4 – 2026-12-14
- **Dashboard from the iPhone home screen:** the top row (weather, buttons, clock) sat under the iPhone's status bar;
  the page now leaves room for it. On an upright phone the quick buttons sit two by two (*All ›* no longer alone
  on its own line), with an alarm across the full width above them.

## 2.36.3 – 2026-12-14
- **Settings → Updates fits an iPhone:** the list of every device's firmware ran off the right edge, and it listed
  Venus OS and the Victron devices, which this page does not update. The list is gone: Updates has one card each
  for what it updates (Venus OS mods, the I/O extension, the micro sensors). Venus OS updates itself (Remote
  Console → Firmware), the Victron devices through VictronConnect. `/api/firmware` lists the same three.

## 2.36.2 – 2026-12-14
- **One I/O extension:** the mods page showed the I/O board twice ("I/O extension" for the tanks and "I/O extender"
  for the switches, climate and tilt). It is one board, so it is one card under Devices, one page (tanks, Wi-Fi,
  switches, climate, tilt and both connection settings) and one entry in the Devices list. Old `#ioboard` links
  open the new page.

## 2.36.1 – 2026-12-14
- **Dashboard on an upright phone (iPhone):** every page stacks into one column and fits the width; nothing is
  cut on the right or at the bottom (room for Safari's bar). The page header keeps to one line.
- **No double entries:** the heater page shows the room temperature once (in the dial); Energy shows the battery
  temperature once (Battery heater card, with the MOS temperature); Levels shows only the tanks (inside and
  outside are on Climate, now with the dew point); the BMS page lists the cell minimum, maximum and difference
  once. Shorter texts for an empty graph and a missing heater switch.

## 2.36.0 – 2026-12-14 (with firmware I/O extension 5.12, micro sensor 1.0.5, Van Display 1.4.0)
- **Backup Wi-Fi:** when the van Wi-Fi (Starlink) is gone, the dashboard phone switches its hotspot on and the
  Pi, the I/O extension and the micro sensors join it by themselves; when the van Wi-Fi is back, the hotspot goes
  off and everything returns. Settings → Backup Wi-Fi: the hotspot's name and password, once, and a list of the
  devices that have it. The header shows *Hotspot* while the Pi is on it; Telegram reports the change.
  The Pi keeps the hotspot as a second network in connman and moves back by itself 5 minutes after it sees the
  van Wi-Fi again. The I/O extension (5.12) and the micro sensors (1.0.5) get the hotspot from the Pi and switch
  after 90 s without the van Wi-Fi. A water driver set to Wi-Fi only finds the board at its new address.

## 2.35.0 – 2026-12-13 (with firmware I/O extension 5.11, micro sensor 1.0.4)
- **No PIN again:** the page, the dashboard and the I/O extension (5.11) need no PIN, as before 2.33.0. The login
  is off unless config.ini says `[web] login = yes`. Set a PIN in 2.33.0 or 2.34.0? That wrote `login = yes`:
  Settings → Page and demo → turn the login off, or delete the line in config.ini.
- **Less text:** the pages show names, values and controls. The explanations under each setting are behind a small
  **i** next to its name; the sentences under rules, cards and in the guides are gone or a few words. A browser
  check keeps every page under 25 words of explanation. The I/O extension's and the micro sensors' own pages too
  (firmware 5.11 and 1.0.4: only the pages changed).
- **iPhone app in the van and away:** Settings → iPhone app opens the page via Tailscale or on the van Wi-Fi; add
  the Tailscale one to the home screen and it works in both places (Tailscale with VPN On Demand on the iPhone).
  The header shows *Van Wi-Fi* or *Tailscale*. Optional `[web] tailscale_host` for the MagicDNS name.

## 2.34.0 – 2026-12-13
- **How long can we stay?** Home has an Outlook tile: the battery in the morning and the days left at today's use
  (from the last days' solar and use, hour by hour). History starts with the same answer and a day-by-day table:
  used, solar, alternator, lowest charge, fresh water used, grey water, gas (kept 90 days on the Pi).
- **System health:** Home shows "OK" or what to check; the Settings section lists it with the fix: a device
  that went quiet, a driver that is down or keeps restarting, the SD card or memory full, the Pi too hot or with
  too low a voltage, a weak micro sensor. A problem that lasts 5 minutes sends a Telegram message (Settings →
  Telegram → "System health"), and one more when it is over.
- **Your own rules** (Automations → Your rules): "when … then …". When the battery, solar, CO₂, a temperature,
  a tank, the gas, an input, the van moving or a time of day … for at least N minutes, then switch an output,
  set the heater or send a Telegram message, and undo it when it is over if you like. Up to 30 rules; the Pi
  checks them every 30 seconds and the card shows what they did. They are in the backup.
- The browser test (`tests/ui_smoke.mjs`) is rewritten for the new layout: every section, the rule editor, the
  backup and both firmware pages, at laptop and phone width. It starts its own server (`tests/ui_server.py`), so
  it no longer needs the D-Bus integration test running.

## 2.33.0 – 2026-12-13 (with firmware I/O extension 5.10, micro sensor 1.0.3)
- **The login is on again by default.** A page without a PIN asks for one the first time it is opened ("Choose a
  PIN"); from then on the page, the dashboard and the I/O extension need it: without it the page shows only
  Unlock. With `login = no` in config.ini the page says so and offers "Turn the login on".
- **One tap back after an update:** the page keeps the version that ran before each update. Settings → Updates →
  "Go back to 2.x.y" puts it back and restarts the drivers; settings and history stay. (Kept from the next update
  on; `sh /data/shared_drivers/rollback.sh` does the same over SSH.)
- **Backup:** Settings → Backup downloads every setting in one file (config.ini, dbus-serialbattery, heater
  schedules, alarm, paired micro sensors, rules) and puts it back. A copy of the settings before a restore stays on
  the Pi (`state/before-restore.json`).
- **Firmware updates roll back by themselves:** the I/O extension (5.10) and the micro sensors (1.0.3) keep a new
  firmware only once it has run for a minute. If it crashes or hangs before that, the previous firmware starts
  again, and the device's own page says so. The I/O extension's PIN lock is on again in 5.10.

## Firmware: I/O extension 5.9, micro sensor 1.0.2 – 2026-12-13
- **The I/O extension's own page (http://192.168.4.1) and the micro sensors' own page look like the dashboard:**
  black background, rounded panels without borders, light big numbers, small upper-case titles, blue pill tabs,
  buttons and choices. Always dark, also when the phone is in light mode.
- Micro sensor: the radar sensitivity fields (9 gates) fit on a phone again.
- Only the pages changed: the `io` answer, the micro sensor status and every command stay the same, so mods 2.32.x
  works with both the old and the new firmware. Update under Settings → Updates.

## 2.32.2 – 2026-12-13
- **Battery → Settings is a guided setup:**
  - steps in plain words: your battery, charging, discharging, state of charge, Venus OS (DVCC); each shows only
    the settings that matter;
  - **Use the recommended LiFePO4 voltages** fills in full 3.45 V, float 3.375 V, empty 2.9 V and SOC reset 3.65 V
    per cell. Nothing is saved until you tap Save;
  - the cell voltage bar follows what you type;
  - the current curves, what you changed, and all other dbus-serialbattery settings are folded away below;
  - an "edit" link jumps to its field.

## 2.32.1 – 2026-12-13
- **Every firmware update is under Settings → Updates, and nowhere else:**
  - the I/O extension's firmware card moved there from its device page; the device page only says when a new
    firmware is out, with a link;
  - the micro sensors' Update button moved there too;
  - "Update ↓" in the list jumps to the device's card;
  - the orange dot on Settings shows that an update waits.

## 2.32.0 – 2026-12-13
- **New layout, like a smart-home app (Homey style), in the look of the dashboard:**
  - five sections: **Home**, **Devices**, **Automations**, **History**, **Settings**. On a laptop they are a rail on
    the left; on a phone, a floating bar at the bottom;
  - **Home** shows the dashboard's tiles. Switches work right on the tile, and the heater has − / +;
  - **Automations** puts every "when … then …" in one list (heater schedules, frost guard, frost alarm, alarm, van
    moving, condensation, Telegram), switched on and off right there;
  - **History** shows every graph together;
  - every page has "‹ back" and, where it has settings, a ⚙ Settings button;
  - black, soft grey panels, round corners, blue switches and buttons, light big numbers, pages that slide in.
- **iPhone home-screen app:** the mods page and the dashboard have their own icon and open full screen after Share →
  Add to Home Screen (Settings shows how).
- The frost guard moved from the Heater page to Automations.

## Van Display app 1.3.3 – 2026-12-13
- **Power button** on the dedicated phone (kiosk): a long press shows Android's power menu (Power off, Restart).
  Status bar, home and recent apps stay blocked. New in Settings → Phone: **Restart phone**.
- **While driving** (Settings → Screen): the driving view or the normal dashboard. While the driving view is up, the
  screen stays on, also at night.

## 2.31.1 – 2026-12-13
- **Compatibility check** of the mods against the I/O board firmware (5.8) and the micro sensor firmware
  (protocol 1):
  - every field the Pi reads is written by the firmware; no firmware change is needed;
  - details are in `docs/COMPATIBILITY.md`.
- Heater: the status line said "gas burning" for electric heating too. It now says what burns (gas, electric, or
  both).

## 2.31.0 – 2026-12-13
- **Battery and JK BMS split:**
  - **Battery → Settings** is the charge control: cell voltage limits, max currents, current-limit curves, what you
    changed, and all dbus-serialbattery settings.
  - **JK BMS** (Devices) shows only what the BMS reports through Venus OS:
    - product, firmware, cells, capacity, cycles, MOSFET temperature;
    - what it allows, and its alarms;
    - how it is connected, and the driver's Log and Restart.
- The **Venus OS** page is now **Venus OS mods** (the mods' drivers). The dbus-serialbattery card moved to JK BMS.

## 2.30.7 – 2026-12-12
- **Demo mode shows micro sensors:**
  - an air sensor ("Van air", CO₂ / °C / %) and a presence radar ("Cab radar"), each with a simulated week of
    history;
  - they appear on Micro sensors, the Overview and Climate.
- Micro sensors: the "Presence sensor trigger is off" warning showed twice.

## 2.30.6 – 2026-12-12
- **Inputs & outputs:**
  - The page now has two clean lists, Outputs and Inputs. Each row says where it comes from: the I/O extender,
    or Venus OS (switch-pane devices and GX relays on manual). Venus OS switches can be switched from here too.
  - **New Settings view:** names for the I/O extender's four outputs (new `ebl_name`, `out1_name`, `out2_name`,
    `usb_name` in `[io_board]`; Venus OS shows the same names) and the inputs' names and modes.
- The I/O extender's settings now hold only its connection.

## 2.30.5 – 2026-12-12
Heater page:
- **No more flicker:**
  - the thermostat keeps what you set until the heater reports it (up to a minute), instead of jumping back;
  - the page refreshes without going blank;
  - a schedule switch changes at once and stays.
- The white tick on the ring is gone, and the knob is a plain dot.
- **Presets** at the bottom, the same as on the dashboard: Comfort 21°, Night 17°, Warm up 23°, Frost 8°, Dishes,
  All off.
- **Frost guard** is on the Info view under the schedule.
- Heater → Settings now holds the heater's on/off switch and its name (it was on the I/O extender page).

## 2.30.4 – 2026-12-12
- Climate: one list of every temperature and humidity in the van, each with the device that measures it
  (I/O extender SHT40, micro sensor SCD40, I/O extension probes, fridge, gas sensor, battery). Tap a row for the
  device.

## 2.30.3 – 2026-12-12
- I/O extender: no **Mains** input any more. Venus OS knows shore power from the MultiPlus; the board's EBL signal
  stays readable as `/IoBoard/Mains`. Remove the `digitalinput.io_board_mains` device on the Venus screen if it stays
  listed as disconnected.
- The **movement alarm** (tilt sensor) moved to Alarm & geofence → Settings.
- The Truma heater switch is only on Heater → Settings now (it was also on the I/O extender page).
- Overview: inputs show Venus OS's states correctly (ok / on / off / warning / ALARM).

## 2.30.2 – 2026-12-12
- Settings: the demo's **engine running** switch is now in the Dashboard card.
- Notifications: the separate **lithium battery low** message is gone (off by default). The Venus OS low-battery
  alarm already comes through **Any alarm**. `alert_battery = yes` in `config.ini` still turns it on.

## 2.30.1 – 2026-12-12
- **Overview grouped by device:** one card per device (house battery, I/O extension, I/O extender, gas sensor,
  fridge, micro sensors, Starlink) with the values it delivers. Tap the header to open the device, a value to open
  its system page.

## 2.30.0 – 2026-12-12
Mods page: **Systems** show the function, **Devices** hold the hardware.
- **Systems pages** keep only the function and its settings:
  - Fresh water: level, graph, frost alarm, calibrate.
  - Grey water: the level only (no rods), graph, tank settings.
  - **Fridge control:** temperatures and switches.
  - **Gas level:** level, graph, calibrate.
- **New Devices pages:**
  - **I/O extension:** connection, Wi-Fi network, address, firmware update, restart, connection log, live reading,
    Wi-Fi settings, change the board.
  - **Fridge:** supply, compressor, read interval, change the fridge.
  - **Gas sensor:** reading, echo, signal, battery, forget or change the sensor.
- **Level graphs over time** for fresh and grey water (24 h / 7 days / 30 days, use or fill per day, lasts / full in),
  recorded every 10 minutes. In demo mode all three graphs (gas too) show a simulated week.
- **Update page:** the I/O board firmware card is gone; its row in the Devices list opens the I/O extension page.
- **Devices ▾ list:** the I/O extension and the I/O extender are two entries now, and a tap opens the device's page.

## 2.29.0 – 2026-12-12
- **Wi-Fi power saving off:** the Pi's Wi-Fi saved power by sleeping between beacons. On a phone or MiFi hotspot
  that gave pings of 60–300 ms and lost packets, so the mods page and the Venus OS screen loaded very slowly over
  Wi-Fi. The settings page now switches it off (`iw dev wlan0 set power_save off`) a few seconds after the start and
  checks every minute, because Venus OS switches it on again after a Wi-Fi reconnect. The log says when it did.

## 2.28.3 – 2026-12-12
- **Faster over a slow connection (phone hotspot):**
  - The mods page and the dashboard are sent compressed: 335 kB → 93 kB, 136 kB → 38 kB. Larger answers (lists,
    histories) are compressed too.
  - The browser keeps the page and only asks whether it changed, so a reload is a few bytes.
  - A slow download is no longer cut off after 20 s while it is still moving; before, a page could stop half-loaded.
- Self-check (`diagnostics/test_venus_compatibility.py`): `[io_board]`, `[security]` and `[microsensor]` no longer show
  a false *unknown driver* warning.

## 2.28.2 – 2026-12-12
- **Saving settings:** after *Save*, the save bar no longer stays on *1 unsaved change* (on Notifications, Heater,
  Alarm and other tabs). Before, a second *Save* sent the same change again.
- **The page restarts after a save** (Telegram, Starlink, page login): the page now waits until the Pi answers again
  and then reloads the tab, instead of leaving buttons that went nowhere for a few seconds.
- Van Display app 1.3.3: the phone's **power button** works again on the dedicated phone (kiosk): a long
  press shows Android's power menu (Power off, Restart). Status bar, home and recent apps stay blocked. New in the
  app's Settings → Phone: **Restart phone**.
- **Save bar on the phone:** one row (*1 change · Discard · Save · Save & restart*); the "Saved" message sits above
  it instead of on it.

## 2.28.1 – 2026-12-12
- **Mods page on the iPhone:**
  - The menu (☰) now scrolls; the lower items (Settings, Notifications, Debug, Update) were off the screen.
  - The page behind the open menu stays put.
  - *Devices ▾* opens on the screen instead of half off the left edge.
  - A tap anywhere closes open menus.
- **Saving settings on the iPhone:**
  - A comma decimal (`1,5`, from the iPhone's keypad in comma countries) was turned into an empty value and the change
    was lost or refused. Commas now become dots.
  - Fields use 16 px text on touch screens, so Safari no longer zooms in on a tap (the zoom moved the save bar and
    menus).

## 2.28.0 – 2026-12-12
- **Choose the dashboard's Home screen** (System → Settings → *Dashboard*): *Classic* (the four tiles), *Brief* (what
  charges, the battery ring, what is used, tanks and heater), *Energy flow* (solar, Orion and shore → battery → DC loads
  and 230 V with moving lines), *Overview tiles* (six cards; the heater ± and the switches work right on Home) or
  *Battery* (state of charge, the last 6 hours, the cells). The app picks the change up within a few seconds, no app
  update needed. *Preview* opens each one; `dashboard?style=flow` etc. shows a style without changing the setting.
  The driving view and the other pages stay the same.

## 2.27.0 – 2026-12-12
- **Dashboard driving view:** while the Orion XS charges (the engine runs) the dashboard shows only the battery (%),
  the charging current and the Orion's status (Bulk / Absorption / Float), as large as the screen allows (readable
  from about 2 m). While the sun charges too, the solar current is shown under the Orion's.
  Charging is read the Victron way: `/Mode` on and `/State` Bulk to Equalize; when it is off, `/DeviceOffReason` says
  why (e.g. *engine off*). It comes after 10 s of charging and goes 60 s after it stops; a tap shows the normal
  dashboard for 2 minutes. Test it without driving: demo mode → *Engine running*, or `dashboard?driving=1`.
- Van Display app 1.3.3: Settings → Screen → *While driving*: driving view or normal dashboard; while
  the driving view is up the screen stays on, also at night.

## 2.26.0 – 2026-12-10
- **Demo mode** (System → Settings): the Pi serves a whole simulated van, so the mods page, the dashboard and the Van
  Display app all show the same made-up values (battery and cells, solar by the time of day, MultiPlus, tanks,
  fridge, I/O board, climate, heater, micro sensor). Switches and settings change the simulated van, nothing real.
  No alarms, no Telegram, no history while it is on. An orange DEMO chip (mods page) and label (dashboard) show it.
- **Update → Devices:** every device with its firmware: Venus OS, Venus OS mods, the I/O board, each micro sensor
  and the Victron devices (MPPT, Orion, MultiPlus, BMS), with the latest version and *up to date* / *update available*
  where the Pi can check (Victron devices: VictronConnect). The I/O board card no longer shows the long help text.
- Climate: the I/O board's climate sensor is no longer shown twice.

## 2.25.1 – 2026-12-09
- Mods page: the Pi's status and Reboot moved from Venus OS to its own page **System → Raspberry Pi**; Venus OS keeps
  the drivers. The micro sensors' firmware is only on **Update** (Micro sensors has no Settings screen any more).
- JK BMS settings: a setting without a description no longer shows "null" under it.

## 2.25.0 – 2026-12-09
- **Dashboard Home:** the battery tile shows the battery current (A) and, while the sun charges, the solar current;
  the levels tile shows fresh, grey and gas; the water pump quick switch is replaced by **230 V** (the MultiPlus
  inverter: On ↔ Charger only); the Venus OS button has a clear V; the **lock arms and disarms the alarm** (with the
  code) instead of opening Switches. The alarm is gone from the Switches page.
- **Mods page:**
  - New **Systems → Inputs & outputs**: the I/O board's switches and inputs. The I/O extender page keeps the board's
    status and settings; the Truma heater is switched on there (*Connected*).
  - **Update** holds every firmware: Venus OS mods, the I/O board (update over Bluetooth / Wi-Fi, check), micro
    sensors.
  - **Fresh water:** no tank drawing; *Restart I/O extension* and *Connection log* are under Settings.
  - **Grey water → Settings:** the rods' wet threshold (mV), set straight on the board; the rods' voltages are shown.
  - **Climate:** a Humidity card.
  - **Heater:** the week schedule looks like the dashboard's (tap a row to change it, switch on the right); no one-off
    timer, no explanations. Settings: no simulation, no heater switch; a **LIN bus log** (also Debug → Heater).
  - **Fridge / Gas:** *Change the fridge* and *Change / add gas sensor* are under Settings.
  - **Alarm settings** cut down: four triggers in a few words, the iPhone's Wi-Fi address, away time, photo interval,
    *Change the code*. The iPhone Bluetooth pairing and the Shortcuts links are gone from the page.

## Van Display app 1.3.2 – 2026-12-10
- The Demo mode shows the new dashboard Home (battery and solar amps, three levels, 230 V, the lock arms the alarm).
- One column of cards; **Cancel** and **Save** in a top bar that stays in view. *Search for the Raspberry Pi*
  instead of *Search the Wi-Fi*; the title says Dashboard; *dedicated phone* moved into the Phone card.

## Van Display app 1.3.1 – 2026-12-09
- **Settings buttons respond to a touch:** lighter while the finger is on them, a ripple, a slight shrink and a
  tick; disabled buttons look disabled. Slow ones say what they do until they are done (*Searching •••*,
  *Testing •••*, *Checking •••*). The Wi-Fi networks and the dropdowns react the same way; dropdowns show ▾.

## 2.24.0 – 2026-12-09
- **Mods page: Systems, Devices, System.** The side panel is split by what a page is about:
  - **Systems** (what the van does): Fresh water, Grey water, Climate, Heater, Fridge, Gas, Starlink, Battery,
    Alarm & geofence.
  - **Devices** (the hardware): I/O extender (the I/O board: connection, inputs, outputs), Micro sensors,
    Venus OS (drivers, Pi power, reboot; moved from Overview), JK BMS (limits & curves, all settings; moved from
    Battery).
  - **System**: Settings (PIN, login, setup guide), Notifications, Debug, Update.
- Water is split into **Fresh water** (level, firmware of the I/O extension, connection, frost alarm, calibration)
  and **Grey water** (level rods, tank settings). The new **Climate** page shows every temperature, humidity and
  dew point and the micro sensors; its Settings hold the I/O board's climate sensor and dew warning and the
  I/O extension's temperature probes, which left the I/O board and water pages.

## 2.23.4 – 2026-12-09
- **Mods page and dashboard: faster.** The Pi's page server answers one request at a time. Victron values older
  than 4 s were asked from D-Bus again during a request, one service after another (up to 2 s each), and every
  other page waited behind it; with the phone's dashboard asking every 3 s this happened all the time. Pages now
  always use the values the background poll renews every 5 s; a service that does not answer is not waited for
  again for 30 s; the driver list (svstat) is asked at most every 8 s. A request that still takes over half a
  second is written to the log (*slow request: … ms*), so the next slow spot shows itself.

## 2.23.3 – 2026-12-09
- **Mods page: no more stray cards.** A tab that was still waiting for the Pi when you opened another one drew its
  cards into the new tab (heater setup and the water levels on *Update*), and two overlapping draws showed the
  Update log twice. Every draw now fills its own box; a late answer from a tab you left goes nowhere.

## 2.23.2 – 2026-12-09
- **Mods page, Heater:** the **Timer** and the **Schedules** are on the Info screen now, next to the dial. The timer
  (once, kept in the heater) shows whether it is on; the week schedules (run by the Pi, the same ones as on the
  dashboard) are listed with an on/off switch, *Edit* and *Delete*, and *+ Add schedule* (times, room °C, days).
  Settings keeps the simulation, the heater setup and the frost guard.

## 2.23.1 – 2026-12-09
- **Dashboard: taps no longer get lost.** The page redraws every 3 seconds; a redraw while a finger is down replaced
  the button and swallowed the tap. Redraws now wait until the finger lifts. *‹ Home* is bigger (44 px).
- **Van Display app 1.3.0:** the hidden "hold 5 s for settings" corner was an invisible view on top of *‹ Home* and
  took most taps; the corner is now only watched, so *‹ Home* reacts at once. Settings: dropdowns for every choice
  (data source Pi / Demo, phone position, black screen at night, alarm photos); only the Pi's **IP address** is
  entered (the port 8088 is added by the app); the settings keep the chosen phone position. The built-in demo is
  the new calm Home.

## 2.23.0 – 2026-12-09
- **Mods page: side panel and Info | Settings.** All tabs are in a panel on the left, grouped as Devices (Fridge,
  Gas, Water, Heater, I/O board, Micro sensors, Battery, Starlink, each with a green or red dot), Van (Alarm &
  geofence, Notifications) and System (Debug, Update). A tab opens on its **Info** screen with the live data and
  controls; its settings are on a second **Settings** screen (switch at the top), no longer folded under the data.
  On a phone the panel opens with *☰*. The address keeps the place (`#gas/settings`), so a reload stays there.
  "Geofence & security" is now "Alarm & geofence".

## 2.22.0 – 2026-12-08
- **Dashboard: calm Home.** Four tiles with one number each: Battery %, Water % (gas underneath), Heater set point,
  Inside °C (outside underneath). A line only when something needs attention, and quick switches (lights, pump,
  12 V) plus *All*. Tap a tile for the page with all details and controls (Energy, Levels, Heater, Climate);
  every page has *‹ Home*. The left column and the side rail are gone; Fridge, Van level, Venus OS, the alarm and
  Night are small icons at the top of Home. The display goes back to Home after 2 minutes without a touch.

## 2.21.1 – 2026-12-08
- **Mods page: tidier header.** Only the title, the version and *Devices* are left (plus *Unlock* when the PIN
  login is on). *Dashboard*, *Low power*, *Setup guide* and *Open · no PIN* are gone: Pi power is in the
  Overview **System** card, which now also has the **Setup guide** button; the dashboard stays at `/dashboard`.

## 2.21.0 – 2026-12-07
- **Dashboard, Heater:** heater schedules ("06:30 – 08:30, Mon–Fri, 21 °C"). A Schedule panel lists them with a
  switch each; *+ Add* or a tap opens a round 24 h clock: drag the start and end dots (15 min steps), pick the days
  and the room temperature. Up to 8 schedules. They run on the Pi (`routes_truma.py`, `state/truma_schedules.json`),
  which switches the heater on at the start and off at the end – only a run it started itself, so switching off by
  hand in between is respected. No firmware update needed. The Truma panel shows "until 22:30" while one runs.
- **Dashboard:** weather today next to the clock and a 3-day weather page; 7-day climate graph; CO₂ on Home and
  Levels, presence under Inputs; starter battery voltage on the Orion panel; date and time on the wide pages;
  Truma shows *water heating* when only hot water is on.
- **Settings page:** a **System** card (CPU load, temperature, memory, storage, power, uptime, address, Venus OS
  version, status messages, reboot); a **Devices** dropdown in the header (I/O board, phone, micro sensors, fridge,
  gas, BMS, each with its state); readable names in the Drivers list; the Micro sensors tab shows found sensors as
  a bar, values on top and when each sensor was last seen; sensor firmware is also on the Update tab.
- **Micro sensors now live in this repository** (`firmware/microsensor`, `hardware/microsensor`,
  `docs/microsensor`). Firmware 1.0.1 checks this repository for updates; sensors with 1.0.0 still look at the old
  one until updated from the Pi.
- **Van Display 1.2.0:** *Settings* is reachable on the "Waiting for Venus OS" screen, so a wrong address or Wi-Fi can be
  fixed there.
- Internal: `web_ui.py` routes split into `routes_system.py` and `routes_truma.py`; protocol contracts in
  `docs/protocols/`, `docs/COMPATIBILITY.md`; CI runs the tests on every push.

## 2.20.0 – 2026-12-04
- **Micro sensors** (the small Wi-Fi cubes, now in `firmware/microsensor` and `hardware/microsensor`: CO₂ / air quality with an SCD40,
  presence with an LD2410C radar). A sensor on the van Wi-Fi announces itself (UDP port 41900, opened in the
  firewall); the page shows **New micro sensor found** with type, firmware and address. *Add* pairs it (a key only
  Venus Mods knows), writes `[microsensor_<id>]` into `config.ini` and starts the new `microsensor` service;
  *Ignore* hides it on this phone.
- New tab **Micro sensors**: live values (CO₂ with the LED colour, temperature, humidity; presence, distance,
  alarm state), the sensor's own settings, update from GitHub, restart, factory reset, remove.
- Venus OS: an air sensor is a temperature device with `/Humidity` and `/CO2` (plus an optional CO₂ alarm input),
  a presence sensor a digital input with `/State` and `/Microsensor/*` paths.
- Alarm: presence sensors are armed and disarmed with the van alarm. A new trigger **Presence sensor**
  (`[security] trigger_presence`) starts the alarm on an intrusion ("someone in the van (presence sensor)").
  Intrusions are pushed by the sensor (`POST /api/microsensor`, checked against its key) and also seen by polling.
- CO₂ above the red level sends a Telegram message, at most once an hour.
- Micro sensor cards: a 7-day chart (CO₂ with the orange and red lines; presence per 15 min), a blue dot while
  the sensor is connected, and an **Update** button when GitHub has newer sensor firmware. History is kept per
  sensor for 7 days (`GET /api/microsensor_history`).
- Air sensors get the van's altitude from the GPS (`/Altitude`) for the CO₂ pressure compensation; no setting.
- Overview: each micro sensor has a tile with its live value (CO₂, or the alarm state); a tap opens the
  Micro sensors tab.
- Micro sensor cards show only Update and Settings; calibrate, LED, sensor page, restart, factory reset and
  remove are in a ⋯ menu.

## 2.19.0 – 2026-12-03
- **The iPhone tells the Pi itself (Shortcuts)** for the alarm's *Auto*: a third way to know you are in the van,
  beside Bluetooth and the Wi-Fi search. *Geofence & security → Settings and test → Or: the iPhone tells the Pi
  (Shortcuts) → Make the link* shows two links; on the iPhone two Shortcuts automations (*Wi-Fi → the van network*,
  *When joining* / *When leaving*, *Run immediately*, *Get contents of URL*) call them. "Joined" counts as in the van
  for 12 h (setting, 0–48 h; 0 = only that moment) or until "left", so a sleeping or switched-off iPhone in the van
  no longer arms the alarm; after "left" the normal away time runs. "Joined" while an Auto alarm runs stops it,
  like the iPhone coming back.
- `GET|POST /api/presence` (`token`, `event=arrive|leave`): its own secret token instead of the PIN, no CSRF
  header, so a Shortcut needs no login; wrong tokens are throttled like wrong passwords (5 per 5 min per address).
  *New link* makes the old one useless, *Switch off* removes it. New settings `[security] webhook_token`,
  `webhook_hold_h`. The hold survives a restart of the page.

## I/O extension firmware 5.7 – 2026-12-02
- iPhone pairing: the iPhone connected to "Van alarm" but no pairing was asked for (the library only starts pairing
  when its own security settings are switched on). Now it asks at once ("Pair?" on the iPhone), takes the iPhone's
  key also when the library's "done" callback does not come (it looks in the bond store every half second), and
  logs each step (pairing requested, disconnected, key found).

## I/O extension firmware 5.6 – 2026-12-02
- Fixed: *Pair the iPhone* crashed the board right after "own address random" (the pairing keyboard's manufacturer
  name was written before it existed), so "Van alarm" never showed up on the iPhone.

## 2.18.3 and I/O extension firmware 5.5 – 2026-12-02
- *Pair the iPhone* was greyed out with a dev board: only the I/O board driver passed the iPhone's Bluetooth state
  to the alarm, and it does not run for a dev board. The water driver passes it on now too (over Wi-Fi from
  `/api/status`, over Bluetooth from `info`), and the button is never greyed out.
- Firmware 5.5: a **Phone (alarm)** card on the board's own page (System): *Pair the iPhone*, *Forget* and the state;
  `info` has `"phone"`; every pairing step goes to the debug log (`dlog`): own address, advertising started or not,
  connection, result. The pairing advertisement has the name, keyboard and HID service in one packet.

## 2.18.2 – 2026-12-02
- Dashboard: the time is on the right of the top line; the green "connected" dot is gone (a red dot only shows when the
  Pi does not answer).

## 2.18.1 – 2026-12-02
- The alarm was shown twice in the dashboard's Health ("Alarm triggered: …: alarm" from Venus OS and "ALARM: …"), and
  "Any alarm" would have sent it to Telegram a second time: the Venus OS *Van alarm* device is now left out of both.
- **Arming dims the dashboard** (alarm button, Auto, Telegram `arm`): the screen goes dark like the Night button, a
  touch wakes it; the camera keeps watching.

## 2.18.0 and I/O extension firmware 5.4 – 2026-12-02
- **The iPhone over Bluetooth Low Energy** for the alarm's *Auto* (a sleeping iPhone drops off the Wi-Fi, so the
  Wi-Fi search was not reliable). Every iPhone sends small BLE signals all the time, also locked, from an address that
  changes every ~15 minutes; the I/O extension recognises yours with its identity key (IRK), learned once by pairing.
  No app, no extra battery use on the iPhone; the board listens 10 % of the time beside its other work.
- Mods page → *Geofence & security* → *Settings and test* → **Pair the iPhone**: the I/O extension restarts as
  "Van alarm" for 3 minutes; on the iPhone *Settings → Bluetooth*, tap *Van alarm*, *Pair*. It then shows "Paired:
  seen 10 s ago, −60 dBm". The Wi-Fi address still counts as a second way (either one finding it is enough).
- Firmware: commands `phone`, `phone pair`, `phone forget`, `phone key <IRK hex>`; `io` has `"phone"`. Pi: the I/O
  board driver writes `state/phone_ble.json`, `POST /api/security_phone` (`action=pair|forget`).
- Not tested with a real iPhone yet: please report what the page shows after pairing.

## I/O extension firmware 5.3 – 2026-12-02
- The board's own page (System tab) has a **Pins (GPIO)** table: every GPIO in use, what it does, the plug, the
  type and the live level of the digital inputs. Made from the firmware's pin plan, so it always matches the build
  (I/O board or dev board). Also as JSON: `GET /api/pins`. Update from the mods page (I/O board tab) or the board's page.

## 2.17.0 – 2026-12-02
- **Alarm button on the dashboard's home screen** (at the bottom of the Tanks panel): Off → armed, armed / Auto /
  a running alarm → off, **always with the code** on a keypad. The Off / Auto / On buttons on Switches ask for it too.
- The first disarm code is now **123456** (an own code set on the mods page stays). A code sent along with any
  mode change must be right.

## 2.16.1 – 2026-12-02
- **Disarm code**: the mods page no longer has a password field for a new code (a browser could fill it in by itself,
  e.g. with a saved PIN, and *Save* then changed the code without you noticing). *Change the code* asks for the
  current code and the new one twice. The page says whether the first code (12345) or your own is in use.
- Telegram command **`code`**: the bot answers with the disarm code (only to your own chat).

## 2.16.0 – 2026-12-02
- **The geofence is part of the alarm.** While the alarm is armed, the spot is where the van was when it was armed;
  the van moving further than the geofence distance raises the alarm (*movement (geofence)*). The map on *Geofence &
  security* shows that circle; the distance slider stays (while armed it asks for the code). Gone: the separate
  "left the parking spot" Telegram message with its switch, *Use the current position*, *Pick the spot on the map*
  and *Geofence follows the iPhone* (Auto arms the alarm while the iPhone is away, which covers it).
- **Orion XS notification removed** from the Notifications tab: the engine start is an alarm trigger
  (*Orion XS (engine started)*) while armed.
- The geofence distance moved to `[security] fence_m` (an old `[telegram] fence_m` is taken over).

## 2.15.0 – 2026-12-02
- **The alarm in Venus OS**: a new device *Van alarm* (a digital input, VRM instance 35). While the alarm runs it is in
  alarm and Venus OS shows the notification **"Alarm triggered: <reason>"** on the screen and in VRM; it clears when
  the alarm is disarmed.
- Reasons: **movement (camera)**, **movement (geofence)**, **Orion XS (engine started)** (and *test*), the same in
  Telegram, on the dashboard and the mods page.
- New trigger **van moved** (geofence): while armed, the van is further than the geofence distance (200 m by default)
  from where it was when the alarm was armed. Needs the GPS; can be switched off like the others.

## 2.14.0 – 2026-12-02
- **Disarm code** (first code **12345**, change it on *Geofence & security → Settings and test*): switching the alarm
  off or stopping a running alarm asks for it, on the dashboard with a keypad (*Disarm (code)* while the alarm runs)
  and on the mods page. The Pi checks it: 5 wrong codes lock it for 5 minutes, and from the 3rd wrong one you get a
  Telegram message. While armed, changing the alarm settings needs the code too. Telegram's `disarm` needs no code
  (only your own chat counts).
- **Geofence follows the iPhone** (on by default once the iPhone's Wi-Fi address is set): while the iPhone is in the
  van the geofence is paused (you are driving); when it has left (2 searches without it), the parking spot becomes
  where the van is now, the geofence is switched on and Telegram says so with a map link.

## 2.13.1 – 2026-12-02
- Alarm: the iPhone line shows the result of the last search. Before, it said "iPhone in the van" until the
  10 minutes away time was over; now "iPhone not on the van Wi-Fi (last seen 2 min ago): Auto arms after 10 min away"
  (the search runs every minute). Same on the dashboard and in Telegram's `status`.

## Van Display app 1.1.4 – 2026-12-02
- Alarm camera: opens the camera again by itself when Android takes it away or it stops delivering pictures
  (before, it stayed dead while the dashboard said "watching").
- More sensitive, also in dim light (a cell counts from 12 brightness steps, in a dark picture from 30 % of its
  brightness; 4 % of the picture instead of 6 %).
- The dashboard's "Phone camera:" line shows the live movement level, e.g. "watching · movement 2 % (alarm from 4 %)",
  so you can see what the camera sees while testing.

## 2.13.0 – 2026-12-02
- **Alarm** on the new tab **Geofence & security** (and on the dashboard → Switches): **Off / Auto / On**.
  *Auto* arms the alarm while your iPhone has not been on the van Wi-Fi for 10 minutes and disarms it when the
  iPhone is back (the Pi looks for the iPhone's Wi-Fi address every minute with an ARP request; Bluetooth cannot be
  used, iPhones change their Bluetooth address all the time).
- While armed, **movement** in front of the dashboard phone or the **engine** being started (the Orion XS starts
  charging) raises the alarm. It runs until it is disarmed: every 30 s a photo from the dashboard phone and the
  position go to Telegram (🚨, with a map link, plus a Telegram live location).
- **Telegram commands** to the bot, only from your own chat: `disarm` (stops the alarm and switches it off), `arm`,
  `auto`, `status`. Disarm also on the mods page (from anywhere, e.g. over Tailscale); the dashboard in the van
  cannot stop a running alarm.
- *Test the alarm* button; new settings section `[security]` (`phone_mac`, `phone_away_min`, `interval_s`,
  `trigger_movement`, `trigger_engine`). `POST /api/camera_arm` (app and older dashboards) now sets the mode on/off.

## 2.12.0 and Van Display app 1.1.3 – 2026-12-02
- **No PIN for now**: new setting `[web] login` (default **no**): the mods page and the dashboard work without a PIN.
  Changes still need the page's own request header, so other websites cannot send any. `login = yes` brings the
  PIN login back. The I/O extension keeps its PIN; the Pi sends it by itself.
- **Fixed**: since 2.8.0 the page read only `password` from `[web]`, never the `pin`, so a PIN was always "wrong".
- **I/O extension firmware 5.2**: the PIN lock is switched off (`USE_PIN 0`): a stored PIN is ignored (kept), `pin set`
  is declined, the board is open as before 5.0, so the Pi connects again even when its PIN and the board's differed.
  A board still on 5.1 with a different PIN refuses the Pi: flash 5.2 once over USB in the browser.
- App 1.1.3: holding the top left corner opens the settings directly (no app PIN unless you set one; the old preset
  1234 counts as none). The built-in demo is the current dashboard.

## Repository – 2026-12-01 (no new mods version)
- I/O board rev 0.5 **prototype ordered** at JLCPCB; next step is `hardware/io-board/BENCH-TEST.md` on delivery.
- **I/O board rev 0.5** in `hardware/io-board`: KiCad 10 project (4 layers, USB-C charging with the IP6520 on the
  board, one front button toggles the EBL, WAGO push-in terminals, RJ45 expansion port removed), Gerbers, JLCPCB
  assembly files, the through-hole parts to solder by hand, `JLCPCB-ORDER.md`, `ORDER-GUIDE.html`, `BENCH-TEST.md`.
- Removed the rev 0.4 leftovers: generator scripts (`tools/`), loose Gerbers, netlist, Specctra file, old BOM and
  placement files, renders, `DESIGN-REVIEW.md`, `HANDOVER.md` (all still in the git history). Van Display 1.1.1 APK
  removed (1.1.2 is current; 1.0.0 stays for the set-up QR code).
- Docs in three parts (`docs/venus-os-mods`, `docs/io-extension`, `docs/android-dashboard`); new rev 0.5
  specification and one pinout page with the van measurements; README lists the folders by part.
- `tests/test_firmware.py` checks `pins.h` against the ESP32 nets in the KiCad files (was: the old `parts.py`).

## 2.11.5 – 2026-12-01
- Home: the Truma button just says **Heating** (lit orange when on), the text fits; the Truma heading no longer
  repeats "heating to 21 °C" (the set point is in the line below).

## 2.11.4 – 2026-12-01
- Switches and Venus OS use the full width too: only Home keeps the left column.

## 2.11.3 – 2026-12-01
- Switches uses the full width (no left column), like Energy, Levels, Heater and Fridge.

## 2.11.2 – 2026-12-01
- **Shower** (hot water boost) is replaced by **Dishes**: hot water in **eco** mode, a second press puts the hot water
  back to what it was. Boost stays under Heater → Hot water.

## 2.11.1 and Van Display app 1.1.2 – 2026-12-01
- The alarm camera says what it is doing: *Phone camera: watching / no camera permission / camera error … /
  upload failed: HTTP …* under Switches → Alarm camera, also from far away (the phone reports it to the Pi).
- *Take photo* asks for the camera permission too (on a phone that is not a dedicated device).
- The camera picture size is chosen from what the front camera offers (closest to 640 x 480).

## Van Display app 1.1.1 – 2026-12-01
- **Save** in the app settings always loads the dashboard again (it only did when the Pi's address changed), and a
  new **Reload dashboard** button: so a phone shows the new dashboard after a Pi update without a restart.
  (Dashboards from 2.10.0 on also reload themselves.)

## 2.11.0 – 2026-12-01 (Van Display app 1.1.0)

**Alarm camera**
- The display phone's **front camera** watches the van while the alarm is **armed** (Switches page → *Alarm camera*,
  or `POST /api/camera_arm`). On movement it takes a photo; the Pi keeps it and sends it to **Telegram**
  ("Movement in the van", at most one photo per 30 s). Off when not armed.
- **Take photo** (Switches page) also works from far away, e.g. the dashboard over Tailscale: the phone takes one
  photo at its next refresh, armed or not.
- The Pi keeps the last 40 photos in `state/camera/` (`camera_store.py`); new routes `GET /api/camera`,
  `POST /api/camera_arm`, `POST /api/camera_request`, `POST /api/camera_photo` (JPEG body), `GET /api/camera_image`.
  All need the PIN.
- Van Display **1.1.0**: camera permission (granted by itself as dedicated device), motion detection
  (brightness grid, two changed frames in a row), photos turned upright; setting "Alarm photos upside down".
  Installed phones update themselves from `android/release/latest.json`.

## 2.10.0 – 2026-12-01

Dashboard, after the first days on the phone:
- **Shower** is a toggle: a second press ends the boost and puts the hot water back to what it was.
- Home: **230 V sockets** on/off (the MultiPlus inverting, or charger only; off asks first), "Status" is now
  **Health**, only the van's three tanks (fresh, grey, LPG); the left column also shows the **fridge** temperature.
- **Energy, Levels, Heater and Fridge use the full width** (no left column). Levels: the three tanks and the
  temperatures.
- Tap the BMS tile on Energy: a **battery page** with every cell (balancing marked) and everything
  dbus-serialbattery reports (state, cells, temperatures, charge limits, switches, history, alarms, device).
- New **Fridge** page: both zones with their set points (− / +, within the fridge's range), power and eco.
- Heater: the **dial turns with a finger** (drag the knob), − / + still work.
- Switches: every on/off switch of the **Venus OS switch pane** (GX relays on "manual", GX IO, smart switches),
  for example a Starlink or battery heater relay. Switching Starlink off warns that the van Wi-Fi may go with it.
- After a Pi update the dashboard **reloads itself** (from this version on).
- `POST /api/dashboard_set` also takes `what=switch` (an on/off output of a Venus OS switch service, not the
  mods' own) and `what=relay` (a GX relay set to manual).

## 2.9.0 – 2026-11-30

**Dashboard and Van Display app**
- New **dashboard** on `/dashboard` (`/d`), made for a phone hanging in landscape and styled like the Venus OS
  display: battery, charging current per source, inside/outside temperature and Starlink always visible;
  pages Home, Energy, Levels, Heater, Switches, Venus OS; Night = black screen only. `?demo` (or opened as a
  file) shows it with made-up values.
- `GET /api/dashboard`, `POST /api/dashboard_set` (only MultiPlus mode and shore current limit, solar charger
  and DC-DC on/off), `POST /api/phone` (keeps the display phone's battery at 40–80 % with the I/O board's
  USB socket; back on when the phone goes quiet for 20 minutes), sunrise/sunset from the GPS position.
- **Van Display** Android app 1.0.0 (`android/`): dedicated-device display set up with a QR code like Victron's
  GX display app, black at night (light sensor after sunset), updates itself from GitHub. Guide:
  `docs/android-dashboard/Van-Display-Setup-Guide.pdf`, details: `docs/android-dashboard/README.md`.

**Fixes and clean-up (repository audit)**
- The locked settings page still talked about a "password" and `[web] password`: now the PIN.
- The locked page asked for the update status (two "401" errors in the browser): now only once unlocked.
- `/api/wifi_networks` answered 502 on a Pi without Wi-Fi: now `available: false`.
- Tabs that wait for the Pi (battery history) show "Loading…" instead of a blank page; the drivers table
  fits a phone (buttons side by side).
- Van Display app: only pages of the Pi and its own demo page can be opened (the `VanApp` bridge is never
  given to another website).
- Truma texts no longer say "in preparation": the LIN part is written, tested against recordings, not yet
  tried at a heater. The unused copy of the Truma help texts in `truma_heater.py` is gone; a test keeps the
  driver's and the page's code lists equal.
- Browser test (`tests/ui_smoke.mjs`) brought up to date (65 checks), a time-dependent unit test fixed,
  unused code and imports removed.
- New `docs/ARCHITECTURE.md` (components, configuration, HTTP API, tests), this changelog.

## 2.8.0 – 2026-11-30
- One 6-digit **PIN** locks the mods page and the I/O extension (firmware 5.1): `[web] pin`, *Change PIN* in
  the Unlocked menu; 5 wrong tries lock for 5 minutes.

## 2.7.0 – 2026-11-29
- Set up the I/O board from the page (I/O board tab: 12 V system, outputs, USB, inputs, climate, tilt).

## 2.6.0 – 2026-11-26
- Grey water tank and the I/O extension (firmware 5.0).

Earlier changes: see the Git history.
