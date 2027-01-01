# UpBox simulator

A PC program that behaves like an UpBox, for building and testing Host programs without the hardware. It runs the firmware's own protocol and control code (`fw/lib/upbox_control`, `sw/protocol/cpp`) and answers over TCP, on this PC only (`127.0.0.1` and `::1`), and on Linux also on a pseudo terminal, which looks like a serial port.

## Run it

```
pio run -d fw -e sim
fw/.pio/build/sim/program --eeprom box.bin
```

This needs a C++17 compiler as `g++` on the PATH: the one of the distribution on Linux, MinGW-w64 on Windows. The Windows program is also an artifact of every CI run (`upbox-simulator-windows`).

| Option | Meaning |
|---|---|
| `--port N` | TCP port, 8732 by default. `0` picks a free one; the first line of output tells which |
| `--eeprom FILE` | Keeps the stored settings and motor positions in `FILE`, a 32 KB image of the EEPROM, created if missing. Without it they are lost when the program ends |
| `--speed N` | The time of the box runs `N` times as fast, 1 to 1000. The Host's side stays in real time: its timeouts and the line `delay`. On a PC that is too slow for `N`, the time of the box runs slower than asked, without a message; the line `time` shows it. At 1 it keeps real time and catches up after a pause of the PC |
| `--pty LINK` | Linux only: also opens a pseudo terminal and makes `LINK` a symbolic link to it, for example `/tmp/upbox`. A link whose terminal still exists is in use and is refused; one that a killed simulator left is replaced |

Stop it with Ctrl+C or kill it: that is a power cut, and starting it again with the same file is the next power-on.

## Connect to it

| Host program | How |
|---|---|
| `upbox.py` | `python fw/tools/upbox.py --port socket://127.0.0.1:8732 identify` |
| Hardware tests | `python -m pytest fw/tools/hwtest --port socket://127.0.0.1:8732`. Those marked `usb` are skipped |
| A program that needs a serial port, on Linux | Start the simulator with `--pty /tmp/upbox` and use `/tmp/upbox` as the port. `upbox.py` and the hardware tests take it too |
| Anything else | Open a TCP connection and speak [PROTOCOL](../../docs/PROTOCOL.md) |

## What differs from the box

- Opening a connection counts as opening the port, so it locks the session until `:32#`. On the pseudo terminal, new port settings lock it too; DTR and RTS do not exist there, and TCP has no settings at all.
- One Host at a time, like a serial port. A second connection is closed after half a second. A program that opens the pseudo terminal takes the port from one on TCP.
- The pseudo terminal has no USB numbers, so a program that searches for the box by VID and PID does not find it.
- `:22#` answers, hangs up and starts again at once. `:31#` does the same: there is no bootloader, so it looks like an update to the same firmware.
- The Power Outputs keep their state through `:22#` and `:31#`. A start of the program is a power-on, so they follow `po.n.boot`.
- Each Power Output has a load: 1500, 800 and 300 mA while it is on, times its gain `cal.po.n`. A line on standard input changes it, see below.
- Each Dew Channel has a strap: 1200 and 600 mA while it is switched through, times its gain `cal.dew.n`. The input current contains their mean over 100 ms.
- An optic does not touch anything but its own Dew Probe: two straps on one optic are not simulated.
- The control code runs for every millisecond of the box, but on Windows up to 16 ms at once, so a trip can come that much later than on the box.
- The Light Output has a panel, but `fp.fitted` is 0 at first, as on the box. Its sink is a nominal one, so `cal.light` changes the current of the input. The light and pin 3 follow at once, without the filters of the box. The servo, once connected, has ID 1 and answers pings 0.5 s after it got its supply. That time is assumed, not measured. The cover is not simulated yet, and so is the bus: an answer is there at once.
- The Stepper Channels have two motor drivers behind their eFuse, but `mot.n.fitted` is 0 at first, as on the box. They answer on their bus at once and 30 ms after their supply came, and forget their registers 240 ms after it went, or 5 ms with the coils on. That they answer at once is assumed; the 30 ms and the 5 ms are calculated. The 240 ms are the measured time that the supply takes from 12 V to 3.6 V, the typical reset level of the datasheet; a reset itself was not measured, and it can take up to about 1 s (calculated, #550). A driver still answers while the eFuse is off and its capacitors empty: the bench showed it after a fast move at 12.0 V (#548). The step timers and the shafts are simulated, but nothing hangs on the shaft: `mot.n.backlash` shows in the steps only, and without current the shaft stays where it is. That a driver counts steps while its coils are off is assumed.
- The Fan Output has a fan, about the one measured on the prototype: 720 rpm at 20 % and 3030 rpm at 100 %, and some seconds to get there. It turns about 1.5 s after a start from standstill, but only about 4.5 s after its supply came back while it still turned; after a gap of 0.5 s or more it gives a few pulses from coasting before that. `fan.fitted` is 0 at first, as on the box, and `mcu <t>` is the temperature it follows. Its current is in the input current.
- A `short` does not take 12 V down by itself. Lines can do that, see below.
- The input current of `:63#` is 15 mA for the box itself, the loads of the outputs that are on, the dew straps, the light, the servo, the fan and 20 mA for both motor drivers, times `cal.in.gain`. The latch of the input reads the current alone in every millisecond, as on the box, and sees the pulses of the straps. The current is at most 33.8 A, the end of the INA226's range. The inside air corrects it as on the box: while the air is as warm as `cal.in.temp`, 25 °C by default, only `cal.in.heat` does.
- The input stage switches at once, with limits near the middle of their calculated ranges (`hw/calc/input_protection.py`): off below 9.85 V (9.51 to 10.20) and above 15.6 V (14.72 to 16.49), on again from 10.2 V (9.69 to 10.66) and up to 15.0 V (14.07 to 16.23). The limits of the firmware, 10.0 and 15.5 V, act after 2 s. Above 15.9 V (15.17 to 16.71) the over-voltage cut-off opens. It closes again at 14.5 V, an assumed value: the calculation gives only the lowest, 13.85 V. While it is open, the box measures 0 V and runs from USB only. It sees 12 V as the box does. The input is measured every 100 ms, not during a save, and a measurement below 9 V counts until the next one, so 12 V can come back up to 0.1 s late in `:33#` and `:60#`. The count of FW-10 does not wait for that: `HSWAP_PGD` shows it every loss, and it is low for 1 ms while the input stage starts again (assumed). Below 5 V `HSWAP_PGD` is high (the LM5069 datasheet says so for a rising input, "about 5 V"; not measured), so such a loss shows with that millisecond, or with the next measurement. The voltage of `:63#` is as old, but the current is not.
- The supply of its MCU in `:40#` is always 3300 mV.
- It always has a running crystal, and starts in safe mode only after the line `watchdog`.
- The serial number is always `51AB00000001`.

## Loads and faults

Write a line to the program's standard input. A line it does not understand is reported on standard error. The end of the input does not end the program. In each millisecond of the box one line acts, in their order.

| Line | Effect |
|---|---|
| `load <output> <mA>` | The load on Power Output 1 to 3, 0 to 50000 mA. It also ends a short |
| `short <output>` | A short circuit. A switch that is on, or is switched on, latches itself off and signals a fault, as the BTS7008 does |
| `dewload <channel> <mA>` | The strap on Dew Channel 1 or 2, 0 to 50000 mA. It also ends a short |
| `dewshort <channel>` | A shorted strap. It behaves like `short` |
| `panel <mV>` | A panel on the Light Output whose LEDs drop so much, 0 to 15000 mV, 2500 at the start, and 6 mV more per mA. It also ends the faults of the next line |
| `panel none`, `panel short`, `panel ground` | No panel, shorted LEDs, or LED− touching ground |
| `servo ok` | A servo is connected and works. Without this line there is none, and `servo none` takes it away |
| `servo broken`, `servo noise` | The answers of the servo have a wrong checksum, or noise comes before each of them |
| `servo status <n>` | The servo reports an error in its answers, 0 to 255, bits as in PROTOCOL `:87#` |
| `servo short` | The supply of the Flat Panel Port is shorted, so that its eFuse signals a fault while it is on |
| `driver <n> none`, `driver <n> noise` | Motor driver 1 or 2 does not answer, or noise comes before each of its answers |
| `driver <n> <t>` | It reports a temperature class: 120, 143, 150 or 157 °C. From 143 it switches itself off. `driver <n> ok` ends this line and the one before |
| `driver <n> reset` | It loses its registers once |
| `motorsupply short`, `motorsupply ok` | The supply of the motor drivers is shorted, so that its eFuse signals a fault while it is on, or not |
| `motorsupply feedback` | A motor that moves in `mode` 0 pushes current back, at any speed: the eFuse signals in pulses of 1.8 ms, 227 per second (measured, #548). `motorsupply ok` ends it |
| `home <n> closes <steps>`, `home <n> opens <steps>` | A home switch at Stepper Channel 1 or 2 that closes or opens there. It operates so many full steps from where the motor stands, −1000000 to 1000000 but not 0. Below 0 is the direction in which positions fall, with `mot.n.reverse` 0. It releases 12.5 full steps further out (measured on one switch, test plan 6.10) and does not bounce; the bounce of a real switch is not measured. Without this line no switch is connected, and the input reads open |
| `home <n> off`, `home <n> on` | The cable of that switch comes off, so that the input reads open, or is connected again |
| `fan stall` | The fan stops, and turns again the next time its supply is switched on |
| `fan blocked`, `fan short` | The fan stops and does not start, or its supply is shorted, so that the eFuse signals a fault. `fan ok` ends both |
| `12v <mV>` | The input voltage, 0 to 30000 mV, 12000 at the start. `12v 0` leaves only USB. `12v 9900` or `12v 15550` for 2 s holds the input off |
| `silent` | Commands still run, but no answer comes. `silent off` ends it |
| `garbage` | Every byte of an answer except the `#` has its top bit set. `garbage off` ends it |
| `nohash` | Answers come without the `#`. `nohash off` ends it |
| `delay <ms>` | Every answer comes so much later, 0 to 60000 ms. `delay 0` ends it. A restart (`:22#`, `:31#`) sends the waiting answers at once |
| `unplug`, `replug` | The USB cable. While it is out, a TCP connection is closed at once and the pseudo terminal is gone. With 12 V the box goes on; with neither it is off, and starts again with the first of them |
| `powercut` | USB and 12 V go and come back at once: a power-on. The stored settings, loads, shorts, link faults and the input voltage stay |
| `watchdog` | The main loop hangs until the watchdog resets the box, which then runs in safe mode until `:22#` or a power-on. The time the reset takes, about 0.8 s, is left out |
| `eeprom <a\|b\|both> bad` | Damages the first, second or both copies of all stored settings. The next start sees it, and a save repairs one copy |
| `eeprom silent`, `eeprom ok` | The EEPROM does not answer, so that nothing is stored or read, or it does again |
| `ambient <t> <rh>`, `ambient none` | What the Ambient Sensor of `:90#` measures, −40 to 125 °C and 0 to 100 %, or that it is unplugged, as at the start. A change shows after 5 s of the box at most, unplugging after 15 s |
| `probe <n> <t>`, `probe <n> none` | What Dew Probe 1 to 4 measures, −40 to 125 °C, or that it is unplugged, as at the start. `:65#` shows 1 and 2 at once. On the box a probe is empty for up to 2 s after a start or after it is plugged in, and while it changes by more than 2 °C a second. 3 and 4 belong to the Extension Module, which is not simulated yet |
| `optic <channel> <kind>` | Puts the strap of Dew Channel 1 or 2 on an optic, at first as warm as the air. Dew Probe `n` then measures it, until a line `probe <n>` ends that. The strap draws the current of its kind: `bare` 580 mA, else 1500 mA |
| `inside <t> <rh>`, `inside none` | What the inside-air sensor of `:40#` measures, −40 to 125 °C and 0 to 100 %, or that it does not answer. 25 °C and 40 % at the start. A change shows after 5 s of the box at most |
| `mcu <t>` | The temperature of the MCU in `:40#`, −40 to 125 °C, 35 °C at the start |
| `hold` | The time of the box stands still. Commands are still answered, but a save (`:23#`, `:55#`) needs time. From here on only lines let it go on, by 1 ms each. `hold off` ends it |
| `wait <ms>` | Takes so long of the time of the box instead of 1 ms, 1 to 86400000 ms: the next line acts that much later, also `hold off`, and nothing ends it early |
| `time` | Prints `time <ms>` on standard output, the time of the box since the program started, which does not start again after 49.7 days as the 32 bits of the box do. All lines before it have acted then, and what the Host sent before it has reached the box when the next `time` is answered |
| `leds` | Prints the status LEDs on standard output, and from then on each change: `leds <ms> <green> <red>`, with the time of the box as in `time` and 1 for lit. `leds off` ends it |

A short that takes 12 V down (FW-10) is a flicker of 1 ms steps. Send these lines after 12 V was there for 1 s, and after `hold`, so that none comes late: `load 2 15000`, then five times `12v 0` and `12v 12000`, then `load 2 800`. Power Output 2 then latches in state 2.

An input overload (FW-13): `load 1 5400` with `:52,in.warn_ma,5000#` and `:52,in.trip_ma,5000#`. The warning comes after 0.2 s and the latch after 2.2 s, with `dew.pwm_hz` at 10. With the default limits, load all outputs and straps: `load 1 5400`, `load 2 3200`, `load 3 3200` latches at 11.8 A. A higher load latches its own output first. With a heater on, its duty falls first (FW-14): after `load 1 5000`, `load 2 3200` and `load 3 1600`, and with `dewload 1 1500` at 80 %, the input stays on and flag 2 is set.

## Optics for the automatic dew control

| Kind | What it is | Where its numbers come from |
|---|---|---|
| `bare` | The strap of the bench alone, 7 W. Reacts within seconds | Measured on 2026-12-24: 35 to 48 °C in 35 s at 100 %. The loss to the air is assumed |
| `strap` | An 18 W strap on a 100 mm lens, the probe inside the strap | Estimated, not measured |
| `lens` | The same, the probe on the lens | Estimated, not measured |
| `plate` | An 18 W strap on an 11 inch plate, the probe on it. Reacts within an hour | Estimated, not measured |

The air has the temperature of the last `ambient <t> <rh>`, 10 °C at the start, and an optic cools to 2 °C below it. The model and the reasons for its numbers are in [optic.h](optic.h). With `--speed 1000`, an hour takes 4 s on a PC that is fast enough: `ambient 8 93`, `optic 1 lens`, then `:66,1,2#`.

## Add a function

`upbox::Control` (`fw/lib/upbox_control/src/upbox/control.h`) holds the whole control layer, and both `fw/src/main.cpp` and the simulator run it. A new function puts its control code there and gets its hardware through an interface, as storage does through `EepromPort`. The simulator then needs only a simulated part for that interface, here in `fw/sim`. The rules and the commands are never written again.

## Tests

`python -m pytest fw/sim/tests` after the build, with `pyserial` and `pytest`. They include the hardware tests, except the two that compare the time of the PC with the 20 ms of FW-61.

A test must give the same result on a busy PC, so times and limits are in the time of the box: `sim = start().hold()`, then `sim.act(<lines>)`, `sim.wait(<seconds>)` and `sim.until(<condition>)`, which returns the seconds of the box it took. Do not compare the time of the PC with a limit of the box. After a command that gets no answer, call `sim.sync()` before a close, a kill or a look at the result. Ways to see what a busy PC does (#498), where `$P` is the process of the simulator:

- Too slow for `--speed`: `taskset -c 0` for the tests and for three busy loops, or stop the program with SIGSTOP for some seconds at `--speed 1000`. Before #498 it answered only after it had caught up, so commands ran into their timeout of 1 s.
- A late line: send `load 2 15000` 0.1 s before the rest of the flicker above. Without `hold` the overload lasts that much longer and latches the output.
- A late answer: `while sleep 0.03; do kill -STOP $P; sleep 0.05; kill -CONT $P; done` while `python -m pytest fw/tools/hwtest -k answers_within_20_ms` runs. The PC stood still, not the box, so the simulator suite leaves this test out.
- A Host that is gone too early: `kill -STOP $P`, send `:32#:52,box.name,Gone#:23#`, close the connection, `kill -CONT $P`. The commands arrive together with the end of the connection, and the name is not saved. A test that slept 0.02 s before the close had this on a busy PC.
- Another moment between two measurements of the input, which the box takes when its time is a multiple of 100 ms: after `hold`, send `time` and then `wait <ms>`, so that the next lines start at the millisecond you want. How busy the PC is before `hold` decides that millisecond, so a test must pass at all 100. Before #498 a `12v 0` in which a measurement fell was lost when 12 V came back 1 ms later: the flicker above counted four losses instead of five and did not latch.
