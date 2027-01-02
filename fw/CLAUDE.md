# Firmware

The requirements are in [REQ-FW](../docs/requirements/REQ-FW-firmware.md), the commands in [PROTOCOL](../docs/PROTOCOL.md), the settings in [PROFILES](../docs/PROFILES.md). Tools and flashing: [tools/README.md](tools/README.md). Simulator: [sim/README.md](sim/README.md).

## Where code goes

- `lib/upbox_control/`: all control logic, free of hardware. The firmware and the simulator both run it, so a new function goes here with an interface for its hardware.
- `src/drivers/`, `src/platform/`: the STM32 side of those interfaces. `src/main.cpp` only connects them.
- `sim/`: the simulated side of the same interfaces. A new interface needs its simulated part in the same pull request, with the times and levels measured on the real part. If nobody has measured them, ask for the measurement first: the simulated fan started at once, the real one needs up to 5 s after a dropout, and only the bench showed the false alarm (#496).
- `../sw/protocol/cpp/`: framing and error codes, shared with the INDI driver, MIT licence.
- `include/`, `pinmap/`: generated from the CubeMX `.ioc`; never edit the pins by hand (ADR 0009).
- `bringup/`: bench firmware, not the product.

## Build and test

PlatformIO is not on the PATH: use `~/.platformio/penv/Scripts/pio.exe`.

```
pio run -d fw -e g0b1 -e g0b0
python fw/tools/check_settings.py
pio test -d fw -e native
pio run -d fw -e sim
python -m pytest fw/sim/tests
```

The last three need `g++`, which Windows on this PC does not have. Use WSL, or push and let CI run them. A run that could not start is not a pass.

## Rules

- Nothing blocks the main loop, and `:60#` answers within 20 ms.
- C++17 without exceptions, no allocation after the start, and none in an interrupt.
- Integer arithmetic: write the largest intermediate value of every product as a comment or a test. Raw ADC times microvolts passed 32 bits once, and only the load test showed it (#322).
- Every conversion and state change has a unit test in `test/`, with zero, full range and the fault value.
- An output comes on only by command, at a start that finds it on (at a power-on by `boot`, the Host Output always; after a reset only if it was on before), or by a retry it still has. Clear what you measured while it was on (counters, timers, samples) when it leaves "on". Fault latches and used retries stay until `:62` or a power-on (FW-12); settle at the trip whether a retry follows. Test each new state with an old value left from before, and add it to `test_an_output_never_comes_on_by_itself`, which alone does not find it. Two reviews of #455 found an output that switched itself on.
- Test every output with 12 V going away and coming back while it is on, for 5 ms to 2 s: no false fault, no used retry. The Light Output (#491) and the Fan Output (#496) both reported a fault that was only a dropout. When you change a protection that `main` has already, also run the old and the new class side by side on the same random loads, dropouts and changes of settings, before the pull request: every difference must be one you want. The new trip rule of #512 brought the false fault back, although this line was here.
- An event can come at any instant, also between two transfers to a chip, in the millisecond after the last step, or while a fault is being cleared. List the events that can hit your change (loss of 12 V from 1 ms, a chip reset, a watchdog reset, a halt, on, off and clear of each channel) and sweep each one over every millisecond and every transfer of each sequence, and then two of them in every order, also two commands in one packet (#538), before the pull request. Check a rule after each step, for example "a trusted position is right" or "no channel goes up by itself". The first reviews of #523, #525, #527 and #528 all found a missed instant or order.
- Write PROTOCOL as one rule that is true in every case ("a position survives a restart only once it is stored"), not as a list of rare faults: each list in #530 and #542 left a case out. Put in a number only if a user or a program acts on it; the others belong in the test. An "up to", "only", "never" or number that has to stay is the worst case of the sweep above, in the simulator, at the lowest and the highest value of each setting it depends on (most false numbers of #566 were at 1 microstep or at high `speed` and `accel`), also with a save running, a long loss of 12 V, a silent chip or EEPROM and every kind of restart, and it names the setting it holds for. Name the test of each such sentence in the pull request. Then search PROTOCOL, REQ-FW and the texts of the app for every older sentence about the same state, because your change can make it false: one on restarts did that twice in #542.
- Flash limit 230 KB, static RAM 100 KB; put both numbers in the pull request.
- A setting is changed in `settings_table.inc` and `docs/PROFILES.md` together.
- A new command, or a new field in an answer, gets its name in `sw/protocol/dotnet/UpBox.Protocol/CommandInfo.cs` in the same pull request. Without it `ConsoleTests.Every_command_can_be_sent_to_the_firmware` fails in CI: three red runs of #527.
- The prototype is one box shared by all sessions. Ask MartinLaza before you open its COM port or flash it; a builder started by the conductor asks the conductor instead.
- `main.cpp`, `session.cpp`, `test_control.cpp`, `test_simulator.py` and PROTOCOL change in nearly every firmware pull request, so firmware issues are built one after another.
