# UpBox simulator

A PC program that behaves like an UpBox, for building and testing Host programs without the hardware. It runs the firmware's own protocol and control code (`fw/lib/upbox_control`, `sw/protocol/cpp`) and answers over TCP, on this PC only (`127.0.0.1` and `::1`).

## Run it

```
pio run -d fw -e sim
fw/.pio/build/sim/program --eeprom box.bin
```

This needs a C++17 compiler as `g++` on the PATH: the one of the distribution on Linux, MinGW-w64 on Windows. The Windows program is also an artifact of every CI run (`upbox-simulator-windows`).

| Option | Meaning |
|---|---|
| `--port N` | TCP port, 8732 by default. `0` picks a free one; the first line of output tells which |
| `--eeprom FILE` | Keeps the stored settings in `FILE`, a 32 KB image of the EEPROM, created if missing. Without it they are lost when the program ends |

Stop it with Ctrl+C or kill it: that is a power cut, and starting it again with the same file is the next power-on.

## Connect to it

| Host program | How |
|---|---|
| `upbox.py` | `python fw/tools/upbox.py --port socket://127.0.0.1:8732 identify` |
| Hardware tests | `python -m pytest fw/tools/hwtest --port socket://127.0.0.1:8732`. Those marked `usb` are skipped |
| Anything else | Open a TCP connection and speak [PROTOCOL](../../docs/PROTOCOL.md) |

## What differs from the box

- Opening a connection counts as opening the port, so it locks the session until `:32#`. There are no port settings to change.
- One Host at a time, like a serial port. A second connection is closed after half a second.
- `:22#` answers, hangs up and starts again at once. `:31#` does the same: there is no bootloader, so it looks like an update to the same firmware.
- The Power Outputs keep their state through `:22#` and `:31#`. A start of the program is a power-on, so they follow `po.n.boot`.
- Each Power Output has a load: 1500, 800 and 300 mA while it is on, times its gain `cal.po.n`. A line on standard input changes it, see below.
- The loop runs about once a millisecond on Linux and every 1 to 16 ms on Windows, so a trip can come that much later than on the box. The slow stage judges the mean of 44 rounds of the loop: 44 ms on Linux, up to 0.7 s on Windows, and the trip can come later by as much. 12 V is always there, so a short that takes 12 V down is not simulated.
- It always has 12 V and a running crystal, and never starts in safe mode.
- The serial number is always `51AB00000001`.

## Loads and faults

Write a line to the program's standard input. A line it does not understand is reported on standard error. The end of the input does not end the program.

| Line | Effect |
|---|---|
| `load <output> <mA>` | The load on Power Output 1 to 3, 0 to 50000 mA. It also ends a short |
| `short <output>` | A short circuit. A switch that is on, or is switched on, latches itself off and signals a fault, as the BTS7008 does |

## Add a function

`upbox::Control` (`fw/lib/upbox_control/src/upbox/control.h`) holds the whole control layer, and both `fw/src/main.cpp` and the simulator run it. A new function puts its control code there and gets its hardware through an interface, as storage does through `EepromPort`. The simulator then needs only a simulated part for that interface, here in `fw/sim`. The rules and the commands are never written again.

## Tests

`python -m pytest fw/sim/tests` after the build, with `pyserial` and `pytest`. They include the hardware tests.
