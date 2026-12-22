---
status: accepted
---

# The box holds one Rig Profile; the library is plain files on the Host

Everything a user sets up for one Rig is a Rig Profile: output names, power-up states, dew offsets, motor settings, cover positions. It can be saved from one UpBox and loaded into another. The box stores exactly one, the active profile. All others are JSON files, one per Rig, in a folder the user chooses, shared by the Control App and the UpBox ASCOM Driver. Chosen by MartinLaza on 2026-12-22.

What belongs to the box itself stays out of the profile: the Box Name, factory and bench calibration, the fan, and motor positions. The Alpaca device IDs keep coming from the box hardware ID ([#8](https://github.com/xlazam01/Upbox/issues/8)).

## Considered Options

- **Several profile slots in the box**: switches rigs without a computer, but leaves copies that drift from the files, and a Rig has only one UpBox anyway.
- **GitHub built into the Control App**: more convenient, but needs sign-in, token storage and conflict handling. A folder that is a git repository gives the same result with no login in our software.
- **Profiles inside each driver**: ASCOM, INDI and the Control App would each hold their own copy.
- **Device IDs that follow the profile**: NINA would keep working after a box swap, but two boxes with the same profile would clash.

## Consequences

- After a box swap the user selects the UpBox devices in NINA once more.
- The box, not the file, decides what runs. A Host compares the two and shows a difference; it never loads a profile by itself.
- A profile holds no hardware ID, serial port or computer name, so it can go into a public repository.
- Loading a profile can change motor scaling, so positions are untrusted afterwards until the axis is homed or synced.
