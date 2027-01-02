# REQ-FW: Firmware specification

Status: **DRAFT 0.1** (2026-12-22), awaiting MartinLaza's review · Owner: MartinLaza

What the UpBox v1 firmware does and how it is built. The Host's view is [PROTOCOL](../PROTOCOL.md); settings and Rig Profiles are in [PROFILES](../PROFILES.md). Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). Hardware facts come from the block contracts, which stay in force; this document collects the duties they give the firmware (table at the end).

**SHALL** is mandatory. **Check**: **UNIT** is a test on the PC, **SIM** a test against the simulator, **HIL** a scripted test on the board, **HR** human review.

## Decided

| Decision | Source |
|---|---|
| STM32Cube HAL/LL with PlatformIO, superloop without RTOS, restricted C++17, ROM USB DFU for updates | ADR 0001 |
| Runs on the STM32G0B1 and G0B0, image ≤ 256 KB | ADR 0010 |
| OpenWheel family protocol, settings by key | ADR 0014 |
| One Rig Profile in the box, library in files on the Host, device IDs stay with the hardware | ADR 0015 |
| Outputs keep their state when the Host disconnects; no Host watchdog | [#9](https://github.com/xlazam01/Upbox/issues/9) |
| Faults latch off and wait for the Host; no automatic retry (the fan has three). Exception, off by default: a Power Output can retry after an overcurrent trip (FW-12) | [#10](https://github.com/xlazam01/Upbox/issues/10), FN-08; exception: [#311](https://github.com/xlazam01/Upbox/issues/311) Q20, MartinLaza, 2026-12-22; new retries only after a clear or a power-on: [#326](https://github.com/xlazam01/Upbox/issues/326), MartinLaza, 2026-12-23 |
| Details of the trip and the retry: inrush time also when 12 V comes (FW-10), no judging in the first 3 ms after a switch-on (FW-11), the retry setting counts at the trip (FW-12), and how a latched output, a waiting retry and safe mode look to a Host (PROTOCOL section 5) | [#455](https://github.com/xlazam01/Upbox/pull/455), MartinLaza, 2026-12-23: "Approve all six" |
| Temperature compensation of focusers stays in the client | [#5](https://github.com/xlazam01/Upbox/issues/5) |
| Dew heating is reduced before the input latch acts (FW-14) | MartinLaza, 2026-12-22; how, and that the set level stays visible: [#345](https://github.com/xlazam01/Upbox/issues/345), MartinLaza, 2026-12-28: "Accept all five" |
| Motor heat limit from the measured inside air, in place of the fixed rest of ST-14, which allows such a model (FW-33) | MartinLaza, 2026-12-22 |
| Stepper Channel 2 is Focuser 2 or the Rotator, set in the Rig Profile (FW-39). Changes the fixed roles of #5 | MartinLaza, 2026-12-22 |
| State is read per block, not in one `GET STATUS`. Changes #9 | MartinLaza, 2026-12-22 |
| Absolute moves are refused while the position is not trusted, focusers included (FW-35) | MartinLaza, 2026-12-22 |

"Similar to OpenWheel and AstroUniBoard" is read as the same protocol, the same update path, and the same module style, start-up order and safe mode. It does not mean the Arduino framework they use: ADR 0001 stays, and the bring-up firmware already runs the board on STM32Cube.

## Requirements

### Start-up, reset and update

| ID | Summary | Requirement | Check |
|---|---|---|---|
| FW-01 | Safe start order. | Start-up SHALL release the UCPD pull-downs first (MC-16), then restore the input latch, set the Host Output high before its pin becomes an output, and start the watchdog, all before clocks, USB and I²C. | HR + HIL |
| FW-02 | The Host Output never drops through firmware action. | No reset, update or settings change SHALL switch the Host Output off. Only `:61,1,0,F`, an overcurrent trip or the input latch may. | HIL |
| FW-03 | Power-up states apply after a power-on only. | After a power-on, outputs and Dew Channels SHALL take their `boot` settings. After a watchdog or software reset they SHALL return to their last commanded state, with latched faults kept, from the backup registers. A Dew Channel SHALL return with the duty that was applied, limited by `dew.n.max`, not with a higher commanded one (MartinLaza, 2026-12-24, #343: "Approve all four"). A reset SHALL keep the duty before the reduction of FW-14, and the reduction (MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345): "Accept all five"). When `:31#` starts an update while the input is latched, the latch SHALL be kept without the reduction, so that older firmware reads it too (MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345#issuecomment-8165357072): "Yes, accept it"). | UNIT + HIL |
| FW-04 | The watchdog covers the whole loop. | The independent watchdog SHALL run from start-up, time out within 1 s, and be fed in one place, only when every module has run. | HR + HIL |
| FW-05 | Safe mode after a crash. | After a watchdog reset the firmware SHALL start without I²C devices: power and dew outputs on MCU pins keep working, motors, cover and light answer `ERR,19`. A reboot by command leaves safe mode. In safe mode a Dew Channel SHALL get at most the duty kept at the reset, because `dew.n.max` is not known (MartinLaza, 2026-12-24, #343: "Approve all four"). In safe mode a Dew Channel SHALL get at most the reduced duty, if FW-14 reduced it before the reset (MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345): "Accept all five"). In safe mode an automatic Dew Channel SHALL run at 30 %, the default of `fallback`, 60 s after the start, and never above the duty kept at the reset (MartinLaza, 2026-12-24, #344: "Accept all ten"). In safe mode the status LEDs SHALL be the only user of the I²C bus. If the watchdog ends a run in safe mode, the next run SHALL not use the bus, and the LEDs stay dark until a reboot by command or a power-on (MartinLaza, 2026-12-25, [#359](https://github.com/xlazam01/Upbox/issues/359#issuecomment-8077141666): "Accept all eight for led"). | HIL |
| FW-06 | Works without the crystal. | If the crystal does not start, the firmware SHALL run from the internal oscillator and set the flag. USB then works on the G0B1 only. | HIL |
| FW-07 | Update without a button. | `:31#` SHALL stop the light, motors and dew, return the expander to inputs (IO-05), and enter the ROM bootloader through a reset. SWD pins SHALL never be reconfigured (MC-06). | HIL |
| FW-08 | Runs from USB alone. | With no 12 V the box SHALL enumerate, answer, and accept settings and profiles. 12 V functions answer `ERR,19`, except switching an output off (MartinLaza, 2026-12-23, #455: "Allow switching off while 12 V is away"). | HIL |

### Power

| ID | Summary | Requirement | Check |
|---|---|---|---|
| FW-10 | Two-stage overcurrent trip per output. | A channel SHALL latch off when its current is above 1.5 × `trip_ma` for 10 ms, or when its current is above 1.1 × `trip_ma` on balance for 2 s: current above this level adds up, current below it is subtracted, and the 2 s start again when nothing is left or after 44 ms without current, so that a pulsed overload trips too (MartinLaza, 2026-12-23, #455: "Yes, fix it now"; the balance: 2026-12-27, #457: "Yes, use the balance"), ignoring `inrush_ms` after switch-on, or after 12 V came to an output that is on. When a new setting raises the level and the mean of the current over the last 44 ms is not above it, the 2 s start again (MartinLaza, 2026-12-27, #457: "Yes, approve it"). A channel SHALL also latch off as overcurrent when it takes 12 V down again and again: when 12 V is lost five times within 100 ms, each time with a current sample of the channel above 2 × `trip_ma` at most 1 ms from the loss. Each loss counts once, whatever the input voltage is during it, down to 6 V (MartinLaza, 2026-12-27, #504: "Yes, with 6 V"). This applies during `inrush_ms` too, and only after 12 V has been present for 1 s without a break since the start. A current whose 1 ms mean stays above 1.5 × `trip_ma` for 2 ms restarts the count. If several outputs qualify, one is latched at a time. When the Host Output qualifies and another output has at least one such loss within the last 100 ms, that output is latched instead, the one with the most losses first. In safe mode this rule is off (MartinLaza, 2026-12-23, #455: "Approve the rule", and for the Host Output "Change FW-10"). The rule about losses of 12 V does not apply to Dew Channels. When 12 V is lost while a Dew Channel is switched through, all Dew Channels SHALL go off for 200 ms and then come back one at a time. A Dew Channel whose on-time ends in a loss of 12 V three times in a row SHALL latch off as overcurrent. This applies only after 12 V has been present for 1 s without a break, and not in safe mode (MartinLaza, 2026-12-24, #343: "Yes, option A"). After a start, Dew Channels SHALL stay off until 12 V has been present for 1 s without a break, except in safe mode (MartinLaza, 2026-12-24, #343: "Yes, wait 1 second"). Dew Channels have no balance: their second stage acts when the mean of the current over the last 44 ms is above 1.1 × `trip_ma` for 2 s without a break (MartinLaza, 2026-12-27, #457: "Yes, approve it"). For Dew Channels the times of both stages and the 44 ms mean count on-time only, and the 200 ms count from when 12 V is back (MartinLaza, 2026-12-24, #343: "Approve all four"). Every channel SHALL be sampled at 1 kHz or faster. | UNIT + HIL |
| FW-11 | A switch fault is told apart from a load. | A sense voltage above the load range (PO-05) SHALL latch the channel off as a switch fault, at once; in the first 3 ms after a switch-on the samples are not judged. For a Dew Channel these are the first 3 ms of on-time after the command, not of every pulse (MartinLaza, 2026-12-24, #343: "Approve all four"). | UNIT + HIL |
| FW-12 | Faults wait for the user. | A latched channel SHALL stay off until cleared; clearing holds the input low for at least 100 ms and leaves the channel off. With `po.n.retry` on at the trip, a Power Output latched by overcurrent SHALL come on again by itself, 30 s after the trip and at most three times, then stay latched. Only a clear or a power-on gives three new retries, however long the output ran in between (MartinLaza, 2026-12-23, #326: "Only clear or power-on"). Switching the setting off ends the retries of a waiting output; switching it on later, also by a profile load, SHALL not start them (FW-53). A switch fault (FW-11) SHALL never be retried. | UNIT |
| FW-13 | Input warning and latch. | The firmware SHALL warn above `in.warn_ma` and switch the input stage off above `in.trip_ma` for 2 s. It SHALL also hold it off outside 10.0–15.5 V, with the recovery levels 10.8 V and 15.0 V. Both currents are a mean, so that a pulsed load counts as its mean. The mean covers whole periods of the dew heating: 0.2 s at 10 Hz, 0.14 to 0.25 s from 5 Hz up, and one period, up to 1 s, below (MartinLaza, 2026-12-26, #339: "Yes, do that"). The 2 s SHALL be without a break; time without a measurement does not count, and a loss of 12 V, or 1 s without any measurement, starts them again. The input SHALL be held off when every measurement for 2 s is outside the window, and come on again by itself when the voltage was within the recovery levels for 5 s. The latch SHALL survive a reset. It ends with `:64`, a power-on, or when 12 V was away for 2 s: this is what "until the box is unplugged" (#311, Q20) means while USB is connected. Without 12 V, without a measurement and in safe mode the firmware SHALL not switch the input off, except to keep a latch. (MartinLaza, 2026-12-26, #339: "Accept all 15", nine of them for this issue.) A hold-off also ends after 10 s without a measurement of the voltage (MartinLaza, 2026-12-26, #339: "Yes, back on"). After an over-voltage the input circuit itself can stay off until the voltage is below 14.07 to 16.23 V, depending on the box; `:63` then shows it as held off (MartinLaza, 2026-12-26, #339: "Yes, both"). | UNIT + HIL |
| FW-14 | Dew heating gives way first. | When the input passes `in.warn_ma`, the firmware SHALL reduce the total dew duty until the current is below it, before the latch can act, and report it. All Dew Channels that heat SHALL be reduced by the same share, in every mode, but not below 1 %. The reduction SHALL go to 0.2 A below `in.warn_ma`. From 10 s after the last cut the total duty SHALL rise by 1 % per second while the current stays below that level. Without a measurement the reduction SHALL stay as it is. The set level SHALL stay as it is, and be reported next to the reduced duty (MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345): "Accept all five"). The reduction SHALL never delay the latch of FW-13. The cut SHALL come when the mean of FW-13 has been above `in.warn_ma` for as long as it covers, or, down to 1 %, when it has been above `in.trip_ma` for 0.6 s; a strap whose current is not known SHALL count as 0 A; the limit of the total duty SHALL go on rising after all channels are back at their level, up to 200 % (MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345#issuecomment-8165068509): "Accept all eight"). The latch does not wait for the reduction; with less heat the mean passes `in.trip_ma` later after a load step, by less than the time of the mean, so the latch comes within the time of the mean plus 2 s. | UNIT + SIM |
| FW-15 | Input current corrected for calibration and temperature. | The input current SHALL use the board's gain and the −0.0122 %/K copper correction (IP-10). | UNIT + HIL |
| FW-16 | The reason for an input trip survives. | The current at the last overcurrent latch SHALL be stored before the supply can go away. The logic is supplied from before the hot-swap switch, so only a pulled plug can interrupt it. Storing takes about 10 ms after the latch, and up to 0.3 s more if a save runs. | HIL |

FW-14 matters because the input latch takes the Host down too when the Host runs from the box. Nothing can then send the clear command, and the user has to unplug the box.

### Dew

| ID | Summary | Requirement | Check |
|---|---|---|---|
| FW-20 | PWM with spread phases. | Dew Channels SHALL run at `dew.pwm_hz` (default 10 Hz) in 1 % steps, with their on-times spread over the period. Current SHALL be judged only in the on-time. | UNIT + HIL |
| FW-21 | Automatic mode with a probe. | With a valid Dew Probe the channel SHALL hold it at the dew point plus `offset`, within ±1 °C once settled. Once a second the duty SHALL be set to 20 % per °C below the target plus an integral part with a time constant of 10 minutes, between 0 % and `max`. When a channel begins to follow its Dew Probe, the integral part SHALL start from the duty applied at that moment, less the part of 20 % per °C, but not below 0 % (MartinLaza, 2026-12-24, #344: "Accept all ten", and for the last sentence "Yes, use it"). The integral part SHALL not change while the channel is reduced (FW-14) (MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345): "Accept all five"). When it starts during a reduction, it SHALL start from the duty before the reduction (MartinLaza, 2026-12-28, [#345](https://github.com/xlazam01/Upbox/issues/345#issuecomment-8165068509): "Accept all eight"). | UNIT + SIM |
| FW-22 | Automatic mode without a probe. | Without a probe the duty SHALL follow the distance between air temperature and dew point: 0 % when it is at least 5 °C above `offset`, rising to `max` when it reaches `offset` − 5 °C. | UNIT |
| FW-23 | Lost sensors are safe. | If the Ambient Sensor gives no valid reading for 60 s, automatic channels SHALL run at `fallback`. Until then the last reading SHALL count. `fallback` applies also with a valid Dew Probe, and is limited by `max`. After a start without a reading, an automatic channel SHALL keep 0 % after a power-on, or the duty kept at a reset, for up to 60 s. A probe that opens or shorts SHALL switch its channel to FW-22. The channel SHALL keep its duty for the first 5 s without a probe value (MartinLaza, 2026-12-24, #344: "Accept all ten"). | UNIT + SIM |
| FW-24 | Automatic mode needs no Host. | Dew control SHALL run in the box and continue when the Host is gone. | SIM |

### Motors

| ID | Summary | Requirement | Check |
|---|---|---|---|
| FW-30 | Exact step counting. | A finished or halted move SHALL leave the position equal to the steps sent. Step pulses come from timer interrupts with a trapezoid ramp. A halt SHALL slow down with `mot.n.accel`. Every move SHALL end in the direction of rising positions: a move down goes `mot.n.backlash` steps past its target and comes back (MartinLaza, 2026-12-28, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8156052176): "Accept all six"), but it does not go below 0 (from the plan for #348) or past the home switch (MartinLaza, 2026-12-31, [#288](https://github.com/xlazam01/Upbox/issues/288): "Accept all"). A homing SHALL end with a motion towards the switch instead, also where positions fall in that direction (MartinLaza, 2027-01-02, [#566](https://github.com/xlazam01/Upbox/pull/566#issuecomment-8302815524): "Accept all"). Both parts are one move, and a halt in either ends it. A move that has not started after 3 s SHALL end with error 2, and its position stays trusted. The settings of a motor SHALL not change while it moves (MartinLaza, 2026-12-28, [#347](https://github.com/xlazam01/Upbox/issues/347): "Accept all five"). | UNIT + SIM + HIL |
| FW-31 | Current caps. | Run current SHALL never exceed 1.1 A RMS and hold current 0.33 A RMS. A setting between two driver steps SHALL be rounded down. The drivers SHALL use `vsense` = 1 for all currents, so run ≤ 1.06 A (CS ≤ 31) and hold ≤ 0.30 A (IHOLD ≤ 8). A `hold_ma` below 34 SHALL switch the coils off at rest, and `mot.n.idle_off` that long after the last move. Coils that went off at rest SHALL stay off until the next move or homing: no setting switches them on, and the position stays trusted (MartinLaza, 2026-12-28, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8156052176): "Accept all six"). With `run_ma` below 300 the driver SHALL use SpreadCycle, whatever `mode` says (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all six"). While StealthChop tunes itself, for up to 0.2 s, the coils at rest may carry the run current. After a move they may carry it for 0.2 s, and the current then falls to the hold current within 0.7 s (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all eleven"). | UNIT |
| FW-32 | One motor at a time. | A move or homing SHALL be refused while any motor moves. | UNIT + SIM |
| FW-33 | Moves stay inside the heat limit. | Before a move, the firmware SHALL predict the inside air at its end from the measured inside air and the PB-08 model, and refuse the move above 50.5 °C. No move SHALL last over 3 minutes at 1.1 A, or as long as gives the same `run_ma`² × time at less current (MartinLaza, 2026-12-29, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8179315082): "Accept all eight"). Until #353, the sum of ST-14 replaces the prediction. It SHALL start at 198 A²s after every start of the box (MartinLaza, 2026-12-31, [#351](https://github.com/xlazam01/Upbox/issues/351#issuecomment-8262812833): "Accept all"). | UNIT + HIL |
| FW-34 | Positions survive power loss once they are stored. | A "moving" marker SHALL be stored, and read back, before the first step, and the position after the move, once 12 V and the driver were checked again (IO-02). If the marker cannot be stored, the move SHALL end before its first step with error 4, and the position stays trusted; after a restart the rule in FW-54 applies. A move cut by a power loss leaves the position not trusted; if the box itself lost its supply, the number is that from before the move, or the steps sent if they could still be stored. A position SHALL be trusted after a move only if MSCNT agrees with the steps sent; a difference of less than one step is allowed, because the driver can round after a change of `usteps`. An update SHALL keep the positions. (All of this: MartinLaza, 2026-12-28, [#349](https://github.com/xlazam01/Upbox/issues/349#issuecomment-8165348090): "Accept all six". The allowed difference of less than one step, and "or the steps sent if they could still be stored", and the next sentence: MartinLaza, 2026-12-31, [#349](https://github.com/xlazam01/Upbox/issues/349#issuecomment-8255986747): "Approved".) If the stored positions cannot be read at a start, error 4 SHALL come, no position SHALL be trusted, and no motor SHALL move until a restart that can read them. A move that is cut SHALL end for good, even if 12 V was away for 1 ms only. After a reset of a driver at rest the firmware SHALL set the driver back to its place before the coils come on, and the position stays trusted; if that fails, it is not trusted (MartinLaza, 2026-12-28, [#347](https://github.com/xlazam01/Upbox/issues/347): "Accept all five"). One exception of less than 10 ms: see "Driver reset at rest" in [PROTOCOL](../PROTOCOL.md) (MartinLaza, 2026-12-30, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8203224726): "Yes, merge it"). | UNIT + HIL |
| FW-35 | No absolute move on an untrusted position. | While the position is not trusted, `:71` SHALL answer `ERR,17`, unless another rejection applies, such as `ERR,19` without 12 V. Relative moves, homing and sync stay allowed, except after a start that could not read the stored positions (FW-34). A relative move is then at most `mot.n.max` steps (MartinLaza, 2026-12-28, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8156052176): "Accept all six"). It makes no extra travel for backlash (from the plan for #348). | UNIT + SIM |
| FW-36 | Homing on the switch. | Homing SHALL move towards the switch, back off until it releases, approach slowly, see it release once more, and return to that place as `home_pos`. If the switch is active at the start, it SHALL back off first. It SHALL give up with error 1 after 1.1 × the travel, or if the switch does not release within 100 full steps + `mot.n.backlash`. It SHALL accept switches that open or close at home. From its first step until it has finished, the position SHALL not be trusted; then it SHALL be `home_pos` and trusted. A move SHALL turn into a homing when the switch is active where the position does not allow it (PROTOCOL, "Home switch"). The travel SHALL end at the switch, and a homing SHALL count for the heat limit at its longest. (All of this: MartinLaza, 2026-12-31, [#288](https://github.com/xlazam01/Upbox/issues/288): "Accept all".) The switch SHALL be found twice in the same place, or the homing ends with error 1; a move that turned into a homing SHALL not search the travel for it (MartinLaza, 2026-12-31, [#288](https://github.com/xlazam01/Upbox/issues/288): "Accept both"). What "the same place" means: PROTOCOL, "Home switch" (MartinLaza, 2027-01-02, [#566](https://github.com/xlazam01/Upbox/pull/566#issuecomment-8302815524): "Accept all"). | UNIT + SIM + HIL |
| FW-37 | Driver faults stop the move. | A driver that does not answer, reports a short or overtemperature, or stalls (when enabled) SHALL stop the move and mark the position not trusted. At the prewarning the current SHALL drop to the hold value after the move. | UNIT + HIL |
| FW-38 | Motor supply latched by firmware. | A motor supply fault read twice in a row SHALL drop its enable and disable the drivers until cleared. The same applies to the Flat Panel supply. The motor supply SHALL also stay off after three losses of 12 V in a row, each within 1 s of it coming on (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all six"). If a motor was moving and its driver kept its supply after the switch-off, the box SHALL also report that current most likely flowed back from the motor. The switch-off SHALL NOT wait for this (MartinLaza, 2026-12-31, [#548](https://github.com/xlazam01/Upbox/issues/548): "Approve all four"). After the firmware has switched the motor supply off, it SHALL keep it off for at least 1 s, so that a driver that no longer answers loses its registers. After a loss of 12 V alone this pause is not needed (MartinLaza, 2026-12-31, [#550](https://github.com/xlazam01/Upbox/issues/550): "Accept all"). | UNIT + HIL |
| FW-39 | Stepper Channel 2 takes the role the rig needs. | Stepper Channel 2 SHALL be Focuser 2 or the Rotator, as `mot.2.role` says. It SHALL be refused as Rotator while Stepper Channel 3 is fitted. | UNIT + SIM |

### Flat panel and fan

| ID | Summary | Requirement | Check |
|---|---|---|---|
| FW-40 | The cover state comes from the servo. | The cover state SHALL be derived from the servo's own angle against the taught angles, ±2°, so it is right after a power loss. | UNIT + HIL |
| FW-41 | Teaching by hand. | `:84` and `:85` SHALL let the user move the cover by hand and store both ends. Until both are taught, `:81` SHALL answer `ERR,9`. | HIL |
| FW-42 | Light limits. | The light SHALL be off until commanded, stay under 0.6 W in the sink and `light_max`, and be cut within 10 ms of a short (FP-14). A limited current SHALL be reported. The light SHALL also go off, with the supply of the Flat Panel Port, when pin 3 stays below 0.5 V at a set current: LED− touches ground, or no panel is connected. While settings are being stored, the supply MAY go off only after that. After a loss of 12 V the light SHALL stay off until commanded. The supply of the Flat Panel Port SHALL be on only while the light or the servo needs it. (Decided 2026-12-25, [#357](https://github.com/xlazam01/Upbox/issues/357#issuecomment-8050535165)) | UNIT + HIL |
| FW-43 | Servo bus timing. | The servo bus SHALL follow FP-14, and stop after three unanswered packets until `:86#` or a restart. An answer that is late or broken counts as unanswered. The count goes on from one command to the next, and a good answer or a restart ends it. A loss of 12 V ends it only before the third unanswered packet; one that the box measures up to 0.25 s after that packet counts as before it. After the third one only `:86#` or a restart allows new tries. After `:86#` the box sends the next packet 1 s after the last one or later, so a Host that repeats `:86#` causes at most three packets in about 1.2 s. The box never retries by itself. The first packet goes out 1 s after the servo got its supply; that time is assumed, not measured. Decided 2026-12-27, [#354](https://github.com/xlazam01/Upbox/issues/354#issuecomment-8131253669), and [the rule for a loss of 12 V](https://github.com/xlazam01/Upbox/issues/354#issuecomment-8132564369). | UNIT + HIL |
| FW-44 | Fan rules. | The fan SHALL follow FN-08. | UNIT + HIL |
| FW-45 | Status LEDs. | The green and red LEDs SHALL show the table in PROTOCOL section 3; if several rows apply, the lowest wins, and with `led.on` = 0 only the last two are shown. A short blink is 0.1 s every 2 s. The fast blink is 0.2 s on and 0.2 s off. Red SHALL be steady while any bit of `faults` in `:33#` is set. The fast blink SHALL show safe mode or status flag 4 (EEPROM fault). A Host counts from its `:32#` until the port is closed or opened again, and not while the USB cable is out or the PC sleeps. Each blink SHALL begin dark, so that a loss of 12 V under 1.9 s shows no red. `led.on` counts at once, also by a profile load (MartinLaza, 2026-12-25, [#359](https://github.com/xlazam01/Upbox/issues/359#issuecomment-8077141666): "Accept all eight for led"). | UNIT + SIM + HIL |

### Settings and profiles

| ID | Summary | Requirement | Check |
|---|---|---|---|
| FW-50 | One settings table. | Every setting SHALL be one row (key, scope, type, range, default) of one table, from which the protocol, storage, CRC and documentation check are derived. | HR + UNIT |
| FW-51 | A profile loads completely or not at all. | A loaded profile SHALL be checked, stored and applied in one step. Any failure, disconnect or power loss SHALL leave the previous profile active. | UNIT + SIM + HIL |
| FW-52 | Same file, same result. | Loading a profile SHALL start from the defaults, so the resulting CRC is the same on every box with the same firmware. | UNIT |
| FW-53 | Loading never switches anything. | A profile load SHALL not switch an output, change a dew mode or move anything, and it SHALL not switch motor coils on (MartinLaza, 2026-12-28, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8156052176): "Accept all six"). A profile load can switch motor coils off: with `mot.n.fitted` 0 (also when the profile does not list it), with a `hold_ma` below 34, or with an `idle_off` that has already passed (MartinLaza, 2026-12-30, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8230467078): "Yes, merge it"; accepted before, on 2026-12-30, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8221311039), "Accept all seven", was: "A lower `hold_ma` or `idle_off` in it can switch them off."). New limits apply at once; `boot` settings apply at the next power-on. It SHALL be refused while something moves. Exception: a load with `fp.fitted` = 0 SHALL switch the light off (decided 2026-12-25, [#357](https://github.com/xlazam01/Upbox/issues/357#issuecomment-8050535165)). | UNIT + SIM |
| FW-54 | A changed axis is not trusted. | When a load or `:52` changes the role, scaling, direction, travel, home settings or `fitted` of a motor, its position SHALL become not trusted (MartinLaza, 2026-12-28 and 2026-12-29, [#348](https://github.com/xlazam01/Upbox/issues/348): "Accept all six", "Accept all eight"). `:24#` follows the same rule (worked out from it). A restart SHALL not make a position trusted that was stored as not trusted. A position survives a restart only once it is stored; if it could not be stored, the box starts with the last stored one, which may be older and still be trusted (the rule under "Stored positions" in [PROTOCOL](../PROTOCOL.md); MartinLaza, 2026-12-31, [#349](https://github.com/xlazam01/Upbox/issues/349#issuecomment-8248798894): "Use one rule", and for this wording ["Approved"](https://github.com/xlazam01/Upbox/issues/349#issuecomment-8255986747)). Each start that finds stored positions, except in safe mode, SHALL store them once more, and SHALL trust none of them if it cannot (MartinLaza, 2026-12-31, [#349](https://github.com/xlazam01/Upbox/issues/349#issuecomment-8255986747): "Approved"). A stored position SHALL be trusted only with the axis settings and `fitted` it was stored with (MartinLaza, 2026-12-28, [#349](https://github.com/xlazam01/Upbox/issues/349#issuecomment-8165348090): "Accept all six"). | UNIT |
| FW-55 | Box Settings are out of reach. | A profile load SHALL refuse Box Settings. | UNIT |
| FW-56 | Changes are visible. | The firmware SHALL report when the running profile differs from the one loaded, and when settings are not saved. | UNIT |
| FW-57 | Settings survive an update. | New firmware SHALL read the settings of any older one, using defaults for new keys. | UNIT |
| FW-58 | Damaged storage is survived. | Settings SHALL have two copies with CRC and sequence number. With both bad, the box SHALL run on defaults and report it. | UNIT + HIL |

### Protocol and general

| ID | Summary | Requirement | Check |
|---|---|---|---|
| FW-60 | The protocol document is complete and true. | Every command in PROTOCOL SHALL have a test, including errors, and the firmware SHALL have no others. | UNIT + SIM |
| FW-61 | Fast answers. | A query SHALL be answered within 20 ms, also during a move; only `:23#` and `:55` may take longer. | HIL |
| FW-62 | Bad input is harmless. | Random bytes, cut commands and a Host that connects in mid-command SHALL never change an output, a setting or a position. | UNIT (fuzz) |
| FW-63 | Size budget. | CI SHALL fail when the image exceeds 230 KB (90 % of 256 KB) or static RAM exceeds 100 KB. | CI |
| FW-64 | Two targets. | CI SHALL build the G0B1 and G0B0 images. | CI |

## Architecture

The rule is one direction of dependency: **protocol → control → drivers → HAL**. Everything in *control* is plain C++ without HAL, so it runs in PC tests and in the simulator.

| Layer | Modules | Notes |
|---|---|---|
| Protocol | `frame`, `commands` | Framing goes into the shared MIT library in `sw/protocol` (ADR 0002) |
| Control | `settings`, `profile`, `power_guard`, `input_guard`, `dew`, `motion`, `homing`, `heat_budget`, `cover`, `light`, `fan`, `status` | All decisions live here |
| Drivers | `adc_scan`, `bts7008`, `ina226`, `tca6416`, `tla2528`, `eeprom`, `sht4x`, `tmc2209`, `step_timer`, `sts3215`, `led_sink` | One per part |
| Platform | `clock`, `usb_cdc`, `i2c_bus`, `watchdog`, `boot` | Start from the bring-up firmware |

| Runs in | Work |
|---|---|
| Timer interrupt per motor | Step pulses (TIM3, TIM4, TIM1). The timer makes the edge and the interrupt counts it, so a late interrupt can delay a step but not lose it. At most 8 µs (calculated). Priority 1: above it only the servo bus (0), whose release has 2 µs; below it USB and I²C (2), then the 1 kHz interrupt and the fan (3) |
| 1 kHz interrupt | Current trips, light short, dew PWM edges |
| ADC with DMA | Continuous scan of the three output currents and VREFINT. Every 333 ms it pauses for about 50 µs to read one slow channel: Dew Probe 1, Dew Probe 2 or the MCU temperature. While a Dew Channel is switched through or the light is on, it also pauses once per millisecond to read the dew currents and the pin 3 voltage, all in one pause. PC4 and PC5 are channels 17 and 18, which the configurable sequencer cannot reach, so the fixed one is used |
| Main loop | USB, I²C state machines, control at 10 Hz, storage |

No I²C transfer blocks the loop. The drivers of a dead device give up and retry every few seconds.

### EEPROM (32 KB, 64-byte pages)

| Address | Size | Content |
|---|---|---|
| 0x0000 | 256 B | Layout version, last input trip |
| 0x0400 | 2 × 4 KB | Rig Profile, copies A and B |
| 0x2400 | 2 × 1 KB | Box Settings, copies A and B |
| 0x4000 | 256 × 64 B | Ring of motor positions and moving markers |

Settings are stored as key number, length and value, not as a memory image, so new firmware can read old records (FW-57). Key numbers are never reused. The Rig Profile record also holds the name, revision and CRC of the loaded profile, so they change together with its settings.

A record of the ring has 48 bytes at the start of its page, little endian. Every attempt to write takes the next sequence number, and the page is that number modulo 256. A start takes the newest record that is whole. If that has an unknown format, no position is trusted: newer firmware can have moved the motors since. Later formats keep the first 12 bytes and the place of the CRC-32.

| Offset | Content |
|---|---|
| 0 | `UPXP` |
| 4 | Format, 1 |
| 5 | 0 |
| 6 | Low half of the CRC-32 of the first 12 bytes, with 0 in its place |
| 8 | Sequence number, 32 bits |
| 12, 22, 32 | Stepper Channel 1, 2, 3: position (32 bits); 16 bits with bit 15 trusted, bit 14 MSCNT known, bits 0–9 MSCNT; CRC-32 of the axis settings that are not at their default |
| 42 | 0, 16 bits |
| 44 | CRC-32 of all before it |

The moving marker is a record in which the channel is not trusted, with the position from before the move.

## Tests

- **UNIT:** PlatformIO `native`, in CI.
- **SIM:** the control layer built for the PC with simulated parts, speaking the protocol over TCP or a virtual port. The Host programs test against it too.
- **HIL:** pytest over USB on the prototype, like OpenWheel's `tools/hwtest`. Not in CI. Tests that need a load, motor or panel are marked.

## Order of work

Each step ends in something usable on the prototype.

| Step | Content | Issues |
|---|---|---|
| 1 | Platform, framing, identify, watchdog, update; settings table and storage | [#22](https://github.com/xlazam01/Upbox/issues/22) |
| 2 | Power Outputs, input guard, faults | [#23](https://github.com/xlazam01/Upbox/issues/23), [#24](https://github.com/xlazam01/Upbox/issues/24), [#26](https://github.com/xlazam01/Upbox/issues/26) |
| 3 | Profile load and save, with a small command-line tool for the file | new |
| 4 | Sensors and dew control | new |
| 5 | Motors, homing, heat limit | new |
| 6 | Cover, light, fan | new |
| 7 | Extension Module | with its board |
| 8 | Protocol freeze | [#27](https://github.com/xlazam01/Upbox/issues/27) |

Issues #22–#26 were rewritten for the prototype and ADR 0014 on 2026-12-22.

## Findings to settle in the hardware documents

- **Hold current step (settled 2026-12-23).** The hold setting is limited to IHOLD 4 (MartinLaza: "Pass, hold 4"). Measured on the prototype, one coil of channel 1 (test 6.6): IHOLD 5 gives 0.35 A RMS, over the 0.33 A cap, and IHOLD 4 gives 0.30 A. The extra track resistance does not bring IHOLD 5 under the cap.
- **Holding draws more than assumed.** Bring-up measured about 0.29 A input per holding motor at IHOLD 5; REQ-PB assumes 0.15 A. PB-08 should be recalculated before FW-33 uses its limit, and `power_budget.py` needs a check of the FW-33 model itself.
- **`HSWAP_PGD` is high without 12 V.** It is an open drain pulled up to `+3V3`, and the hot-swap controller has no supply then (seen on the prototype on USB power). The "12 V present" flag therefore also needs the INA226 to read at least 9 V.
- **The ROM bootloader starts new firmware with a jump, not a reset.** The vector table still points to the ROM and its interrupts stay enabled, which hung the first start after an update. The firmware now resets once more when it finds itself in that state.
- **An input latch does not survive a reset.** The latch line falls low while the MCU resets, so 12 V returns for a moment before FW-01 sets it again.

## Duties from the hardware contracts

| Contract | Duty | Here |
|---|---|---|
| MC-06, MC-16 | Bootloader entry, SWD, UCPD strobe | FW-01, FW-07 |
| IO-02, IO-05, IO-11 | Moving marker, expander to inputs, TLA2528 reset | FW-34, FW-07, step 7 |
| IP-10, IP point 15 | Input calibration and temperature correction | FW-15 |
| REQ-IP decided inputs | Warning, latch, exact voltage window | FW-13 |
| REQ-PO, #33 | Trips, fault clearing, one DEN per board | FW-10 to FW-12 |
| ST-13, ST-14, #34 | Current caps, one motor, prewarning, supply latch | FW-31 to FW-33, FW-37, FW-38 |
| FP-14 | Light cap and short, servo bus | FW-42, FW-43 |
| FN-08 | Fan | FW-44 |
| IO-07 | Status LEDs | FW-45 |
| SN-09, SN-15 | Probe open or short, inside air | FW-23, FW-33 |
