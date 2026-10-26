import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import fan_output as fn  # noqa: E402

REQ = pathlib.Path(__file__).resolve().parents[3] / "docs" / "requirements"


@pytest.mark.parametrize("check", fn.checks(), ids=lambda c: f"{c.req} {c.name}")
def test_check(check):
    assert check.ok, check.line()


def test_check_ids_exist_in_the_contract():
    text = (REQ / "REQ-FN-fan-output.md").read_text(encoding="utf-8")
    for c in fn.checks():
        assert f"| {c.req} |" in text, c.req


def test_design_parts_are_approved():
    for ref, (lcsc, _) in fn.DESIGN.items():
        part = fn.PARTS[lcsc]
        if part["class"] != "basic":
            assert part.get("alternative") in fn.PARTS, f"{ref} {lcsc} needs a listed alternative"


def test_rilm_is_two_parts_already_on_the_base_unit():
    """6.65 kΩ (the datasheet row) is not a Basic part; 4.7 kΩ + 1.5 kΩ in series stays inside the 6.65 kΩ maximum."""
    assert fn.r_ilm() == 6200
