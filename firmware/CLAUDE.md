# Notes for Claude: firmware

- `firmware/io_board` is the I/O board firmware. Build it for **rev 0.5** (`hardware/io-board`, ordered,
  frozen). Pins come from `pins.h`, which `tests/test_firmware.py` checks against the KiCad files.
- **Every device file follows one pattern:** `dev_<name>.cpp` has `<name>_begin/_poll/_cmd/_json/_help`.
  Register new ones in `cmd.cpp` and in the `io` answer.
- **The Pi reads the board through `docs/protocols/io-board.md`.**
  - Add fields; never rename or remove them.
  - A breaking change raises `"io"`.
  - Update the contract's change log and `docs/COMPATIBILITY.md` in the same commit.
- Commands that change something need the PIN (`cmd_public` decides).
- A release sets `FW_VERSION` (`config.h`), puts the images and `VERSION` in `firmware/bin`, and gets a line
  in `firmware/io_board/README.md`.
- The micro sensor firmware is **not** here; it is in `mich-crypto/microsensor`. Its contract is
  `docs/protocols/microsensor.md`.
