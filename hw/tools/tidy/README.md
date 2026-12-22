# tidy: reusable tools for the hand board

Scripts that are used more than once on `hw/base_unit_hand/base_unit_unlocked.kicad_pcb`, the layout of record. A change that runs once is a numbered patch in [`hw/base_unit_hand/patches/`](../../base_unit_hand/patches/), not a script here (#262). CI checks that every `*.py` here is in this table.

| Tool | What it does | Python |
|---|---|---|
| `handpatch.py` | Change history: `new`, `apply [--write]`, `manual`, `check` (see the patches README) | any 3.11+ |
| `handlib.py` | Helpers for patches: `free_spot` (nearest spot clear of parts, vias, tracks), `crosses`, `body` | KiCad |
| `board_diff.py` | What changed between two versions of the board: parts moved, vias by net, track length per net | KiCad |
| `region.py` | One region of a board (parts, zones) or of a DRC json; compare two boards | KiCad |
| `dump.py`, `plot.py` | Copper of a region to JSON, then a before/after plot | KiCad, then matplotlib |
| `drc_diff.py` | Two kicad-cli DRC json reports: counts by type, items new in the second and gone from the first | any |
| `mfg_audit.py` | Read-only manufacturing audit before a JLC order: vias against JLC's free sizes, drills and rings, parts near the edge, fiducials, DNP/LCSC fields, polarity marks | KiCad |
| `near.py` | Pads, and F.Cu tracks and vias within R mm, around given parts (before a swap or move) | KiCad |
| `exits.py` | Straight track exits from rectangular pads | KiCad |
| `polys.py` | Thick tracks into mitred copper zones | KiCad |
| `prune.py` | Delete dangling copper in a box, optionally only some nets (was `fp236_prune.py`) | KiCad |
| `stitch_hand.py` | GND via stitching: edge fence, return vias, shield, pour cover | KiCad + numpy, shapely |
| `silk_hand.py` | Silkscreen labels, pin names, logo (`MYLIB_LOGO`) | KiCad |
| `sync_values.py` | Value-only schematic changes onto the board | KiCad |
| `mfg_audit.py` | Read-only manufacturing audit before a JLC order: vias vs free sizes, drills, rings, edge clearance, fiducials, DNP / LCSC fields, polarity marks | KiCad |
| `hand_schematic.py` | Copy of the generated schematic into the hand project (`hw/base_unit/build.py` runs it; `--check`) | any |
