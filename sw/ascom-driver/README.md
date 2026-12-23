# UpBox ASCOM Driver

A classic ASCOM driver (COM LocalServer) that gives ASCOM programs such as NINA the functions of an UpBox. One driver process owns the serial port and all programs share it ([ADR 0016](../../docs/adr/0016-ascom-com-driver-first-shared-by-all-programs.md)). It needs Windows, .NET Framework 4.8 and ASCOM Platform 7.

- `UpBox.Ascom/`: the driver, `UpBox.Ascom.Server.exe`. It talks to the box only through [`UpBox.Protocol`](../protocol/).
- `UpBox.Ascom.Tests/`: tests of the devices without COM. They run on any Windows PC, also without the ASCOM Platform.
- `tools/`: checks of the registered driver.
- `conformance/`: ConformU reports.

GPL-3.0-or-later. The LocalServer is adapted from the [AstroUniBoard](https://github.com/xlazam01/AstroUniBoard) driver, also GPL-3.0.

## Devices

| ProgID | Interface | CLSID |
|---|---|---|
| `ASCOM.UpBox.Switch` | ISwitchV3 | `b50afeb6-22f0-4f5d-a148-e8c30afaddc1` |
| `ASCOM.UpBox.ObservingConditions` | IObservingConditionsV2 | `3fe34c69-25d7-483f-9983-4c80cb294f32` |
| `ASCOM.UpBox.Focuser` | IFocuserV4 | `c4966dc2-9878-485d-9c7c-5552b3c1cc5e` |
| `ASCOM.UpBox.Focuser2` | IFocuserV4 | `af179f8a-3007-40dc-be7e-1edc2d52a640` |
| `ASCOM.UpBox.Rotator` | IRotatorV4 | `8b911407-c1fa-4a93-88a0-646c81161773` |
| `ASCOM.UpBox.CoverCalibrator` | ICoverCalibratorV2 | `cdf4110e-2f18-4364-bc49-b2a07d68b433` |

They are in `Devices.cs` and never change, because programs store them.

**Only the Switch works so far.** The others are registered, but connecting one always fails with the reason, so that none of them looks as if it worked:

| Device | Not fitted when | Fitted: "This version of the driver cannot ... yet", until |
|---|---|---|
| ObservingConditions | - | #294 |
| Focuser | `mot.1.fitted` = 0 | #370 |
| Focuser2 | `mot.2.fitted` = 0, or `mot.2.role` = 1 | #370 |
| Rotator | `mot.3.fitted` = 0, and `mot.2.fitted` = 0 or `mot.2.role` = 0. Also `mot.3.fitted` = 1 without an Extension Module | #372 |
| CoverCalibrator | `fp.fitted` = 0 | #296 |

The settings are read from the box at each connecting. All members other than the general ones throw `NotConnectedException`.

### Switch

One on/off switch per Power Output. Switch 0 is Power Output 1, the Host Output, and the numbers never change.

| Member | Meaning |
|---|---|
| `GetSwitchName` | `po.n.name` from the box, or "Host Output" / "Power Output n" while it is empty. It cannot be set here |
| `CanWrite`, `CanAsync` | false for a protected output (`po.n.protect`), and while the protection is not known |
| `GetSwitch` | true while the output has power. False too after a fault and without 12 V |
| `SetSwitch`, `SetSwitchValue` | return when the box has switched and the new state is read back |
| `SetAsync`, `SetAsyncValue` | the same, without waiting. `StateChangeComplete` reports the end or throws the error |
| `CancelAsync`, `SetSwitchName`, writing a protected output | `MethodNotImplementedException` |
| Refused by the box (`ERR,18`, `19`, `21`) | `InvalidOperationException` with the reason |
| `Action`, `CommandString`, `CommandBlind`, `CommandBool` | not implemented yet (#417) |

A changed name or protection shows up within about a second, also while connected. The driver has no way to force a protected output off.

## Several programs at once

Windows starts one driver process for all programs, 32-bit and 64-bit, and all their devices share one connection to the box.

| When | What happens |
|---|---|
| The first device connects | The port is opened. `Connect()` returns at once and `Connecting` tells when it is done, `Connected = true` waits |
| One program disconnects | Nothing changes for the others |
| The last device disconnects | The port is free when `Disconnect()` returns, within 5 s even if the box has stopped answering |
| A program ends or crashes without disconnecting | The driver watches the process that connected a device, and drops the device when it ends |
| No program has a device any more | The process ends after about 5 s |
| The box is unplugged or stops answering | `Connected` is false in all programs, and everything else throws `NotConnectedException` |
| It is back | `Connected` is true again in all programs, without connecting again |
| A command was interrupted by the loss | It is reported as an error. No command is ever sent again by the driver, so read the state before you repeat it |
| A program connects again during the loss | It waits for the box, and fails after 10 s if the box stays away |

## Setup dialog

The setup button of any UpBox device opens it, also while other programs are connected.

![Setup dialog](docs/setup.png)

| Part | Meaning |
|---|---|
| UpBox | The boxes on USB by serial number, and the remembered one also while it is not plugged in. *Use this box* remembers it and connects to it at once. *The first UpBox found on USB* forgets the remembered one. Neither is possible while a program is connected |
| State, Faults, Firmware | What the box reports, about once a second. Everything that changes the box is done in the Control App |
| Log | The end of the log file |
| Open Control App | Starts `UpBox.ControlApp.exe` from the folder of the driver with the same box, and closes the dialog. Until #418 the Control App opens the USB port itself, so it connects only when no program is connected |

The dialog uses the shared connection, and opens the port if no program has. So the port is free only when the last program has disconnected and the dialog is closed. It changes nothing in the box.

## Which box

The first UpBox that a device connects to is remembered by its serial number, and from then on the driver uses only that one, on any USB port and with any Rig Profile. If it is not there, connecting fails after 10 s with its serial number and those of the devices with the same USB ID that are plugged in instead. They are not opened.

To change to another box, disconnect all UpBox devices and choose it in the setup dialog.

The serial number is the value `BoxSerial` of `ASCOM.UpBox.Switch` in the ASCOM Profile, shared by all devices. `/unregserver` removes it.

For developers, the value `SimulatorAddress` of `ASCOM.UpBox.Switch` in the ASCOM Profile, for example `tcp://127.0.0.1:8732`, makes the driver use the [simulator](../../fw/sim/README.md) and no USB port. It is read when the first program connects. A simulator is never remembered as the box.

## Register

Build it, then:

```
UpBox.Ascom.Server.exe /regserver
UpBox.Ascom.Server.exe /unregserver
```

Both ask for administrator rights. `/regserver` writes, and `/unregserver` removes:

- in `HKLM\SOFTWARE\Classes`, for 32-bit and 64-bit programs: the ProgID and `CLSID\{...}` of each device in the table above, `AppID\{F3850973-AC82-4C10-8359-AE3D4E8AF8FA}` and `AppID\UpBox.Ascom.Server.exe`
- in the ASCOM Profile: each ProgID under the drivers of its type

The registration holds the path of the program, so register again after moving it. The log is `%LOCALAPPDATA%\UpBox\ascom-driver.log`.

## Check

```
dotnet test sw/ascom-driver/UpBox.Ascom.Tests
```

With the driver registered:

- `tools/check-simulator.ps1 -Simulator <program>` uses all devices through COM against the simulator. Run it with the 32-bit PowerShell (`C:\Windows\SysWOW64\WindowsPowerShell\v1.0\powershell.exe`) too.
- `tools/check-sharing.ps1 -Simulator <program>` runs a 32-bit and a 64-bit program at the same time, with a loss of the box and a program that crashes. With `-Box` it asks you to unplug a real box instead and switches nothing.
- `tools/check-box.ps1` checks with a real box that it is remembered and found again, and that no other one is used. It switches nothing.
- `tools/registry-snapshot.ps1 <file>` before `/regserver` and after `/unregserver` shows whether anything stays behind.
