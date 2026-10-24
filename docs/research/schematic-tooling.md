# Schematic tooling spike (issue #18)

Which code-first tool generates UpBox's KiCad schematics? The deciding criterion comes from the schematic rules spec (`docs/requirements/REQ-SCH-schematic-rules.md`, branch `docs/schematic-readability-research`): the tool must emit **multi-instance hierarchical KiCad sheets with correct instance paths, note text boxes, and the layout rules**.

Spike run 2026-10-24 on Windows 11 with KiCad 10.0.0. Each candidate built the same reference design, and each has its own `EVALUATION.md` with evidence under `hw/spike/<tool>/`.

## Reference design

- **Root sheet:** connectors only (two Micro-Fit 3.0 load connectors, a 12 V input, a 1x7 header standing in for the MCU) and two instances, `Power_Output_1` and `Power_Output_2`, of **one** sheet file `power_output.kicad_sch`, each with a `Channel` sheet field.
- **Channel sheet:** the BTS7008-1EPP application circuit from Infineon DS Rev 1.11, Figure 37 p50 and Table 22 p51 (ADR 0007). It holds input resistors, the IS sense chain with clamp and filter, VS decoupling, RGND, COUT and RPD, plus the design-note text box.
- **Symbol:** KiCad standard `Power_Management:BTS7004-1EPP` renamed to BTS7008-1EPP. The package and pinout are identical, so SCH-PRT-01 option 2 applies.

## Results

| Criterion | atopile 0.15.7 | SKiDL 3.0.0 | circuit-synth 0.12.1 | tscircuit 0.0.3012 | **Own generator (kicad-sch-api 0.5.6)** |
|---|---|---|---|---|---|
| Writes `.kicad_sch` | **No** (PCB only) | Yes | Yes | Yes | Yes |
| One sheet file, two instances | Fail | Fail (copies) | Fail (overwrites) | Fail (copies) | **Pass** (post-processed) |
| Instance paths, per-instance refs | Fail | Fail | Fail (duplicates) | Fail | **Pass** (U1 / U2 …) |
| Sheet field per instance | Fail | Fail | Fail | Fail | **Pass** |
| Hier. pins inputs left / outputs right | Fail | Fail (no pins) | Fail (one side) | Fail (no pins) | **Pass** |
| Note text box on sheet | Fail | Fail | Partial (untested) | Fail | **Pass** |
| Layout control and readability | n/a | Fail (random) | Fail (no wires) | Poor (auto) | **Pass** (explicit) |
| KiCad std symbols / footprints | Partial | Pass | Partial | Fail | Pass (adapter) |
| MPN / LCSC fields | BOM only | Pass | Pass | Fail | Pass |
| KiCad 10 ERC (errors / warnings) | not possible | 5 / 36 | 60 / 11 | 9 / 202 | **0 / 0** |
| Deterministic regeneration | Partial | Fail | Fail | Fail | **Pass** |
| Netlist for CI checks | Partial | Pass (model) | Partial | Partial | Pass |
| Score (agent, /10) | 1 | 2 | 2 | 2 | **7** |

Findings that decided it:

- **atopile** is code → netlist/PCB only. Its schematic-generation issue (atopile/atopile#1472) was closed as stale. Its JLCPCB part picker would suit ADR 0005, but its hosted parts service did not resolve and three releases crashed with an illegal instruction on this CPU. On first run it also installed a KiCad 9 plugin and enabled the KiCad 9 API server outside its sandbox.
- **SKiDL** is a good netlist model, but its `schematizer` writer has random placement, no sheet pins and no shared sheet file. Its auto-router shorted SENSE to GND in the drawing.
- **circuit-synth** names sheet files after the circuit, so the second instance overwrites the first. It has no placement or wiring, just label stubs, and pulls in a heavy dependency set (openai, fastapi, pyspice …).
- **tscircuit** exports sheets without sheet pins (they are joined only by labels) and no custom fields, text boxes or KiCad library symbols. Fixing that means rewriting its KiCad exporter.
- **Own generator** meets every rule because placement is explicit. Root and channel sheets render cleanly (`hw/spike/kicad-sch-api/render/`). The cost: the `kicad-sch-api` package needed six text patches on its output. The two central ones are writing multiple instance paths and keeping the shape and rotation of hierarchical labels. The package also cannot read KiCad 10 `.kicad_symdir` libraries, and its last release was 2025-11. There is no auto-routing, so every block's coordinates are hand-written.

KiCad 10 ERC and the shared-file instance paths of the own-generator result were re-checked independently of the spike agent (0 violations; both `Power_Output_1` and `Power_Output_2` paths present in `power_output.kicad_sch`).

## Cost of the own-generator approach

- **Reusable layer:** about 213 lines (`helpers.py`: part placement, pin transform, wiring, label/field styling, instance patching), plus about 86 lines of build, ERC, render and netlist-check glue.
- **Per block:** the channel sheet is 77 lines for 22 parts (~3.5 lines per part). The root is 112 lines.
- **Ongoing:** no overlap checker of its own; ERC plus a netlist check in CI catch connectivity errors, but text overlap (SCH-RDB-05) needs a CI check or review.

## Recommendation

Use a **project-owned schematic generator with explicit placement**. Generate KiCad 10 files directly: one Python module per sheet, a small shared helper layer, regenerated whole and deterministically (SCH-STD-02), with ERC and netlist checks in CI.

Two ways to build the writer:

1. **Own the S-expression writer (recommended).** Replace `kicad-sch-api` with about 300 lines of our own that write exactly what the rules need (multi-instance paths, label shapes, field placement, `.kicad_symdir` reading). This removes the six output patches and the dependency on an unmaintained single-vendor package.
2. **Keep `kicad-sch-api` plus post-processing.** Quicker to start, since the spike code already works. But the patches are regex rewrites that a KiCad format change can break silently.

## Open questions for the owner

1. Writer: own it (1) or keep `kicad-sch-api` with patches (2)?
2. Sense-chain layout: the standard BTS7004-1EPP symbol has IS on the left, so the sense chain wraps under the IC. Accept it, or allow a project symbol with IS on the right (SCH-PRT-01 option 3)?
3. Text overlap (SCH-RDB-05): add a CI bounding-box check to the generator, or rely on render review at the design-note approval?
4. Revert atopile's KiCad 9 side effects: the plugin `Documents/KiCad/9.0/scripting/plugins/atopile.py` and `"api": {"enable_server": true}` in `AppData/Roaming/kicad/9.0/kicad_common.json`?

## Sources

- atopile: https://github.com/atopile/atopile, https://pypi.org/project/atopile/, issues #1472 and #1829
- SKiDL: https://github.com/devbisme/skidl, https://pypi.org/project/skidl/
- circuit-synth: https://pypi.org/project/circuit-synth/
- tscircuit: https://github.com/tscircuit, https://www.npmjs.com/package/circuit-json-to-kicad
- kicad-sch-api: https://pypi.org/project/kicad-sch-api/
- Infineon BTS7008-1EPP datasheet Rev 1.11: https://www.infineon.com/assets/row/public/documents/10/49/infineon-bts7008-1epp-datasheet-en.pdf
- Per-tool details, versions and links: `hw/spike/<tool>/EVALUATION.md`
