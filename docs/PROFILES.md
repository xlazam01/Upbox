# Settings and Rig Profiles

Status: **DRAFT 0.1** (2026-12-22), awaiting MartinLaza's review. The profile concept is decided in [ADR 0015](adr/0015-one-rig-profile-per-box-library-in-files.md); keys, ranges and defaults below are proposals.

An UpBox has two kinds of settings. A **Rig Profile** setting describes the Rig and moves with it. A **Box Setting** describes the hardware in the box and stays there.

| | Rig Profile | Box Setting |
|---|---|---|
| Examples | output names, dew offsets, motor current, cover angles | Box Name, calibration, fan |
| Saved to a profile file | yes | no |
| Changed by loading a profile | yes, all of them | never |

Motor positions are neither. They are state, kept by the firmware, and never leave the box.

## 1. Moving a rig to another UpBox

1. In the Control App, choose *Save profile*. It reads the settings from the old box and writes the file.
2. Connect the new box, choose *Load profile*, and pick the file. The app shows what will change before it sends anything.
3. The box checks the whole profile, stores it and applies it in one step.
4. Home or sync each motor. The new box cannot know where they stand.
5. In NINA, select the UpBox devices again, because the new box has its own ID.

## 2. The profile file

One file per Rig, named `<something>.upbox.json`, UTF-8 with LF line ends. `settings` maps protocol keys to values, one per line in ascending order, so a git diff shows exactly what changed.

```json
{
  "format": "upbox-profile",
  "format_version": 1,
  "name": "Esprit 100",
  "revision": 3,
  "notes": "Camera on output 2, mount on output 3.",
  "settings": {
    "dew.1.name": "Main scope",
    "dew.1.offset": 30,
    "mot.1.max": 60000,
    "mot.1.name": "Esprit focuser",
    "mot.1.run_ma": 800,
    "po.2.boot": 1,
    "po.2.name": "Camera",
    "po.2.protect": 1
  },
  "host": {}
}
```

| Field | Rule |
|---|---|
| `format`, `format_version` | A program refuses a `format_version` it does not know |
| `name` | 1–24 characters, the protocol's text rules. Stored in the box |
| `revision` | Whole number from 1. The Control App adds 1 on each save that changes a setting |
| `notes` | Free text. Stays in the file |
| `settings` | Only `P` keys. A saved file always contains all of them; a hand-written one may leave some out |
| `host` | For settings the firmware does not need, such as a sky-angle offset. A program keeps entries it does not know. Empty in v1 |

The file never contains the hardware ID, Box Name, serial port, computer name or calibration, so it is safe to publish.

**Missing and unknown keys.** A missing key gets the firmware's default, never the value the box had before, so one file gives the same result on every box. The app lists missing keys. An unknown key (from newer firmware) is listed too, and the user decides whether to load without it. A value out of range stops the load; nothing is clamped silently.

**CRC.** The CRC identifies the content: CRC-32 (the zlib one), eight upper-case hex digits, over `key=value` plus LF for every `P` key the firmware has, in ascending order. The Host fills in missing keys with the defaults from `:53` before it computes the CRC. Name, revision and notes are not part of it. The test vector for every program that computes it is in [`sw/protocol/testdata`](../sw/protocol/testdata/README.md).

## 3. The library folder

- The user picks a folder. The Control App reads it. The default is `UpBox/profiles` in the user's documents.
- **GitHub:** make the folder a git repository and commit, push and pull with any git tool. UpBox software never runs git and never asks for a login.
- A program writes a temporary file and renames it, so a sync tool never sees half a file.

| Program | v1 |
|---|---|
| Control App | Save, load, compare and edit profiles |
| UpBox ASCOM Driver | Passes profiles between the Control App and the box. Shows the active profile's name |
| UpBox INDI Driver | Shows the active profile's name, revision and whether it was changed |

**The box wins.** At connect a Host may compare the box with the file and show the difference. It never loads or saves a profile without the user asking.

## 4. Settings

`n` stands for the channel. Extension Module channels are always listed, so a profile made without an Extension Module fits a box with one.

### Rig Profile settings (`P`)

| Key | Range | Default | Meaning |
|---|---|---|---|
| `dew.n.boot` (1–4) | 0–2 | 0 | Mode at power-up: off, manual, automatic |
| `dew.n.fallback` | 0–100 % | 30 | Duty when automatic mode loses the Ambient Sensor |
| `dew.n.manual` | 0–100 % | 0 | Duty in manual mode at power-up |
| `dew.n.max` | 1–100 % | 100 | Highest duty |
| `dew.n.name` | 0–15 characters | empty | |
| `dew.n.offset` | 0–200 (0.1 °C) | 30 | Automatic mode keeps the optic this far above the dew point |
| `dew.n.trip_ma` | 200–1500 | 1500 | Rating used by the overcurrent trip |
| `dew.pwm_hz` | 1–100 Hz | 10 | |
| `fp.closed` | 0–4095 | 0 | Servo angle with the cover closed |
| `fp.fitted` | 0/1 | 0 | A Flat Panel Cover is connected |
| `fp.light_max` | 1–1500 (0.1 mA) | 200 | Highest light current |
| `fp.open` | 0–4095 | 0 | Servo angle with the cover open. Equal to `fp.closed` = not taught |
| `fp.servo_id` | 0–253 | 1 | |
| `fp.speed` | 1–1000 (0.1 °/s) | 300 | |
| `in.trip_ma` | 1000–11500 | 11500 | Input latch |
| `in.warn_ma` | 1000–11000 | 11000 | Input warning. Above it the dew heating is reduced until the input draws 0.2 A less than this (FW-14) |
| `led.on` | 0/1 | 1 | Status LEDs, for a dark site. 0 shows only a fault, safe mode and damaged settings. Counts at once |
| `mot.n.accel` (1–3) | 1–100000 steps/s² | 2000 | |
| `mot.n.backlash` | 0–10000 steps | 0 | Play of the drive; 0 when the client compensates itself. Every move ends in the direction of rising positions. A move down goes this far past its target, but not below 0 or the home switch, and comes back (MartinLaza, 2026-12-28, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8156052176): "Accept all six"; "but not below 0" is from the plan for #348). Details: [PROTOCOL](PROTOCOL.md), "Backlash" |
| `mot.n.fitted` | 0/1 | 0 | |
| `mot.n.hold_ma` | 0–330 | 240 | Standstill current. 0 to 33: coils off at rest (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all six") |
| `mot.n.home` | 0–2 | 0 | 0 no switch, 1 closes at home, 2 opens at home. With 2 the box notices a cable that is off. Details: [PROTOCOL](PROTOCOL.md), "Home switch" |
| `mot.n.home_dir` | 0/1 | 0 | Direction towards home: 0 down, 1 up |
| `mot.n.home_pos` | 0–10000000 steps | 0 | Position given at home. The travel ends there (MartinLaza, 2026-12-31, [#288](https://github.com/xlazam01/Upbox/issues/288): "Accept all"). With `home_dir` 1 set it to `max`: with 0 the motor can only go to 0 |
| `mot.n.idle_off` | 0–3600 s | 0 | Coils off this long after the last move; 0 = keep holding. The position stays trusted, so use it only where the load cannot turn the motor (MartinLaza, 2026-12-28, [#348](https://github.com/xlazam01/Upbox/issues/348#issuecomment-8156052176): "Accept all six"). Details: PROTOCOL, "Coils" |
| `mot.n.max` | 1–10000000 steps | 10000 | Travel is 0 to this; a home switch ends it at `home_pos`. For a Rotator the default is 3.1 turns: set what its cables allow |
| `mot.n.mode` | 0/1 | 0 | 0 StealthChop, 1 SpreadCycle. StealthChop needs `run_ma` ≥ 300 and a coil of at least 0.7 V / run current (2.3 Ω at 300 mA); else use mode 1. Below 300 the box uses SpreadCycle whatever is set (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all six") |
| `mot.n.name` | 0–15 characters | empty | |
| `mot.n.reverse` | 0/1 | 0 | |
| `mot.2.role` | 0/1 | 0 | Stepper Channel 2: 0 Focuser 2, 1 Rotator |
| `mot.n.run_ma` | 50–1100 | 300 | Running current. The driver has steps of 33 mA, and the box rounds down: 300 gives 298 mA, 1100 gives 1061 mA (MartinLaza, 2026-12-28, [#346](https://github.com/xlazam01/Upbox/issues/346): "Accept all eleven") |
| `mot.n.speed` | 1–20000 steps/s | 1000 | |
| `mot.n.stall` | 0–255 | 0 | StallGuard threshold; 0 = off |
| `mot.n.step_size` | 0–100000 (0.01 µm) | 0 | Reported to clients; 0 = unknown. Focusers only |
| `mot.n.usteps` | 1, 2, 4 … 256 | 16 | |
| `mot.2.cdeg_per_rev`, `mot.3.cdeg_per_rev` | 1–36000 | 36000 | Rotator angle per `steps_per_rev` |
| `mot.2.steps_per_rev`, `mot.3.steps_per_rev` | 1–10000000 | 3200 | |
| `po.n.boot` (2–4) | 0/1 | 0 | State at power-up. The Host Output is always on |
| `po.n.inrush_ms` (1–4) | 0–500 | 100 | Overcurrent ignored this long after switch-on |
| `po.n.name` | 0–15 characters | empty | |
| `po.n.protect` | 0/1 | 0 (1 for output 1) | Refuse an accidental switch-off |
| `po.n.retry` (1–4) | 0/1 | 0 | After an overcurrent trip, switch the output on again: up to three times, 30 s apart. Then it stays latched off. Only a clear or a power-on gives three new retries (MartinLaza, 2026-12-23, #326: "Only clear or power-on"). Never after a fault of the switch itself |
| `po.n.trip_ma` | 200 to the rating | the rating | Rating used by the overcurrent trip. A lower value protects a smaller load |

### Box Settings (`B`)

| Key | Range | Default | Meaning |
|---|---|---|---|
| `box.name` | 0–15 characters | empty | Box Name |
| `box.warn_temp` | 300–700 (0.1 °C) | 500 | Inside-air warning |
| `cal.dew.n` (1–4), `cal.po.n` (1–4) | 800–1200 ‰ | 1000 | Current-sense gain |
| `cal.in.gain` | 9000–11000 (0.01 %) | 10000 | Input current gain |
| `cal.in.heat` | 0–10000 (0.001 K/A²) | 0 | Shunt copper self-heating |
| `cal.in.temp` | −400–1000 (0.1 °C) | 250 | Copper temperature at calibration |
| `cal.light` | 800–1200 ‰ | 1000 | Light Output gain: measured current / set current, taken at 1000 |
| `fan.fitted` | 0/1 | 0 | |
| `fan.full` | 200–800 (0.1 °C) | 480 | MCU temperature for full speed |
| `fan.min` | 0–100 % | 20 | Duty at `fan.start`; from there it rises in a straight line to 100 % at `fan.full`. Each start runs at 100 % for 4 to 10 s |
| `fan.rpm` | 100–12000 | 3000 | Speed at full duty, for the stall alarm. Below 10 % of it the fan counts as standing still |
| `fan.start` | 200–800 (0.1 °C) | 400 | The fan starts at `fan.start` and stops 2 °C below it (MCU temperature). In between it runs at `fan.min` |

Rules between settings, checked by `:52` (during a profile load only by `:55`, so the order of keys does not matter): `hold_ma` ≤ `run_ma`; `home_pos` ≤ `max`; `in.warn_ma` ≤ `in.trip_ma`; `fan.start` < `fan.full`; `mot.2.role` = 1 only with `mot.3.fitted` = 0.
