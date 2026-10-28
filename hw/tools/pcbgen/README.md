# pcbgen

Writes a project's mechanical PCB baseline from `<project>/board.toml` and the project's schematic. First-pass draft for the map [Base Unit PCB mechanical baseline (G3)](https://github.com/xlazam01/Upbox/issues/91); how the baseline is generated and checked for good is [#94](https://github.com/xlazam01/Upbox/issues/94).

```
"C:/Program Files/KiCad/10.0/bin/python.exe" hw/tools/pcbgen/pcbgen.py hw/base_unit
```

It needs KiCad 10's Python (`pcbnew`) and `kicad-cli` (override with `KICAD_CLI` and `KICAD10_FOOTPRINT_DIR`).

| What | How |
|---|---|
| Outline | `Edge.Cuts` rectangle with rounded corners, from `[board]` |
| Fixed parts | `[[part]]`: panel connectors, link, headers at their footprint origin, rotation and side; locked |
| Holes | `[[hole]]`, board-only footprints (no symbol), locked unless `locked = false` (a start position placement may move) |
| Keep-outs | `[[keepout]]` rule areas: `copper` (no tracks, vias, pads, fills or footprints on any copper layer) or `bottom_parts` (no footprints on the bottom side) |
| Counterparts | `[[counterpart]]` per connector footprint: mating-plug envelope on the `Counterparts` user layer, as a top view from the body face outward and as a view of each panel at the axis heights; overlapping envelopes are printed |
| Everything else | every schematic footprint with its nets and fields, in one group per sheet beside the board |

Footprints carry their schematic paths, so `kicad-cli pcb drc --schematic-parity` reports no parity errors and "Update PCB from Schematic" links to them.

**A full run overwrites `<project>.kicad_pcb`.** Once placement starts in the board file, run only `--counterparts`, which redraws that layer and leaves everything else; `--out` writes elsewhere (e.g. to compare the toml with the board). Close the board in KiCad first.
