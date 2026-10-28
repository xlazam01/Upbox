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
