# Floorplan R3 spike

Throwaway tools from the 2026-11-11 session that asked why the Base Unit stopped routing at 22 open nets (#119)
and what floorplan would fix it. They score a floorplan before anything is placed. None of them writes the board.

```
PY="C:/Program Files/KiCad/10.0/bin/python.exe"
"$PY" extract.py ../../base_unit/base_unit.kicad_pcb board.json      # the board as rigid bodies
"$PY" plan.py board.json candidates.toml now r3s_pins --png out      # score candidates
"$PY" scan.py board.json                                             # best MCU spot per J14 option, 12 V star point
"$PY" pins.py board.json candidates.toml r3s_frozen --write out/pins_r3s.json   # MCU pin assignment
"$PY" apply_pins.py out/pins_r3s.json                                # write it into fw/pinmap/UpBox.ioc
"$PY" link_order.py board.json candidates.toml r3s_pins --write      # J14 signal order in board_pins.toml
```

`board.json` is the extraction of origin/main at 92c081a, before the pin map changed.

- `plan.py`: each sheet's parts are a rigid body a candidate can move. Scores the signal ratsnest, a global route
  on a 2 mm grid against the copper that pads and power pours leave free on F.Cu and B.Cu, the 12 V path lengths
  and collisions. The scale is pessimistic (today's board scores as overloaded although it routed to about 90 %),
  so compare candidates with each other only.
- `pins.py`: assigns MCU pins inside the rules of `fw/pinmap/README.md` (ST pin data for both MCUs, clean ADC
  pins, one timer per stepper, unique EXTI lines, weak pins, bootloader pins), at the least distance to where each
  net goes, and validates with `pinmap.check`. Today's pin map passes the same rules.
- `candidates.toml`: `now` is the board as placed; `r3s_pins` is the chosen one (J14 left on the top face, MCU in
  the centre turned 180°, Light Output to the right).

Result (2026-11-11): `now` 6952 mm routed, 252 cells over capacity, 158 overflow at the MCU, 59 mm 12 V link;
`r3s_pins` 5656 mm, 127 cells, 65 overflow, 6 mm link. Three bootloader-pin choices of the solver still need
MartinLaza's confirmation: STEP1 on PA6, FAN_TACH on PC11, the internal I2C on PB11/PB13.
