# Handover: "iPhone here" from the micro sensors → Venus Mods

**Status:** the sensor side is done (micro sensor firmware **1.0.36**, on master). The Venus Mods side isn't
started. This note is everything the Pi work needs.

## What the sensor does now

- Each micro sensor (air and presence nodes alike) can know whether **a paired iPhone is near**. It only
  listens on Bluetooth: no app on the phone, nothing sent to it.
- **Adding a phone (once):** sensor page → Status → **Add iPhone** → popup → **Start**. The sensor restarts into
  pairing mode (~15 s), and for 3 min it appears on the iPhone under *Settings → Bluetooth → Other Devices*
  (as a small HID remote). Tap it, then **Pair**. The sensor stores the phone's identity key (IRK), restarts into
  normal running and shows *iPhone added*. Up to 4 phones per sensor, each with a name (rename / remove on the page).
- **Recognising:** the bond lets the Bluetooth controller resolve the phone's rotating addresses; the firmware
  also checks them against the IRK itself. Other people's phones are never shown.
- **Here / Away:** *Here* when heard at ≥ `ph_rssi` (default −85 dBm, 6 dB hysteresis); *Away* after `ph_away`
  seconds without hearing it (default 120 s: a locked iPhone in a pocket sends less often).
- Code: `firmware/microsensor/microsensor/ble.cpp`; the pure logic (AES-128, address resolution, cache,
  hysteresis) in `logic.cpp` with host tests in `tests/test_logic.cpp`. User docs: `firmware/microsensor/README.md`.

## What the Pi gets (contract: `docs/protocols/microsensor.md`)

In `GET /api/status` (the poll the Pi already does every 5 s):

```json
"phones": {"on": true, "here": true, "pairing": 0, "name": "Presence sensor", "msg": "", "err": "",
           "bt": {"up": true, "pkt": 4531, "rpa": 3198, "match": 335, "by_id": 335, "free_kb": 33},
           "list": [{"i": 0, "name": "Michel's iPhone", "near": true, "rssi": -61, "ago_s": 1}]}
```

| Field | Use on the Pi |
|---|---|
| `here` | **The one to publish:** any paired phone near this sensor |
| `list[].near`, `list[].name` | Per phone: who is here (for names in the UI / notifications) |
| `list[].ago_s` | Seconds since last heard (−1 = never); for "last seen 25 min ago" |
| `log` | (1.0.36+) last 30 arrived/left events, newest first, `[t, i, here, clock]`; `t` is a clock time when `clock` is 1, else seconds since the start (then compare with `up`). The Pi can show it as is, or keep its own longer history from `near` changes |
| `on` | Detection switched on (setting `ph_on`); `false` → show nothing |
| `pairing` | `0` idle, `-1` restarting into pairing mode, `>0` seconds left of an open pairing |
| `msg` | Result of the last pairing, `ok:<text>` or `fail:<text>`; cleared by `phone-ack` |
| `bt`, `rssi`, `err` | Diagnostics only; don't show them to users |

Commands (`POST /api/cmd`, `X-Token` as for the other commands): `phone-pair`, `phone-stop`, `phone-ack`,
`phone-forget <i>`, `phone-name <i> <name>`.
Settings come through `/api/config` in the group **Phones** (`ph_on`, `ph_rssi`, `ph_away`). The mods settings
dialog builds itself from the schema, so they show up without Pi changes.

## What to build in Venus Mods

1. **Read it** in `data/shared_drivers/microsensor_link.py`: a `phone_values(status)` beside `presence_values`,
   e.g. `/Microsensor/PhoneHere` (0/1) and `/Microsensor/PhonesHere` (names), published by `microsensor.py` for
   both node types. Add the result to `node_summary` (`· iPhone here`). Tests in `tests/test_microsensor.py`.
2. **Combine across sensors:** "someone's phone is in the van" = any sensor reports `here`. That is the useful
   signal for the van; individual sensors only differ in range.
3. **Mods page, per sensor:** a *Phones* row (Here / Away · last seen …) and **Add iPhone** that sends
   `phone-pair` through the existing command proxy and follows `pairing` / `msg` with the same popup texts as
   the sensor page (see `firmware/microsensor/web/page.html`, `phOpen` / `phones()`). Rename / Remove with
   `phone-name` / `phone-forget`. Pairing still happens on the iPhone in its Bluetooth settings.
4. **Use it** (ask the user which ones they want):
   - Notification (Telegram) "Michel arrived" / "Michel left the van".
   - Alarm: remind to arm when everyone's phone has left with the van unarmed; or disarm when a phone arrives
     (only as an opt-in: a phone isn't a key).
   - A "Who's in the van" tile on the dashboard, with the arrived/left history.

## Things to know

- **The sensor restarts twice while adding a phone** (into and out of pairing mode), ~15 s each. While
  `pairing` ≠ 0, don't treat the missing answers as a fault.
- **Bluetooth is off during updates** (HTTPS needs its memory) and for 30 s after a GitHub check: phones read
  *Away* then. Ignore phone changes while `ota.state` isn't `idle`, or debounce "left" by a few minutes.
- Bluetooth only runs while at least one phone is added. A sensor without phones behaves as before.
- A factory reset clears the phones. *Reset Network Settings* on an iPhone gives it a new key: add it again.
- An iPhone can keep sending some Bluetooth with the Bluetooth switch off (Find My), so *Away* needs the phone
  out of range. Airplane mode keeps Bluetooth on.
- Watches and tags were tried and dropped: a Garmin watch is silent while connected to the phone and uses
  rotating addresses; Find My tags (AirTag, Fresh 'n Rebel) can't be told apart. Phones only.
- Repo rules for the Pi side: `data/shared_drivers/CLAUDE.md` (run the tests, bump VERSION in `web_ui.py`,
  CHANGELOG, `pi_bundle.py` after changes under `data/`).
