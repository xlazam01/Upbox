# UpBox Control App

The desktop program to control, set up and check an UpBox. It runs on Windows and Linux (.NET 10, Avalonia). Specification: [#297](https://github.com/xlazam01/Upbox/issues/297).

So far it has the window, the list of boxes, the connection, the 12 V input and the Power Outputs, the Dew Channels with the sensors and the fan, the chart of the last hour, the settings editor, the library of Rig Profiles, the status page, the firmware update, the log with the report file, and the command console.

| Light | Dark | Red |
|---|---|---|
| ![Light theme](docs/light.png) | ![Dark theme](docs/dark.png) | ![Red theme](docs/red.png) |

- **Boxes** lists every UpBox that is plugged in, by serial number. One click connects. The name is the one stored in the box; the app knows it after the first connection.
- **Always visible:** Box Name, connection, 12 V, theme and *Stop all motion* (`:30#`). Firmware FW0.1.0 does not have that command yet. The app then says that nothing was stopped.
- **Stop all motion wins over every move that was asked for before the click,** directly and through the driver. A move that still waits is not sent, and whoever asked for it, for example the console, is told so. Outputs, heaters and the light stay as they are. You can press it again at any time; the notice shows the result of the last press. A stop that you pressed is still sent when you disconnect or close the app (MartinLaza, 2026-12-28, [#514](https://github.com/xlazam01/Upbox/issues/514#issuecomment-8163313937): "Good for both"). If no answer came, the app says that the stop is not confirmed: look at the motors.
- After connecting, the app reads all settings of the box once, for all pages. Until it has them, the bottom left shows how far it is. Everything else works meanwhile.
- A box that is unplugged is waited for. The app stays on the same page.
- Connecting, disconnecting and closing change nothing in the box.

## Together with NINA or Polaris

With the [UpBox ASCOM Driver](../ascom-driver/README.md) installed, the app works through it, and other programs can use the box at the same time. The line under the Box Name says so.

![The question before settings are changed while another program is connected](docs/shared-dark.png)

- **Settings are for all programs.** While another program is connected, *Apply* (always if it changes *Protected* of a Power Output), *Load into box* and a console command that changes settings (`:24#`, `:52`, `:55`, `:85`) warn first. The app does not see whether the other program is running a sequence.
- What another program changes shows up in the app.
- The console cannot begin the load of a Rig Profile (`:54`) through the driver, because settings of other programs would get lost in it. *Load into box* does it.
- **Firmware update:** disconnect the other programs and close the setup dialog of the driver first; the app tells you what is still open. While another program uses the box, no update starts. The app then leaves the driver and opens the USB port itself. After the check the app goes back to the ASCOM driver by itself, so that other programs can connect again. After `:31#` in the console it stays on USB until you click *Connect*.
- If the driver is installed but does not start, the app says so and does not take the USB port instead.

The app opens the USB port itself, and then no other program can use the box, in these cases:

- on Linux, or without the driver
- for a box that is not the one of the driver, which has one box per computer
- when the driver has no box yet and several boxes are plugged in: it could take the wrong one and keep it

## Power

| Light | Dark | Red |
|---|---|---|
| ![Power, light theme](docs/power-light.png) | ![Power, dark theme](docs/power-dark.png) | ![Power, red theme](docs/power-red.png) |

The page works in the same way when other programs use the box through the ASCOM driver. *On* and *Off* work at once, for all programs. The button you clicked stays marked until the box reports the new state.

- **Names.** The name you gave comes first, then what is printed at the output on the box: `H`, `O1` or `O2`.
- ***Off* asks first** on a protected output, always on the Host Output, and in safe mode on every output, because the box then does not know which ones you have protected. The question says what loses power. It closes by itself when it is no longer true, for example when the output gets a fault or the box may have restarted. *Cancel* and *Esc* send nothing.

  ![The question before the Host Output is switched off](docs/power-question-light.png)
- **Without 12 V** the box does not tell what the outputs will do when it is back, so no button is marked. *Off* still works for an output without a fault: it then stays off when 12 V is back, as long as the box keeps its USB power.
- **After a fault** the output is off, with the reason. Without 12 V the box does not tell the reason, and the card says so. *Clear fault* does not switch it on again, unlike a click in NINA. If *Retry after overcurrent* is on in the settings, the box may switch the output on again by itself after too much current, while there is 12 V and the input is on, and the card says so.
- **The input.** The box switches it off after 2 s above the limit. The page then shows the current at that moment and the button *Release*, which brings back the outputs and heaters that were on. In safe mode it cannot be released: restart the box first.

  ![The input is switched off by too much current](docs/power-latched-light.png)
- A change of *Protected* on the page Settings, or by a Rig Profile, moves the switches in NINA's list. *Apply* and *Load into box* warn about it, also while NINA is closed.
- After a connection loss the last values stay, with their time.
- In a small window everything is in one column:

  ![Power in a small window](docs/power-narrow-light.png)

## Dew and sensors

| Light | Dark | Red |
|---|---|---|
| ![Dew and sensors, light theme](docs/dew-light.png) | ![Dew and sensors, dark theme](docs/dew-dark.png) | ![Dew and sensors, red theme](docs/dew-red.png) |

The page works in the same way when other programs use the box through the ASCOM driver. A change works at once, for all programs and without a question.

- ***Off*, *Manual*, *Automatic*** set the mode of a Dew Channel. *Manual* starts with the last manual level of the box. The slider sends its level when it has rested for 0.3 s; it ends at *Highest level* of the settings. In the short pause after a start of the box or a loss of 12 V, the box applies 0 %. The slider then keeps the manual level, and the card says so. If the box may have restarted while you moved the slider, the level is not sent, and the card says so.
- **Reduced heating.** When the input current is above its warning level, the box heats less before it has to switch the input off, and later goes back to the set level by itself. The slider keeps the set level, *Heating level* is what is left of it, and the card says so: "Reduced to 30 % to protect the input." A level that you choose meanwhile becomes the set level. In *Automatic* and in safe mode the card says only that the box heats less now, because the box does not tell which channel it is.

  ![The heating is reduced: the slider shows the set level](docs/dew-reduced-light.png)
- **Older firmware** does not tell the manual level, so the app remembers it. After connecting and after a restart of the box, the slider then starts at 0 until the level is known: when the box heats in *Manual*, or after 5 s at 0 % with 12 V, which is longer than any pause. A level that you choose before that is sent as it is.

  ![The slider starts at 0 until the manual level of the box is known](docs/dew-level-light.png)
- **Heating level** is what the box applies now. **Current while on** is the current while the heater is switched on, not the average.
- **Automatic** keeps the optic above the dew point, and the card shows the target temperature. Without an Ambient Sensor, without a Dew Probe or in safe mode the box heats in another way, and the card says how.
- **A sensor that is not there is shown as *missing***, never with 0 or an old value.
- After a short circuit or too much current the channel is off, with the reason. *Clear fault* does not switch it on again.
- The fan is run by the box. *Clear fault* is there when the box has given up starting it.
- What a channel does at power-up is a setting. This page does not change settings.
- After a connection loss the last values stay, with their time.

![An Ambient Sensor and Dew Probes that are missing](docs/dew-missing-dark.png)

## Chart

| Light | Dark | Red |
|---|---|---|
| ![Chart, light theme](docs/chart-light.png) | ![Chart, dark theme](docs/chart-dark.png) | ![Chart, red theme](docs/chart-red.png) |

The last hour of the box: the currents of the input and the Power Outputs, the temperatures, and the levels of the Dew Channels and the fan. The app collects one value a second while it is connected, whichever page is open. It asks the box nothing more for it.

- The names are as on the page *Power*: `H`, `O1` and `O2` are printed on the box, and the name you gave is in brackets. The CSV file has the names without `H`, `O1` and `O2`.
- The legend shows the latest values. With the mouse on a chart it shows those at that time.
- A click on a name hides or shows its line. *Inside the box* and *Processor* are hidden at first, because they are usually much warmer and the other lines would become flat.
- **A gap is a value that is missing,** for example without a sensor, or the current of an output without 12 V. An output that is off has 0 A, and a Dew Channel that does not heat has 0 %, also without 12 V. When the box no longer answers a question, the last value goes on for up to about 5 s before the gap begins.
- **After a connection loss or *Disconnect*** the chart stops and keeps its last hour. When the same box is back, the lines go on after a gap. What is then older than an hour goes.
- **A dashed upright line** is where the box was connected again. It may have restarted then: the app cannot tell a restart from a missed answer.
- Choosing another box starts a new chart. Closing the app ends it: it is kept in memory only.
- A peak between two answers is not seen, so a short inrush can be missing.

***Save as CSV*** writes everything that the chart has, also hidden lines: one row a second, with the unit in the name of each column and an empty cell for a missing value. The column *Note* tells where the connection was lost and came back, and where the app did not run, for example because the computer slept. The time is that of the computer.

Separator and decimal sign are those of the regional settings of the computer, so a spreadsheet program on it opens the file as a table. If Excel shows `####` for the time, make that column wider. On a computer with other settings, or in a script, say which ones they are: on a Czech or German computer a semicolon and a comma. The file has the names you gave to the outputs and Dew Channels.

![Chart in a small window](docs/chart-narrow-light.png)

## Settings

| Light | Dark | Red |
|---|---|---|
| ![Settings, light theme](docs/settings-light.png) | ![Settings, dark theme](docs/settings-dark.png) | ![Settings, red theme](docs/settings-red.png) |

The box itself tells which settings it has, with their limits. **Settings** has those of the Rig Profile, **Box Settings** those that stay with the box ([PROFILES](../../docs/PROFILES.md)).

1. Change what you like. An orange frame marks a value that is not applied yet.
2. *Apply* sends the changes. They work at once. A value that the box refuses keeps a red frame, with the reason below it.
3. *Save to box* keeps them. Until then *Settings not saved* is at the top of every page, and a power-off brings the old values back.

A page opened while the settings are still being read shows how far that is:

![The settings are being read](docs/settings-reading-light.png)

- The app reads the settings again by itself: after a new connection, after a restart of the box, and after a change by another program, a load or the console. Opening a page does not read them again. *Read again* does.
- While they are read again, values that may have changed are grey. You can go on typing; what you have typed stays.
- After a connection loss the last values stay, in grey. Those of another box or another firmware are never shown.
- A setting that the box did not answer for does not hold up the others. It is asked for again after them, with a pause of 1 s to 15 s, and the page names it. A report then has all other settings.
- After a missed answer the app cannot tell at once whether the box has restarted. The next status of the box tells. If none comes for 3 s, the values are grey until then.
- With a UpBox ASCOM Driver from before this version, the reading takes about 5 s instead of less than 1 s.

*Advanced* also shows the overcurrent limits, inrush times, dew switching frequency, acceleration, driver mode, microsteps, StallGuard threshold and servo ID. A setting that this version of the app does not know is shown by its key and can be edited too.

## Rig Profiles

| Light | Dark | Red |
|---|---|---|
| ![Rig Profiles, light theme](docs/profiles-light.png) | ![Rig Profiles, dark theme](docs/profiles-dark.png) | ![Rig Profiles, red theme](docs/profiles-red.png) |

One file per rig, all in one folder ([PROFILES](../../docs/PROFILES.md)). Only *Load into box* changes the box.

- **Folder:** `UpBox/profiles` in your documents, until you choose another one. It can be a git repository; the app never runs git. *Read again* shows what git or an editor has changed.
- ***Load into box*** shows first what would change: setting, value in the box, value in the file. It lists the settings that the file leaves out, which get their defaults, and those that the box does not know. Nothing is sent before *Load revision N*; *Cancel* sends nothing.
  - The box takes the whole profile or keeps the one it had, also when it is unplugged meanwhile. The page says which. If the connection ends at the very last moment, it says so as soon as the box is back. If the box is there but does not tell, the page asks again every few seconds.
  - A value that is out of range stops the load, with the setting and the reason. Nothing is corrected silently.
  - After the load the page lists the motors that you must home or set to a position: those that are new to the box, and those whose travel, direction, scaling, role or home settings changed.
- ***Save box as new profile*** writes the settings that the box runs with now, saved in the box or not. The file is named after the rig. It never replaces another file.
- ***Update from box*** shows first what would change in the file, and writes only after *Save revision*. The revision goes up by 1 if a setting changed. Without a change the file stays byte for byte the same.
- ***Compare*** shows the settings that differ from the box or from another profile.
- ***Rename*** changes the name of the rig and of the file. ***Duplicate*** copies everything, also the revision and the notes.
- A damaged file is in the list with its reason and line. The app never writes into it.
- A file that another program has changed since you saw it is not overwritten. It is read again.
- In safe mode the box runs with the defaults, so nothing is saved from it.

## Status

| Light | Dark | Red |
|---|---|---|
| ![Status, light theme](docs/status-light.png) | ![Status, dark theme](docs/status-dark.png) | ![Status, red theme](docs/status-red.png) |

Everything the box says about itself, in words: faults with their reason, all conditions, state and last error, temperatures, and why it started last. The page changes nothing in the box.

- **Safe mode** has its own explanation at the top, with what still works and how to leave it.
- After a connection loss the last values stay, with their time.
- What a newer firmware reports and the app does not know is shown by its number.

## Firmware update

| Light | Dark | Red |
|---|---|---|
| ![Firmware, light theme](docs/firmware-light.png) | ![Firmware, dark theme](docs/firmware-dark.png) | ![Firmware, red theme](docs/firmware-red.png) |

The page **Firmware** writes a firmware file (`.bin`) to the connected box and checks that the box runs with it.

- An update through a USB hub that is powered by this box can fail, because the hub can lose its power. Connect the box directly to the computer.
- The app refuses a file that is damaged, or made for something else than this box, before anything is sent.
- Settings that are not saved in the box are lost. The app says so if there are any.
- While something moves, no update starts. Stop it first.
- Only the box with this serial number is written, also when others wait in their bootloader.
- The app shows the version before and after. It cannot tell beforehand which version a file has.
- A box that is in safe mode after the update counts as a failed update. The app goes on watching for about 10 s after "The update is done" and then changes the result. If the firmware hangs later than that, only the page *Status* shows it.
- If dfu-util does not work, the app says so and leaves the box as it is.
- The window cannot be closed while the firmware is written.
- If the box does not appear as a bootloader or the writing fails, leave it connected and switched on and choose *Try again*. That works until you close the app, also after *Disconnect*. Until then, no other file or box can be updated. After you have closed the app, see [After an interrupted update](#after-an-interrupted-update).
- If the firmware was written but the box does not come back, disconnect 12 V and USB from the box, then connect them again.
- After an update that ended without the check, the app stays on USB until you click *Connect*.

### After an interrupted update

If the box was unplugged or the app was closed during an update, the box can wait in its USB bootloader. The app then says so on every page.

1. Connect the box directly to the computer, and connect 12 V.
2. Choose *Finish update* on the page **Firmware**, and the firmware file.
3. Compare the serial number, confirm that the device is your UpBox, and choose *Update now*. The app never writes by itself.
4. If the app says that the box has not started, disconnect 12 V and USB from the box, then connect them again. After an interrupted update this can be necessary although the firmware is complete.

![The question before an interrupted update is finished](docs/firmware-recover-light.png)

- The app cannot see what waits: every STM32 microcontroller with USB has the same bootloader. If it is something other than an UpBox, its firmware will be lost. Only the mark in the file says which model the firmware is for.
- With several bootloaders connected, only the one you choose is written.
- While another window of the app updates a box, nothing is offered and no second update starts.

### The computer cannot use the bootloader

- **Windows** needs the WinUSB driver for the bootloader once on each computer. Without it the app says so. The app does not install it. Download [Zadig](https://zadig.akeo.ie) and start it; it needs administrator rights. Choose *DFU in FS Mode* with the USB ID `0483 DF11` in its list. If it is not there, select *List All Devices* in the menu *Options*. Choose no other device: Zadig replaces the driver of the device you choose, and that device can stop working. Select WinUSB as the driver and install it.
- **Linux** needs a udev rule. Create `/etc/udev/rules.d/60-upbox.rules` as root with this line, then run `sudo udevadm control --reload && sudo udevadm trigger`:

  ```
  SUBSYSTEM=="usb", ATTR{idVendor}=="0483", ATTR{idProduct}=="df11", MODE="0660", GROUP="plugdev", TAG+="uaccess"
  ```

- **Another program uses the bootloader**, for example STM32CubeProgrammer: close it.

Firmware is written with dfu-util 0.11 (GPL-2.0-or-later), which uses libusb (LGPL-2.1-or-later). Both are separate, unchanged programs; their licences and source are part of the release. A build from source does not have them on Windows: use `--dfu-util`.

## Log and report

| Light | Dark | Red |
|---|---|---|
| ![Log, light theme](docs/log-light.png) | ![Log, dark theme](docs/log-dark.png) | ![Log, red theme](docs/log-red.png) |

The last 1000 lines of the log file, also from before the app was started. The field above the list shows only the lines with that text.

*Save report* writes one text file for a bug report: identity, status, reset information, the active Rig Profile, all settings and these log lines. It only reads from the box. Without a box, or after a connection loss, it has what is known and names what is missing.

**The report contains personal data**, and says so at its top: the serial number of the box, the names you gave (to the box, its outputs, Dew Channels and motors, and to your rig) and when you used the app. The log can also name other boxes that you connected. Read it before you publish it.

## Console

| Light | Dark | Red |
|---|---|---|
| ![Console, light theme](docs/console-light.png) | ![Console, dark theme](docs/console-dark.png) | ![Console, red theme](docs/console-red.png) |

Turn on *Advanced* to see it. It sends any command of the [protocol](../../docs/PROTOCOL.md) and shows the answer in words. A field or an error that this version of the app does not know is shown as it came.

- Type `:33#`, or only `33`. The arrow keys up and down bring back earlier commands.
- The list has all traffic of the app with the box, also from before the page was opened: the last 1000 commands. *Show polling* adds what the app asks again and again, and its last 1000 answers. Select a line to see its answer in full.
- `:22#` (restart), `:31#` (bootloader) and `:61,n,0,F#` (switch off a protected output) ask first.

## Options

| Option | Meaning |
|---|---|
| `--box <serial>` | Connect to this box at the start |
| `--address tcp://<host>:<port>` | Connect to a [simulator](../../fw/sim/README.md) instead, for developers. Through the driver if it is set to the same address |
| `--page <name>` | Open with this page. So far there are `boxes`, `power`, `dew`, `chart`, `settings`, `box-settings`, `profiles`, `status`, `firmware`, `log` and, with *Advanced* on, `console` |
| `--dfu-util <path>` | Use this dfu-util, for developers. Without it the app uses only the one that is installed with it |

## Files on this computer

In `%LOCALAPPDATA%\UpBox` on Windows and `~/.local/share/UpBox` on Linux:

- `control-app.json`: the theme, *Advanced*, the folder of the Rig Profiles if you chose one, and the names of the boxes
- `update.lock`: empty; keeps two windows of the app from writing firmware at the same time
- `control-app.log`, `control-app.log.1`: connections, errors and commands of the user

## Build and test

```
dotnet run --project sw/control-app/UpBox.ControlApp -- --address tcp://127.0.0.1:8732
dotnet test sw/control-app/UpBox.ControlApp.Tests
```

On Linux the window needs `libx11-6`, `libice6`, `libsm6` and `libfontconfig1`, and your user must be in the group that owns the port, usually `dialout`.

The tests run the real window without a screen. Those against the simulator are skipped unless `UPBOX_SIM` holds the path of the program. No test starts the real dfu-util: `FakeDfuUtil` prints what it would print. Those that look at the pixels of the red theme run on Windows only.

`tools/check-driver.ps1 -Simulator <program>` runs the app with the registered ASCOM driver and a second COM program, against the simulator. It is not part of CI, where no driver is registered.

## Add a page

Derive a class from `Page`, add it to `ShellViewModel.Pages`, and add a data template for it in `MainWindow.axaml`. `BoxConnection.Session` is the box; it is another one after each *Connect*. `BoxConnection.Settings` has the settings, read once for all pages: take values from there and do not ask the box for them. `Opened` and `Closed` tell when the user comes and goes. Texts go into `Texts.cs`, those of the status page into `StatusTexts.cs`, those of the page with the input and the Power Outputs into `PowerTexts.cs`, those of the page with the Dew Channels and sensors into `DewTexts.cs`, those of the chart into `ChartTexts.cs`, those of the log page into `ReportTexts.cs`, those of the firmware update into `UpdateTexts.cs` and `RecoveryTexts.cs`, those of the Rig Profiles into `ProfileTexts.cs`; name, explanation and unit of a new setting go into `SettingTexts.cs`. Take colours from `Themes.cs` with `{DynamicResource ...}`, otherwise they stay the same in the red theme.

GPL-3.0-or-later.
