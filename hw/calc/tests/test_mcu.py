import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import mcu  # noqa: E402

REQ = pathlib.Path(__file__).resolve().parents[3] / "docs" / "requirements"


@pytest.mark.parametrize("check", mcu.checks(), ids=lambda c: f"{c.req} {c.name}")
def test_check(check):
    assert check.ok, check.line()


def test_check_ids_exist_in_the_contract():
    text = (REQ / "REQ-MCU-controller.md").read_text(encoding="utf-8")
    for c in mcu.checks():
        assert f"| {c.req} |" in text, c.req


def test_design_parts_are_approved():
    for ref, (lcsc, _) in mcu.DESIGN.items():
        part = mcu.PARTS[lcsc]
        if part["class"] != "basic":
            assert part.get("alternative") in mcu.PARTS, f"{ref} {lcsc} needs a listed alternative"


def test_adc_sources_cover_every_analog_pin_kind():
    """MC-07 must check both kinds of analog source on the Base Unit: the Power Output sense and the Dew Probes."""
    names = " ".join(mcu.adc_sources())
    assert "SENSE" in names and "Dew Probe" in names

