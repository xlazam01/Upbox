# Traceability: REQ-SCH schematic rules

Maps each rule of [REQ-SCH](REQ-SCH-schematic-rules.md) to the check that verifies it (SCH-CAL-05). **schcheck** is `hw/tools/schcheck`. **ERC** is KiCad ERC with the committed severities. **HR** is human review at the block design-note approval or gate G2.

| Rule | Check |
|---|---|
| SCH-HIE-01 | HR |
| SCH-HIE-02 | schcheck `check_hierarchy` (duplicate sheet files) |
| SCH-HIE-03 | schcheck `check_hierarchy` |
| SCH-HIE-04 | schcheck `check_hierarchy` |
| SCH-HIE-05 | ERC (hierarchical label / sheet pin mismatch) |
| SCH-HIE-06 | schcheck `check_hierarchy` |
| SCH-HIE-07 | schcheck `check_hierarchy` |
| SCH-HIE-08 | schcheck `check_hierarchy` |
| SCH-HIE-09 | schcheck `check_border` |
| SCH-NOT-01 | schcheck `check_notes` |
| SCH-NOT-02 | schcheck `check_notes` |
| SCH-NOT-03 | schcheck `check_notes` (status value). The RELEASED-needs-clean-ERC part is ERC in CI |
| SCH-NOT-04 | schcheck `check_notes` |
| SCH-NOT-05 | schcheck `check_notes` |
| SCH-NOT-06 | schcheck `check_instance_fields` |
| SCH-NOT-07 | HR |
| SCH-RDB-01, 02, 03 | HR |
| SCH-RDB-04 | schcheck `check_decoupling` (placement and direct wire; `Bulk capacitors:` note line exempts a rail's bulk capacitor); HR (which caps are decoupling) |
| SCH-RDB-05 | schcheck `check_text_overlap` (estimated text extents) + HR on the render |
| SCH-RDB-06 | schcheck `check_wires_through_symbols` |
| SCH-RDB-07 | ERC (four-way junction) + schcheck `check_junction_dots` (missing dots, overlapping wires) |
| SCH-RDB-08 | ERC (off-grid) |
| SCH-RDB-09 | schcheck `check_wire_length` (length); HR (wire vs label use) |
| SCH-RDB-10 | schcheck `check_annotation_visible` |
| SCH-RDB-11 | ERC (unconnected pins) + HR (termination) |
| SCH-RDB-12, 13 | HR |
| SCH-NAM-01 | ERC (annotation, duplicate references) |
| SCH-NAM-02 | schcheck `check_naming` |
| SCH-NAM-03 | schcheck `check_naming` |
| SCH-NAM-04 | schcheck `check_naming` (common markers) + HR |
| SCH-NAM-05 | schcheck `check_naming` |
| SCH-NAM-06 | schcheck `check_naming` |
| SCH-NAM-07 | ERC (similar labels) |
| SCH-NAM-08 | schcheck `check_naming` |
| SCH-PRT-01 | schcheck INFO report of project-library symbols + HR |
| SCH-PRT-02 | schcheck `check_part_fields` |
| SCH-PRT-03 | schcheck `check_packages` |
| SCH-ELE-01 | Calculations as code: `hw/calc/` derating checks per block (PO-11 for the Power Output) |
| SCH-ELE-02..07 | HR |
| SCH-CAL-01, 04 | HR |
| SCH-CAL-02, 03 | `hw/calc/tests`: every input cites a source, every cited datasheet is in `hw/datasheets/` |
| SCH-CAL-05 | One trace table per block contract, e.g. [TRACE-PO](TRACE-PO.md) |
| SCH-STD-01 | schcheck `check_erc_config` |
| SCH-STD-02, 03 | HR |
