import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import fab  # noqa: E402
import jlcfix  # noqa: E402

FIXES = jlcfix.load()


def fixes(text, tmp_path):
    p = tmp_path / "fixes.toml"
    p.write_text(text, encoding="utf-8")
    return jlcfix.load(p)


# ---------------------------------------------------------------- the committed corrections

def test_committed_fixes_are_valid():
    assert FIXES.problems() == []


def test_q201_q204_come_out_turned_and_centred():
    # done-when of #261: IRFS7430 (C500543) needs +180 on top of KiCad's rotation, IPB017 (C3289286) none
    assert FIXES.rotation("TO-263-7_TabPin4", -90, "C500543") == 90     # Q201
    assert FIXES.rotation("TO-263-7_TabPin4", 90, "C500543") == -90     # Q204
    assert FIXES.rotation("TO-263-7_TabPin4", -90, "C3289286") == -90   # Q202
    # centre: 1.875 mm for the footprint (KiCad origin) plus 2.0 mm for JLC's IRFS7430 model, both toward the leads
    x, y = FIXES.centre("TO-263-7_TabPin4", 46.2, -74.8, -90, "C500543")       # Q201, leads up
    assert (round(x, 3), round(y, 3)) == (46.2, -70.925)
    x, y = FIXES.centre("TO-263-7_TabPin4", 46.2, -87.8, 90, "C500543")        # Q204, leads down
    assert (round(x, 3), round(y, 3)) == (46.2, -91.675)
    x, y = FIXES.centre("TO-263-7_TabPin4", 63.5, -94.3, -90, "C3289286")      # Q202
    assert (round(x, 3), round(y, 3)) == (63.5, -92.425)


def test_footprint_rules():
    assert FIXES.rotation("SOT-23", 90) == -90
    assert FIXES.rotation("SOT-23", 0) == 180
    assert FIXES.rotation("SOT-23-6", 90) == 90           # only the 3-pin SOT-23
    assert FIXES.rotation("SOIC-8_3.9x4.9mm_P1.27mm", 180) == 90
    assert FIXES.rotation("CP_Elec_6.3x7.7", -90) == 90
    assert FIXES.rotation("R_0402_1005Metric", -90) == -90
    assert FIXES.centre("R_0402_1005Metric", 1.0, -2.0, 90) == (1.0, -2.0)


def test_no_viewer_fix_is_pending():
    assert FIXES.pending == []


def test_pending_entry_blocks(tmp_path):
    f = fixes('''
[[pending]]
refs = ["Q9"]
note = "moved in the viewer"
''', tmp_path)
    cpl = [{"Designator": "Q9"}]
    bom = [{"Reference": "Q9", "LCSC": "C1"}]
    assert fab.pending(cpl, bom, f) == [("Q9", "moved in the viewer")]


# ---------------------------------------------------------------- the file format

def test_part_rule_replaces_footprint_rule_and_centres_add(tmp_path):
    f = fixes('''
[[rotation]]
footprint = "^X$"
add = 90
checked = 2026-12-01
note = "x"

[[rotation]]
lcsc = "C1"
add = 180
checked = 2026-12-01
note = "c1"

[[centre]]
footprint = "^X$"
offset = [1.0, 0.0]
checked = 2026-12-01
note = "fx"

[[centre]]
lcsc = "C1"
offset = [1.0, 0.0]
checked = 2026-12-01
note = "fc1"
''', tmp_path)
    assert f.rotation("X", 0, "C2") == 90
    assert f.rotation("X", 0, "C1") == 180
    assert f.centre("X", 0, 0, 0, "C1") == (2.0, 0.0)
    assert f.rules_for("X", "C1") == ["c1", "fx", "fc1"]


def test_problems_name_each_mistake(tmp_path):
    f = fixes('''
[[rotation]]
footprint = "^X$"
lcsc = "C1"
add = 45

[[centre]]
lcsc = "C1"
offset = [1.0]
checked = 2026-12-01
note = "n"

[[pending]]
note = "n"
''', tmp_path)
    p = "\n".join(f.problems())
    assert "exactly one of footprint, lcsc" in p
    assert "multiple of 90" in p
    assert "checked must be the date" in p
    assert "offset is [x, y]" in p
    assert "[[pending]] 1: refs and note" in p


# ---------------------------------------------------------------- fab.py's pure parts

def test_sums_catch_a_changed_missing_or_extra_file(tmp_path):
    (tmp_path / "a.csv").write_text("1\n")
    (tmp_path / "b.zip").write_bytes(b"\x00\x01")
    assert fab.write_sums(tmp_path) == 2
    assert fab.verify(tmp_path) == []
    (tmp_path / "a.csv").write_text("2\n")
    (tmp_path / "b.zip").unlink()
    (tmp_path / "c.csv").write_text("x")
    assert sorted(fab.verify(tmp_path)) == ["a.csv: changed since the build", "b.zip: missing",
                                            "c.csv: not in SHA256SUMS"]


def test_verify_without_sums(tmp_path):
    assert "no SHA256SUMS" in fab.verify(tmp_path)[0]


def test_hand_rows_give_a_reason():
    split = [{"ref": "U10", "route": "hand", "jlc_class": "extended", "stage": "S2", "note": ""},
             {"ref": "U2", "route": "hand", "jlc_class": "extended", "stage": "S1", "note": "Mouser 0 in stock"},
             {"ref": "R1", "route": "jlc"}]
    rows = fab.hand_rows(split)
    assert [r["ref"] for r in rows] == ["U2", "U10"]
    assert rows[0]["reason"] == "Mouser 0 in stock"
    assert rows[1]["reason"] == "extended part, not in the JLC assembly; soldered by hand at stage S2"


def test_corrections_and_pending_list_the_touched_parts():
    pos = [{"Ref": "Q201", "PosX": "46.2", "PosY": "-74.8", "Rot": "-90"},
           {"Ref": "R1", "PosX": "1", "PosY": "-1", "Rot": "0"}]
    bom = [{"Reference": "Q201", "Footprint": "lib:TO-263-7_TabPin4", "LCSC": "C500543"},
           {"Reference": "R1", "Footprint": "lib:R_0402_1005Metric", "LCSC": "C25744"}]
    cpl = [{"Designator": "Q201", "Mid X": "46.2000mm", "Mid Y": "-72.9250mm", "Rotation": "90"},
           {"Designator": "R1", "Mid X": "1.0000mm", "Mid Y": "-1.0000mm", "Rotation": "0"}]
    rows = fab.corrections(cpl, pos, bom, FIXES)
    assert [r[:6] for r in rows] == [("Q201", "C500543", "TO-263-7_TabPin4", "-90", "90", "1.875")]
    assert fab.pending(cpl, bom, FIXES) == []
