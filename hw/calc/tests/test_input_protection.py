import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import input_protection as ip  # noqa: E402

REQ = pathlib.Path(__file__).resolve().parents[3] / "docs" / "requirements"


@pytest.mark.parametrize("check", ip.checks(), ids=lambda c: f"{c.req} {c.name}")
def test_check(check):
    assert check.ok, check.line()


def test_check_ids_exist_in_the_contract():
    text = (REQ / "REQ-IP-input-protection.md").read_text(encoding="utf-8")
    for c in ip.checks():
        assert f"| {c.req} |" in text, c.req


def test_design_parts_are_approved():
    for ref, (lcsc, _) in ip.DESIGN.items():
        part = ip.PARTS[lcsc]
        if part["class"] != "basic":
            assert part.get("alternative") in ip.PARTS, f"{ref} {lcsc} needs a listed alternative"


def test_start_up_stalls_without_enough_power_limit():
    """The start-up model must be able to fail: at a 10 kΩ RPWR the power-up load takes all the FET current."""
    saved = ip.DESIGN["RPWR"]
    ip.DESIGN["RPWR"] = (saved[0], 10e3)
    try:
        assert ip.start_time(16.5, 1 - ip.PLIM_TOL, 19.3, 600e-6, ip.I_DEFAULT) is None
    finally:
        ip.DESIGN["RPWR"] = saved


def test_host_capacitance_lengthens_the_start():
    """IP-06 counts the Host's input capacitance (#124): the start into the 2.2 mF Host takes longer than without it."""
    args = (16.5, 1 - ip.PLIM_TOL, 19.3, 600e-6, ip.I_DEFAULT)
    assert ip.start_time(*args, ip.C_HOST) > 2 * ip.start_time(*args)


def test_diy02_irfs7430_fails_its_soa():
    """DIY-02 rejected (#124): no power limit and fault timer pairing keeps the IRFS7430 within its SOA."""
    assert ip.diy02()[-1] > 0.8
