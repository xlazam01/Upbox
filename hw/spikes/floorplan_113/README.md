# Floorplan prototype (#113)

Throwaway prototype for [#113](https://github.com/xlazam01/Upbox/issues/113): it packs each block's footprints into a rectangle on a copy of `hw/base_unit/base_unit.kicad_pcb`, so the block floorplans can be compared with every part in place. It never writes the real board.

```
PY="C:/Program Files/KiCad/10.0/bin/python.exe"
"$PY" floorplan.py ../../base_unit/base_unit.kicad_pcb options.toml A out   # writes out/A.kicad_pcb, prints the table
"$PY" render.py out/A.kicad_pcb options.toml A out/A.svg
powershell -File raster.ps1 out/A.svg out/A.png
```

- `options.toml`: one table per option. Block rectangles use the board frame from `board.toml` (back-left origin, x across, y towards the front).
- `floorplan.py`: first-fit packer (biggest part first, 0.4 mm courtyard gap, 90° retry). Prints fill, free area against the #80 copper needs (BTS7008 300 mm² each, input path 645 + 600 mm²) and the length of the signal ratsnest. The block rectangles are drawn on User.2.
- `render.py`: board SVG with blocks coloured hot or cool and the 12 V spine sketched.
- `A.png`, `B.png`, `A.txt`, `B.txt`: the result posted on #113.
- `now.png`, `R1.png`, `R2.png` and their `.txt`: the revision proposed on #113 after #115–#177 (2026-10-29). `now` is `board.toml` as on main 8c89f1d. `fixed` in an option lists placed `[[part]]`s the packer treats as obstacles.
- `H3_options.png` and `P0.txt`–`P3.txt`: where the H3 standoff goes (#178), the input area of each option. `move` in an option puts a fixed part's courtyard top-left corner; `render.py` draws parts of blocks the option doesn't pack in grey.
- `PO_options.png`, `PO_O1a.txt`, `PO_O1b.txt`, `PO_O1b.diff`: PO1–3 turned straight to J6/J7/J8 (#116, 2026-10-29). Made with `pcbgen --place --check --unrouted --render` on a scratch copy, not the packer: the narrow `[placement.power_output_top]` table (9.7 mm across), the spare VIN_RAW pour and Input Protection's piece under J6 given to PO1, H3 moved to (36.5, 36.5) in O1a or (58.5, 21) in O1b. The diff is O1b against #184.
- `Rev2.png`, `Rev2.txt` (2026-10-29): the second floorplan revision, for the blocks still on seed tables after #116: Stepper Channel 1 under J11 and H3 at (41.5, 34) (MartinLaza's choice), Fan Output and J16 toward the front, a temperature-sensor area for #188. `others = "obstacles"` keeps the placed blocks where the board has them, and `reserve` keeps an area free.
