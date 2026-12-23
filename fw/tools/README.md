# Firmware tools

Python 3 with `pyserial` (and `pytest` for the hardware tests).

| Tool | Use |
|---|---|
| `upbox.py` | Talk to a box over USB or to the [simulator](../sim/README.md): `identify`, `list`, `get`, `set`, `save`, `raw` |
| `hwtest/` | Tests on a real box: `python -m pytest fw/tools/hwtest --port COM5`. They restart the box, write Box Name, and load Rig Profiles; the settings are put back at the end, and a box without a profile then names "Before hwtest". With the address of the simulator as `--port`, those that need no USB port run against it. Those that switch Power Outputs 2 and 3 on run on a real box only with `--switch-outputs`: check first what is connected. |
| `check_settings.py` | Compares the settings table with `docs/PROFILES.md` and checks the CRC test vector in `sw/protocol/testdata` (CI) |
| `cxx_flags.py` | Build script for PlatformIO: C++ flags and the RAM limit |

## Update a box over USB

```
pio run -d fw -e g0b1
python fw/tools/upbox.py raw :31#
dfu-util -d 0483:df11 -S <serial> -a 0 -s 0x08000000:leave -D fw/.pio/build/g0b1/firmware.bin
```

`<serial>` is the one `:32#` reports; the ROM bootloader has the same. The Power Outputs return to their last state after the update.

To test what survives a watchdog reset, flash the image of `pio run -d fw -e g0b1_hang` the same way. Its main loop hangs 20 s after a start, once: the box then restarts in safe mode (`:46#` has bit 5 of `reset_flags`). Flash the normal image again afterwards.

`pio run -d fw -e g0b1_scanrate` measures how often the ADC samples every channel: some seconds after a start, `:32#` has the scans per second behind the firmware version (`FW0.1.0+5780`). They are counted against the crystal.

With `--bin <image>` (and `--dfu-util <path>` if it is not on the PATH) the hardware tests do these steps too. dfu-util comes with PlatformIO (`~/.platformio/packages/tool-dfuutil`).
