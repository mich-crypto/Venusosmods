# Changelog

The version is shown at the top of the settings page (`VERSION` in `data/shared_drivers/web_ui.py`).
The I/O extension firmware has its own version (`firmware/bin/VERSION`), the Van Display app too
(`android/release/latest.json`).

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
  `docs/Van-Display-Setup-Guide.pdf`, details: `docs/DISPLAY.md`.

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
