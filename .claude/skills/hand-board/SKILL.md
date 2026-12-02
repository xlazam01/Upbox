---
name: hand-board
description: Scripted edits of the hand-routed Base Unit board (hw/base_unit_hand/base_unit_unlocked.kicad_pcb), the layout of record. Use before any script touches that board - syncing schematic changes or values onto it, footprint swaps, moving parts or holes, copying routing, via stitching, silkscreen - and when looking for a tool that dumps, plots or checks its copper.
---

The hand board is routed by MartinLaza in KiCad. A script may change it only in the way asked, and must leave everything else where it is. The schematic sheets in `hw/base_unit_hand` are copies made by `hand_schematic.py`: change `hw/blocks` or `hw/base_unit/build.py`, never those sheets.

## Steps

1. **Lock.** If `hw/base_unit_hand/~base_unit_unlocked.kicad_pcb.lck` exists, the PCB editor is open: stop and ask the user to close it. A `~…kicad_pro.lck` alone only makes KiCad ask "Open anyway". Done when there is no PCB lock.
2. **Baseline.** Copy the board to the scratchpad, and run DRC on that copy to a json (`kicad-cli pcb drc --schematic-parity --format json`). Done when the backup and the baseline json exist.
3. **Look for the tool first.** Read the table below before writing a script. A new one-off script goes into `hw/tools/tidy/`, not the scratchpad, with a docstring that says what it changes and what it leaves alone.
4. **Try on a scratch copy.** Run the script on a copy of the board, refill and run DRC, and compare the json with the baseline by item (type, description, position). Done when every new item is explained: either expected (a part the user still wires) or fixed.
5. **Write.** Scripts save with `pcbnew.SaveBoard` into a temp folder and copy the file back after the save succeeded. Saving under another name beside the board leaves a stray `.kicad_pro`. Then refill: `kicad-cli pcb drc --refill-zones --save-board`.
6. **Parity.** `kicad-cli pcb drc --schematic-parity` on the written board (CI runs the same). Done when `schematic_parity` is empty, or each item is a part the user was told about.
7. **Report** the new part positions, the DRC difference and what the user still wires. Leave it uncommitted unless asked.

Put a new part on the nearest spot free of parts, vias and tracks (`free_spot` in `review_1129_sync.py`); a part dropped onto a track is a short.

Traps that give no error (#236 compression):

- Track items by `t.m_Uuid.AsString()`, never `id(t)`: each `GetTracks()` call returns new wrappers, so an `id()` set moves items twice and misses others.
- Net names start with `/` (`/LIGHT_SET`), so `b.FindNet("LIGHT_SET")` returns None. Take the net code from a pad.
- A move script moves by offsets: run it once, on the committed board. A second run moves everything again.
- Run the baseline DRC with the board's `.kicad_pro` and `.kicad_dru` beside the copy. Without them the counts are bogus.
- A via's net after a python save: `references/protocol.md` in pcb-layout (via nets).

## Tools in `hw/tools/tidy/`

Run with KiCad's python (`C:/Program Files/KiCad/10.0/bin/python.exe`) unless noted.

| Job | Tool |
|---|---|
| Copper of a region to json, before/after picture | `dump.py`, `plot.py` (plot needs matplotlib) |
| Parts and zones in a box; a DRC json filtered to a box; part positions on two boards (hand vs generated, to update `board.toml`) | `region.py map` / `drc` / `cmp` |
| Value, LCSC, MPN changes only | `sync_values.py NETLIST.xml BOARD` |
| Parts added, removed or renamed in the schematic | `pcbgen.sync(board, comps, nets, project_dir)`; worked example `review_1129_sync.py` |
| Footprint swap in place, stubs to the moved pads | `package_audit_sync.py` |
| Copy one channel's routing to another, turned | `review_1129_stepper2.py` (example) |
| GND via stitching (fence, return, shield, cover) | `stitch_hand.py` |
| Silkscreen labels, pin names, logo | `silk_hand.py` (needs `MYLIB_LOGO`) |
| Schematic copy in the hand project | `hand_schematic.py` (`--check`) |
| Straight pad exits, thick tracks to zones | `exits.py`, `polys.py` |
| Copper solve for PB-08 / PB-10 | `hw/tools/copper/run.py`, after any power-copper edit |
| Manufacturing audit before an order: outline, vias vs JLC surcharge, drills, rings, edge overhang, fiducials, holes, test points, DNP/BOM, THT joints, silk marks (read-only) | `mfg_audit.py BOARD` |
| MCU pin map vs the schematic (each `.ioc` label against U801's net, through a series resistor) | `python fw/pinmap/pinmap.py --netlist NET.xml` (plain python) |
