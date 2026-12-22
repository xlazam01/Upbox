# Firmware tools

Python 3 with `pyserial` (and `pytest` for the hardware tests).

| Tool | Use |
|---|---|
| `upbox.py` | Talk to a box over USB or to the [simulator](../sim/README.md): `identify`, `list`, `get`, `set`, `save`, `raw` |
| `hwtest/` | Tests on a real box: `python -m pytest fw/tools/hwtest --port COM5`. They restart the box and write Box Name. With the address of the simulator as `--port`, those that need no USB port run against it. |
| `check_settings.py` | Compares the settings table with `docs/PROFILES.md` (CI) |
| `cxx_flags.py` | Build script for PlatformIO: C++ flags and the RAM limit |

## Update a box over USB

```
pio run -d fw -e g0b1
python fw/tools/upbox.py raw :31#
dfu-util -d 0483:df11 -S <serial> -a 0 -s 0x08000000:leave -D fw/.pio/build/g0b1/firmware.bin
```

`<serial>` is the one `:32#` reports; the ROM bootloader has the same. With `--bin <image>` (and `--dfu-util <path>` if it is not on the PATH) the hardware tests do these steps too. dfu-util comes with PlatformIO (`~/.platformio/packages/tool-dfuutil`).
