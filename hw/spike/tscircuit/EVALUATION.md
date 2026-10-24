# tscircuit schematic spike (issue #18)

Verdict: **cannot meet the deciding criterion.** tscircuit can emit a hierarchical `.kicad_sch` set, but only as distinct one-file-per-sheet copies, with no sheet pins, no multi-instance sheets, no text boxes, no KiCad standard symbols or footprints and no LCSC/MPN fields in the output.

## Tool

- `tscircuit` 0.0.3012 (MIT, npm, last modified 2026-10-23), `circuit-json-to-kicad` 0.0.252 (npm, first published 2025-10-01, modified 2026-10-23), `@tscircuit/cli` 0.1.2406. Very active (releases daily). Repos: <https://github.com/tscircuit/tscircuit>, <https://github.com/tscircuit/circuit-json-to-kicad>; docs <https://docs.tscircuit.com>.
- Install (local only): `npm i tscircuit circuit-json-to-kicad @tscircuit/cli polygon-clipping; npm i -D tsx`. `polygon-clipping` is an undeclared dependency of the converter and had to be added by hand. The converter README assumes Bun; it works under Node 24 via `tsx` (`"type": "module"`). `tsci export` needs no Bun but offers no `.kicad_sch` target, so I called the library directly.
- Run: `npx tsx gen.tsx` writes `out/*.kicad_sch` (root plus one file per sheet). Source: `gen.tsx` (92 lines for the whole block plus root).
- The converter's own README lists "Hierarchical schematic sheets (multi-file `<schematicsheet>` export)" and says nets shared across sheets "become KiCad labels that connect by name ... so no hierarchical sheet pins are required". The source comment in `buildChildSheetNodes` confirms: "No pins: cross-sheet connectivity is carried by global labels."

## Results

| Item | Result | Evidence |
|---|---|---|
| Multi-instance hierarchical sheet from one file | **FAIL** | Each `<schematicsheet>` becomes its own file (`power_output_1.kicad_sch`, `power_output_2.kicad_sch`, ~67 kB each, identical content except names). The channel is a JS function called twice, so the repetition lives in the source, not in KiCad. Violates SCH-HIE-02 |
| Instance paths / per-instance refs | **FAIL** (n/a) | Paths are `/Power_Output_1/` and `/Power_Output_2/` only because they are two separate sheets. Refs are made unique by hand (`U1`, `U2`, `RIN1`, `RIN2`). Netlist: `netlist.net` |
| Sheet fields per instance (`Channel`) | **FAIL** | Sheet node has only `Sheetname` and `Sheetfile` properties; no way to set custom fields (`buildSheetNode`) |
| Hierarchical pins left/right | **FAIL** | Sheet symbols are empty boxes with no pins (`render/upbox_spike.png`). Channel files use plain local `(label ...)`, no `hierarchical_label` |
| Cross-sheet connectivity | **FAIL (silent)** | Local labels do not cross sheets in KiCad. Netlist has `/Power_Output_1/PO1_IN` as a net on its own, not joined to J4 pin 1 (`Net unconnected-(J4-Pad1)`). Only `GND` and `V12_IN` (power symbols) are global. Root connectors J1..J4 carry no wires or labels at all |
| Note text box on sheet | **FAIL** | No schematic text-box / note element in the JSX API or converter; not tested further |
| Layout control | **PARTIAL / poor** | Sheets are placed by a Circuit-JSON auto-layout; `schX/schY` per component exist, but the result has no flow rules. Channel sheet (`render/upbox_spike-Power_Output_1.png`) is left to right in parts but: passives scattered, the sense chain sits below the IC with long loops, `IS_F`/`PO1_OUT` wiring doubles back, `V12_IN` is drawn at the bottom (12 V below, not above), CVS wired to a power symbol with a loop, my chip definition omitted the VS/EP pin and no-connect flags (spike shortcut, so the 12 V caps are not wired to U1 and RGND/CVS are not tied to VS; no-connect flags not tried). Root sheet: all four connectors are stacked at one point, overlapping (`render/upbox_spike.png`). The fixed 40x25 mm child sheet boxes are default-placed |
| KiCad standard symbols / footprints | **FAIL** | Every part gets a generated `lib_symbols` entry (`Conn_01x2_J3` etc., `U_BTS7008-1EPP`) not found in KiCad libraries; footprint field is empty or `tscircuit:BTS7008-1EPP`. Reusing `Power_Management:BTS7004-1EPP` is impossible. ERC: 42 `lib_symbol_issues` |
| MPN / LCSC fields | **FAIL** | Props `manufacturerPartNumber` and `supplierPartNumbers` exist in tscircuit but the converter writes no `LCSC` or `MPN` property to the symbol (only Reference, Value, Footprint, Datasheet, Description, Sheetname, Sheetfile). The symbol Value shows MPN for chips |
| ERC | **FAIL** | `erc.rpt`: 211 violations, 9 errors (7 `pin_not_connected` on J4, 2 `power_pin_not_driven` on `V12_IN` / `GND` symbols), 202 warnings (146 `endpoint_off_grid`, 42 `lib_symbol_issues`, 8 `unconnected_wire_endpoint`, 6 `isolated_pin_label`). 146 off-grid endpoints violate SCH-RDB-08 |
| Netlist for CI | **PARTIAL** | The tscircuit side gives a rich Circuit JSON (`out/circuit.json`, with source components, nets, supplier numbers) that is the better CI source than the KiCad file. The KiCad netlist (`netlist.net`) is exportable but not equal to design intent because of the cross-sheet label issue |
| Deterministic regeneration | **FAIL** | Two runs differ: every UUID is random (`crypto.randomUUID()`, diff of 568 lines per channel file, 104 root). Layout itself looked stable; normalising UUIDs would be needed for git-clean output |
| Windows + KiCad 10 | **PASS** | Node 24 on Windows 11 runs it; KiCad 10 opens, ERCs, exports SVG and netlist from the output without parse errors |
| Code size | 92 lines for both channels plus connectors (the best part: compact, JS-composable) |

## Renders and files

- `render/upbox_spike.{svg,png}` root, `render/upbox_spike-Power_Output_{1,2}.{svg,png}` channels (PNG via `sharp`, bundled with tscircuit; `topng.mjs`).
- `out/` generated KiCad files and `out/circuit.json`. `erc.rpt`, `netlist.net`.

## Blockers and workarounds

1. No sheet instancing and no sheet pins: the central requirement. Workaround: none inside the tool; it would need the converter extended (hierarchical sheet pins, `hierarchical_label`, one `Sheetfile` referenced by several `(sheet ...)` nodes with per-instance `(instances)` paths, sheet properties, `text_box`), or a post-processing script.
2. Cross-sheet nets rely on local labels, so the generated hierarchy is electrically disconnected from the root. Per-channel names such as `PO1_IN` are also forced into the channel sheet (breaks SCH-NAM-06).
3. Standard KiCad symbols/footprints and LCSC/MPN properties are not emitted.
4. Non-deterministic UUIDs, off-grid endpoints, overlapping root connectors.
5. Minor: undeclared `polygon-clipping` dependency; converter documented for Bun only. Project is young and fast-moving (API churn risk).

## Score

**2 / 10** against the rules spec. tscircuit is a good PCB-first code-first flow, but its KiCad schematic export is a flat-ish render of its own schematic view, not a schematic authoring tool for the UpBox hierarchy rules.
