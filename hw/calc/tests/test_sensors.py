import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import sensors as sn  # noqa: E402

REQ = pathlib.Path(__file__).resolve().parents[3] / "docs" / "requirements"


@pytest.mark.parametrize("check", sn.checks(), ids=lambda c: f"{c.req} {c.name}")
def test_check(check):
    assert check.ok, check.line()


def test_check_ids_exist_in_the_contract():
    text = (REQ / "REQ-SN-sensors.md").read_text(encoding="utf-8")
    for c in sn.checks():
        assert f"| {c.req} |" in text, c.req


def test_design_parts_are_approved():
    for ref, (lcsc, _) in [*sn.AMBIENT.items(), *sn.PROBE_HEAD.items(), *sn.INTERNAL.items(), *sn.DEW.items()]:
        part = sn.PARTS[lcsc]
        if part["class"] != "basic":
            assert part.get("alternative") in sn.PARTS, f"{ref} {lcsc} needs a listed alternative"


def test_ntc_conversion_round_trips():
    for t in (-40, -20, 0, 25, 60, 125):
        assert abs(sn.t_from_code(sn.code(t)) - t) < 1e-6


def test_dew_point_matches_a_known_value():
    """Magnus at 20 °C and 50 %RH gives about 9.3 °C."""
    assert abs(sn.dew_point(20, 50) - 9.27) < 0.05
