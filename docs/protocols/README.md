# Protocols: the contracts between the devices and the Pi

Every expansion device talks to Venus OS mods through one written contract. The device firmware and the Pi
driver are built against that file, so either side can change without guessing what the other expects.

| Device | Contract | Firmware lives in | Pi side |
|---|---|---|---|
| I/O board (I/O extension) | [io-board.md](io-board.md) | this repo, `firmware/io_board` | `esp32_hydro_tank.py`, `truma_heater.py`, `io_board.py` |
| Micro sensors | [microsensor.md](microsensor.md) | `mich-crypto/microsensor` | `microsensor.py`, `microsensor_link.py`, `web_ui.py` |

Which versions work together is in [../COMPATIBILITY.md](../COMPATIBILITY.md).

## Rules for changing a contract

1. **Add, don't change.**
   - A new field or command is fine at any time. Readers ignore keys they don't know, and treat a missing key as
     "this firmware can't do it".
   - Renaming, removing or changing the meaning or unit of a field is a breaking change.
2. **A breaking change raises the protocol number.** That is `"io": 1` in the I/O board's `io` answer,
   `"microsensor": 1` in the micro sensor's hello, and byte 2 of the BLE advertisement.
   - The Pi keeps reading the old number until no released firmware sends it.
3. **Update the contract in the same PR as the code.** If the firmware is in another repository, change the
   contract here first, then build the firmware against it.
4. **A feature that needs a minimum firmware** goes into the table in `COMPATIBILITY.md`. The page then says
   "update the firmware" instead of showing nothing.
5. **Every parser on the Pi is a pure function with a test** (`tests/test_*`). Its input is a sample taken from
   the contract.
