# pcbgen

Writes a project's mechanical PCB baseline from `<project>/board.toml` and the project's schematic. First-pass draft for the map [Base Unit PCB mechanical baseline (G3)](https://github.com/xlazam01/Upbox/issues/91); how the baseline is generated and checked for good is [#94](https://github.com/xlazam01/Upbox/issues/94).

```
"C:/Program Files/KiCad/10.0/bin/python.exe" hw/tools/pcbgen/pcbgen.py hw/base_unit
```

It needs KiCad 10's Python (`pcbnew`) and `kicad-cli` (override with `KICAD_CLI` and `KICAD10_FOOTPRINT_DIR`).

| What | How |
|---|---|
| Outline | `Edge.Cuts` rectangle with rounded corners, from `[board]` |
| Panel connectors | `[[back]]` / `[[front]]`, left to right; rotated so the mating face points out, spread evenly between `edge_margin`s, fab outline placed `gap + protrude` past the board edge; locked |
| Internal parts | `[[internal]]` at fixed positions, optionally on the bottom side; locked |
| Holes | `[[hole]]`, board-only footprints (no symbol), locked |
| Keep-outs | `[[keepout]]` rule areas: `copper` (no tracks, vias, pads, fills or footprints on any copper layer) or `bottom_parts` (no footprints on the bottom side) |
| Everything else | every schematic footprint with its nets and fields, in one group per sheet beside the board |

Footprints carry their schematic paths, so `kicad-cli pcb drc --schematic-parity` reports no parity errors and "Update PCB from Schematic" links to them.

**Running it overwrites `<project>.kicad_pcb`.** Use it for the baseline only. Once placement starts in the board file, do not rerun it.
