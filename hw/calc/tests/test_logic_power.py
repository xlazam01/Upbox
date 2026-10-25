import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import logic_power as lp  # noqa: E402

REQ = pathlib.Path(__file__).resolve().parents[3] / "docs" / "requirements"


@pytest.mark.parametrize("check", lp.checks(), ids=lambda c: f"{c.req} {c.name}")
def test_check(check):
    assert check.ok, check.line()


def test_check_ids_exist_in_the_contract():
    text = (REQ / "REQ-LP-logic-power.md").read_text(encoding="utf-8")
    for c in lp.checks():
        assert f"| {c.req} |" in text, c.req


def test_design_parts_are_approved():
    for ref, (lcsc, _) in lp.DESIGN.items():
        part = lp.PARTS[lcsc]
        if part["class"] != "basic":
            assert part.get("alternative") in lp.PARTS, f"{ref} {lcsc} needs a listed alternative"


def test_vbus_current_grows_with_the_path_drop():
    """The USB-only current model must include the PTC and P-FET drop: more current than the lossless estimate."""
    lossless = lp.V3V3_MAX * lp.I_3V3_MAX / (lp.ETA * lp.V_VBUS_MIN)
    assert lp.vbus_current(lp.I_3V3_MAX) > lossless

