# UpBox serial protocol

Status: **DRAFT 0.1** (2026-12-22), awaiting MartinLaza's review. Protocol version reported by identify: **1**. Becomes v0-frozen under [#27](https://github.com/xlazam01/Upbox/issues/27) once real clients have used it.

UpBox is a member of the OpenWheel family ([ADR 0014](adr/0014-openwheel-family-protocol-with-keyed-settings.md)): same framing, reply style, common commands and error codes as OpenWheel and AstroUniBoard. Behaviour behind the commands is in [REQ-FW](requirements/REQ-FW-firmware.md). Settings and Rig Profiles are in [PROFILES](PROFILES.md).

## 1. Transport

- USB CDC serial. The baud rate is nominal (115200 8N1).
- The firmware does not gate output on DTR and does not reset on DTR.
- VID `0x1209`, PID `0x0001` (the pid.codes test PID) until UpBox has its own. Product string `UpBox`. The serial number is the MCU unique ID, the same 12 hex digits identify returns and the ROM bootloader shows.
- The box never sends anything unsolicited.

## 2. Framing

- A command is `:NN[params]#`, `NN` being two digits. Bytes outside `:...#` are ignored, and a `:` inside a command restarts it.
- At most **62 characters** between `:` and `#` (the family has 46), so a whole command fits one 64-byte USB packet. A longer one is answered `ERR,11`.
- Parameters are comma separated. The first may follow `NN` directly, or after a space or comma.
- Text is printable ASCII without `,` `#` `:` `|`.
- Hosts send one command at a time and use a timeout: 1 s, or 3 s for `:23#` and `:55`.

| Answer | Meaning |
|---|---|
| `<value>#` | Query result: a number, text, or a tagged comma-separated record |
| `OK#` | Accepted. A move has started, not finished |
| `ERR,<code>#` | Rejected ([§8](#8-error-codes)) |

**Identify first.** After a reset, and whenever a Host opens the port or changes its settings, only `:25#` and `:32#` are accepted. Everything else answers `ERR,16`. A `:32#` unlocks the rest. The lock also drops an unfinished profile load (`:54`).

**Growing the protocol.** Within one protocol version, fields are only appended to records and commands only added. Hosts ignore extra fields. Anything else raises the version, and a Host refuses a version it does not know.

### Units

| Quantity | Unit |
|---|---|
| Current, voltage | mA, mV |
| Temperature, humidity | 0.1 °C, 0.1 %RH |
| Duty | % |
| Motor position | steps (microsteps at the current setting) |
| Rotator angle | 0.01° |
| Light Output | 0.1 mA |

A value that is not available is an **empty field**, for example an unplugged Dew Probe. `-1` is not used, since temperatures and positions can be negative.

### Channel numbers

| Kind | Base Unit | Extension Module |
|---|---|---|
| Power Output | 1 = Host Output (5 A), 2 and 3 (3 A) | 4 (6 A) |
| Dew Channel | 1, 2 | 3, 4 |
| Stepper Channel | 1 = Focuser 1, 2 = Focuser 2 or Rotator (`mot.2.role`) | 3 = Rotator |

Without an Extension Module, commands for its channels answer `ERR,19`.

## 3. Common block (20–49)

| Cmd | Name | Params | Answer |
|---|---|---|---|
| 22 | reboot | | `OK#`, then resets / `ERR,8` |
| 23 | save settings to the EEPROM | | `OK#` / `ERR,4` / `ERR,19` |
| 24 | reset the profile settings to defaults (running values; Box Settings are kept) | | `OK#` / `ERR,8` |
| 25 | ping | | `OK#` |
| 30 | halt everything that moves | | `OK#` |
| 31 | reboot into the USB DFU bootloader | | `OK#`, then resets / `ERR,8` |
| 32 | identify | | below |
| 33 | status | | below |
| 34 | read / clear the sticky error | none / `0` | `E,<code>#` / `OK#` |
| 40 | housekeeping | | below |
| 41 | StallGuard readings of a Stepper Channel | `n` | `G,<threshold>,<last>,<min>,<max>#` |
| 46 | reset information | | `R,<reset_flags>,<last_marker>,<safe_mode>#` |

Unlisted numbers answer `ERR,10`. The family's `:42`, `:44` and `:48` are settings here ([PROFILES](PROFILES.md)).

**Reboot and update.** `:22#` and `:31#` answer `ERR,8` while a motor or the cover moves, and can answer it while the box tries to store a position. `OK#` does not mean that every position is stored; see the rule under "Stored positions" in section 6. In the bootloader the Host Output stays on; every other output is off. If the input is latched, `:31#` keeps the latch but not a reduction of the dew heating, so that older firmware reads the latch too; after the latch ends, the heating is reduced again if it is needed (MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345#issuecomment-8165357072): "Yes, accept it").

**Reset information (`:46#`).** `reset_flags` is `RCC_CSR >> 24` at the last start, hex: bit 1 option bytes, bit 2 reset pin, bit 3 power-on, bit 4 software, bit 5 watchdog, bit 6 window watchdog, bit 7 low power. `last_marker` is where the firmware was when it stopped: 1 start, 2 clock, 3 settings and I²C, 4 USB start, 5 loop: USB, 6 loop: commands, 7 loop: end. `safe_mode` is 1 after a watchdog reset; `:22#` leaves it. In safe mode the stored settings are not read, so `:23#` answers `ERR,19` and cannot overwrite them.

### Identify (`:32#`)

```
UPBOX,<model>,<firmware>,<protocol>,<serial>,<caps>#
UPBOX,BASE1,FW0.1.0,1,206B35645830,1F#
```

`caps` is a hex mask of what this firmware build supports: bit 0 power and dew, bit 1 Stepper Channels, bit 2 Flat Panel Port, bit 3 sensors, bit 4 profiles, bit 5 Extension Module. Whether an Extension Module is fitted is a status flag. The bring-up firmware reports model `BRINGUP`, which drivers refuse.

### Status (`:33#`)

```
S,<state>,<error>,<flags>,<faults>#
```

`state` is 0 starting, 1 idle, 2 busy (a motor or the cover moves). `error` is the sticky error. `flags` and `faults` are hex.

| Flag | Meaning | | Fault | Meaning |
|---|---|---|---|---|
| 0 | 12 V present and switched through | | 0–3 | Power Output 1–4 latched off |
| 1 | mean of the input current above `in.warn_ma` (section 5, Input latch) | | 4–7 | Dew Channel 1–4 latched off |
| 2 | dew heating reduced to protect the input (section 5, Reduced dew heating) | | 8, 9 | motor supply, Base Unit / Extension Module |
| 3 | Extension Module fitted | | 10 | Flat Panel supply |
| 4 | EEPROM fault, defaults in use | | 11 | Light Output off by a fault, see `light_state` 3 |
| 5 | safe mode | | 12 | fan |
| 6 | settings changed but not saved | | 13 | input latched off |
| 7 | active profile changed since it was loaded | | 14–16 | Stepper Channel 1–3 driver |
| 8 | temperature warning (inside air or motor driver) | | 17 | servo not answering or in error |
| 9 | crystal not running | | 18 | with fault 8, current most likely flowed back from a moving motor. `:76,1#` or a restart clears both. The position is not trusted. |

### Status LEDs

No command reads or sets them; the setting is `led.on` (FW-45).

| Green | Red | Meaning |
|---|---|---|
| steady | off | running, a Host has identified the box |
| 0.1 s every 2 s | off | running, no Host |
| off | 0.1 s every 2 s | running from USB, no 12 V, or the input is held off by its voltage |
| off | steady | `faults` is not 0, also while an output or the fan waits for its own retry |
| off | 0.2 s on, 0.2 s off | safe mode, or flag 4 (EEPROM fault) |

If several apply, the lowest row wins. With `led.on` = 0 only the last two rows are shown. The power LED is hard-wired. While settings are being stored the LEDs do not change, so a blink can last longer. If the I/O expander does not answer, the box tries again every 3 s and reports nothing. If the watchdog ends a run in safe mode, the LEDs stay dark until `:22#` or a power-on.

### Housekeeping (`:40#`)

```
H,<mcu_temp>,<vdda>,,,<driver_temp>,<warnings>,<inside_temp>,<inside_rh>,<drv1>,<drv2>,<drv3>#
```

The first six fields are the family's; the two 5 V fields are empty. Driver temperatures are the TMC2209 classes: `0` below 120 °C, else `120`, `143`, `150` or `157`; `driver_temp` is the highest of them. A field is empty while its channel is not `fitted`, without 12 V, and while the driver does not answer. The drivers are read every 0.2 s (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all eleven"). `warnings` is hex: bit 1 driver overtemperature prewarning, from 120 °C, which also sets status flag 8, bit 2 a driver was reset and set up again, also by a loss of 12 V, until `:76,1#` or a restart (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all eleven"), bit 3 crystal not running, bit 4 inside air above its limit.

The inside air is measured every 5 s. Its fields are empty while its sensor does not answer, and in safe mode; it then gives no warning. Its limit is `box.warn_temp`: a warmer air sets bit 4 and status flag 8 with the next reading, and a changed limit counts at once. The MCU has no limit, so its temperature sets no flag (MartinLaza, 2026-12-24, #342: "Inside air only").

## 4. Settings and profiles (50–59)

| Cmd | Name | Params | Answer |
|---|---|---|---|
| 50 | settings summary | | `N,<count>,<schema>#` |
| 51 | get a setting | `key` | value |
| 52 | set a setting | `key,value` | `OK#` / `ERR,7` / `ERR,8` / `ERR,22` |
| 53 | describe setting number *i* (0…count−1) | `i` | `<key>,<scope>,<type>,<min>,<max>,<default>#` |
| 54 | begin loading a profile | `name,revision` | `OK#` / `ERR,7` / `ERR,8` / `ERR,19` |
| 55 | check, save and apply the loaded profile | `crc` | `OK#` / `ERR,4` / `ERR,7` / `ERR,8` / `ERR,20` |
| 56 | drop the loaded profile | | `OK#` |
| 57 | active profile | | `F,<name>,<revision>,<crc>,<modified>,<saved>#` |
| 58 | why the last `:52` or `:55` was refused | | the key at fault, or empty |

- `scope` is `P` (Rig Profile) or `B` (Box Setting). `type` is `i` integer, `b` 0/1 or `t` text; for text, `min` and `max` are lengths. Keys come in ascending ASCII order.
- Outside a profile load, `:52` changes the running value at once and `:23#` saves it. For a motor that moves it answers `ERR,8` (section 6).
- **Loading a profile.** `:54` starts from the defaults, not from the current values. Each `:52` then fills the copy being loaded, and only `P` keys are accepted. `:55` checks the whole set and its CRC, writes the EEPROM and applies everything in one step. If anything fails, the old profile keeps running.
  - `name` is 1–24 characters, `revision` a whole number from 1, `crc` eight upper-case hex digits ([PROFILES](PROFILES.md) section 2). A malformed one is `ERR,7`.
  - A `:52` with a `B` key, an unknown key or a bad value answers `ERR,7`, and `:58#` names the key. The load stays open without that setting.
  - `:55` answers `ERR,20` without `:54` before it, when the CRC is wrong (`:58#` is then empty), when two settings contradict each other (`:58#` names one of them), or when the Host went away while it was storing. `ERR,8` means something moves.
  - After a refused `:55` the load stays open: correct it and send `:55` again, or drop it with `:56#`. While it is open, every `:52` goes to the load. `:23#`, `:24#`, `:51` and `:57#` still act on the running settings.
  - A new `:54`, also a refused one, drops the load before it. So do a restart and the lock.
  - In safe mode `:54` answers `ERR,19`, as `:23#` does.
  - If the connection ends before the answer to `:55`, read `:57#` after reconnecting. It names the old profile, or the new one if storing had just finished.
  - Box Settings that are not saved stay so: `:55` stores only the profile.
- **Active profile (`:57#`).** `name` and `revision` are those of the last loaded profile, both empty if none was loaded. `crc` is that of the settings running now, so a Host can compare it with a file. `modified` is 1 when they differ from the profile as loaded (also status flag 7), `saved` is 1 when the running `P` settings are stored.

```
:54,Esprit 100,3#        → OK#
:52,po.2.name,Camera#    → OK#
:52,mot.1.run_ma,800#    → OK#
...
:55,7C1E09A4#            → OK#
:57#                     → F,Esprit 100,3,7C1E09A4,0,1#
```

## 5. Power and dew (60–69)

| Cmd | Name | Params | Answer |
|---|---|---|---|
| 60 | Power Outputs | | `P,<count>,{<state>,<mA>}…#` |
| 61 | switch a Power Output | `n,0/1[,F]` | `OK#` / `ERR,18` / `ERR,19` / `ERR,21` |
| 62 | clear the latched fault of a Power Output | `n` | `OK#` (the output stays off) / `ERR,19` |
| 63 | input | | `I,<state>,<mV>,<mA>,<last_trip>#` |
| 64 | release the input latch | | `OK#` / `ERR,7` (voltage outside the window) / `ERR,19` |
| 65 | Dew Channels | | `D,<count>,{<state>,<mode>,<duty>,<mA>,<probe>}…,{<manual>}…#` |
| 66 | set a Dew Channel | `n,<mode>[,<duty>]` | `OK#` / `ERR,7` / `ERR,19` / `ERR,21` |
| 67 | clear the latched fault of a Dew Channel | `n` | `OK#` (the channel stays off) / `ERR,19` |

- `state` of an output or channel: 0 off, 1 on, 2 latched off by overcurrent, 3 latched off by the switch (short or overtemperature), 4 not available (no 12 V). An output keeps its setting while 12 V is away and returns to it with 12 V.
- In safe mode the box cannot check for 12 V: `:60#` then shows the switch positions and `:61` is accepted.
- `mA` of a Power Output is the mean over the last 44 ms, and 0 while the output is off. It is empty when it is not known: without 12 V, when the measurement does not work, or while the switch signals a fault.
- **Latched Power Outputs.** `:61,n,1` answers `ERR,21` until `:62,n#`. The clear leaves the output off; switched on within 100 ms after it, the output is in state 1 at once but comes on when the 100 ms are over. `:62` on an output that is not latched switches nothing. A latched fault survives a reboot by command and a watchdog reset, not a power-on.
- `:61,n,0` also works while 12 V is away: the output stays off when 12 V returns. `:61,n,1` answers `ERR,19` then.
- **A short that takes 12 V down.** 12 V can come and go many times a second, so `:60#` changes between state 4 and state 1 and commands can answer `ERR,19`. The output then latches in state 2, usually within 0.1 s, and 12 V returns for the others. A healthy output with a large input capacitor can latch as well: clear it with `:62` once the short is gone. A short that is there when 12 V comes for the first time is not found.
- **Retry.** With `po.n.retry` = 1 at the trip, an output latched by overcurrent (state 2) comes on again by itself 30 s after the trip, at most three times, then it stays latched. While it waits it is in state 2, has its bit in `faults`, and answers `ERR,21` to `:61,n,1`. `:61,n,0`, or setting `po.n.retry` to 0, ends the retries: the output stays latched. Setting it to 1 later, also by a profile load, does not switch a latched output on. Only `:62` or a power-on gives three new ones (MartinLaza, 2026-12-23, #326: "Only clear or power-on"); a reset keeps the count and starts the 30 s again. State 3 is never retried. Safe mode ends the retries, because the settings are not read.
- `:61,n,0#` on a protected output answers `ERR,18`; the `F` (force) parameter overrides it. An output switched off by force stays off through a reboot, the Host Output too, until the next power-on.
- Input `state`: 0 no 12 V, 1 on, 2 latched by overcurrent, 3 held off by voltage. `last_trip` is the input current in mA at the last overcurrent latch, kept over a power loss, or empty. `mV`, `mA` and `last_trip` are empty in safe mode, because the box does not measure its input or read the EEPROM then; `state` is empty too, or 2 if the input was latched before. `mV` and `mA` are empty when the INA226 does not answer.
- **Input latch.** The input switches off and stays off (state 2, fault 13) when the mean of its current stays above `in.trip_ma` for 2 s without a break. The mean covers whole periods of the dew heating: 0.2 s at 10 Hz, 0.14 to 0.25 s from 5 Hz up, and one period, up to 1 s, below. Time without a measurement, for example during a save, does not count; a loss of 12 V, or 1 s without any measurement, starts the 2 s again. A change of `dew.pwm_hz` starts the mean and the 2 s again, so a Host that changes it every 2 s or faster keeps the latch from acting; with changes slower than the time of the mean plus 2 s it acts. The reduced dew heating is kept from acting (MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345#issuecomment-8165068509): "Accept all eight") only by changes faster than the time of the mean, which is the shorter one of the two frequencies: 0.14 to 0.25 s from 5 Hz up, 1 s at 1 Hz (these numbers were corrected on 2026-12-29, after that answer, which named 2 s). The latch ends with `:64#`, a power-on, or when 12 V was away for 2 s. A voltage below 9 V for 2 s ends the latch too, and so does an over-voltage that opens the cut-off for 2 s: the box cannot tell them from 12 V being away. It survives `:22#` and a watchdog reset; during the reset 12 V returns for a moment. In the bootloader the latch is off, so 12 V and the outputs that the bootloader leaves on are supplied until the new firmware starts. `last_trip` is this mean at the latch. A current that cannot be stored sets the sticky error 4, and `last_trip` keeps it until the next restart.
- `:64#` answers `ERR,7` when the voltage is not between 10.0 and 15.5 V, when it still holds the input off, or when it is not measured, and `ERR,19` in safe mode. Without a latch it answers `OK#` and changes nothing. After it the outputs return to their state from before the latch, as after a loss of 12 V. If the overload is still there, the input latches again after 2 s.
- **Voltage window.** The input is held off (state 3) when every measurement for 2 s is below 10.0 V or above 15.5 V. It comes on again by itself when the voltage was between 10.8 and 15.0 V for 5 s; until then the state stays 3. A reset while the input is held off by its voltage switches it on again for about 2 s, until the voltage has been measured outside the window for 2 s. A hold-off also ends after 10 s without a measurement of the voltage. No bit in `faults` shows it. The input circuit also has limits of its own, which act at once and depend on the box: off below 9.51 to 10.20 V and above 14.72 to 16.49 V. After an over-voltage the input circuit itself can stay off until the voltage is below 14.07 to 16.23 V, depending on the box. State 3 shows these too: without a latch, and while 12 V is not switched through, the state is 3 from 9.0 to 10.8 V and from 14.07 V up. Below 9 V the state is 0. Far above 15.5 V it can also be 0, with `mV` near 0: from 15.17 to 16.71 V on, depending on the box, an over-voltage cut-off disconnects the measurement too, and the box then runs from USB only.
- The warning (flag 1) has no delay and no hysteresis: near its limit it can change from one poll to the next.
- **Dew Channels.** `:66,n,1` without a duty takes the last one, which is `dew.n.manual` after a power-on. A duty above `dew.n.max` is accepted, but only `dew.n.max` is applied, and a reset keeps the duty that was allowed, before any reduction. In safe mode `dew.n.max` is not known, so the highest duty is the one that was kept: `:66` can lower it, not raise it. Without 12 V, `:66` can only switch off.
- **Automatic mode.** `:66,n,2` is accepted without an Ambient Sensor: the channel then heats with `dew.n.fallback`. Automatic mode keeps the manual duty: `:66,n,1` returns to it, and a duty in `:66,n,2` only sets it. After a reset in automatic mode it is `dew.n.manual`, in safe mode the duty kept at the reset. In automatic mode `duty` changes up to once a second, and the state is 1 also at 0 %. Switched on during a reduction, it goes on from the duty the channel would have without the reduction (the last sentence: MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345#issuecomment-8165068509): "Accept all eight").
- **Latched Dew Channels.** The channel goes to mode 0. `:66,n,1` and `:66,n,2` answer `ERR,21` until `:67,n#`, and there is no retry. Switched on within 100 ms after the clear, it is in state 1 at once but heats when the 100 ms are over. A latched fault survives a reboot by command and a watchdog reset, not a power-on.
- **A strap that takes 12 V down.** After a start the Dew Channels heat only when 12 V was there for 1 s without a break, so that a strap that is shorted already is found. After a loss of 12 V both Dew Channels pause until 12 V was there for 200 ms, and come back one at a time. While 12 V is there they are in state 1. A channel that loses 12 V three times in a row latches in state 2.
- **Reduced dew heating.** When the mean of the input current is above `in.warn_ma`, the box lowers the dew heating before the input latches, in manual and automatic mode, and sets flag 2 while a channel that is on gets less than it would without this, also while it does not heat, for example without 12 V (the last part, from "also": MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345#issuecomment-8165068509): "Accept all eight"). `duty` is then the reduced duty; the set level stays in `<manual>` (MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345): "Accept all five").
  - All Dew Channels that heat give way by the same share, but not below 1 % each. The sum of their duties goes in one step to where the input draws 0.2 A less than `in.warn_ma`. From 10 s after the last cut the limit of this sum rises by 1 % per second while the current stays below that level, until every channel is back at its level.
  - The cut comes one mean time after the mean passed the warning, so about 0.4 s after a load step at 10 Hz and up to 2 s at 1 Hz. If the mean stays above `in.trip_ma` for 0.6 s, all channels go to 1 % at once. A strap whose current is not measured counts as 0 A, so the cut is too large rather than too small. The 2 s of the input latch do not wait for any of this: if the other loads alone stay above `in.trip_ma`, the input latches as before (MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345#issuecomment-8165068509): "Accept all eight"). With heaters that are reduced already, the mean passes `in.trip_ma` later after the same load step than with full heating, so the latch can come later, by less than the time of the mean, but always within the time of the mean plus 2 s.
  - Without 12 V, with a latched input and without a measurement the reduction stays as it is, and this time does not count for the return. It survives `:22#` and a watchdog reset together with the set level, and the 10 s then start again. A power-on ends it. In safe mode the input is not measured, so a channel gets at most its reduced duty until `:22#`, also when the other one is switched off. (That this time does not count, that the 10 s start again, and the last words from "also": MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345#issuecomment-8165068509): "Accept all eight".) So a reduced channel goes up in safe mode only by a `:66` for itself, and then at most to the duty it had at the reset, or, if it was off, would have got if it had been on too.
  - The limit is one for both channels. When one is switched off or latches, the other can get more, up to the limit; a latched channel stays off after its clear, as always. After all levels are reached, the limit goes on rising in the same way to 200 %, so a channel switched on up to 3.5 min after a cut can start reduced (the last sentence: MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345#issuecomment-8165068509): "Accept all eight").
- Dew `mode`: 0 off, 1 manual, 2 automatic. After the last channel, one more field per channel follows: `<manual>`, its manual level, which `:66,n,1` without a duty returns to, before `dew.n.max` and any reduction. `duty` in the reply is the duty now applied, so it is 0 while a channel that is on does not heat: without 12 V, in the first second of 12 V after a start, in the pause after a loss of 12 V, and for 100 ms after a clear. Dew current is the mean during the last 44 ms of on-time, 0 while the channel does not heat, and empty until it is measured. `probe` is empty without a probe, for up to 2 s after a start or after a probe is plugged in, and while its temperature changes by more than 2 °C a second.

## 6. Motors, cover and fan (70–89)

| Cmd | Name | Params | Answer |
|---|---|---|---|
| 70 | Stepper Channel | `n` | `M,<state>,<position>,<target>,<flags>#` |
| 71 | move to a position | `n,position` | `OK#` / `ERR,7` / `ERR,8` / `ERR,17` / `ERR,19` / `ERR,21` / `ERR,23` |
| 72 | move relative | `n,±steps` | as `:71`, without `ERR,17` |
| 73 | halt (decelerate) | `n` | `OK#` / `ERR,7` / `ERR,19` |
| 74 | set the position without moving (sync) | `n,position` | `OK#` / `ERR,4` / `ERR,7` / `ERR,8` / `ERR,19` |
| 75 | home | `n` | `OK#` / `ERR,7` / `ERR,8` / `ERR,12` / `ERR,19` / `ERR,21` / `ERR,23` |
| 76 | clear the faults of the motor supply and the motor drivers | `1` Base, `2` Extension | `OK#` / `ERR,7` / `ERR,19` |
| 80 | Flat Panel Port | | `C,<cover>,<angle>,<light_set>,<light_actual>,<light_state>,<servo_mA>,<servo_temp>#` |
| 81 | move the cover | `0` close, `1` open | `OK#` / `ERR,8` / `ERR,9` / `ERR,19` |
| 82 | halt the cover | | `OK#` |
| 83 | set the light | 0.1 mA, `0` = off | `OK#` / `ERR,7` / `ERR,19` / `ERR,21` |
| 84 | release (`0`) or hold (`1`) the servo, to move the cover by hand | `0/1` | `OK#` / `ERR,8` / `ERR,19` |
| 85 | take the present angle as closed (`0`) or open (`1`) | `0/1` | `OK#` / `ERR,8` / `ERR,19` |
| 86 | clear a Flat Panel fault | | `OK#` |
| 87 | without a parameter: read the servo test; with `<n>`, 1 to 1000: ping the servo n times, it does not move | `[n]` | `V,<state>,<sent>,<answered>,<status>#`; with n `OK#` / `ERR,7` / `ERR,8` while a test runs / `ERR,19` without 12 V, in safe mode or with `fp.fitted` = 0 / `ERR,21` after a fault |
| 88 | fan | | `A,<state>,<duty>,<rpm>#` |
| 89 | clear a fan fault | | `OK#` |

- Motor `state`: 0 not available, 1 idle, 2 moving, 3 homing, 4 halting. `target` is empty when idle. Motor `flags` (hex): bit 0 position not trusted, bit 1 home switch active, bit 2 coils powered.
- **`:70`** (MartinLaza, 2026-12-29, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8179315082): "Accept all eight"). State 0: not `fitted`, without 12 V, or in safe mode. A latched fault shows as state 1. A move that has not ended always shows 2, 3 or 4 (3: see "Home switch"), so `:70` and `:33#` agree. `position` and bit 0 count in every state. Bit 2 means that this motor has current. Bit 1: see "Home switch". Why a move ended is not shown.
- **Which moves are accepted.** If several reasons apply, the first of these is the answer: `ERR,7` wrong format or channel, `ERR,19`, `ERR,21` a latched fault, `ERR,8` a motor moves, `ERR,17`, `ERR,7` outside the travel, `ERR,23` (MartinLaza, 2026-12-29, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8179315082): "Accept all eight").
  - With a trusted position the target must be 0 to `mot.n.max`; a home switch makes this range smaller, see "Home switch". Without one, `:71` answers `ERR,17`, and `:72` moves in both directions by up to `mot.n.max` steps in one command. The number can then go below 0, and the box cannot stop at the mechanical end (MartinLaza, 2026-12-28, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8156052176): "Accept all six").
  - `ERR,23`: the move would heat the box too much, together with the moves before it. The heat of a move is `run_ma`² × time and fades by half in about 8 minutes. Wait, make the move shorter or lower `mot.n.run_ma`. After 3 minutes at 1.1 A, the same move is possible again after about 37 minutes. At 539 mA or less, waiting is never needed. A single move above 217.8 A²s is always refused. After a start the box counts as warm (MartinLaza, 2026-12-31, [#351](https://github.com/xlazam01/Upbox/issues/351#issuecomment-8262812833): "Accept all"). The moves of both motors count together. A motor at rest counts while the box tunes its driver with the run current, for example when it holds again after a loss of 12 V: about 1 A²s at 1.1 A each time. If 12 V goes away every few seconds, this adds up, and a move above 539 mA can have to wait (these three sentences: worked out from ST-14). The extra travel of `mot.n.backlash` and the turn count too, so a move down can be refused where the same move up is not (MartinLaza, 2026-12-30, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8221311039): "Accept all seven").
  - A new `:71` within about 0.3 s after a move (0.4 s if the driver stops answering, found later in the simulator) can start before the box has noticed a loss of 12 V or a fault in the move before. Both moves then end as not trusted.
- **Halt and `:74`** (MartinLaza, 2026-12-29, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8179315082): "Accept all eight"). `:30#`, and `:73` for channels 1 and 2, always answer `OK#`, also when nothing moves, without 12 V and in safe mode. `:74` takes 0 to `mot.n.max`. It works without 12 V, with a latched fault and while the other motor moves. While its own motor moves it answers `ERR,8`; in safe mode or without `fitted`, `ERR,19`. Channel 3 answers `ERR,19` to `:70` to `:74`.
- **A move goes on without the Host.** When the program closes or USB comes out, the motor goes on to its target. After reconnecting, a program must send `:32#` before `:30#` counts (MartinLaza, 2026-12-29, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8179315082): "Accept all eight").
- **Settings that end the trust.** A changed `role`, `fitted`, `usteps`, `step_size`, `reverse`, `max`, `home`, `home_dir`, `home_pos`, `cdeg_per_rev` or `steps_per_rev` makes the position not trusted, by `:52` or a profile load (MartinLaza, 2026-12-28 and 2026-12-29, [#348](https://github.com/xlazam01/Upbox/issues/348): "Accept all six", "Accept all eight"). `:24#` follows the same rule (worked out from it). The number stays. The same value again, or a refused one, changes nothing.
- **Stored positions.** The points marked with (1): MartinLaza, 2026-12-28, [#349](https://github.com/xlazam01/Upbox/issues/349#issuecomment-8165348090): "Accept all six". The points marked with (2): MartinLaza, 2026-12-31, [#349](https://github.com/xlazam01/Upbox/issues/349#issuecomment-8255986747): "Approved". The others were worked out from the accepted ones.
  - **The rule: a position survives a restart only once it is stored. If it could not be stored, the box starts with the last stored one, which may be older and still be trusted** (2). MartinLaza chose this one rule instead of a list of faults (2026-12-31, [#349](https://github.com/xlazam01/Upbox/issues/349#issuecomment-8248798894): "Use one rule"). It holds for a move, for `:74` and for a loss of trust, and for every restart: a power cut, `:22#` and `:31#`.
  - Error 4 can mean that a position is not stored. After it, compare the position with the motor after the next start, before you use `:71`. For example, you correct a wrong position with `:74` and it cannot be stored: after a restart the old, wrong one can be back as trusted. A power cut right after `:74` can do the same without error 4. The box tries again by itself every 10 s; sending the same `:74` again starts no new try, and no new error comes, also if error 4 was cleared.
  - After a move the position is stored about 0.3 s after the last step, if nothing fails (1); in the simulator after 0.15 to 0.26 s. Until then `:22#` and `:31#` answer `ERR,8` (1). A save or a fault can make it longer. If the position cannot be stored, error 4 comes.
  - After a power cut in a move the position is not trusted, also if the motor has not made a step yet: from when the box has stored that the motor moves until the position is stored again. A move that waits for the motor supply can be in that state for up to 3 s before its first step (MartinLaza, 2027-01-01, [#550](https://github.com/xlazam01/Upbox/issues/550): "Accept all five"). `position` is then that from before the move (1), or the steps sent, if the box could still store them (2). While USB keeps the box running, "Moves", "Details of moves" and "Driver reset at rest" apply instead; `position` shows the steps sent (MartinLaza, 2027-01-01, [#550](https://github.com/xlazam01/Upbox/issues/550): "Accept both").
  - `:22#` and `:31#` can answer `ERR,8` while the box tries to store a position; send them again. `OK#` does not mean that every position is stored: they do not wait for an EEPROM that fails, or for a driver that the box cannot read after `:74`, for example without 12 V.
  - Before the first step the box stores that the motor moves, and reads it back. If the EEPROM already says that the position is not trusted, there is nothing to store. This runs while the motor gets its current, so normally the first step does not come later (simulator). A `:23#` sent right behind the move command delays it by the length of that save.
  - If the box cannot store that a motor moves, the move ends before its first step with error 4, and the position stays trusted (1); after a restart the rule applies. Coils that were off are off again. The next move command tries again.
  - If the stored positions cannot be read at a start, error 4 comes, no position is trusted, and no motor moves (2). **Only a restart helps**, because the box reads them only at a start. Until it could read them, `:74` can answer `ERR,4`, and a `:72` can be accepted but then ends before its first step with error 4. So does a `:75` (MartinLaza, 2027-01-02, [#566](https://github.com/xlazam01/Upbox/pull/566#issuecomment-8302815524): "Accept all"). If the EEPROM does not answer at all, the settings are the defaults, so no motor is `fitted`, and both can answer `ERR,19`.
  - At each start that finds stored positions, the box stores them once more, but not in safe mode (2). If it cannot, error 4 comes and it no longer trusts them; `:70,n#` still shows the numbers. This can also undo a `:74`, or end a move before its first step, that came right after the start. So after error 4 read `:70,n#` again.
  - A restart does not make a position trusted that was stored as not trusted. A stored position is trusted only with the axis settings and `fitted` it was stored with (1). So after a change of `usteps` and a `:74`, save with `:23#`; without it the position can be not trusted after a restart.
  - An update keeps the positions (1). But firmware from before [#349](https://github.com/xlazam01/Upbox/issues/349) and the bring-up firmware move motors without storing it. After using one of them, set the position again or home.
  - After a start with a trusted position the driver is set back to its place before the coils come on, as after a driver reset at rest. Exception: the position was set with `:74` before the box had read the driver since its last start, for example without 12 V. Then the motor can jump by up to two full steps when its coils come on.
  - In safe mode the box neither reads nor stores positions: `:70,n#` shows 0, not trusted. The next normal start reads them again.
- **The step counter of the driver.** After every move, and after a start if the driver kept its power, the box compares the steps sent with MSCNT, the driver's own counter. If they differ, the position is not trusted (MartinLaza, 2026-12-28, [#349](https://github.com/xlazam01/Upbox/issues/349#issuecomment-8165348090): "Accept all six"). After a move, a difference of less than one step is allowed, because the driver can round after a change of `usteps` (2, as under "Stored positions"). The position also stops being trusted when the counter changes at rest. No message or error comes. The counter does not show:
  - a motor that stalled or was turned by hand, also while the box was off. Up to two full steps are pulled back when the coils come on. Beyond that the position is wrong by a multiple of four full steps (64 steps at 16 microsteps);
  - an error of a multiple of four full steps.
- **Home switch** ([#288](https://github.com/xlazam01/Upbox/issues/288)). It counts for a motor with `mot.n.home` 1 or 2. The points marked with (1): MartinLaza, 2026-12-31, [#288](https://github.com/xlazam01/Upbox/issues/288): "Accept all". The points marked with (2): MartinLaza, 2026-12-31, [#288](https://github.com/xlazam01/Upbox/issues/288): "Accept both". The points marked with (3): MartinLaza, 2027-01-02, [#566](https://github.com/xlazam01/Upbox/pull/566#issuecomment-8302815524): "Accept all", and six corrections of them on the same day, [#566](https://github.com/xlazam01/Upbox/pull/566#issuecomment-8311023449): "Accept all six".
  - The box takes the switch as home only after it has seen it become active and release again. From the first step of a homing until it has finished, the position is not trusted. A finished homing sets it to `home_pos`, trusted; one that ends in any other way leaves it not trusted. A homing halted before its first step leaves the trust as it was. (1)
  - A move turns into a homing, and ends at `home_pos` instead of its target, when the switch is active where the position does not allow it (1):
    - Allowed with a trusted position: the switch becomes active on the way towards home within 2 full steps of `home_pos`. Or it is active at the start of a move, or becomes active on the way out, within 100 full steps + `mot.n.backlash` of `home_pos`. The count then stays as it is. (1)
    - Without a trusted position nothing is allowed, except to move away from a switch that is active at the start. (1)
  - A homing goes fast to the switch, back until it releases, slowly to the switch, back until it releases, and by count to the place of the slow hit. If the switch is active at the start, the first part is left out, and a `:75` makes the slow approach twice. The fast parts run at `mot.n.speed`, but never so fast that slowing down takes more than 50 full steps; the slow one at no more than 25 full steps/s. (3)
  - The slow approach counts only if an earlier hit of the same homing was in the same place: no more than 2 full steps apart. Further in, the limit is smaller, because the box takes the earlier hit as up to 5 ms late: by the way of 5 ms at the speed limit of the move or the part of the homing that made it, and 1 step, so by up to 6 steps with the default settings. If that is more than 2 full steps, even the same place does not count, and another slow hit has to confirm it: at 16 microsteps from 6400 steps/s on, at 1 microstep already with the default settings. If the slow approach does not count, the motor approaches once more. If that does not match either, the homing ends with error 1. (3)
  - A move that turned into a homing does not search the travel for the switch. If the switch is not found again where it was hit, it ends with error 1. (2)
  - If the switch does not release within 100 full steps + `mot.n.backlash`, or is not found within 1.1 × `mot.n.max`, the homing ends with error 1. To go on without the switch, set `mot.n.home` 0, then `:74`. (1)
  - With a home switch, the travel is `home_pos` to `mot.n.max` (`home_dir` 0) or 0 to `home_pos` (`home_dir` 1). A target outside it answers `ERR,7`, and the extra travel for backlash stops at `home_pos`. (1) `:74` still takes 0 to `mot.n.max`, and `:72` without a trusted position keeps its limit. (3)
  - For a motor with a home switch, `ERR,23` counts the longest homing too: for `:75` all of it, for other moves the part after the switch was hit. (1) So even a short move above 539 mA can have to wait, for example after a start of the box. If that homing alone is above 217.8 A²s, waiting does not help. With a long `max`, `:75` then always answers `ERR,23`. With a very low `speed` or `accel` every move can do so, most of all with a large `backlash`, also at 539 mA or less. Raise `speed` and `accel`, or lower `max`, `backlash` or `run_ma`. (3)
  - At rest the switch changes only bit 1 of `flags`. Bit 1 also counts without 12 V; it is 0 with `mot.n.home` 0 and in safe mode. (1) It follows the switch after 5 equal reads, 1 ms apart. If the cable is off, the input reads as an open switch: bit 1 is then set with `mot.n.home` 2, and 0 with 1. (3)
  - `:75` needs no trusted position. If several reasons apply, the first of these is the answer: `ERR,7`, `ERR,19`, `ERR,21`, `ERR,8`, `ERR,12` no home switch in the settings, `ERR,7` a position beyond ±1,000,000,000, `ERR,23`. (3)
  - `:70` shows state 3 from `:75` on, with `home_pos` as `target`. When a move meets the switch where it is not allowed, bit 0 is set at once, but state 2 and the old `target` stay until the motor has stopped and the homing begins. After a halt, `:70` shows state 4 until the motor stands. A motor that stands already, or is slow enough to stop at once, can be idle in the next answer. `position` goes on counting from the old number, so it can go below 0 or above `mot.n.max`; only a finished homing changes it to `home_pos`. With a home switch, a move ends 20 ms after its last step, because the box reads the switch there once more; a move that is halted or cut does not wait for that. (3)
  - A halt, a loss of 12 V or a fault ends a homing for good, as it ends a move. It also ends a move that has met the switch where it is not allowed: no homing follows, and the position is not trusted. A homing that waits while setting the driver back fails goes on, because it needs no position. (3)
  - **Limits** (3):
    - That a switch bounces for less than 5 ms is assumed and not measured. With less, a switch cable that comes off once and comes back once, or stays off, makes no trusted home that is more than 2 full steps off with the default settings (simulator). With `speed` 20000 and `accel` 100000 it was up to 4 full steps. With 8 ms of bounce it was up to 3.75 with the default settings, and up to 5 with that speed and `accel` (simulator).
    - If the cable comes off and back twice in one homing, a trusted home can be hundreds of full steps off (simulator).
    - A wrong position is not always noticed. If a move reaches the switch and the position is wrong by up to 2 full steps, it stays so; with a high `accel` and bounce it can be a few more (up to 7 at 1 microstep in the simulator). A move that starts while the switch is active notices it only once the position is more than 100 full steps + `mot.n.backlash` from `home_pos`, so the motor can go up to that far further behind the switch. If the motor stops before the switch, or if the cable is off and `mot.n.home` is 1, it is never noticed, however wrong it is. If you are not sure, send `:75`.
    - Error 1 can come although the switch works (simulator):
      - The motor stands more than 100 full steps + `mot.n.backlash` behind the place where the switch releases, for example because a fast move met the switch and was then halted. Each `:75` moves the motor that far outward, so send it again until it finds home: up to three times after a halt at `speed` 4000 and the other settings at their defaults.
      - A move away from the switch had a wrong position. Send `:75`.
      - At 1 microstep, a very fast move met the switch, and the switch bounced: above about 13,000 steps/s with the hysteresis of the switch that was measured, and less with more hysteresis (simulator). Send `:75`.
      - The drive has much more play than `mot.n.backlash` says. Then error 1 comes every time: set the right play.
    - Leave room behind the switch, because the motor runs past it before it stops: by up to about `speed`² / (2 × `accel`) + `speed` / 100 steps, 260 with the defaults, and in a homing never by more than 100 full steps. If something blocks the motor there, it loses steps. A homing still finds the right place if the slow approach has room, 45 steps with the defaults; with less room it can end with error 1 (simulator).
- The Rotator uses the same commands in steps; `mot.n.cdeg_per_rev` and `mot.n.steps_per_rev` of its channel let the Host convert to an angle.
- **Backlash.** Every move ends in the direction of rising positions. A move down goes `mot.n.backlash` steps past its target and comes back (MartinLaza, 2026-12-28, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8156052176): "Accept all six"), but it does not go below 0 (from the plan for #348), or below `home_pos` with a home switch and `home_dir` 0. A homing always ends with a motion towards the switch. With `home_dir` 0 positions fall in that direction, so the play is not taken out (see "Home switch"; MartinLaza, 2027-01-02, [#566](https://github.com/xlazam01/Upbox/pull/566#issuecomment-8302815524): "Accept all"). The sub-points on play that is left, on play that is not known and on the present position: MartinLaza, 2026-12-30, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8221311039): "Accept all seven".
  - Both parts are one move. State 2, `S,2` in `:33#`, the commanded `target` and `ERR,8` for other commands last until the end. `position` shows every step, so it passes the target and comes back. In between the motor stands for about 20 ms (assumed until the bench confirms it).
  - A halt in either part ends the move where the motor then stands. It never comes back by itself. The position is exact and trusted, up to `mot.n.backlash` steps past the target (exceptions: see "Moves"). A loss of 12 V or a fault ends the move for good, also between the parts, and the position is then not trusted.
  - The box remembers how much play is left, for example after a halt. A move up that is too short to take it out first goes down, to `mot.n.backlash` steps below its target, but not below 0 or the home switch.
  - After a start of the box, also with a trusted position, after a new `mot.n.backlash`, and when the position stops being trusted, the box does not know how much is left and takes all of it as left. So the next short move up first goes down as well. `:74` alone does not change what the box remembers.
  - Closer to 0 than `mot.n.backlash`, the play is not taken out completely: at target 0 all of it is left.
  - `:72` without a trusted position makes no extra travel, in either direction. Its play counts, so the next move with a trusted position takes it out.
  - `:71` to the present position moves nothing, also when play is left. To take it out, move somewhere else and back.
  - With the default speed and acceleration, a move down by 100 steps takes 0.4, 0.6 or 1.0 s longer with a backlash of 50, 100 or 200 steps (simulator). It is never more than 2 × (`backlash` / `speed` + `speed` / `accel`) + 0.02 s. Very short moves come close to that when `backlash` is near `speed`² / `accel`, 500 steps with the defaults, or above it (calculated).
- **Coils.** After a start the coils are off until the first move or homing (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all six"). After a loss of 12 V a motor that was holding holds again if its driver kept its settings. Else the coils stay off until the next move or homing, and warning bit 2 of `:40#` is set: while the motor holds, that happens after about 5 ms without 12 V (calculated) (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all eleven"). If the box notices the loss within these 5 ms and switches the coils off, it happens later: after up to about 0.1 s if the driver keeps its settings for 0.24 s without current, and after up to about 0.7 s if it keeps them for 1 s, the worst case (simulator) (MartinLaza, 2027-01-01, [#550](https://github.com/xlazam01/Upbox/issues/550): "Accept all five").
  - Coils that went off at rest stay off until the next move or homing. No setting switches them on (MartinLaza, 2026-12-28, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8156052176): "Accept all six"). That holds after `hold_ma` below 34, `idle_off` and `fitted` 0, and also for a profile load, for 12 V that comes back and for `:76,1#`. It is the same when the setting is changed back at once, also in one packet (the last sentence: MartinLaza, 2026-12-30, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8221311039): "Accept all seven").
  - `mot.n.idle_off` counts from when the run current ends, 0.05 s after the last step. The coils go off at that moment; while the other motor has current, up to about 0.1 s later (calculated; 0.04 s in the simulator), and up to about 0.4 s later if the driver stops answering just then, which is fault 14 or 15 (simulator: 0.32 s; a save adds its length). A halted move, and one that ended before its first step, start the time again. A refused command, `:71` to the present position, `:74`, a save, `:76,1#` and a loss of 12 V do not (MartinLaza, 2026-12-30, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8221311039): "Accept all seven"). If the other motor starts within that 0.05 s, the run current ends then, and the time counts from there (found later).
  - A new `idle_off`, also from a profile load, counts from the last move too: if the motor has rested longer already, its coils go off at once. The same with `hold_ma` below 34 (MartinLaza, 2026-12-30, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8221311039): "Accept all seven"). So a profile load can switch motor coils off: with `mot.n.fitted` 0 (also when the profile does not list it), with a `hold_ma` below 34, or with an `idle_off` that has already passed (MartinLaza, 2026-12-30, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8230467078): "Yes, merge it").
  - While the coils are off, the position stays trusted (MartinLaza, 2026-12-28, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8156052176): "Accept all six"). The shaft can settle by up to half a full step. The coils pull it back at the next move. If the load turned it by more than two full steps, the position is wrong by four full steps or a multiple (64 steps at 16 microsteps), and the box cannot see it (calculated).
- **Moves.** State 2 begins with the command; the first step follows up to about 0.3 s later (calculated), or later if the motor supply has just come on, see "Driver reset at rest". A move that has not started after 3 s ends with error 2, and its position stays trusted. `:73` and `:30` slow down with `mot.n.accel`; the position is then exact and trusted, except in a homing, or once a move has met the home switch where it is not allowed (see "Home switch"; MartinLaza, 2027-01-02, [#566](https://github.com/xlazam01/Upbox/pull/566#issuecomment-8302815524): "Accept all"). While a motor moves, `:52` answers `ERR,8` for all its `mot.n` settings. A loss of 12 V ends a move for good, even one of 1 ms. `position` then shows the steps sent and is not trusted (MartinLaza, 2026-12-28, [#347](https://github.com/xlazam01/Upbox/issues/347): "Accept all five"). The same applies to fault 8, to a fault or a reset of the driver of that motor, and to a fault of the other driver that takes the current from both motors.
- **Driver reset at rest.** After a driver reset at rest the box sets the driver back to its place before the coils come on, and the position stays trusted. If that fails, the position is not trusted (MartinLaza, 2026-12-28, [#347](https://github.com/xlazam01/Upbox/issues/347): "Accept all five"). A loss of 12 V, fault 8, fault 14 or 15, and `fitted` 0 can all reset the driver. That it counts steps with its coils off is assumed until the bench confirms it. The three points below: MartinLaza, 2026-12-28, [#347](https://github.com/xlazam01/Upbox/issues/347#issuecomment-8165087983): "Accept all three". The times after `fitted` 0 and after a cleared fault, and the cases under the third point, were worked out later from the same rules.
  - The first step can come up to about 0.7 s after the command if 12 V has just come back, and up to about 1.7 s after `fitted` was 0, after fault 8, 14 or 15 was cleared, or after a start of the box, because the supply then stays off for 1 s first (calculated; 1.6 s in the simulator; a save adds its length). If the I/O expander misses one transfer just then, it can take up to about 2.8 s. A second one, or a save in that time, can end the move with error 2; its position stays trusted (MartinLaza, 2026-12-31, [#550](https://github.com/xlazam01/Upbox/issues/550): "Accept all").
  - A move that waits while setting back fails ends without a step. If the position was not trusted before, the move goes on, and a homing always does (see "Home switch").
  - After a move that was cut, a position set with `:74` holds only once the box has read the driver again. Until then `:74` answers `OK#`, but if the box then finds that the driver was reset, the position becomes not trusted, because nobody knows where that driver stood. No message or error comes: bit 0 of `flags` in `:70,n#` is set again, and `:71` answers `ERR,17`.
    - 12 V is away: the box finds it up to about 0.5 s after 12 V is back (calculated). So set the position after that, or read `:70,n#` then and set it again if bit 0 is set.
    - 12 V is there, and the driver was reset by itself: the same, up to about 0.2 s after the end of the move (calculated).
    - After fault 8, 14 or 15 the box finds it only after `:76,1#`, about 1.7 s later at most (calculated), and not before the driver answers again.
    - The driver was not reset, for example in a loss of 1 ms: the position holds from the first `:74` on.
    - It is stored as trusted only when the box has read the driver, as long as the box has not been restarted since the cut move.
  - After such a reset the motor can still jump by up to two full steps when its coils come on, although the position was set and is trusted. So set it again after the first move, or home. Told to MartinLaza on 2026-12-29 with the merge of [#528](https://github.com/xlazam01/Upbox/pull/528) ([#347](https://github.com/xlazam01/Upbox/issues/347#issuecomment-8178977745)).
  - The same jump can come after the first `:74` after a start of the box at which the position was not trusted: the coils are off, and the shaft can stand anywhere. Set the position again after the first move, or home. The same holds for a `:74` while the coils are off for another reason, such as `idle_off` (worked out from it).
  - **One exception** (MartinLaza, 2026-12-30, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8203224726): "Yes, merge it", and "[Yes](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8215210058)" to the corrected times below): whenever the box writes the one register that lets current into the coils of a motor (GCONF) while the drivers are enabled, a driver reset in the less than 10 ms (calculated) around that write can make this motor jump by up to two full steps, and its position is then not trusted. A loss of 12 V in that time that resets the driver has the same result, because the box cannot tell the two apart. It is an exception to the first point under "Details of moves".
    - The drivers are enabled, both with one line, from when the first motor gets current until the box switches the last one off.
    - The box writes this register when the coils get current for the first time after the driver lost its settings (12 V or the motor supply was off, a driver reset, a cleared fault, `fitted` 0), or after a new `mode` that came while they were off; when `mode` changes while the motor holds; and again if one of these writes failed. `run_ma` across 300 in `mode` 0 counts as a new `mode`. At rest, without such a command, it does not write it.
    - It looks for a reset just before and just after. If it finds one after while the drivers are enabled, it switches the coils off, and the position is not trusted, also if the motor did not jump. No other write lets current into a driver that was reset. While the drivers are not enabled, no motor has current: the position stays trusted, and the box enables them only after a second look that finds no reset.
    - Bit 0 of `flags` comes later than the jump. Until then `:70,n#` can show the position as trusted although the motor jumped, and `:71` and `:72` can be accepted; in the simulator each of those moves that sent a step ended as not trusted.
      - These times are for a reset around this write, before the first step. Normally bit 0 comes after up to about 50 ms (simulator).
      - After a loss of 12 V: up to about 0.5 s after 12 V is back (calculated; 0.4 s in the simulator).
      - The driver stops answering: bit 0 comes up to about 0.3 s after the jump (found later in the simulator). If fault 14 or 15 comes, which is possible from about 0.2 s of silence, bit 0 comes only after `:76,1#`, up to about 1.7 s later (calculated; 1.4 s in the simulator), and not before the driver answers again. A restart or a changed `fitted` sets it too. Exception (MartinLaza, 2026-12-31, [#349](https://github.com/xlazam01/Upbox/issues/349#issuecomment-8255986747): "Approved"): a restart that does not wait for the record, which is a loss of all power (12 V and USB) or a reset of the controller such as the watchdog, after the jump but before the box has stored that the position is not trusted. After it the position can be trusted and wrong by four full steps. A save delays that record by up to its length. `:22#` and `:31#` wait for it with `ERR,8`; if the EEPROM fails, the rule under "Stored positions" applies.
      - A reset later in a move, when steps are already being sent: bit 0 comes by itself, up to about 0.2 s after the reset. If the driver also stops answering, up to about 0.5 s, with or without fault 14 or 15 (found later in the simulator).
      - A save in that time adds up to its length.
- **What the box cannot see.** A dip of the motor supply that is too short for its two reads 10 ms apart, while 12 V at the input stays up, can cost steps in a move. (The sentences on the step counter in this point: MartinLaza, 2026-12-31, [#349](https://github.com/xlazam01/Upbox/issues/349#issuecomment-8255986747): "Approved".) The step counter of the driver shows them if the driver does not count without supply, which is assumed. The position then stays trusted only if the steps that the driver missed are a multiple of four full steps (64 steps at 16 microsteps). **Limit:** a dip can leave the driver running but the motor too weak to follow. The driver then counts every step, so any number of steps can be lost and the position stays trusted (worked out, not run). In the simulator, dips of 1 to 9 ms were all found at 1000 steps/s; at 4000 steps/s 28 of 240 were not. If the driver does count, the position stays trusted. Apart from the limit above, lost are at most the steps sent during the dip and in the time until the driver takes steps again, for which 30 ms are assumed. The bench has to show whether this happens.
  - Dips shorter than 5 ms: the driver keeps its settings, so only the step counter can show them. In the simulator almost every such dip while steps were being sent cost steps (found later). By the rule above that is at most 35 steps at 1000 steps/s, 140 at 4000 and 700 at 20,000 (calculated).
  - Longer dips: a driver whose motor has current forgets its settings after about 5 ms without supply (calculated, not measured), and the box finds that. The position is then not trusted.
  - A longer dip can also leave the settings as they were when the driver has current for less than about 5 ms of it, because the coils come on or go off during the dip or were off just before the move. Without current the driver keeps its settings for about 0.25 s at 12 V (from the measured fall of the supply to its typical reset level), and for up to about 1 s in the worst case (calculated). In the simulator this cost at most 16 steps at the start or the end of a move, with dips of up to about 0.25 s, both for a driver that keeps its settings for 0.24 s without current and for one that keeps them for 1 s (found later in the simulator) (MartinLaza, 2027-01-01, [#550](https://github.com/xlazam01/Upbox/issues/550): "Accept all five"). The step counter shows these too, with the same exception.
  - If the driver remembers its settings for 30 ms with current, instead of 5 ms, dips of up to 30 ms can cost more: at most 60 steps at 1000 steps/s, 240 at 4000 and 1200 at 20,000 (calculated).
- **Details of moves** (MartinLaza, 2026-12-28, [#347](https://github.com/xlazam01/Upbox/issues/347): "Accept all six").
  - A loss or a fault before the first step ends the move, and the position stays trusted.
  - The box sees a loss of 12 V up to 0.1 s late and a driver fault or reset up to 0.2 s late (up to about 0.5 s after a reset in a move if the driver also stops answering, found later in the simulator). So the position can still become not trusted for about 0.3 s after a move has ended (0.4 s if the driver stops answering, found later in the simulator), and longer while settings are being saved: until 12 V, the motor supply and the driver were all looked at again.
  - After a move that ended before its first step, coils that were off are off again.
  - `:71` to the present position, and `:72` with 0, answer `OK#`. Nothing moves, and the coils stay as they are.
  - `:73` before the first step ends the move at once.
  - The run current stays on for 0.05 s after the last step, or until the other motor starts, if that is sooner. A loss of 12 V, a fault that switches the coils off, or `fitted` 0 ends it at once (these exceptions were found later). That time is assumed until the bench confirms it. With `hold_ma` below 34 the coils then go off.
- **Motor supply.** It is on while a Stepper Channel is `fitted`, 12 V is there and fault 8 is not set. When the box has switched it off, it stays off for at least 1 s. After a loss of 12 V alone it comes back at once (MartinLaza, 2026-12-31, [#550](https://github.com/xlazam01/Upbox/issues/550): "Accept all"). The same can apply if 12 V goes away up to about 0.25 s after the second of the two reads that lead to fault 8, because the box then takes the signal for a part of the loss. A save in that time adds up to its length (simulator) (MartinLaza, 2027-01-01, [#550](https://github.com/xlazam01/Upbox/issues/550): "Accept both"). Fault 8: its eFuse signalled a fault in two reads 10 ms apart. The coils of both motors and the supply go off at once; the fault shows up to 0.25 s later, when the box has measured that 12 V was there (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all eleven"). A short can also take 12 V away before that: fault 8 also comes after three such losses in a row, each within 1 s of the supply coming on (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all six"). Once the supply has stayed on for 1 s, the count starts again at 0. A supply that is switched off earlier with `fitted`, and a loss while it is off, leave the count as it is.
  - **Current from a motor.** The eFuse signals also when a motor pushes current back into its supply, as a fast move in `mode` 0 can do. Fault 8 comes as for an overload, and fault 18 with it at the same moment (MartinLaza, 2026-12-31, [#548](https://github.com/xlazam01/Upbox/issues/548): "Approve all four"). Fault 18 comes only if a motor was moving when the eFuse signalled, or had made its last step up to 60 ms before, and its driver still answered without a fault once the supply was off. An overload would have emptied that supply. It does not prove that the motor was the source. In doubt fault 8 comes alone, so without 18 it can still have been a motor (MartinLaza, 2026-12-31, [#548](https://github.com/xlazam01/Upbox/issues/548#issuecomment-8262930360): "Accept all four").
  - Both reads have to fall into the pulses of the motor, so such a move can go on for a while: 1.1 to 1.5 s from its start at 20,000 steps/s (measured with one motor).
  - Set the position again about 1.7 s after `:76,1#`, or home. Set earlier, it does not stay trusted if the driver lost its settings meanwhile (MartinLaza, 2026-12-31, [#548](https://github.com/xlazam01/Upbox/issues/548#issuecomment-8262930360): "Accept all four"; the 1.7 s: 2027-01-01, [#550](https://github.com/xlazam01/Upbox/issues/550): "Accept all five"). See "Driver reset at rest".
- **Motor drivers.** Faults 14 and 15, with the sticky error 5: the driver of Stepper Channel 1 or 2 does not answer, reports a short of a coil, or is at 143 °C or more. They show within about 0.5 s, and after `:76,1#` a driver that stays silent shows again after up to about 1.7 s. The coils of that motor stay off, and the other channel works on. Only when a driver stops answering while its motor has current do both motors lose it, because the box cannot switch off that one alone. Until the fault is cleared, commands to either motor are refused. After `:76,1#` or a restart the other motor works again, also while that driver stays silent (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all eleven"). A short of the motor supply silences both drivers too, but shows as fault 8 only: the box reports a driver only after two reads of the eFuse without a fault. Those reads wait while settings are being saved, so faults 14 and 15 can then show later, by up to 0.05 s and the length of two saves. The coils do not wait for that. Exception: when saves follow each other without a pause and the short lasts, 14 or 15 can still show next to fault 8.
- `:76,1#` clears faults 8, 14, 15, 18 and warning bit 2; a restart does too. After a restart a short gets one more try, about 0.2 s (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all six"). Coils that a fault switched off stay off until the next move or homing, and error 5 stays until `:34,0#`. A fault that is still there comes back. `:76,2#` answers `ERR,19` without an Extension Module. In safe mode `:76` answers `ERR,19`, and the drivers are off (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all eleven").
- `cover` follows ASCOM `CoverStatus`: 0 not present, 1 closed, 2 moving, 3 open, 4 unknown, 5 error. `angle` is the servo's own reading, 0–4095.
- `light_state`: 0 off, 1 at the set current, 2 dimmer than set: limited by the power cap, by `fp.light_max` lowered later, or by what this box can reach (at least 140 mA), 3 off after a short, or because no panel is connected, or because the panel needs more voltage than the 12 V input leaves (fault 11). State 3 can also come with a healthy panel when the input is above 13.9 V: at 13.94 to 14.95 V, depending on the box, the port's own over-voltage protection switches its supply off. A client taking flats must check for 2, because the light is then dimmer than asked.
- **Light.** `light_actual` is the current the box sets after all limits, not a measured one. The light comes on about 0.3 s after `:83`. Until then `light_state` is 0 and `light_actual` 0, while `light_set` already has the new value. The light stays on until `:83,0#`, also without a Host; the one exception is a 12 V that keeps jumping, see below. After a loss of 12 V or a reset it stays off until commanded (repeated from FW-42).
- `:83` above `fp.light_max` answers `ERR,7`. A limit lowered later dims the light at once, and `light_set` stays. A limited light goes down at once and up at most once a second; take flats when `light_actual` no longer changes.
- `:83` with a current answers `ERR,21` after a short until `:86#`. The clear leaves the light off. A reset forgets the short.
- `:83` with a current answers `ERR,19` without 12 V and with `fp.fitted` = 0. `:83,0#` always works, except in safe mode, where `:83` answers `ERR,19`. `fp.fitted` set to 0 switches the light off, also by a profile load (repeated from FW-53).
- Firmware that does not drive the cover yet answers `cover` 0 and leaves `angle`, `servo_mA` and `servo_temp` empty; capability bit 2 is then 0.
- When 12 V jumps up by more than about 1 V, the light can go dark for 0.3 s, while the box checks for a short; `light_state` is 0 then. After five such jumps with less than 10 s of light in between, the light goes off until commanded, without a fault. After a real short or without a panel, `light_state` is 0 for about 0.1 s before it is 3, or up to 1.1 s while the input is below 10.5 V.
- **Servo test** ([#354](https://github.com/xlazam01/Upbox/issues/354#issuecomment-8131253669)). `state`: 0 none since the start, 1 running, 2 all n answered, 3 ended after three unanswered packets, 4 broken off, because 12 V, the panel or `fp.fitted` went away, the supply had a fault, was on for 8 s, or did not come on within 8 s. `status` is the error byte of the last answer in hex, empty before the first one: bit 0 voltage, 1 position sensor, 2 temperature, 3 current, 5 overload. 1000 pings take about 7 s. The box sends nothing more after three unanswered packets in a row until `:86#` or a restart; a loss of 12 V does not change that (FW-43).
- The servo has its supply only during a test, for 8 s at most, unless the light is on. While the light is off, the box cannot see LED− touching ground: the supply for the servo then also feeds the LEDs, without a current limit.
- Fault 17 is set after three unanswered packets, and when an answer reports an error. It stays until `:86#` or a restart. After an error in an answer a running test goes on; a new `:87,<n>#` answers `ERR,21`.
- Fault 10: the eFuse of the Flat Panel Port signalled a fault in two reads 50 ms apart. Light and servo lose their supply at once; the fault shows up to 0.25 s later, when the box has measured that 12 V was there. `light_state` is then 0, and `:83` with a current and `:87,<n>#` answer `ERR,21` until `:86#`. An over-voltage is no such fault: it shows as fault 11. A short of the supply pin while the light is on can show as fault 11 first.
- After a fault 11 because LED− touches ground or no panel is connected, the servo gets no supply either until `:86#`. After a short of the LEDs the servo still works.
- Fan `state`: 0 not fitted, 1 idle, 2 running, 3 stalled, 4 failed. State 3: the fan stood still or its eFuse signalled a fault, and the box tries again after 10 s without supply. It goes back to 2 when the fan turns. Fault 12 is set in states 3 and 4. `duty` is the applied one, 0 while the fan has no supply.
- **Fan.** After each switch-on, each time 12 V comes back, and after `:89#` in state 4, the fan runs at 100 % until it has turned at 10 % of `fan.rpm` or faster for 2 s without a break, but for at least 4 s and at most 10 s, because the lowest duty may not start it and a fan that still turned starts late. If it does not turn after these 10 s, the state is 3. A fan that stops later gives state 3 after about 3 s. A blocked fan reaches state 4 about 70 s after its first start. `rpm` is the mean over the last second, in steps of 30 rpm, with two pulses per turn. It is empty in the first second after a switch-on, and 0 while the fan is off. At `fan.min` a fan that stands still gives no alarm, unless `fan.min` is 100.
- After the third failed restart the state is 4. A fan that only stands still keeps its supply, because it can be a fan without a tach wire; after a fault of its eFuse the supply stays off.
- Only `:89#`, a restart of the box or `fan.fitted` = 0 gives three new restarts, however long the fan ran in between. A restart that ends before it shows a result, because 12 V or the need for cooling went away, does not count. After `:89#` the fan starts again by itself if the box is warm, at the latest after 10 s. If it still has its supply, the new start begins at once, without switching the supply. A fan that is still blocked therefore goes to state 3 after 10 s, also at `fan.min`.
- In safe mode the fan is off and its state is 0, because `fan.fitted` is not read. Without 12 V the state is 1, or still 3 or 4 after a fault; the fan comes back with 12 V.

## 7. Environment (90–99)

| Cmd | Name | Params | Answer |
|---|---|---|---|
| 90 | Ambient Sensor | | `W,2,<t>,<rh>,<dew>#` / `ERR,14` |

`:90#` has AstroUniBoard's format; source `2` means an external sensor. The inside-air sensor is in `:40#` and is never used as ambient.

## 8. Error codes

Codes 0–17 are the family's. A sticky fault stays in `:33#` and `:34#` until cleared; a rejection appears only in the reply.

| Code | Name | Kind | UpBox use |
|---|---|---|---|
| 1 | home timeout | sticky | home switch not found within the travel, not found again in the same place, or it does not release. See "Home switch" in section 6 of PROTOCOL |
| 2 | move timeout | sticky | motor or cover did not finish in time, or a motor did not start within 3 s |
| 4 | EEPROM missing or write failed | sticky | also: a motor position could not be stored or read; a move can then end before its first step. As a rejection: `:74` after a start that could not read the stored positions. See "Stored positions" in section 6 of PROTOCOL |
| 5 | motor driver not answering, overtemperature or short | sticky | |
| 7 | bad parameter | rejection | also an unknown key, or a target outside the travel |
| 8 | busy | rejection | also a setting of a motor that moves, and `:22#` or `:31#` while the box tries to store a position |
| 9 | not calibrated | rejection | cover angles not taught |
| 10 | unknown command | rejection | |
| 11 | bad format or too long | rejection | |
| 12 | not possible in this setup | rejection | homing without a home switch configured |
| 13 | motor stalled | sticky | |
| 14 | sensor missing or no valid reading | rejection | |
| 16 | not identified | rejection | |
| 17 | position not trusted | rejection | absolute move before homing or `:74` |
| **18** | protected | rejection | switching off a protected Power Output |
| **19** | not available | rejection | no 12 V, no Extension Module, or safe mode |
| **20** | profile refused | rejection | `:58#` names the key |
| **21** | latched fault | rejection | clear the fault first |
| **22** | setting conflict | rejection | value valid by itself, but not with another setting; `:58#` names the key |
| **23** | thermal limit | rejection | the move would heat the box too far, alone or together with the moves before it; make it shorter or lower the current. Waiting helps only if it is not too much alone |

3, 6 and 15 are not used. 18–23 are new in the family and must be reserved in the OpenWheel and AstroUniBoard documents.

## 9. Typical Host session

1. Find ports by VID and PID. Open the port with its final settings and do not change them afterwards. Discard what arrives in the first 100 ms: it can be an answer meant for the Host before.
2. Send `:25#` until it answers, then `:32#`. Accept only `UPBOX`, a supported protocol version and, when reconnecting, the same serial.
3. Read `:53` for every setting once (names, limits), then `:57#` for the active profile.
4. Poll about once a second: `:33#`, `:60#`, `:63#`, `:65#`, `:90#`, and `:70` / `:80#` for the parts in use. Poll a moving part faster.

## 10. Firmware image marker

Every image contains the ASCII bytes `UPBOX-IMG:<model>;`, for example `UPBOX-IMG:BASE1;`. An updater looks for it before sending `:31#` and refuses a file without it.
