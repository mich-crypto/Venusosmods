# Notes for Claude: Van Display app

- **The app is a kiosk shell around the Pi's dashboard** (`data/shared_drivers/web/dashboard.html`, also bundled
  for the demo without a Pi). Build dashboard features in that page, not in Java. The app does only what a page
  can't: kiosk/device owner, settings, Wi-Fi, updater, camera.
- **Debug build:** `cd android && gradle --no-daemon -q assembleDebug`. Never commit `local.properties`.
- **Releases:** bump `android/VERSION` on `master` (or push a `display-v*` tag); `.github/workflows/display-app.yml`
  builds, signs with the repository's keystore secrets and makes the release. Release only when the user asks.
