# circuit-synth spike (issue #18)

Tool: circuit-synth 0.12.1 (PyPI, released 2026-01-09), MIT. Repo https://github.com/circuit-synth/circuit-synth (last push 2026-03-08, ~288 stars, 19 open issues). Docs https://circuit-synth.readthedocs.io. Pulls in kicad-sch-api 0.5.6, plus openai, fastapi, pyspice, scipy, matplotlib (very heavy dependency set).

Install: `python -m venv venv; venv/Scripts/python -m pip install circuit-synth`. Run: `python flatten_libs.py`, set `KICAD_SYMBOL_DIR=<dir>/symlibs`, then `python build.py`.
Files: `build.py` (94 lines for the whole design), `flatten_libs.py` (workaround), `upbox_spike/` (generated), `render/` (SVG+PNG, from the first run), `erc.rpt`, `netlist.net`. The committed `upbox_spike/` is from a second run; it differs from the first only in UUIDs.

## Results

| Criterion | Result | Evidence |
|---|---|---|
| Multi-instance sheet from ONE file | FAIL (broken) | The library writes `<circuit name>.kicad_sch` (`sch_gen/schematic_writer.py` ~L1707, `filename=f"{sub_name}.kicad_sch"`). With the same circuit name twice, both sheet symbols point at `power_output.kicad_sch` (overwritten by the second channel) but are placed on top of each other at the same position, with sheet names `power_output1/2`. With default naming (`power_output_1/_2`) the code produces two separate copied files (not run). |
| Instance paths / per-instance references | FAIL | The shared file carries `(instances)` only for the 2nd sheet UUID. KiCad prints "schematic has annotation errors"; the netlist shows R1..R7/C1..C4/U1 duplicated under `/power_output1/` and `/power_output2/`. No U1/U2 style per-instance refs. |
| Sheet fields per instance (Channel) | FAIL | No API for sheet-symbol properties. |
| Hier pins left/right | FAIL | Sheet pins come from nets passed as arguments, take the parent net names (`PO1_IN`, ...) and all sit on one side, not generic `IN`/`OUT` (SCH-NAM-06 impossible in a shared sheet; channel 2 nets then mismatch: 10 `hier_label_mismatch`). Power nets also become sheet pins. The root gets bogus hierarchical labels. |
| Note text box on sheet | PARTIAL / untested | `TextBox`, `add_text_box`, `Circuit.add_annotation` exist (`core/annotations.py`); docstrings become text annotations. Not exercised, since the sheet structure was already broken. |
| Layout control | FAIL | Only `placement_algorithm` and `draw_bounding_boxes`; no per-part position API. Result (`render/ch1.png`, `render/root.png`): no wires at all, each pin gets a net-label stub; parts in a row, rotated vertically, labels overlap each other and parts (values unreadable), no left-to-right flow, no 12V above / GND below, no clustering. Violates SCH-RDB-01/02/03/05/09. |
| KiCad standard symbols and footprints | PARTIAL | `Lib:Symbol` and footprints by name. But KiCad 10 `.kicad_symdir` libraries are not understood (it looks for `<Lib>.kicad_sym`: `Library 'Connector_Generic' not found`); worked around with `flatten_libs.py`. Symbol cannot be renamed, so `BTS7004-1EPP` is used with value `BTS7008-1EPP`. Footprint links: 4 `footprint_link_issues` in ERC. |
| MPN / LCSC fields | PASS | Arbitrary kwargs (`LCSC=`, `MPN=`) become fields. |
| ERC | FAIL | `erc.rpt`: 60 errors, 11 warnings (47 pin_not_connected, 10 hier_label_mismatch, 4 isolated_pin_label, 4 footprint_link_issues, 3 pin_to_pin, 3 multiple_net_names). No-connect flags not emitted (n.c. pins were tied to dummy nets). |
| Netlist for CI | PARTIAL | Tool emits its own JSON netlist (`upbox_spike.json`) and a `.net`. The KiCad-exported `netlist.net` is not a trustworthy per-channel net list (per-channel nets missing, duplicate refs, no wires). |
| Deterministic regeneration | FAIL | Two runs give different `power_output.kicad_sch` hashes (random UUIDs). It also rewrites the source file's refs unless `update_source_refs=False`. |
| Windows + KiCad 10 | PARTIAL | Runs on Windows; kicad-cli opens the output; symdir workaround needed. |
| Code size | 94 lines for the design, plus 40 for the library workaround. |

## Blockers and workarounds
- Main blocker: the instancing model. One shared sheet file with two instances is not supported (file named after circuit, instance data only for the last, sheet symbols overlap, parent net names leak into the sheet).
- No wires and no placement API; readability is poor. Fixing it would need post-processing the `.kicad_sch`, which defeats the tool.
- KiCad 10 symdir libs: flatten workaround.
- Not tried: using the underlying `kicad-sch-api` directly; it may be a better candidate to evaluate on its own.

## Score: 2/10 against the rules spec (a flat netlist/skeleton generator at best).
