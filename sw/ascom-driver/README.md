# UpBox ASCOM Driver

A classic ASCOM driver (COM LocalServer) that gives ASCOM programs such as NINA the functions of an UpBox. One driver process owns the serial port and all programs share it ([ADR 0016](../../docs/adr/0016-ascom-com-driver-first-shared-by-all-programs.md)). It needs Windows, .NET Framework 4.8 and ASCOM Platform 7.

- `UpBox.Ascom/`: the driver, `UpBox.Ascom.Server.exe`. It talks to the box only through [`UpBox.Protocol`](../protocol/).
- `UpBox.Ascom.Tests/`: tests of the devices without COM. They run on any Windows PC, also without the ASCOM Platform.
- `tools/`: checks of the registered driver.
- `conformance/`: ConformU reports, see [ConformU](#conformu).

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

**The Switch and ObservingConditions work so far.** The others are registered, but connecting one always fails with the reason, so that none of them looks as if it worked:

| Device | Not fitted when | Fitted: "This version of the driver cannot ... yet", until |
|---|---|---|
| Focuser | `mot.1.fitted` = 0 | #370 |
| Focuser2 | `mot.2.fitted` = 0, or `mot.2.role` = 1 | #370 |
| Rotator | `mot.3.fitted` = 0, and `mot.2.fitted` = 0 or `mot.2.role` = 0. Also `mot.3.fitted` = 1 without an Extension Module | #372 |
| CoverCalibrator | `fp.fitted` = 0 | #296 |

The settings are read from the box at each connecting. All members other than the general ones throw `NotConnectedException`.

### Switch

One on/off switch per Power Output, level and automatic mode of the Dew Channels, and the readings of the box. The numbers never change, because programs store them. The whole table is in [#293](https://github.com/xlazam01/Upbox/issues/293).

| Number | Switch | Range | Access |
|---|---|---|---|
| 0, 1, 2 | Power Output 1 (the Host Output), 2, 3 | 0 or 1 | write, unless protected. In safe mode every write is refused |
| 3, 4 | Level of Dew Channel 1, 2 | 0 to 100 %, step 1 % | write |
| 5, 6 | Automatic mode of Dew Channel 1, 2 | 0 or 1 | write |
| 7, 8, 9 | Input voltage, current, power | -1 to 50 V, 40 A, 2000 W, step 0.01 V, 0.01 A, 0.1 W | read |
| 10, 11, 12 | Current of Power Output 1, 2, 3 | -1 to 40 A, step 0.01 A | read |
| 13, 14 | Current of Dew Channel 1, 2 | -1 to 40 A, step 0.01 A | read |
| 15, 16 | Dew Probe 1, 2 | -100 to 150 °C, step 0.1 °C | read |
| 17 | Inside temperature: the air in the box | -100 to 150 °C, step 0.1 °C | read |
| 18 | Latched faults: how many the box reports | -1 to 32 | read |
| 19 | Dew heating reduced: 1 while the box heats less than wanted, to protect its input, otherwise 0. With older firmware always 0 | -1 to 1 | read |
| 20, 21, 22 | Air temperature, humidity, dew point of the Ambient Sensor | -100 to 150 °C, -1 to 100 %, -100 to 150 °C, step 0.1 | read |

NINA's *Set Switch Value* stores the place in the list of the writable switches, not the number. The Dew Channels come after the Power Outputs and are always writable, so they move no place. Changing the protection of a Power Output does: a stored "1" for an output can then go to a Dew Channel. Look through the sequences after such a change.

**The readings** come from the polls of `:33#`, `:40#`, `:60#`, `:63#`, `:65#` and `:90#`, about once a second:

| When | Reading |
|---|---|
| The box knows the value | the value, rounded to its step |
| A temperature or the dew point is not known: no probe, no sensor, or no valid reading | -100 |
| Any other value is not known, for example the humidity without a sensor, or the current of an output that is on but not measured | -1 |
| Current of an output or a Dew Channel that is off, latched or without 12 V | 0 |

- An unknown value is the minimum of the range, because ASCOM has no "no value" for a switch. An error would leave the last value standing in NINA. Take care in a sequence: -100 °C is also "below 0 °C".
- The current of a Dew Channel is the one while its strap is switched through, not the mean over its duty. The input current has the mean.
- The input power is the input voltage times the input current.
- The name of a current is that of the output (`po.n.name`) or Dew Channel (`dew.n.name`) with "current", for example "Camera current". The description has the unit and the meaning of -1 or -100, because NINA shows no unit.
- `GetSwitch` is true above 0. Of a temperature it is true while the value is known.
- *Latched faults* counts the fault bits that the firmware reports in `:33#`, one for each. One case counts once: current from a motor comes as the motor supply fault (bit 8) and "current flowed back" (bit 18) at the same moment. The Control App names them, and shows these two as one row as well.

The members, for a Power Output if not said otherwise:

| Member | Meaning |
|---|---|
| `GetSwitchName` | `po.n.name` from the box, or "Host Output" / "Power Output n" while it is empty. It cannot be set here |
| `CanWrite`, `CanAsync` | false for a reading, for a protected output (`po.n.protect`), and while the protection is not known. In safe mode it follows the default protection, see [Safe mode](#safe-mode) |
| `GetSwitchDescription` | "Power Output n", why it is latched off if it is (without 12 V only that a fault has switched it off), and why it cannot be switched here if so |
| `GetSwitch` | true while the output has power. False too after a fault and without 12 V |
| `SetSwitch`, `SetSwitchValue` | return when the box has switched and the new state is read back. Switching on also waits until the output has stayed on for 0.25 s, see below |
| `SetAsync`, `SetAsyncValue` | the same, without waiting. `StateChangeComplete` reports the end or throws the error |
| `DeviceState` | State and value of all switches, and `TimeStamp`, the local time of the last answer to `:60#` |
| `CancelAsync` | ends the waiting for an asynchronous change, not the change: the box still carries out what it was told, and the switch shows what the box does. `StateChangeComplete` then throws `OperationCancelledException` until the next asynchronous change of this switch. If no change is running, or the switch is read-only, `CancelAsync` does nothing |
| `SetSwitchName`, writing a protected output or a reading | `MethodNotImplementedException` |
| Writing a Power Output in safe mode | `InvalidOperationException` with the reason, or `MethodNotImplementedException` with the same text if `CanWrite` is false |
| Writing a Power Output while the box has not told within 3 s whether it may be switched | `DriverException` |
| Refused by the box (`ERR,18`, `19`, `21`) | `InvalidOperationException` with the reason |

**A latched output.** After a short circuit or an overload the box switches the output off and keeps it off:

- It reads off within about a second, and its description says why.
- Switching it on clears the fault and switches the output on. NINA cannot send "off" to a switch that already reads off, so "on" has to be enough.
- Switching it off clears the fault too, and the output stays off.
- If the cause is still there, the output trips again: switching on then fails with an `InvalidOperationException` that gives the reason. The driver does not try again by itself. A sequence can therefore also switch into a short. An overload can trip later than the switching on ends: then the output reads off, with the reason in its description.
- A protected output cannot be switched here, so its fault is cleared with the action [`UpBox:ClearFaults`](#actions-and-raw-commands), which clears those of the other outputs too.

**Dew Channels.** The names are those of `dew.n.name`, or "Dew 1" and "Dew 2", and for the automatic mode the same with "automatic".

| Write | What the box does |
|---|---|
| Level 1 to 100 | Heats with this level, and ends automatic mode. A value between two steps goes to the nearest |
| Level 0 | Switches the channel off, also out of automatic mode and without 12 V. The manual level is 0 afterwards |
| Automatic = 1 | Starts automatic mode, also without a Dew Probe or Ambient Sensor. The box then heats as described in [REQ-FW](../../docs/requirements/REQ-FW-firmware.md), without the Ambient Sensor with `dew.n.fallback` |
| Automatic = 0 | Returns to the last manual level, whichever program set it. A channel that is off or in manual mode stays as it is. To switch off, write level 0 |
| `SetSwitch(true)` on a level | 100 %, as ASCOM demands. NINA does not use it |

- The box keeps the last manual level, and the driver never sends one of its own. So neither a pause nor the level of the control can become the manual level. If nobody has set one since the box got power, it is `dew.n.manual`, by default 0 %. It is that too after a restart of the box in automatic mode.
- The driver sends nothing again after a restart or a loss of the connection. The switches then show what the box does.

| Reading | When |
|---|---|
| The level that was set | in manual mode, also while the box pauses the heating for a moment, and also if `dew.n.max` allows less or the box reduces the heating to protect its input (switch 19 is then 1). NINA waits for the value that it has set, and would report an error otherwise. The Control App shows the applied level, and the log file has the limit |
| The level that the box applies now | in automatic mode and in safe mode. With firmware that does not tell the manual level, also in manual mode until the driver has seen it. In a pause it is 0 |
| 0 | off, after a fault, without 12 V, or with firmware without Dew Channels |

The automatic switch shows the mode, also without 12 V.

- Writing a level or automatic = 1 returns when the channel has heated for 0.25 s, or in automatic mode is at 0 %. With `dew.pwm_hz` of 6 or less it is one period and 0.1 s, so 1.1 s at 1 Hz: the box tells the current from before until the next pulse, and only that one shows a short. It watches for a short like a Power Output, see below. So does automatic = 0 when it ends automatic mode, because the channel then heats with the manual level. It returns at once if that level is 0. If the level is not known, which happens only with older firmware, and the channel stays at 0 %, it returns after 5 s without an error. While the box reduces the heating, writing does not wait for the set level.
- A latched Dew Channel reads 0 in both switches, and their descriptions say why. Writing a level or automatic = 1 clears the fault and heats again, level 0 clears it and leaves the channel off. If the cause is still there, writing fails with the reason. In automatic mode at 0 % a short shows only later, when the channel heats: then it reads off.
- Without 12 V, writing anything but level 0 or automatic = 0 on a channel that is not in automatic mode is an `InvalidOperationException`.
- A channel that does not heat steadily within 5 s is an error, and the setting stays. One reason is safe mode, in which the box allows no more than the level before the restart, also if that is 0. Another is a long pause.

**Switching on into a short.** A short can take 12 V away from the whole box, for up to 0.42 s at a time, before the box latches the output. That took up to 2.7 s on a small supply ([#469](https://github.com/xlazam01/Upbox/issues/469)). So switching on watches the output, while other programs and commands go on:

| What the output does | Switching on |
|---|---|
| Stays on for 0.25 s | is done |
| Latches | fails with the reason |
| Loses 12 V, then stays on for 1 s | is done |
| The connection is lost or the box restarts meanwhile | fails with a `NotConnectedException`, also if the box is back at once |
| Loses 12 V, and is neither latched nor steady after 5 s | fails and says that 12 V is not steady. The output stays switched on |

`UpBox:Log` shows this as polls of `:60#`, one after the other.

A changed name or protection shows up within about a second, also while connected. A protected output goes off only with the action [`UpBox:ForceOutputOff`](#actions-and-raw-commands).

#### Safe mode

After a watchdog reset the box runs without its stored settings ([FW-05](../../docs/requirements/REQ-FW-firmware.md)). It then answers the default protection, which is 0 for Power Output 2 and 3, also if you have protected them. So the driver lets no program write a Power Output in safe mode ([#540](https://github.com/xlazam01/Upbox/issues/540)). The Dew Channels stay writable.

| When | What the driver does |
|---|---|
| The box is in safe mode | Writing a Power Output fails with the reason, and nothing is sent. `CanWrite` is what the box answers then: by default false for the Host Output and true for Power Output 2 and 3 |
| The box was identified again, which it needs after each restart | A write is sent only when the box has answered both that it is not in safe mode and that the output is not protected. The write waits up to 3 s for these answers, and so do the description and, for the protection, `CanWrite`. They ask nothing themselves. Commands of other programs can wait behind a write for that time, but not a halt |
| An answer stays away or cannot be read | Writing the output waits for up to 3 s and then fails, until both answers are there |
| A write waits when the box restarts | It is not sent before both answers of the restarted box are there, and then only if they allow it |
| The box has restarted, and the write is the first command that meets it | The box refuses it with `ERR,16`, because it was not identified. It is an error, and is not sent again |
| Safe mode ends, with `:22#` or a power-on | The stored protection counts again, without a new connection |

- The numbers of the switches stay the same. **NINA asks for `CanWrite` only when it connects**, and a sequence stores the place in the list of writable switches. With the default protection this list is the same in safe mode.
- **If you have changed the protection of an output, do not start a sequence after NINA has connected in safe mode.** The list is then another one, and a stored place can reach another switch: with the Host Output not protected, "Power Output 3 off" sets Dew Channel 1 to 0 %. Restart the box, and connect NINA again.
- If safe mode begins while NINA is connected, its list stays as it is, and switching a Power Output fails with the reason.
- `UpBox:ForceOutputOff` and raw commands work in safe mode as before. The Control App uses them, and asks before each switching off.

### ObservingConditions

The weather device: temperature, humidity and dew point from the Ambient Sensor. It connects also without a sensor, and stays connected when the sensor is unplugged.

| Member | Meaning |
|---|---|
| `Temperature`, `Humidity`, `DewPoint` | The last answer to `:90#`, in °C, % and °C, in steps of 0.1. Without a valid reading `ValueNotSetException`, and NINA then shows nothing. Any other error would leave the last value standing in NINA |
| `AveragePeriod` | 0. Any other value is an `InvalidValueException` |
| `Refresh` | Asks `:90#` once and returns when the answer is there. That there is no sensor is no error. If the box does not answer, it is a `DriverException` after about 1 s. If the connection is lost meanwhile, it is a `NotConnectedException`, which is a `DriverException` too |
| `SensorDescription` | For the three values, also without connecting |
| `TimeSinceLastUpdate` | Seconds since the box gave this value last, also after the sensor was unplugged. With an empty name, the newest of the three. -1 if there was none since the driver opened the port |
| `DeviceState` | Those of the three values that are valid, and `TimeStamp`, the local time of the last answer to `:90#`. Empty, also without `TimeStamp`, if none is valid |
| The other sensor properties, and their `SensorDescription` and `TimeSinceLastUpdate` | `PropertyNotImplementedException`, `MethodNotImplementedException` |

- The box measures every 5 s, and `Refresh` does not make it measure. After the sensor is unplugged, the box gives the last value for up to 15 s more.
- The switches 20 to 22 show the same values, but -100 or -1 instead of nothing.
- The air inside the box is only in switch 17, never here.
- With firmware that does not know `:90#`, connecting fails and says so.

### Notifications

NINA writes the reason of a fault only to its log. So the driver shows a Windows notification when a fault switches a Power Output off while a program is connected, also if nobody clicked anything:

> **UpBox**: Power Output 2 (Camera) was switched off by too much current, an overload or a short circuit. Remove the cause, then switch it on again, which clears the fault.

| When | Notification |
|---|---|
| An output trips | One, within about a second, however many programs are connected. Several outputs give one each |
| It stays latched, also through a loss of the box | No other one |
| It is switched on again and trips | A new one each time |
| The box itself tries again (`po.n.retry`) and it trips | Perhaps a new one. The first trip is always told, but after a hard short the output is on for only about 0.1 s in a retry, and the driver asks once a second |
| It was latched already when the first program connected | None. The description of the switch tells it |
| Only the setup dialog is open | None. The dialog shows the faults |
| The output is protected or is Power Output 4, the box is in safe mode, or it was just identified again | It names the page Power of the Control App, because the output cannot be switched here: `Clear fault` there leaves the output off, then `On` switches it on |
| Switching on fails for another reason, such as no or unsteady 12 V | None. The error goes to the program |

- Dew Channels, the light, the fan and the input give no notification.
- It does not take the keyboard. Windows decides how long it shows, whether it makes a sound, and whether it only goes to the notification list, for example with "Do not disturb". If notifications are switched off in Windows, everything else works as before.
- The first one puts a warning icon next to the clock. Clicking it does nothing. It goes away when the driver ends, about 5 s after the last program has let go of its devices.
- The same text is in the log file, after "Fault:".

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

## Actions and raw commands

Every UpBox device has them, whichever one a program is connected to. They are the contract with the Control App ([#418](https://github.com/xlazam01/Upbox/issues/418)), and a sequence in NINA can use them too. Names and fields are only added, never changed.

### CommandString

`CommandString(":61,2,1#", raw)` sends one command of the [protocol](../../docs/PROTOCOL.md) and returns the answer without its `#`. `raw` makes no difference. `CommandBlind` and `CommandBool` are not implemented.

| Error | When |
|---|---|
| `InvalidValueException` | not one complete command, or `ERR,7` |
| `InvalidOperationException` | refused by the driver (below), or `ERR,8`, `9`, `12`, `17`, `18`, `19`, `21`, `23` |
| `ValueNotSetException` | `ERR,14` |
| `NotConnectedException` | not connected, or the connection was lost |
| `DriverException` | any other error of the box, or no answer |

**Three raw commands are refused and never reach the box**, in `CommandString` and in the actions:

| Command | Instead |
|---|---|
| `:31#`, firmware update | Disconnect all programs. The Control App then updates over USB |
| `:61,n,0,F#`, force an output off, also if it is not protected | The Control App, which asks first and uses `UpBox:ForceOutputOff`. For an output that is not protected: `:61,n,0#` |
| `:54`, begin to load a Rig Profile, as a single command | The whole load, from `:54` to `:55`, in one `UpBox:RawSequence`. Only there `:54` is allowed |

`:61,n,0#` without `F` goes to the box, which itself refuses it for a protected output (`ERR,18`). In safe mode the box knows only the default protection, so it then switches off Power Output 2 and 3 also if you have protected them.

A setting changed with `:52` works for all programs. The names and the protection of the outputs show up in them within about a second. A changed setting is not saved until `:23#`.

### Actions

| Action | Parameter | Returns |
|---|---|---|
| `UpBox:Snapshot` | - | The state of the connection and the last readings, see below |
| `UpBox:Log` | the last `seq` you have, or empty | What went to the box after that, from all programs, see below |
| `UpBox:HaltAll` | - | A result with `halts`, see below. `:30#`, at once. Moves that still wait are dropped |
| `UpBox:ClearFaults` | - | A result. Reads `:33#`, then clears the sticky error and the latched Power Outputs and Dew Channels, which stay off. Clear any other fault with its own raw command, because that can put power back on |
| `UpBox:SetSetting` | `key,value` | A result with `keyAtFault` instead of `answer`: the setting to correct, or null |
| `UpBox:Raw` | one command, and in a second line the `halts` you knew when the user asked for it, if you want | A result |
| `UpBox:RawSequence` | commands, one per line | A list of results. It ends with the first command that is not done, and leaves no Rig Profile load open. If the driver refuses one of them, it sends none and returns only that result |
| `UpBox:ForceOutputOff` | `1` to `4` | A result. Switches a Power Output off even if it is protected, at once and again after what was waiting, see below. **Ask the user first**: output 1 can be the supply of this computer |

- `UpBox:Snapshot` and `UpBox:Log` also work without connecting, and then open no port. The others throw `NotConnectedException` while the device or the box is not connected.
- A wrong parameter of `Log`, `SetSetting`, `RawSequence` or `ForceOutputOff` throws `InvalidValueException`, an unknown action `ActionNotImplementedException`. Everything else that goes wrong is in the result.
- **Load a Rig Profile with one `UpBox:RawSequence`** from `:54` to `:55`. While a load is open, the box puts every `:52` into it, so `:52` of another program must not come in between. The driver holds raw commands and `UpBox:SetSetting` of other programs back until the sequence has ended. If a sequence with `:54` ends without a successful `:55`, the driver drops the load with `:56#` before it lets them go on, and the settings that run now stay. This `:56#` is in the log, but not in the results. If it fails while the box is connected, the `message` of the last result says so, or its own result follows if all commands were done. So put the whole load into one sequence, and start again from `:54` after an error. `:58#` then still names the setting at fault, until the next `:52`.
- A sequence also ends, with `NotSent`, when the box may have restarted after its `:54`. The load is gone then, and the next `:52` would change the settings that run now.
- A single `:54` is refused, because nobody would close its load: `:52` and `UpBox:SetSetting` of every program would go into it, answer `OK` and change nothing.
- **Order.** Raw commands, sequences, `UpBox:SetSetting` and writes to the switches go to the box in the order in which they came, each one as a whole. So switching an output or a Dew Channel waits for a `UpBox:RawSequence` of another program that is on its way: 3.7 s for one of 200 commands.
- **A halt wins over every move that was asked for before it.** `UpBox:HaltAll` and a single `:30#` through `UpBox:Raw` or `CommandString` are the same. `:30#` goes to the box right after the one command that is on its way, also into the middle of a sequence.
  - A move of any program that was asked for before and still waits is not sent. Its result is `NotSent` with a `message` that says so, and `CommandString` throws `DriverException` with it. A sequence ends at its first dropped move; its other commands before that go on, so a Rig Profile load is still completed. A `:30#` inside a sequence stops only what came before it.
  - Moves are `:71`, `:72`, `:75`, `:81`, `:84,1` and every command that the driver does not know. Outputs, Dew Channels and the light are not moves: they stay as they are, and such commands still go to the box.
  - A move that is asked for after the halt goes to the box after it.
  - A program that lets a move wait in a queue of its own passes the count `halts` with it: the last one that it had when the user asked for the move, read while no halt of its own was on its way, plus one for each halt of its own since then. Do not take a count that came after the user asked: a later halt of another program can be in it. The driver then sees that another program has halted since, and does not send it. Up to the next snapshot this also stops a move that was asked for just after that halt. The Control App does this.
  - `:30#` is not sent again after the commands that were waiting, because none of them is a move any more (MartinLaza, 2026-12-28, [#514](https://github.com/xlazam01/Upbox/issues/514#issuecomment-8163313937): "Good for both"). The action does not wait for a sequence. Halts that wait at the same time go to the box as one, and all get its result.
  - If the answer to an earlier command is missing or the box has restarted, `:30#` can go to the box twice. If the connection is lost before the answer, the result is `Unknown`, or `NotSent` if it never went out: nobody has confirmed the halt then, and it is not repeated after the reconnection. Moves that waited when the connection was lost are not sent later either.
- **`UpBox:ForceOutputOff` wins over commands that are still waiting.** Its command goes to the box at once, also into the middle of a sequence. If commands were on their way or waiting at that moment, it goes there once more after all of them, the rest of a sequence included. So an output can come on briefly before the second command. An "on" that is asked for later comes after both.
  - The action returns after the second command. It waits for what came before it: 3.7 s for a sequence of 200 commands. There is no fixed limit, because a sequence can have any length, but a command without an answer ends its sequence after 1 to 3 s.
  - The result is that of the second command. If that one fails, the action does not report `Done`, and `message` says that the first one was done. If the connection was lost before it, `outcome` is `Unknown`: read the state.
- `UpBox:ClearFaults` does not wait and is sent once. It switches nothing on.
- Everything else goes through `UpBox:Raw`: motors, cover, light, dew, saving (`:23#`), restart (`:22#`).

A **result** is the `CommandResult` of [`UpBox.Protocol`](../protocol/):

```json
{ "outcome": "Refused", "answer": "ERR,19", "errorCode": 19, "message": "Not available now. Check the 12 V supply, ..." }
```

`outcome` is `Done`, `Refused` by the box, `NotSent` (refused by the driver, or the connection was lost before) or `Unknown` (sent, but no answer: read the state before you repeat it). `message` is for the user and empty for `Done`.

The **snapshot**:

```json
{
  "connection": "Connected",
  "address": "COM5",
  "problem": null,
  "identity": { "model": "BASE1", "firmware": "FW0.1.0", "serial": "206B35645830", "capabilities": 16 },
  "readings": {
    ":33#": { "answer": "S,1,0,1,0", "time": "2026-12-23T20:15:01.1234567Z" },
    ":51,po.2.name#": { "answer": "Camera", "time": "2026-12-23T20:15:01.2345678Z" }
  },
  "halts": 3,
  "devices": 2,
  "setupOpen": false,
  "driverVersion": "0.1"
}
```

- `connection` is `Disconnected`, `Connecting`, `Connected` or `Reconnecting`. `problem` says why there is none.
- `readings` has the last answer to each command that the driver repeats, as the box sent it (also `ERR,...`): `:33#`, `:40#`, `:60#`, `:63#`, `:65#`, `:90#`, name and protection of the outputs, and the names of the Dew Channels. Ask for the others with `UpBox:Raw`. After a loss they are old: look at `time`.
- `halts` goes up with each halt of any program and with each lost connection. It is only for the second line of `UpBox:Raw`; an older driver does not have it.
- `devices` counts the connected devices of all programs, with your own. More than your own means that another program uses the box.
- The port is free when `devices` is 0, `setupOpen` is false and `connection` is `Disconnected`. Until then the driver can still be closing it.

The **log** is a list, oldest first, of the last 1000 polls and the last 1000 other commands:

```json
[{ "seq": 812, "time": "2026-12-23T20:15:01.1234567Z", "source": "Command", "command": ":52,po.2.name,Camera#", "kind": "Ok", "answer": "OK", "milliseconds": 3 }]
```

`source` is `Command`, `Poll` or `Connection`; `kind` is `Value`, `Ok`, `Error`, `NoAnswer` or `Garbage`. A `:52`, `:24` or `:55` of another program in it means: read the settings again. `seq` starts again with a new driver process. The log file has the commands that change something, those that the driver did not send, and a question without a value. A question that fails again in the same way is not repeated there.

## Setup dialog

The setup button of any UpBox device opens it, also while other programs are connected.

![Setup dialog](docs/setup.png)

| Part | Meaning |
|---|---|
| UpBox | The boxes on USB by serial number, and the remembered one also while it is not plugged in. *Use this box* remembers it and connects to it at once. *The first UpBox found on USB* forgets the remembered one. Neither is possible while a program is connected |
| State, Faults, Firmware | What the box reports, about once a second. Everything that changes the box is done in the Control App |
| Log | The end of the log file |
| Open Control App | Starts `UpBox.ControlApp.exe` from the folder of the driver with the same box, and closes the dialog. It works through the driver, beside the other programs |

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
- `tools/check-weather.ps1` checks the Ambient Sensor of a real box, and asks you to unplug it and to plug it in again. It switches nothing.
- `tools/registry-snapshot.ps1 <file>` before `/regserver` and after `/unregserver` shows whether anything stays behind.

### ConformU

`tools/run-conformu.ps1` runs [ConformU](https://github.com/ASCOMInitiative/ConformU) for every device that works and stores one report per device in `conformance/`, `ConformU-<date>-<device>-<simulator or box>.txt`. It needs the ASCOM Platform 7 and ConformU, and takes about half a minute per device against the simulator, about two minutes for the Switch device. With a real box the Switch device takes about 10 minutes, and up to 15 if the heating is slow to become steady.

```
powershell -ExecutionPolicy Bypass -File tools/run-conformu.ps1 -Simulator <program> [-Register]
powershell -ExecutionPolicy Bypass -File tools/run-conformu.ps1 -Box [-Register]
```

| Option | Meaning |
|---|---|
| `-Simulator <program>` | Starts this simulator on a port of its own, and stops it at the end |
| `-Box` | Uses the real UpBox that the driver remembers, or the first one found. **It switches the Power Outputs that are not protected**, so disconnect what must not be switched. It does not start while Power Output 1 is not protected |
| `-Register` | Registers the driver built in this checkout, if another one or none is registered. Windows asks for administrator rights. Without it, the script tests the registered driver and prints which one that is |
| `-Devices Switch,...` | Only these. With a real box, ObservingConditions needs an Ambient Sensor. The simulator gets one |
| `-Fault 'short 2'` | Sends the simulator a [line](../../fw/sim/README.md#loads-and-faults), to see a run fail. Use `-Reports <folder>` with it, or the report replaces the good one of the day |

The exit code is 1 if ConformU reports an error, an issue or a configuration alert, or does not get to the end of its test. A member that is slower than its target time is counted in the report and does not fail the run, as in ConformU itself.

ConformU gets settings of its own, so what is chosen in its window does not count. Against the simulator it waits 0.5 s after switching instead of 3 s: the driver returns when the output has switched. With a real box it waits the 3 s.

With `-Box`, ConformU also heats both Dew Channels with up to 100 %. Unplug the straps, or lay them where they can get warm. The script starts only while both channels are off, and switches them off at the end, each one by itself and up to five times. It fails and names the channels that may still heat.

A new device gets a line in the list at the top of the script.
