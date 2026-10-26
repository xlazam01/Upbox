import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import flat_panel as fp  # noqa: E402

REQ = pathlib.Path(__file__).resolve().parents[3] / "docs" / "requirements"


@pytest.mark.parametrize("check", fp.checks(), ids=lambda c: f"{c.req} {c.name}")
def test_check(check):
    assert check.ok, check.line()


def test_check_ids_exist_in_the_contract():
    text = (REQ / "REQ-FP-flat-panel.md").read_text(encoding="utf-8")
    for c in fp.checks():
        assert f"| {c.req} |" in text, c.req


def test_design_parts_are_approved():
    for ref, (lcsc, _) in [*fp.SERVO.items(), *fp.LIGHT.items()]:
        part = fp.PARTS[lcsc]
        if part["class"] != "basic":
            assert part.get("alternative") in fp.PARTS, f"{ref} {lcsc} needs a listed alternative"


def test_servo_settings_rise_monotonically():
    """More select lines on never lowers the rail, so firmware's order 5 -> 6 -> 7.4 V holds over tolerance."""
    for corner in (-1, 0, 1):
        v = [fp.v_setting(n, corner) for n in ("5 V", "6 V", "7.4 V")]
        assert v == sorted(v)


def test_servo_ilim_is_the_datasheet_row():
    assert fp.par(fp.sval("RILMA"), fp.sval("RILMB")) == 750


def test_ina226_addresses_are_unique():
    """The input INA226 sits at 0x40 (REQ-IP); the expander is 0x20, the EEPROM 0x50, the TLA2528 0x10 (#39)."""
    used = [0x40, 0x20, 0x50, 0x10, *fp.INA_ADDR.values()]
    assert len(used) == len(set(used))
