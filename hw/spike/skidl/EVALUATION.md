# SKiDL schematic tooling spike (issue #18)

## Tool
- SKiDL 3.0.0 (PyPI, released 2026-10-16), MIT, https://github.com/devbisme/skidl , docs https://devbisme.github.io/skidl . Classifier "Production/Stable", long-lived, active project.
- Schematic drawing is NOT in SKiDL: it is delegated to `schematizer` 0.2.0 (MIT, same author, classifier "Alpha", https://github.com/devbisme/schematizer ). Placement and routing are randomised (schematizer README: "no way to pin a layout down").
- Install: `python -m venv venv; venv/Scripts/pip install skidl` (+ `resvg-py` only for PNG). Needs `KICAD10_SYMBOL_DIR` (set inside `build.py`, process-local). KiCad 10 `.kicad_symdir` libraries are supported natively; `generate_schematic` supports KiCad 6-10, not 5.
- Run: `venv/Scripts/python build.py`, then `sh verify.sh`, then `venv/Scripts/python png.py`. The block is ~100 lines of Python (`build.py`).

## Results (evidence: `out/`, `erc.rpt`, `render/`)
- Multi-instance hierarchical sheet from ONE file: **FAIL**. Each call of the `@subcircuit` function gets its own file: `out/upbox_spike_power_output1.kicad_sch` and `..._power_output2.kicad_sch` (two copies). Violates SCH-HIE-02.
- Instance paths / per-instance refs: **FAIL**. Refs are made unique by suffixing (`U1`, `U1_1`, `RIN`, `RIN1`, ...) and baked into each file; no hierarchical annotation (`kicad_export.net`). Sheet names are `power_output1/2`, not `Power_Output_1/2`.
- Sheet fields per instance (Channel=1/2): **FAIL** (no API; only Sheetname/Sheetfile written).
- Hierarchical pins left/right: **FAIL**. Root sheet symbols have NO pins and child sheets have no hierarchical labels (0 `hierarchical_label` in all files). Interfaces cross sheets as global labels (`PO1_IN`, ...), which breaks SCH-HIE-05/06/07.
- Note text box on the sheet: **FAIL** (no text_box emission; would need post-processing of the .kicad_sch).
- Layout control: **FAIL**. No coordinate API, only hints (rotate/mirror, stub); output is random per run. `render/upbox_spike-power_output1.png`: all ~15 parts piled in the page centre, labels/values overlapping each other and symbols, no left-to-right flow. `render/upbox_spike.png` (root): connectors with global-label stubs, empty sheet boxes. Routing failed on the first attempt (GlobalRoutingFailure); needed `retries=20, auto_stub=True`.
- KiCad standard symbols/footprints: **PASS** for symbols (`Power_Management:BTS7004-1EPP`, `Device:R/C/D_Zener`, `Connector_Generic:Conn_01x0N` from the KiCad 10 symdir). Footprints are only strings (no fp-lib-table found, so my wrong Micro-Fit name was only caught by ERC `footprint_link_issues`). Renaming to BTS7008-1EPP changes the value only; lib_id stays BTS7004-1EPP.
- MPN/LCSC fields: **PASS** (`fields={"LCSC":...}` become properties). No-connect flags: **PASS** (4 on U1).
- ERC (KiCad 10, `erc.rpt`): **5 errors, 36 warnings**. Errors: 1 pin_to_pin (IS output), 4 power_pin_not_driven (no PWR_FLAG; fixable). Warnings: 30 lib_symbol_mismatch, 3 footprint link, 1 isolated label, and 2 `multiple_net_names`: "PO1_SENSE and GND are attached to the same items" (and PO2). The auto-router shorted SENSE to GND in the drawn schematic, also visible in `kicad_export.net`, although SKiDL's own netlist is right.
- Netlist for CI: **PASS on the SKiDL side** (`generate_netlist` -> `out/upbox_spike.net`, and the Python object model is inspectable), but it can differ from what the drawn schematic yields (see short above).
- Deterministic regeneration: **FAIL**. Two runs: every .kicad_sch and .net differs (random placement, random tags).
- Works on Windows + KiCad 10: **PASS** (kicad-cli ERC/SVG/netlist all ran).

## Blockers and workarounds
1. No real hierarchy output: no sheet pins, no shared sheet file, no instance paths. Workaround: own post-processor on the .kicad_sch, or use SKiDL only as a netlist model.
2. Random, unreadable layout and net shorts in drawn output; no placement API.
3. No text boxes or sheet fields.

## Score vs rules spec: 2/10
SKiDL is a usable Python connectivity model for CI checks, but it fails the deciding criterion (multi-instance hierarchical sheets, notes, layout).
