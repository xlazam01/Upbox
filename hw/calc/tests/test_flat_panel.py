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


def test_efuse_ilim_is_the_datasheet_row():
    assert fp.par(fp.sval("RILMA"), fp.sval("RILMB")) == 750


def test_led_current_rises_with_the_setpoint():
    """The sink is monotonic over the whole DAC range at every corner, so firmware's brightness steps never reverse."""
    for corner in (-1, 0, 1):
        i = [fp.i_led(v / 100 * 3.3, corner) for v in range(101)]
        assert i == sorted(i)
