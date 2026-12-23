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

## Which box

The first UpBox found on USB. There is no setup dialog yet (#360, #364).

For developers, the value `SimulatorAddress` of `ASCOM.UpBox.Switch` in the ASCOM Profile, for example `tcp://127.0.0.1:8732`, makes the driver use the [simulator](../../fw/sim/README.md) and no USB port. It is read when the first program connects.

## Register

Build it, then:

```
UpBox.Ascom.Server.exe /regserver
UpBox.Ascom.Server.exe /unregserver
```

Both ask for administrator rights. `/regserver` writes, and `/unregserver` removes:

- in `HKLM\SOFTWARE\Classes`, for 32-bit and 64-bit programs: `ASCOM.UpBox.Switch`, `CLSID\{B50AFEB6-22F0-4F5D-A148-E8C30AFADDC1}`, `AppID\{F3850973-AC82-4C10-8359-AE3D4E8AF8FA}` and `AppID\UpBox.Ascom.Server.exe`
- in the ASCOM Profile: `ASCOM.UpBox.Switch` under the Switch drivers

The registration holds the path of the program, so register again after moving it. The log is `%LOCALAPPDATA%\UpBox\ascom-driver.log`.

## Check

```
dotnet test sw/ascom-driver/UpBox.Ascom.Tests
```

With the driver registered:

- `tools/check-simulator.ps1 -Simulator <program>` uses it through COM against the simulator.
- `tools/registry-snapshot.ps1 <file>` before `/regserver` and after `/unregserver` shows whether anything stays behind.
