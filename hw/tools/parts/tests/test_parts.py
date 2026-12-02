import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import jlc_stock  # noqa: E402
import partscheck  # noqa: E402

PARTS = partscheck.load_parts()


def netlist(tmp_path, *comps):
    rows = "".join(
        f'<comp ref="{ref}"><value>x</value><footprint>{fp}</footprint><fields>'
        f'<field name="MPN">{mpn}</field><field name="LCSC">{lcsc}</field></fields></comp>'
        for ref, fp, mpn, lcsc in comps)
    f = tmp_path / "net.xml"
    f.write_text(f'<export version="E"><components>{rows}'
                 f'<comp ref="#PWR1"><value>GND</value></comp></components></export>', encoding="utf-8")
    return f


def test_clean_netlist(tmp_path):
    f = netlist(tmp_path, ("R201", "Resistor_SMD:R_0402_1005Metric", "0402WGF4701TCE", "C25900"),
                ("U201", "Package_SO:Infineon_PG-TSDSO-14-22", "BTS7008-1EPP", "C534828"))
    assert partscheck.check(f, PARTS) == ([], {"C534828"})


def test_dnp_part_pays_no_fee(tmp_path):
    f = netlist(tmp_path, ("J15", "Connector_JST:JST_PH_B5B-PH-K_1x05_P2.00mm_Vertical", "B5B-PH-K-S(LF)(SN)",
                           "C157993"))
    assert partscheck.check(f, PARTS) == ([], {"C157993"})
    f.write_text(f.read_text(encoding="utf-8").replace("</fields>", '</fields><property name="dnp"/>'),
                 encoding="utf-8")
    assert partscheck.check(f, PARTS) == ([], set())


def test_preferred_part_pays_no_fee(tmp_path):
    f = netlist(tmp_path, ("R1", "Resistor_SMD:R_0402_1005Metric", "0402WGF470JTCE", "C25118"))
    assert partscheck.check(f, PARTS) == ([], set())


def test_violations(tmp_path):
    f = netlist(tmp_path, ("R1", "Resistor_SMD:R_0603_1608Metric", "0402WGF4701TCE", "C25900"),
                ("R2", "Resistor_SMD:R_0402_1005Metric", "WRONG", "C25900"),
                ("R3", "Resistor_SMD:R_0402_1005Metric", "x", "C999999"))
    bad, _ = partscheck.check(f, PARTS)
    assert [b.split(":")[0] for b in bad] == ["R1", "R2", "R3"]


def test_parts_file_is_consistent():
    for lcsc, p in PARTS.items():
        assert p["class"] in ("basic", "preferred", "extended"), lcsc
        for key in ("mpn", "manufacturer", "package", "rating_src"):
            assert p.get(key), f"{lcsc} has no {key}"
        if p["class"] != "basic" or p.get("critical"):
            assert p.get("alternative") in PARTS or p.get("no_alternative"),                 f"{lcsc} needs an alternative listed in parts.toml, or no_alternative with the reason"


def test_jlc_class_mapping():
    assert jlc_stock.jlc_class({"componentLibraryType": "base"}) == "basic"
    assert jlc_stock.jlc_class({"componentLibraryType": "expand", "preferredComponentFlag": True}) == "preferred"
    assert jlc_stock.jlc_class({"componentLibraryType": "expand", "preferredComponentFlag": False}) == "extended"
