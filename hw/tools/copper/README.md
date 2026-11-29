# copper

DC copper loss of the Base Unit hand board (`hw/base_unit_hand`, the layout of record) for the power budget's heat
cases. `hw/calc/power_budget.py` reads the result for PB-08 (box heat) and PB-10 (spine loss), in place of the
generated board's spine lengths.

```
python hw/tools/copper/run.py
```

It needs a Python with numpy, scipy and matplotlib, plus KiCad 10 (`KICAD_PYTHON` and `KICAD_CLI`; on Windows the
defaults are under `C:/Program Files/KiCad/10.0/bin`). It takes about 5 minutes.

## What it does

1. **Currents:** reads each heat case's currents from `power_budget.copper_currents()`: the thermal design case, the
   typical rig and the Extension heat case.
2. **Board copy:** refills the zones of a scratch copy of the board, so a stale fill in the committed file doesn't
   count.
3. **Raster:** `extract.py` (KiCad Python) samples the copper of the power nets every 0.15 mm on all four layers,
   along with the via and THT barrels. The power nets are VIN_RAW → Q201-D → +12V_TAP → Q202-D → +12V_IN, the five
   OUT nets and GND.
4. **Solve:** `solve.py` treats each net as a resistor grid. Sheet resistance comes from the copper thickness at
   60 °C. Each barrel joins the layers it reaches at its plating (18 µm).
   - The supply pad is held at 0 V. In the GND net that is the XT60 pin 1 (pin 2 is VIN_RAW since the 2026-11-29 review, 1.1).
   - Each load pad draws its current, spread evenly over its area.
   - The FETs and the shunt are ideal joints between the nets on their pins. Their own loss is in the budget.
5. **Output:** writes `hw/base_unit_hand/out/copper.json` with the currents, the loss per net and per group, and the
   drop to each load pad. It also writes `copper_supply.png` and `copper_return.png`, the current per copper width in
   the thermal design case.

The budget refuses a `copper.json` solved at other currents than its own. After changing a load current, or the board,
run it again. `board_sha256` records which board file was solved.

## Limits

- **Thin tracks:** a track narrower than the 0.15 mm grid counts as one cell wide, which makes 0.127 mm signal tracks
  a little too wide. That doesn't matter on the power nets.
- **Pad current:** each pad's current is spread evenly over its area. A THT pin shares its current across the copper
  layers its pad has. Both make crowding at a pad's edge look a little smaller than it is.
- **Returns of the fixed loads:** the stepper drivers return through their exposed pads, the fan and servo through
  their connector pins, and the logic through the buck's GND pin.
