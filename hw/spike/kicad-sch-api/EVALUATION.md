# Spike #18, baseline: thin project-owned generator on `kicad-sch-api`

Role in the spike: the "we own the layout" baseline. Python code states every coordinate; `kicad-sch-api` is only the file writer. Design: the shared brief (root sheet with J1-J4 and two `Power_Output` sheet symbols, one `power_output.kicad_sch` channel with BTS7008-1EPP).

## Tool

| Item | Value |
|---|---|
| Package | `kicad-sch-api` 0.5.6 (PyPI), installed in `.venv` (Python 3.12), plus `pymupdf` (PDF to PNG, venv only) |
| Licence | MIT |
| Source | https://pypi.org/project/kicad-sch-api/ , https://github.com/circuit-synth/kicad-sch-api |
| Maturity | 32 releases from 2025-08-14 to 0.5.6 on 2025-11-19; last GitHub push 2025-12-05 (about 10 months before this spike); 57 stars, 15 open issues. Single vendor (circuit-synth), writes KiCad 9 file format (`version 20250114`) |
| Install | `python -m venv .venv; .venv\Scripts\pip install kicad-sch-api` |
| Run | `hw/spike/kicad-sch-api/run.ps1` (build, ERC, SVG, PNG, netlist) |
| KiCad 10 | Output opens and checks in KiCad 10.0 `kicad-cli` with no load errors |

Verdict on "package or hand-written S-expression": the package supports sheets, sheet pins, text boxes, labels, no-connects and loading standard symbols, so I used it. It falls short in six places that I patched by rewriting the written text (see "Blockers"). The writer is a good base, but it is not a layout engine and it is not complete.

## Results (pass / partial / fail)

| Criterion | Result | Evidence |
|---|---|---|
| Multi-instance hierarchical sheet from one file | PASS (needs post-processing) | `project/upbox_spike.kicad_sch` has two `sheet` symbols (`Power_Output_1/2`) both with `power_output.kicad_sch`; child file has one `(path ...)` per sheet symbol per part. The library writes only one path per part, so `helpers.multi_instance()` rewrites them. ERC walks `/Power_Output_1/` and `/Power_Output_2/` |
| Correct instance paths and per-instance references | PASS (needs post-processing) | `netlist.xml`: U1/R1-R7/C1-C4/D1 on `/Power_Output_1/`, U2/R11-R17/C11-C14/D2 on `/Power_Output_2/` (`netlist-check.txt`). The reference rule (+10, U/D +1) is project code, not the tool |
| Sheet fields per instance (`Channel` = 1 / 2) | PASS (needs post-processing) | Library has no custom sheet fields. `helpers.sheet_fields()` inserts them; they show on the root render ("Channel: 1/2") and arrive in the netlist as `<property name="Channel" value="1|2"/>` on the child components. Needed `(show_name yes)` to be visible |
| Hierarchical pins left (IN, DEN) / right (SENSE, OUT) | PASS | `render/sheet-root.png`. Library convention to know: left-edge pins are measured from the bottom, right-edge pins from the top |
| Note text box at top of sheet | PASS | `add_text_box`, `render/sheet-power_output_1.png`: Purpose, Requirements REQ-TBD, Status DRAFT, Interface, Key refs. Box margins are not honoured by the writer; the box is a plain rectangle with the text |
| Layout control and readability | PASS (by construction) | Code states every grid position. Flow left to right, +12V above, GND below, passives clustered at their pins, no overlaps found in the PNG/SVG. One departure: U1 pin IS is on the left side of the stock symbol, so the sense chain leaves left, wraps down and runs left to right below the IC. Stock symbol quirk: pin names `DEN` and `OUT` touch inside the small body (same in KiCad's own BTS7004 symbol) |
| KiCad standard symbols and footprints | PASS (needs an adapter) | KiCad 10 stores stock libs as `Lib.kicad_symdir/Sym.kicad_sym`; the package only reads `Lib.kicad_sym`. `helpers.build_libs()` merges the used symbols into one file per library. BTS7004-1EPP renamed to BTS7008-1EPP lives in the project library `UpBox_Parts` (copied into the project with a `sym-lib-table`). Footprints are plain strings; all used footprints exist in KiCad 10 (`Package_SO:Infineon_PG-TSDSO-14-22`, Micro-Fit 43650-0215, PinHeader 1x07) but the tool does not verify them |
| MPN / LCSC fields | PASS | `**properties` on `components.add`; hidden through `helpers.restyle()`. U1 carries `MPN=BTS7008-1EPP`, `LCSC=C534828`; passives carry `LCSC` (C25900, C25862, C25118, C25792, C49678 are plausible, unverified; `TBD` where unknown) and `MPN=TBD` |
| ERC result | PASS: 0 errors, 0 warnings | `erc.rpt`. `PWR_FLAG` symbols are needed on `+12V_IN`, root `GND` and on the U1.GND / RGND node (the GND pin is a power input behind a resistor); that is a design fact, not tool noise |
| Per-channel nets, no shorting (SCH-HIE-07) | PASS | `netlist-check.txt`: `/Power_Output_1/IS_F`, `/Power_Output_2/IS_F`, `/PO1_OUT`, `/PO2_OUT`, ... are separate; only `GND` and `+12V_IN` cross channels; check "CROSS-CHANNEL NETS" is empty |
| Netlist for CI (derating, LCSC stock, fw pin map) | PASS | `kicad-cli sch export netlist --format kicadxml`; `check_netlist.py` reads refs, values, footprints, fields, nets with plain `xml.etree`. `J4.n` to net name gives the fw pin map directly |
| Deterministic whole-file regeneration | PASS | `build.py` deletes `project/` and rewrites everything. UUIDs come from a counter (uuid4 is patched). Two runs: 0 differing files (SHA-256 compared) |
| Works on Windows with KiCad 10 | PASS | Windows 11, Python 3.12, KiCad 10.0.0 `kicad-cli.exe`: ERC, SVG, PDF, netlist all run |
| Code size | see below | |

## Code size: reusable layer vs per-block

| File | Lines | Role |
|---|---|---|
| `helpers.py` | 213 (about 170 non-blank) | Reusable layer: grid and uuid determinism, symdir adapter and symbol rename, `Page` (parts with own pin math, wires, junctions, labels, no-connects, note), text restyle, label and hlabel fixes, multi-instance paths, sheet fields |
| `build.py`, `run.ps1`, `topng.py`, `check_netlist.py` | 35 + 13 + 9 + 29 | Reusable glue and CI check |
| `power_output.py` | 77 | Per-block: one channel, 22 parts, about 3.5 lines per part including wiring |
| `root.py` | 112 | Per-block: root sheet; about 35 of those lines are project-level glue (ref map, project files) that would move into the reusable layer |

Estimate: the reusable layer is about 250-300 lines once tidied (currently about 300 across helpers + glue). A new block costs roughly 3-4 lines per part plus coordinates thought out by hand: a 20-part channel is about 75 lines. The cost is not typing, it is thinking in grid coordinates and checking the picture. There is no auto-routing, so every net is a hand-written polyline; a wrong coordinate shows up only as an ERC dangling wire or in the render. Adding a rule check (text overlap, wire through symbol) would be a further reusable module, not written here.

## Layout rules (rules spec) against the result

| Rule | Status |
|---|---|
| SCH-HIE-02/03/04/06/07 | met (root has connectors, sheet symbols, labels, power symbols and PWR_FLAGs only) |
| SCH-NOT-01/06 | met (note + `Channel` field). SCH-NOT-05 (title block variables) not done |
| SCH-RDB-01/02/03/04 | met except IS exits left (see above); CVS direct wire, 2 grid from VS |
| SCH-RDB-05/06 | no overlap seen in the renders; not machine-checked (no checker written) |
| SCH-RDB-08 | all pins and wire ends on the 50 mil grid by construction (every coordinate is `grid * 1.27`); not ERC-verified since the ERC off-grid check is not enabled in the default config used |
| SCH-RDB-10 | ref and value visible; capacitor voltage and dielectric are in the value text; pin numbers visible on the IC and connectors |
| SCH-RDB-11 | NC flags on pins 5, 6, 7, 11 |
| SCH-NAM-06/08 | met (`IN/DEN/SENSE/OUT` inside; `PO1_*`, `PO2_*` and instance names at the root) |
| SCH-PRT-01/02/03 | met (option 2 symbol rename; MPN + LCSC; 0402 except 12 V caps 0805) |

## Biggest blockers and workarounds

1. KiCad 10 `.kicad_symdir` libraries are not read by the package. Workaround: merge needed symbols into `.kicad_sym` (30 lines).
2. Only one instance path per part is written, so a sheet used twice is wrong out of the box. Workaround: regex rewrite of the `instances` blocks after save. This is the key deciding item of the spike and it needs a post-processing step in every project.
3. Hierarchical labels lose `shape` (all `input`) and rotation, and labels at 180 degrees keep left justification. Workaround: rewrite after save.
4. `get_pin_position()` is wrong for the y axis at rotation 0/180 (symbol y-up not flipped). Workaround: own pin transform in `Part.pin()`; verified by ERC and by the render.
5. Every property is written at the part origin and custom fields are visible, so the default output has text on top of symbols. Workaround: `restyle()` rewrites Reference/Value positions and hides MPN/LCSC; field angle is relative to the symbol rotation.
6. No custom sheet fields, no mirror support, no property `show_name`. Sheet fields are inserted as text. J4 is rotated 180 instead of mirrored, so pin 1 is at the bottom.
7. Output is KiCad 9 format (`20250114`); KiCad 10 accepts it, but a later format step is a risk. The project looks unmaintained since 2025-12.

All workarounds are text patches on the generated file, so a future KiCad format change can break them silently; ERC + netlist checks in CI would catch most of it.

## Score

7 / 10 against the rules spec. All layout rules are satisfiable because placement is explicit and the deterministic regeneration, ERC cleanliness and netlist access are excellent. Points lost for: the tool needing six workarounds (two of them central: multi-instance paths and hierarchical labels), no layout or rule checking of its own, hand-written coordinates for every block, and an unmaintained single-vendor dependency. A project that adopts this approach should treat `kicad-sch-api` as replaceable and own the thin S-expression writer (about 300 lines) instead of patching its output.

## Files

- `helpers.py`, `power_output.py`, `root.py`, `build.py`: generator
- `run.ps1`: build + ERC + render + netlist; `check_netlist.py`, `topng.py`: helpers
- `project/`: generated KiCad project (`upbox_spike.kicad_pro`, `upbox_spike.kicad_sch`, `power_output.kicad_sch`, `UpBox_Parts.kicad_sym`, `sym-lib-table`)
- `erc.rpt`: ERC report (0 errors, 0 warnings)
- `netlist.xml`, `netlist-check.txt`: KiCad netlist and CI-style check output
- `render/`: SVG of all sheets and PNGs `sheet-root.png`, `sheet-power_output_1.png`, `sheet-power_output_2.png` (instances share one file, so the two channel pictures differ only in references)
