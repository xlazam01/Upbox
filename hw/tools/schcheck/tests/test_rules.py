"""One broken design per rule. Each test asserts the rule fires; most also assert nothing else does."""
import pytest
from builder import block_sheet, root_sheet

BLOCK = "block.kicad_sch"


def blk(design):
    return design.sheets[BLOCK]


def drop(sheet, start, contains=""):
    sheet.items = [i for i in sheet.items if not (i.startswith(start) and contains in i)]


def edit_note(sheet, old, new):
    sheet.items = [i.replace(old, new) if i.startswith("(text_box") else i for i in sheet.items]


# ---------------------------------------------------------------- 1. geometry
def test_label_over_symbol(design, check):
    blk(design).label("X", (125, 83))
    assert "SCH-RDB-05" in check(design)[0]


def test_vertical_label(design, check):
    blk(design).wire((60, 100), (60, 110))
    blk(design).label("V", (60, 105), 90)
    assert check(design)[0] == {"SCH-RDB-05"}


def test_fields_overlap(design, check):
    blk(design).resistor("R2", (110.49, 88.9))
    assert check(design)[0] == {"SCH-RDB-05"}


def test_label_text_over_wire(design, check):
    blk(design).label("Y", (145, 83.5))
    assert "SCH-RDB-05" in check(design)[0]


def test_wire_through_symbol_body(design, check):
    blk(design).wire((115, 81.28), (140, 81.28))
    assert "SCH-RDB-06" in check(design)[0]


def test_wire_along_a_pin(design, check):
    blk(design).wire((110, 80.01), (121, 80.01))
    assert "SCH-RDB-06" in check(design)[0]


def test_t_connection_without_dot(design, check):
    drop(blk(design), "(junction")
    assert check(design)[0] == {"SCH-RDB-07"}


def test_overlapping_wires(design, check):
    blk(design).wire((134.62, 82.55), (150, 82.55))
    assert check(design)[0] == {"SCH-RDB-07"}


def test_long_wire(design, check):
    blk(design).wire((20.32, 150.0), (149.86, 150.0))
    assert check(design)[0] == {"SCH-RDB-09"}


def test_outside_frame(design, check):
    blk(design).resistor("R9", (5.08, 100.33))
    assert "SCH-HIE-09" in check(design)[0]


# ---------------------------------------------------------------- 2. decoupling
def test_decoupling_through_label_only(design, check):
    drop(blk(design), "(wire", "(xy 127 67.31) (xy 139.7 67.31)")
    drop(blk(design), "(junction")
    blk(design).label("+12V_IN", (139.7, 67.31))
    ids, found = check(design)
    assert ids == {"SCH-RDB-04"}
    assert any("only through a label" in v.message for v in found)


def test_supply_pin_without_cap(design, check):
    drop(blk(design), "(symbol (lib_id \"Device:C\")")
    ids, found = check(design)
    assert "SCH-RDB-04" in ids
    assert any("share 0 decoupling" in v.message for v in found)


def test_cap_on_rail_without_ic(design, check):
    s = blk(design)
    c1, c2 = s.cap("C5", (60.96, 120.65))
    s.power("+5V", c1, "#PWR10")
    s.power("GND", c2, "#PWR11")
    ids, found = check(design)
    assert ids == {"SCH-RDB-04"}
    assert any("no IC supply pin" in v.message for v in found)


def test_bulk_capacitor_exception(design, check):
    s = blk(design)
    c1, c2 = s.cap("C5", (60.96, 120.65))
    s.power("+5V", c1, "#PWR10")
    s.power("GND", c2, "#PWR11")
    edit_note(s, "Key refs:", "Bulk capacitors: C5\\nKey refs:")
    assert "SCH-RDB-04" not in check(design)[0]


def test_shared_decoupling_exception(design, check):
    drop(blk(design), "(symbol (lib_id \"Device:C\")")
    edit_note(blk(design), "Key refs:", "Shared decoupling: U1\\nKey refs:")
    assert "SCH-RDB-04" not in check(design)[0]


# ---------------------------------------------------------------- 3. notes
def test_missing_note(design, check):
    design.sheets[BLOCK] = block_sheet(note=False)
    assert check(design)[0] == {"SCH-NOT-01"}


def test_unknown_requirement(design, check):
    edit_note(blk(design), "REQ-PWR-001", "REQ-PWR-999")
    assert check(design)[0] == {"SCH-NOT-02"}


def test_no_requirement_ids(design, check):
    edit_note(blk(design), "REQ-PWR-001", "TBD")
    assert check(design)[0] == {"SCH-NOT-02"}


def test_bad_status(design, check):
    edit_note(blk(design), "Status: DRAFT", "Status: FINAL")
    assert check(design)[0] == {"SCH-NOT-03"}


def test_interface_mismatch(design, check):
    design.sheets[BLOCK] = block_sheet(iface="IN, EN (in); +12V_IN, GND (system rails)")
    ids, found = check(design)
    assert ids == {"SCH-NOT-04"}
    assert len(found) == 2   # OUT missing, EN extra


def test_typed_date(design, check):
    edit_note(blk(design), "Status: DRAFT", "Status: DRAFT\\nDate: 2026-10-25")
    assert check(design)[0] == {"SCH-NOT-05"}


def test_missing_instance_fields(design, check):
    design.root = root_sheet(fields=False)
    assert check(design)[0] == {"SCH-NOT-06"}


def test_repeated_instance_fields(design, check):
    design.root.items = [i.replace('"Channel" "2"', '"Channel" "1"') for i in design.root.items]
    assert check(design)[0] == {"SCH-NOT-06"}


# ---------------------------------------------------------------- 4. naming
def test_reference_prefix(design, check):
    blk(design).symbol("Device:R", "X1", "1k", (60.96, 120.65), 90, {"MPN": "a", "LCSC": "C1"},
                       "Resistor_SMD:R_0402_1005Metric",
                       {"Reference": (60.96, 117.6, 270, None), "Value": (60.96, 123.7, 270, None)})
    assert check(design)[0] == {"SCH-NAM-02"}


def test_unnamed_net_leaving_sheet(design, check):
    drop(design.root, "(label", "B1_OUT")
    assert check(design)[0] == {"SCH-NAM-03"}


def test_interface_wraps_on_indented_lines(design, check):
    edit_note(blk(design), "Interface: IN (in); OUT (out);", "Interface: IN (in);\\n  OUT (out);")
    assert "SCH-NOT-04" not in check(design)[0]


def test_interface_unindented_line_is_not_continued(design, check):
    edit_note(blk(design), "Interface: IN (in); OUT (out);", "Interface: IN (in);\\nOUT (out);")
    assert "SCH-NOT-04" in check(design)[0]

def test_no_connect_sheet_pin_needs_no_name(design, check):
    drop(design.root, "(label", "B1_OUT")
    drop(design.root, "(wire (pts (xy 132.08 40.64)")
    design.root.items.append('(no_connect (at 132.08 40.64) (uuid "00000000-0000-0000-0000-0000000000aa"))')
    assert "SCH-NAM-03" not in check(design)[0]


@pytest.mark.parametrize("name,rule", [("~{EN}", "SCH-NAM-04"), ("RESET#", "SCH-NAM-04"), ("out_net", "SCH-NAM-03"),
                                       ("+12V-IN", "SCH-NAM-05"), ("12V", "SCH-NAM-05")])
def test_net_names(design, check, name, rule):
    blk(design).wire((60.96, 120.65), (73.66, 120.65))
    blk(design).label(name, (60.96, 120.65))
    assert check(design)[0] == {rule}


def test_numbered_label_in_repeated_sheet(design, check):
    blk(design).items = [i.replace('(hierarchical_label "OUT"', '(hierarchical_label "OUT1"') for i in blk(design).items]
    assert "SCH-NAM-06" in check(design)[0]


def test_pin_named_label_exception(design, check):
    blk(design).items = [i.replace('(hierarchical_label "OUT"', '(hierarchical_label "OUT1"') for i in blk(design).items]
    edit_note(blk(design), "OUT (out)", "OUT1 (out)")
    edit_note(blk(design), "Key refs:", "Pin-named labels: OUT1\\nKey refs:")
    assert "SCH-NAM-06" not in check(design)[0]


def test_instance_names_numbered(design, check):
    design.root = root_sheet(names=("Block_A", "Block_B"))
    assert check(design)[0] == {"SCH-NAM-08"}


def test_instance_names_unique(design, check):
    design.root = root_sheet(names=("Block_1", "Block_1"))
    assert "SCH-NAM-08" in check(design)[0]


# ---------------------------------------------------------------- 5. parts
def test_placeholder_part_number(design, check):
    blk(design).resistor("R2", (60.96, 120.65), LCSC="TBD")
    assert check(design)[0] == {"SCH-PRT-02"}


def test_wrong_package(design, check):
    blk(design).resistor("R2", (60.96, 120.65), footprint="Resistor_SMD:R_0603_1608Metric")
    assert check(design)[0] == {"SCH-PRT-03"}


def test_0805_cap_needs_voltage(design, check):
    s = blk(design)
    c1, c2 = s.cap("C5", (60.96, 120.65), value="100nF 10V", footprint="Capacitor_SMD:C_0805_2012Metric")
    s.wire(c1, (60.96, 113.03))
    s.label("SIG", (60.96, 113.03))
    s.power("GND", c2, "#PWR10")
    assert check(design)[0] == {"SCH-PRT-03"}


def test_package_exception(design, check):
    blk(design).resistor("R2", (60.96, 120.65), footprint="Resistor_SMD:R_0603_1608Metric")
    edit_note(blk(design), "Key refs:", "Package exceptions: R2 (pulse rating)\\nKey refs:")
    assert check(design)[0] == set()


# ---------------------------------------------------------------- 6. hierarchy
def test_duplicate_sheet_file(design, check):
    design.sheets["copy.kicad_sch"] = block_sheet()
    design.root.sheet("Copy_1", "copy.kicad_sch", (101.6, 165.1),
                      [("IN", "input", "left", 2.54), ("OUT", "output", "right", 2.54)])
    assert "SCH-HIE-02" in check(design)[0]


def test_part_on_root(design, check):
    design.root.resistor("R5", (60.96, 180.34))
    assert check(design)[0] == {"SCH-HIE-03"}


def test_panel_switch_on_root(design, check):
    design.root.symbol("Connector_Generic:Conn_01x02", "SW1", "DFU", (60.96, 180.34), 0, {"MPN": "a", "LCSC": "C1"}, "x",
                       {"Reference": (60.96, 175.26, 0, None), "Value": (60.96, 185.42, 0, None)})
    assert "SCH-HIE-03" not in check(design)[0]


def test_connector_in_block(design, check):
    blk(design).symbol("Connector_Generic:Conn_01x02", "J5", "LOAD", (60.96, 120.65), 0,
                       {"MPN": "a", "LCSC": "C1"}, "x", {"Reference": (60.96, 115.57, 0, None),
                                                        "Value": (60.96, 125.73, 0, None)})
    assert check(design)[0] == {"SCH-HIE-04"}


def test_input_pin_on_right(design, check):
    design.root.items = [i.replace('(pin "OUT" output', '(pin "OUT" input') for i in design.root.items]
    assert "SCH-HIE-06" in check(design)[0]


def test_per_channel_power_symbol(design, check):
    blk(design).power("+12V_SW", (60.96, 120.65), "#PWR10")
    assert check(design)[0] == {"SCH-HIE-07"}


def test_global_label(design, check):
    blk(design).wire((60.96, 120.65), (73.66, 120.65))
    blk(design).label("FOO", (60.96, 120.65), 180, kind="global_label", shape="input")
    assert check(design)[0] == {"SCH-HIE-07"}


def test_hierarchy_depth(design, check):
    pins = [("IN", "input", "left", 2.54)]
    blk(design).sheet("L2_1", "l2.kicad_sch", (40.64, 127), pins, {"Channel": "1"})
    design.sheets["l2.kicad_sch"] = l2 = block_sheet("L2")
    l2.sheet("L3_1", "l3.kicad_sch", (40.64, 127), pins, {"Channel": "1"})
    design.sheets["l3.kicad_sch"] = block_sheet("L3")
    assert "SCH-HIE-08" in check(design)[0]


# ---------------------------------------------------------------- 7. ERC config
def test_erc_severity(design, check):
    design.erc.pop("four_way_junction")
    ids, found = check(design)
    assert ids == {"SCH-STD-01"}
    assert found[0].where == "four_way_junction"


# ---------------------------------------------------------------- annotation (added with SCH-RDB-10)
def test_hidden_value(design, check):
    blk(design).items = [i.replace('(property "Value" "4.7k" (at 110.49 85.598 270) (effects (font (size 1.27 1.27))  ))',
                                   '(property "Value" "4.7k" (at 110.49 85.598 270) (effects (font (size 1.27 1.27)) (hide yes)))')
                         for i in blk(design).items]
    assert check(design)[0] == {"SCH-RDB-10"}


def test_cap_without_voltage(design, check):
    blk(design).items = [i.replace('"100nF 50V"', '"100nF"') for i in blk(design).items]
    assert check(design)[0] == {"SCH-RDB-10"}
