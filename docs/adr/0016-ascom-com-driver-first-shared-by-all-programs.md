---
status: accepted
---

# A classic ASCOM driver first, shared by all programs on the PC

ASCOM support is the UpBox ASCOM Driver: a classic COM LocalServer with Switch, ObservingConditions, Focuser, Rotator and CoverCalibrator devices. One driver process owns the serial port, and NINA, Polaris and the Control App use the box through it at the same time. Alpaca comes after v1. This changes the ASCOM and Control App parts of [ADR 0002](0002-alpaca-server-native-indi-and-direct-control-app.md); the native INDI driver stays.

MartinLaza decided this on 2026-12-22 in [#315](https://github.com/xlazam01/Upbox/issues/315). AstroUniBoard already works this way: its driver shares one connection between several COM clients, including a debug app. ADR 0002 rejected COM because it saw no way to share the port, which that driver disproves.

## Considered Options

- **Alpaca server without a COM driver (ADR 0002)**: the direction ASCOM recommends, but it needs a network server, an autostart and a web page for homing and faults, and the Control App could not run beside NINA.
- **COM and Alpaca together in v1**: two interfaces to build and test before the first night.

## Consequences

- The Control App has two ways to a box: through the driver on Windows, and over USB directly on Linux, without the driver, and for firmware updates.
- The driver needs .NET Framework 4.8 and ASCOM Platform 7. The Control App runs on .NET 10, so the shared .NET library targets `netstandard2.0`.
- Code of the AstroUniBoard driver can be reused.
- The driver accepts settings and raw commands, because only programs on the same PC reach it. It refuses a raw command that switches a protected output off, and the start of a firmware update. Alpaca will offer no maintenance, because it has no login.
- The driver works with one box per PC. Several boxes on one PC come with Alpaca.
- ConformU needs Windows with the ASCOM Platform, so it does not run in the Linux CI.
- The driver is in `sw/ascom-driver`. It replaced the empty skeleton of the old design in `sw/server` (#321).
