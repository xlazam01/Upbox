# schcheck: schematic rule checker

Checks generated KiCad schematics against the CI-checkable rules of [REQ-SCH](../../../docs/requirements/REQ-SCH-schematic-rules.md) that KiCad ERC does not cover. It only reads `.kicad_sch` and `.kicad_pro` files and never edits them (SCH-STD-02). Standard library only, Python 3.12.

```bash
PYTHONPATH=hw/tools/schcheck python -m schcheck hw/<project-dir>
```

Each violation prints as `RULE  file  where  message`, and the exit code is 1 when there is any violation. Symbols from project libraries are reported as `INFO` lines for SCH-PRT-01, which is a human-review rule. CI runs the tests and then checks every KiCad project under `hw/` (job `schematic-rules`).

## Rules covered

| Group | Rules | Check |
|---|---|---|
| Annotation | SCH-RDB-10 (reference and value shown, capacitor voltage, IC and connector pin numbers) | `check_annotation_visible` |
| Geometry | SCH-RDB-05 (text overlap, horizontal labels), RDB-06 (wire through symbol or over pin), RDB-07 (T without junction dot, overlapping wires), RDB-09 (wires > 100 mm), HIE-09 (inside the frame) | `check_text_overlap`, `check_wires_through_symbols`, `check_junction_dots`, `check_wire_length`, `check_border` |
| Decoupling | SCH-RDB-04 (cap on its IC's sheet, direct wire to the supply pin, one per pin; `Shared decoupling:` note line for datasheet-approved sharing, `Bulk capacitors:` for a rail's bulk capacitor with no IC supply pin on the sheet) | `check_decoupling` |
| Notes | SCH-NOT-01..05 (headings, requirement IDs exist, status, interface = hierarchical labels, no typed revision/date; a heading continues on indented lines), NOT-06 (per-instance sheet fields) | `check_notes`, `check_instance_fields` |
| Naming | SCH-NAM-02, 03 (a sheet pin capped with a no-connect needs no name), 04, 05, 06 (`Pin-named labels:` note line for digits that come from a part's pin name), 08 | `check_naming` |
| Parts | SCH-PRT-02 (MPN + LCSC, no placeholders), PRT-03 (0402; 0805 caps on +12V nets or rated ≥ 25 V; others listed under `Package exceptions:` in the note) | `check_part_fields`, `check_packages` |
| Hierarchy | SCH-HIE-02, 03, 04, 06, 07 (system-net allow-list), 08 | `check_hierarchy` |
| ERC config | SCH-STD-01 (`four_way_junction`, `endpoint_off_grid`, `similar_*` set to `error` in `.kicad_pro`) | `check_erc_config` |

SCH-PRT-03 when adding a part: it is 0402 and JLC Basic unless a calc check needs more (voltage, pulse, power). A
`Package exceptions:` entry names that check. Never add an entry only to make schcheck pass, and never reuse a
bigger part because it is already in `parts.toml`.

Policy values (allow-lists, limits, note headings) are constants at the top of `schcheck/rules.py`.

## Known approximations

- **Text extents are estimated** from character counts, not KiCad's font metrics. Boxes are shrunk by 0.2 mm before overlap tests, so only clear overlaps fail. A near-miss can still pass, so the rendered sheet is still reviewed at the design-note approval.
- **Field justification** follows KiCad's rule for rotated symbols (text kept upright, justification flipped at 180°) as far as observed on KiCad 10 output, not from KiCad source.
- **Active-low names** are found by common foreign conventions (`~{}`, `#`, `_n`, `_B`, `_L`, `nXXX`); a signal that is active-low but named without any marker can't be detected (SCH-NAM-04 is also HR).
- **Decoupling** looks at one sheet at a time: a capacitor counts for a supply pin only if wires alone join them.

## Tests

```bash
python -m pytest -q hw/tools/schcheck/tests
```

`tests/builder.py` writes a small, clean two-instance project from real KiCad library symbols. Every rule test breaks it in one way. `tests/data/spike/` is the Power Output from the tooling spike (#18); the builder takes its library symbols from there. The real channel sheet is checked in CI as the `hw/blocktest/power_output` project.
