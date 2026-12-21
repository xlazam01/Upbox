---
name: hand-board
description: Scripted edits of the hand-routed Base Unit board (hw/base_unit_hand/base_unit_unlocked.kicad_pcb), the layout of record. Use before any script touches that board - syncing schematic changes or values onto it, footprint swaps, moving parts or holes, copying routing, via stitching, silkscreen - and when looking for a tool that dumps, plots or checks its copper.
---

The hand board is routed by MartinLaza in KiCad. A script may change it only in the way asked, and must leave everything else where it is. The schematic sheets in `hw/base_unit_hand` are copies made by `hand_schematic.py`: change `hw/blocks` or `hw/base_unit/build.py`, never those sheets.

## Steps

1. **Lock.** If `hw/base_unit_hand/~base_unit_unlocked.kicad_pcb.lck` exists, the PCB editor is open: stop and ask the user to close it. A `~…kicad_pro.lck` alone only makes KiCad ask "Open anyway". Done when there is no PCB lock.
2. **Patch, not a loose script.** Read the table below first. A change that is not a tool run is a patch: `python hw/tools/tidy/handpatch.py new <slug>` writes `hw/base_unit_hand/patches/NNN_<slug>.py` from the template. It has `applied(board)` and `change(board)`, so a second run does nothing. Never a one-off script in `hw/tools/tidy/` or the scratchpad (#262).
3. **Dry run.** `python hw/tools/tidy/handpatch.py apply <patch or tool> [ARGS]` runs it with KiCad's python on a scratch copy (project, rules and schematics beside it, so the counts are real), refills and prints the DRC change by type. For the items themselves, `region.py drc` on a json. Done when every new item is explained: either expected (a part the user still wires) or fixed.
4. **Write.** The same command with `--write` copies the board back (it refuses while the PCB editor has it open) and adds the entry to `patches/applied.toml`. A tool run gets a `tool` entry with its arguments. Commit the board and `applied.toml` together.
5. **Hand routing.** A KiCad session of MartinLaza's gets `python hw/tools/tidy/handpatch.py manual "<what changed>"` before its commit. CI fails a PR that changes the board without changing `applied.toml`.
6. **Parity.** `kicad-cli pcb drc --schematic-parity` on the written board (CI runs the same). Done when `schematic_parity` is empty, or each item is a part the user was told about.
7. **Ledger.** After a power-copper edit run `hw/tools/copper/run.py` first, then `python hw/tools/ledger/ledger.py`. It rewrites `hw/ledger.json` and `hw/LEDGER.md` from the board's DRC, parts and copper, and CI fails when they are stale (#260). A hand-routing commit needs the same run.
8. **Report** the new part positions, the DRC difference, the ledger headline changes and what the user still wires. Leave it uncommitted unless asked.

Put a new part on the nearest spot free of parts, vias and tracks (`free_spot` in `handlib.py`); a part dropped onto a track is a short.

Traps that give no error (#236 compression):

- Track items by `t.m_Uuid.AsString()`, never `id(t)`: each `GetTracks()` call returns new wrappers, so an `id()` set moves items twice and misses others.
- Net names start with `/` (`/LIGHT_SET`), so `b.FindNet("LIGHT_SET")` returns None. Take the net code from a pad.
- A move script moves by offsets: run it once, on the committed board. A second run moves everything again.
- Run the baseline DRC with the board's `.kicad_pro` and `.kicad_dru` beside the copy. Without them the counts are bogus.
- A via's net after a python save: `references/protocol.md` in pcb-layout (via nets).

## Tools in `hw/tools/tidy/`

Run with KiCad's python (`C:/Program Files/KiCad/10.0/bin/python.exe`) unless noted, through `handpatch.py apply` when they change the board. The full list is in `hw/tools/tidy/README.md`; the history of every change is `hw/base_unit_hand/patches/applied.toml`.

| Job | Tool |
|---|---|
| Copper of a region to json, before/after picture | `dump.py`, `plot.py` (plot needs matplotlib) |
| Parts and zones in a box; a DRC json filtered to a box; part positions on two boards (hand vs generated, to update `board.toml`) | `region.py map` / `drc` / `cmp` |
| DRC before against after, by item (step 4) | `drc_diff.py BEFORE.json AFTER.json` (any python) |
| Pads, tracks and vias around a part | `near.py BOARD R REF…` |
| Value, LCSC, MPN changes only | `sync_values.py NETLIST.xml BOARD` |
| Parts added, removed or renamed in the schematic | `pcbgen.sync(board, comps, nets, project_dir)`; worked example `patches/025_review_1129_sync.py` |
| Footprint swap in place, stubs to the moved pads | example `patches/027_package_audit_sync.py` |
| Copy one channel's routing to another, turned | example `patches/026_review_1129_stepper2.py` |
| GND via stitching (fence, return, shield, cover) | `stitch_hand.py` |
| Silkscreen labels, pin names, logo | `silk_hand.py` (needs `MYLIB_LOGO`) |
| Schematic copy in the hand project | `hand_schematic.py` (`--check`) |
| Straight pad exits, thick tracks to zones | `exits.py`, `polys.py` |
| Dangling copper in a box | `prune.py BOARD X1 Y1 X2 Y2 [NET ...]` |
| Copper solve for PB-08 / PB-10 | `hw/tools/copper/run.py`, after any power-copper edit |
| Manufacturing audit before an order: outline, vias vs JLC surcharge, drills, rings, edge overhang, fiducials, holes, test points, DNP/BOM, THT joints, silk marks (read-only) | `mfg_audit.py BOARD` |
| MCU pin map vs the schematic (each `.ioc` label against U801's net, through a series resistor) | `python fw/pinmap/pinmap.py --netlist NET.xml` (plain python) |
