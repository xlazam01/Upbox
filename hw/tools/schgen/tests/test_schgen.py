import os
import pathlib
import re
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

import example_design
from schgen import Page, Project
from schgen import sexpr as sx
from schgen.library import Library


# ---------------------------------------------------------------- sexpr
def test_dump_round_trip():
    node = ["kicad_sch", ["version", 20260306], ["title_block", ["title", sx.Str('a "b"\nc')]],
            ["wire", ["pts", ["xy", 1.27, 2.54], ["xy", 3.81, 2.54]]]]
    assert sx.parse(sx.dump(node)) == [
        "kicad_sch", ["version", "20260306"], ["title_block", ["title", 'a "b"\nc']],
        ["wire", ["pts", ["xy", "1.27", "2.54"], ["xy", "3.81", "2.54"]]]]


@pytest.mark.parametrize("x,s", [(12.7, "12.7"), (2.0, "2"), (-0.0, "0"), (1.27 * 3, "3.81"), (0.95250001, "0.9525")])
def test_number_format(x, s):
    assert sx.num(x) == s


# ---------------------------------------------------------------- library
def test_library_pins_and_embedded_name():
    r = Library().get("Device:R")
    assert r.node[1] == "Device:R"
    assert sorted(r.pins()) == [("1", 0.0, 3.81), ("2", 0.0, -3.81)]


def test_derived_symbol_is_flattened():
    s = Library().get("Device:Filter_EMI_C")
    assert sx.child(s.node, "extends") is None
    assert all(c[1].startswith("Filter_EMI_C_") for c in sx.children(s.node, "symbol"))
    assert len(s.pins()) == 3
    assert {c[1]: c[2] for c in sx.children(s.node, "property")}["Value"] == "Filter_EMI_C"


# ---------------------------------------------------------------- placement
@pytest.mark.parametrize("rot,mirror,pin1", [(0, None, (10, 7)), (90, None, (7, 10)), (180, None, (10, 13)),
                                             (270, None, (13, 10)), (0, "x", (10, 13)), (90, "y", (13, 10))])
def test_pin_transform(rot, mirror, pin1):
    p = Page("t", "t")
    r = p.part("Device:R", "R1", "1k", (10, 10), rot, mirror=mirror)
    assert r.pin(1) == pin1
    assert r.pin(2) == (20 - pin1[0], 20 - pin1[1])


@pytest.mark.parametrize("rot,out1", [(0, (0, -1)), (90, (-1, 0)), (180, (0, 1)), (270, (1, 0))])
def test_pin_out(rot, out1):
    r = Page("t", "t").part("Device:R", "R1", "1k", (10, 10), rot)
    assert r.pin_out(1) == out1 and r.pin_out(2) == (-out1[0], -out1[1])


def _child(stem, placeholder=False):
    ch = Page("c", stem)
    ch.hlabel("A", (10, 10), "input", 180)
    if placeholder:
        ch.placeholder = True
    else:
        r = ch.part("Device:R", "R1", "1k", (20, 13), 0, "Resistor_SMD:R_0402_1005Metric")
        ch.wire((10, 10), (20, 10))
        ch.part("power:GND", "#PWR1", "GND", r.pin(2), txt="lib")
    return ch


def _root(children, label_on):
    root = Page("r", "root")
    for i, ch in enumerate(children):
        s = root.sheet(f"C_{i + 1}", ch, (40, 20 + 20 * i), (20, 6), [("A", 2)])
        if i in label_on:
            a = s.pin("A")
            root.wire(a, (a[0] - 6, a[1]))
            root.label("N", (a[0] - 6, a[1]), 180)
        else:
            root.nc(s.pin("A"))
    return root


def test_sheet_only_root_labels_get_exclusions():
    ch = _child("c")
    ex = Project("t", _root([ch, ch], {0, 1}))._erc_exclusions()
    assert len(ex) == 2 and all(e.startswith("label_dangling|") and e.endswith("||") for e in ex)


def test_root_label_on_one_sheet_pin_fails():
    with pytest.raises(ValueError):
        Project("t", _root([_child("c"), _child("d")], {0}))._erc_exclusions()


def test_placeholder_labels_excluded():
    ex = Project("t", _root([_child("c"), _child("p", placeholder=True)], {0, 1}))._erc_exclusions()
    kinds = sorted(e.split("|")[0] for e in ex)
    # root labels: sheet-only (dangling) and one pin in all (isolated); the real child's own label; the placeholder's
    assert kinds == ["isolated_pin_label"] * 3 + ["label_dangling"] * 3

def test_diagonal_wire_rejected():
    with pytest.raises(ValueError):
        Page("t", "t").wire((0, 0), (2, 2))


def test_sheet_pins_follow_label_shape():
    ch = Page("c", "c")
    ch.hlabel("A", (0, 0), "input", 180)
    ch.hlabel("B", (9, 0), "output")
    ch.hlabel("C", (9, 2), "bidirectional")
    s = Page("r", "r").sheet("C_1", ch, (10, 10), (20, 10), [("A", 2), ("B", 4), ("C", 6)])
    assert s.pin("A") == (10, 12) and s.pin("B") == (30, 14) and s.pin("C") == (30, 16)
    with pytest.raises(KeyError):  # every label needs a sheet pin
        Page("r", "r").sheet("C_1", ch, (10, 10), (20, 10), [("A", 2), ("B", 4)])


def test_project_library_symbol_and_table(tmp_path):
    lib = Library()
    q = lib.get("UpBox:Q_NMOS_D2PAK7")   # hw/lib, SCH-PRT-01 option 3
    assert sorted(n for n, _, _ in q.pins()) == ["1", "2", "3", "4", "5", "6", "7"]
    assert lib.project_lib("Device") is None
    p = Page("r", "root", library=lib)
    p.part("UpBox:Q_NMOS_D2PAK7", "Q1", "x", (20, 20), footprint="Package_TO_SOT_SMD:TO-263-7_TabPin4")
    Project("t", p).write(tmp_path)
    table = (tmp_path / "sym-lib-table").read_text(encoding="utf-8")
    assert '(name "UpBox")' in table and "UpBox.kicad_symdir" in table


def test_project_footprint_table(tmp_path):
    p = Page("r", "root")
    p.part("UpBox:TPS259470L", "U1", "x", (40, 40), footprint="UpBox:Texas_RPW0010A_VQFN-HR-10_2x2mm_P0.5mm")
    Project("t", p).write(tmp_path)
    table = (tmp_path / "fp-lib-table").read_text(encoding="utf-8")
    assert table.startswith("(fp_lib_table") and "UpBox.pretty" in table

def test_no_table_without_project_library(tmp_path):
    example_design.project().write(tmp_path)
    assert not (tmp_path / "sym-lib-table").exists()


# ---------------------------------------------------------------- project
def test_regeneration_is_byte_identical(tmp_path):
    example_design.project().write(tmp_path / "a")
    example_design.project().write(tmp_path / "b")
    for f in (tmp_path / "a").iterdir():
        assert f.read_bytes() == (tmp_path / "b" / f.name).read_bytes(), f.name


def test_one_file_many_instances(fixture_dir):
    ch = sx.parse((fixture_dir / "power_output.kicad_sch").read_text(encoding="utf-8"))
    u1 = next(s for s in sx.children(ch, "symbol") if sx.child(s, "lib_id")[1].endswith("BTS7004-1EPP"))
    paths = sx.children(sx.child(sx.child(u1, "instances"), "project"), "path")
    assert [sx.child(p, "reference")[1] for p in paths] == ["U201", "U301"]
    root = sx.parse((fixture_dir / "schgen_fixture.kicad_sch").read_text(encoding="utf-8"))
    sheets = sx.children(root, "sheet")
    root_uuid = sx.child(root, "uuid")[1]
    assert [p[1] for p in paths] == [f"/{root_uuid}/{sx.child(s, 'uuid')[1]}" for s in sheets]
    pages = [sx.child(sx.child(sx.child(sx.child(s, "instances"), "project"), "path"), "page")[1] for s in sheets]
    assert pages == ["2", "3"]
    assert {sx.child(s, "property")[1] for s in sheets} == {"Sheetname"}
    assert [[c[2] for c in sx.children(s, "property") if c[1] == "Channel"] for s in sheets] == [["1"], ["2"]]


def test_dnp_part(tmp_path):
    p = Page("r", "r")
    p.part("Device:R", "R1", "1k", (10, 10))
    p.part("Device:R", "R2", "1k", (20, 10)).dnp = True
    Project("x", p).write(tmp_path)
    root = sx.parse((tmp_path / "x.kicad_sch").read_text(encoding="utf-8"))
    dnp = {sx.child(s, "property")[2]: sx.child(s, "dnp")[1] for s in sx.children(root, "symbol")}
    assert dnp == {"R1": "no", "R2": "yes"}


def test_duplicate_reference_rejected(tmp_path):
    p = Page("r", "r")
    p.part("Device:R", "R1", "1k", (10, 10))
    p.part("Device:R", "R1", "1k", (20, 10))
    with pytest.raises(ValueError, match="R1"):
        Project("x", p).write(tmp_path)


def test_project_file_sets_erc_severities(fixture_dir):
    text = (fixture_dir / "schgen_fixture.kicad_pro").read_text(encoding="utf-8")
    assert re.search(r'"four_way_junction": "error"', text)
    assert '"REVISION"' in text


def test_project_file_keeps_board_setup(tmp_path):
    import json
    p = Page("r", "r")
    p.part("Device:R", "R1", "1k", (10, 10))
    (tmp_path / "x.kicad_pro").write_text(json.dumps(
        {"board": {"design_settings": {"rules": {"min_clearance": 0.15}}},
         "erc": {"erc_exclusions": ["stale"], "rule_severities": {"bus_definition_conflict": "warning"}}}))
    Project("x", p).write(tmp_path)
    pro = json.loads((tmp_path / "x.kicad_pro").read_text(encoding="utf-8"))
    assert pro["board"]["design_settings"]["rules"]["min_clearance"] == 0.15
    assert "erc_exclusions" not in pro["erc"]
    assert pro["erc"]["rule_severities"]["bus_definition_conflict"] == "warning"
    assert pro["erc"]["rule_severities"]["four_way_junction"] == "error"


# ---------------------------------------------------------------- checks on the output
def test_schcheck_clean(fixture_dir):
    from schcheck import model, rules
    assert [str(v) for v in rules.run(model.load(fixture_dir))] == []


def kicad_cli():
    """KICAD_CLI, then PATH, then the usual Windows install; None when KiCad 10 is not installed."""
    for c in (os.environ.get("KICAD_CLI"), shutil.which("kicad-cli"),
              "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"):
        if c and pathlib.Path(c).is_file():
            return c
    return None


KICAD = kicad_cli()


# CI sets SCHGEN_REQUIRE_KICAD=1 so a missing kicad-cli fails instead of skipping
@pytest.mark.skipif(KICAD is None and not os.environ.get("SCHGEN_REQUIRE_KICAD"), reason="kicad-cli not installed")
def test_kicad_erc_clean_and_netlist(fixture_dir):
    sch = str(fixture_dir / "schgen_fixture.kicad_sch")
    rpt = fixture_dir / "erc.rpt"
    subprocess.run([KICAD, "sch", "erc", "--severity-all", "-o", str(rpt), sch], check=True, capture_output=True)
    report = rpt.read_text(encoding="utf-8")
    assert "ERC messages: 0  Errors 0  Warnings 0" in report, report
    net = fixture_dir / "net.xml"
    subprocess.run([KICAD, "sch", "export", "netlist", "--format", "kicadxml", "-o", str(net), sch],
                   check=True, capture_output=True)
    t = ET.parse(net).getroot()
    nets = {n.get("name"): sorted(f"{x.get('ref')}.{x.get('pin')}" for x in n) for n in t.find("nets")}
    assert nets["/PO1_IN"] == ["J4.1", "R201.1"]           # mirrored connector: pin 1 on top
    assert nets["/PO2_SENSE"] == ["J4.6", "R307.2"]        # second instance numbered from page 3
    assert nets["/Power_Output_1/IS_F"] != nets["/Power_Output_2/IS_F"]


# ---------------------------------------------------------------- side columns
from schgen import sides  # noqa: E402


def test_wrap_fits_and_hangs_bullets():
    text = "- " + " ".join(["word"] * 60) + "\nplain line"
    lines = sides.wrap(text, 60, 1.5)
    assert all(sides.width(ln, 1.5) <= 60 for ln in lines)
    assert lines[0].startswith(sides.BULLET) and lines[1].startswith(sides.INDENT) and lines[-1] == "plain line"


def test_wrap_keeps_value_and_unit_together():
    for w in range(20, 80):
        assert not any(ln.rstrip().endswith("2.2") for ln in sides.wrap("x " * 7 + "up to 2.2 mF of input capacitance", w, 1.5))


def _block_page(req_line):
    p = Page("Block", "block")
    p.note(f"Block\nPurpose: test.\nRequirements: {req_line}\nStatus: DRAFT\nInterface: A (in)\nKey refs: none", (12, 10),
           (100, 10))
    p.part("Device:R", "R1", "1k", (60, 40), 90)
    p.hlabel("A", (50, 40), "input", 180)
    return p


def test_sides_place_columns_around_the_circuit():
    p = _block_page("IP-01, IP-12 (docs/requirements/REQ-IP-input-protection.md)")
    x_before = p.parts[0].at[0]
    p.sides("Does one thing.\n\nNORMAL OPERATION\n- Works.")
    (tx, ty), widths, heights, cells, _ = p.tables[0]
    assert [r[0] for r in cells] == ["ID", "IP-01", "IP-12"]
    fn_at, fn_size = p.mm_notes[0][1:3]
    circuit_x = p.parts[0].at[0] * sides.G
    assert p.parts[0].at[0] > x_before
    assert fn_at[0] + fn_size[0] < p.notes[0][1][0] * sides.G < circuit_x < tx
    assert p.paper == "A3"
    with pytest.raises(ValueError):
        p.sides("again")


def test_sides_need_a_summary_for_every_requirement():
    with pytest.raises(KeyError):
        _block_page("IP-01, IP-99").sides("x")
