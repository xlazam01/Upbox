# Firmware tools

Python 3 with `pyserial` (and `pytest` for the hardware tests).

| Tool | Use |
|---|---|
| `upbox.py` | Talk to a box over USB or to the [simulator](../sim/README.md): `identify`, `list`, `get`, `set`, `save`, `raw`, `profile` |
| `rig_profile.py` | The [Rig Profile](../../docs/PROFILES.md) files of `upbox.py profile`. Needs no box |
| `hwtest/` | Tests on a real box: `python -m pytest fw/tools/hwtest --port COM5`. What they change and store: [below](#what-a-run-of-the-hardware-tests-changes). With the address of the simulator, or the link of its `--pty`, as `--port`, those that need no USB port run against it. Those that switch Power Outputs 2 and 3, the dew straps, the light, the fan or the supply of the servo on run on a real box only with `--switch-outputs`: check first what is connected. |
| `bench_prompt.py` | A large window with the next step, for a bench script that waits for a person. Needs no box |
| `check_settings.py` | Compares the settings table with `docs/PROFILES.md` and checks the CRC test vector in `sw/protocol/testdata` (CI) |
| `cxx_flags.py` | Build script for PlatformIO: C++ flags and the RAM limit |

## What a run of the hardware tests changes

- It does not start while the box has settings that are not saved (flag 6 of `:33#`), because it restarts the box. Save or drop them first.
- It restarts the box and changes running settings, Box Name among them. With `--switch-outputs` it switches outputs, with `--move` it moves a motor, with `--bin` and `--save-settings` it updates the firmware.
- It saves settings (`:23#`, and the load of a Rig Profile with `:55`) only with `--save-settings`, on the simulator always (a `socket://` address on this PC or its pseudo terminal; every other port counts as a real box). Without the option, the tests that need it are skipped, and the run ends with a restart, which drops the running settings it changed.
- With the option, the box restarts before each save, so that temporary values are not saved. The stored Box Name and Rig Profile settings are put back, and a box without a profile then names "Before hwtest". Such a run also does not start in safe mode or with an EEPROM fault.

A run without the option can still store, because the box does this by itself:

- **Motor positions.** `test_motor_drivers.py` (with 12 V) switches `mot.n.fitted` off and on. A change of it ends the trust in that position, and the box stores this: home the motor or set its position again afterwards. With `--move` the box also stores the positions of the moves, and that position is left not trusted.
- **The input current of an overcurrent latch** (`last_trip` of `:63#`), if the input latches during a run. No test makes it latch.
- At each start, so also at each restart of a run, the box stores the positions it has once more.

## Rig Profile files

```
python fw/tools/upbox.py profile save "Esprit 100.upbox.json"
python fw/tools/upbox.py profile diff "Esprit 100.upbox.json"
python fw/tools/upbox.py profile load "Esprit 100.upbox.json"
```

- `save` writes the running settings, saved to the box or not. If the file exists, it shows the changes and asks. It keeps the file's name, notes, `host` and unknown settings, and adds 1 to `revision` if a setting changed. A new file takes name and revision from the profile in the box (plus 1 if that was changed since), otherwise the file name and revision 1. `--name` sets another name.
- `diff` shows what a load would change. It ends with exit code 0 only if the settings are the same.
- `load` shows the same, asks, and then loads everything or nothing. The settings running before are lost: save them first if you need them.
- `--yes` answers the question, for scripts. It also accepts leaving out settings that the firmware does not know.

## Update a box over USB

```
pio run -d fw -e g0b1
python fw/tools/upbox.py raw :31#
dfu-util -d 0483:df11 -S <serial> -a 0 -s 0x08000000:leave -D fw/.pio/build/g0b1/firmware.bin
```

`<serial>` is the one `:32#` reports; the ROM bootloader has the same. The Power Outputs return to their last state after the update.

To test what survives a watchdog reset, flash the image of `pio run -d fw -e g0b1_hang` the same way. Its main loop hangs 20 s after a start, once: the box then restarts in safe mode (`:46#` has bit 5 of `reset_flags`). With `g0b1_hang_safe` it hangs 20 s after every start: from the second hang on, safe mode does not use the I²C bus and the status LEDs stay dark. Flash the normal image again afterwards.

`pio run -d fw -e g0b1_scanrate` measures how often the ADC samples every channel: some seconds after a start, `:32#` has the scans per second and the number of scan restarts behind the firmware version (`FW0.1.0+10868.0`). Any restart is a fault. The scans are counted against the crystal.

`pio run -d fw -e g0b1_coil` switches motor coils on without a move, to measure their current: `:79,<n>,1#` gives Stepper Channel `n` its hold current, `:79,<n>,2#` its run current for 10 s and then the hold current, `:79,<n>,0#` switches it off. The channel has to be `fitted` and 12 V there, else the answer is `ERR,19`. After a reset of the driver coil B carries the peak and coil A nothing, so the RMS current is the DC reading of coil B divided by √2. Set `mot.n.run_ma` to what the motor is rated for first. `:79,<n>#` answers `G,<gstat>#`: what the driver said of itself (GSTAT, 0 to 7) when the box read it for the first time after it had switched the motor supply off, empty until then. An odd number means that the driver had lost its settings in the pause; an even one means that the pause was too short (#550). `G,1#` also comes after a plain start, so test the pause in these steps: switch the supply off (`:52,mot.<n>.fitted,0#` for both channels), check that `:79,<n>#` answers `G,#`, set `fitted` to 1 again, and read `:79,<n>#` about 2 s after the supply is on, which is about 3 s after `fitted`. Flash the normal image again afterwards: it has no `:78` and no `:79`.

The same image moves a motor: `:78,<n>,<steps>#` by so many steps, `:78,<n>,0#` halts, and `:78,<n>#` answers `T,<state>,<position>,<target>,<trusted>,<end>,<mscnt>,<late>#`. `state` is that of `:70`. `end` is why the last move ended: 0 none yet, 1 at the target, 2 halted, 3 loss of 12 V, 4 fault or reset of a driver, 5 not started within 3 s, 6 the EEPROM did not store that the motor moves, 7 the home switch was not found. `mscnt` is the driver's own step counter, up to 0.2 s old. `late` counts the steps since the start of the box that came later than planned. `:78,<n>,p<pulses>#` sends -511 to 511 pulses that no position counts, as after a driver reset: with the coils off, at 256 microsteps, so `mscnt` changes by `<pulses>`. It answers `ERR,8` while the motor has current, so set `hold_ma` to 0 first. A move that would heat the box too much, alone or with the moves before it, answers `ERR,23` as `:71` does; `:79` adds to that heat but is never refused. `python -m pytest fw/tools/hwtest/test_steps.py --port COM5 --move 1` moves Stepper Channel 1 at 300 mA.

With `--bin <image>` (and `--dfu-util <path>` if it is not on the PATH) the hardware tests do these steps too. On a real box this needs `--save-settings`: without it the run does not start. dfu-util comes with PlatformIO (`~/.platformio/packages/tool-dfuutil`).
