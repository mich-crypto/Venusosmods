# Notes for Claude: the Pi side (Venus OS mods)

- **Runs on Venus OS.** That Python is trimmed: no `requests`, no `urllib` and no threads are guaranteed.
  - Network calls go through curl as child processes (`starlink_hub.run_async`, `esp32_wifi_link.http`).
  - Everything runs in the GLib main loop and nothing may block it.
- **Bluetooth uses BlueZ over D-Bus** (`ble_scanner.py`, `ble_gatt.py`), never bleak.
- **Layers:** parser (pure) → transport → device (`venus_service.py`) → driver. Each device is one process,
  configured by a `config.ini` section. Pages read D-Bus only through the background poll in `web_ui.py`.
- **Parsers and data builders stay pure functions with a unit test** (`dashboard_data`, `climate_row`,
  `microsensor_link`, `notifier.parse_*`). Run `python3 -m unittest discover tests` before each commit.
- **Pages** (`web/index.html`, `web/dashboard.html`) use no external JS, CSS or fonts. They must work without
  internet.
- **The device protocols are contracts** in `docs/protocols/`. Change the contract in the same commit as the
  parser. A feature that needs newer firmware goes into `docs/COMPATIBILITY.md`.
- **New routes follow the rules in `docs/ARCHITECTURE.md`:** PIN, the `X-Requested-With` header for POST, and
  fixed argument lists, never a shell. Bump `VERSION` in `web_ui.py` and add a `CHANGELOG.md` entry for
  user-visible changes.
- **After any change in `data/`, run `python3 tools/pi_bundle.py`.** Updates download `dist/pi.tar.gz` (only the Pi's
  files), not the repository; `tests/test_install.py` fails while it is out of date.
