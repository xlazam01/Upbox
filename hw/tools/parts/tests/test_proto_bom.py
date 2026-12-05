import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import proto_bom  # noqa: E402

POS = [{"Ref": "R1", "PosX": "10", "PosY": "-20.5", "Rot": "90", "Side": "top"},
       {"Ref": "R2", "PosX": "11", "PosY": "-21", "Rot": "0", "Side": "top"},
       {"Ref": "U1", "PosX": "30", "PosY": "-40", "Rot": "180", "Side": "top"}]
BOM = [{"Reference": "R1", "Value": "10k", "Footprint": "Resistor_SMD:R_0402_1005Metric", "LCSC": "C25744"},
       {"Reference": "R2", "Value": "10k", "Footprint": "Resistor_SMD:R_0402_1005Metric", "LCSC": "C25744"},
       {"Reference": "U1", "Value": "INA226", "Footprint": "Package_SO:MSOP-10_3x3mm_P0.5mm", "LCSC": "C49851"}]


def split(*rows):
    return [{"ref": r, "route": route, "lcsc": lcsc} for r, route, lcsc in rows]


def test_keeps_only_jlc_rows():
    bom, cpl, errors = proto_bom.filter_split(
        split(("R1", "jlc", "C25744"), ("R2", "jlc", "C25744"), ("U1", "hand", "C49851")), POS, BOM)
    assert errors == []
    assert bom == [{"Comment": "10k", "Designator": "R1,R2", "Footprint": "R_0402_1005Metric", "LCSC": "C25744"}]
    assert [c["Designator"] for c in cpl] == ["R1", "R2"]
    assert cpl[0] == {"Designator": "R1", "Mid X": "10.0000mm", "Mid Y": "-20.5000mm", "Layer": "Top",
                      "Rotation": "90"}


def test_reports_disagreements():
    _, _, errors = proto_bom.filter_split(
        split(("R1", "jlc", "C25900"), ("U1", "maybe", "C49851"), ("R9", "hand", "C1")), POS, BOM)
    assert any("R1: split says C25900" in e for e in errors)
    assert any("U1: route 'maybe'" in e for e in errors)
    assert any("R9: in the split but not in the schematic" in e for e in errors)
    assert any("R2: on the board but not in the split" in e for e in errors)


def test_split_file_matches_the_board_refs():
    rows = proto_bom.read_csv(proto_bom.SPLIT)
    refs = [r["ref"] for r in rows]
    assert len(refs) == len(set(refs))
    assert {r["route"] for r in rows} <= {"jlc", "hand", "dnp"}
    assert all(r["route"] != "jlc" or r["jlc_class"] in ("basic", "preferred") or r["source"].startswith("JLC (")
               for r in rows)


def test_rotation_offsets():
    assert proto_bom.jlc_rotation("SOT-23", 90) == -90
    assert proto_bom.jlc_rotation("SOT-23", 0) == 180
    assert proto_bom.jlc_rotation("SOIC-8_3.9x4.9mm_P1.27mm", 180) == 90
    assert proto_bom.jlc_rotation("CP_Elec_6.3x7.7", -90) == 90
    assert proto_bom.jlc_rotation("SOT-23-6", 90) == 90      # not the 3-pin SOT-23 rule
    assert proto_bom.jlc_rotation("R_0402_1005Metric", -90) == -90


def test_center_offset_to263():
    # Q201: KiCad (46.2, 74.8) rot -90 -> leads point up on the board, centre moves 1.875 mm toward them
    x, y = proto_bom.jlc_center("TO-263-7_TabPin4", 46.2, -74.8, -90)
    assert (round(x, 3), round(y, 3)) == (46.2, -72.925)
    x, y = proto_bom.jlc_center("TO-263-7_TabPin4", 46.2, -87.8, 90)
    assert (round(x, 3), round(y, 3)) == (46.2, -89.675)
    assert proto_bom.jlc_center("R_0402_1005Metric", 1.0, -2.0, 90) == (1.0, -2.0)


def test_rotation_by_lcsc():
    assert proto_bom.jlc_rotation("TO-263-7_TabPin4", -90, "C500543") == 90
    assert proto_bom.jlc_rotation("TO-263-7_TabPin4", -90, "C3289286") == -90
