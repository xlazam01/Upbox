# Host software

Read the README of the part you change first: [protocol](protocol/README.md), [ascom-driver](ascom-driver/README.md), [control-app](control-app/README.md). The wire format is [docs/PROTOCOL.md](../docs/PROTOCOL.md), the settings are [docs/PROFILES.md](../docs/PROFILES.md).

## Build and test

From `sw/`:

```
dotnet build UpBox.sln
dotnet test protocol/dotnet/UpBox.Protocol.Tests --no-build -f net10.0
dotnet test protocol/dotnet/UpBox.Protocol.Tests --no-build -f net48
dotnet test control-app/UpBox.ControlApp.Tests --no-build
dotnet test ascom-driver/UpBox.Ascom.Tests --no-build
```

The simulator tests are **skipped, not failed**, while `UPBOX_SIM` does not hold the path of the simulator program. Set it, and look at the skipped count before you call a run green. This PC has no Windows C++ compiler: take `program.exe` from a CI run of a commit with the same `fw/` and `sw/protocol/cpp/`:

```
gh run download <run-id> -n upbox-simulator-windows -D <folder>
```

## Rules

- Test both net10.0 and net48. The library is `netstandard2.0` because the ASCOM driver needs it, and sockets and processes behave differently on net48.
- All access to the box goes through `UpBox.Protocol`. The driver and the app hold no command strings of their own.
- Control App tests: a control is in the window only after a layout. Call `UpdateLayout()` before you search for it, and wait for a result with `Rig.Until`, not for a fixed time. One search before the layout was green on the pull request and broke main (#453). Never look for a state that lasts only a moment: record the changes. A box that falls silent or drops out in a test does so when it receives the command under test, not before the click. Prove both with `await Task.Delay(3000)` at that place: the test must still pass. Several old tests failed for this (#494, #500).
- Before you open the pull request, run each test project you changed with `python sw/tools/repeat_tests.py <test project>`: five runs on one processor core. Repeat new tests 20 times together with their whole test class, not alone: one of #510 failed in 4 of 20 runs beside the others and in 0 of 24 alone. When other sessions test too, take a free core with `--first-core`.
- The whole Control App suite takes half an hour in one process, and nearly all of that is waiting. Split it: `python sw/tools/repeat_tests.py sw/control-app/UpBox.ControlApp.Tests --processes 8 --first-core 4` runs each case once per run, in 8 processes on cores 4 to 11, in about 5 minutes. A process needs about 200 MB of memory: take fewer when little is free, and leave cores for the other sessions. CI uses the same split.
- A test of a time limit drives the clock itself, as `Switching_on_into_a_short_fails_with_the_reason_whenever_it_latches` does. Prove it: hold one reading for 60 ms, and it must still pass. With the real clock, a busy PC failed two such tests (#484, #485).
- A question to the box can stay unanswered for good, be answered late, or come back garbled. When you add or repeat a question, or send a write after one, test all three for each command involved: the page and the report finish, the question is asked less and less often, and an "off" stays the last word. State a time limit only as the sum of the waits in the worst of these cases. A garbled answer let an "on" overtake a later "off" (#510); an unanswered one made the settings readout start again without end, and its stated 3 s could be 4.6 s (#515).
- What several programs, or a program and a disconnect, can do in any order gets a test that plays random orders and checks one rule on what the box received, for example "no move from before a halt after the last `:30#`". The fixed orders in the tests of #526 all passed, and both reviews found an order that broke the rule.
- Test servers listen on `127.0.0.1` and `::1` only.
- Never open a window on the desktop of this PC: it takes the keyboard while MartinLaza types. Use the headless rig in `UpBox.ControlApp.Tests`. If it must be the real app, run it, or the whole script that drives it, through `python sw/tools/offscreen.py -- <command>`; `--shot FILE.png` takes a picture. COM starts a second ASCOM driver for a program on another desktop, so programs that share one box must run in the same `offscreen.py`.
- ProgIDs, CLSIDs and switch numbers never change: programs store them.
- Do not register the ASCOM driver (`/regserver`). It needs administrator rights and changes this PC; MartinLaza does it.
- `BoxSession.cs`, `Server.cs` and the READMEs change in most pull requests. Merge `main` into your branch before you open yours.
