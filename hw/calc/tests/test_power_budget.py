import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import power_budget as pb  # noqa: E402

REQ = pathlib.Path(__file__).resolve().parents[3] / "docs" / "requirements"


def _params():
    for c in pb.checks():
        marks = [pytest.mark.xfail(strict=True, reason=pb.OPEN[c.name])] if c.name in pb.OPEN else []
        yield pytest.param(c, marks=marks, id=f"{c.req} {c.name}")


@pytest.mark.parametrize("check", list(_params()))
def test_check(check):
    """A check listed in OPEN must still fail (strict xfail), so it leaves the list once its open point is decided."""
    assert check.ok, check.line()


def test_open_checks_exist():
    names = {c.name for c in pb.checks()}
    assert set(pb.OPEN) <= names


def test_check_ids_exist_in_the_contract():
    text = (REQ / "REQ-PB-power-budget.md").read_text(encoding="utf-8")
    for c in pb.checks():
        assert f"| {c.req} |" in text, c.req


@pytest.mark.parametrize("case", ["design", "typical", "extension"])
def test_copper_solve_matches_the_budget(case):
    """The heat cases' copper loss is the hand board's DC solve (hw/tools/copper/run.py), made at the budget's own
    currents; board_copper() raises on a stale solve."""
    assert sum(pb.board_copper(case).values()) > 0


def test_spine_lengths_come_from_the_board():
    """The budget's spine lengths are the board's: pcbgen --check writes them at the cross-section the budget uses."""
    import json
    d = json.loads(pathlib.Path(pb.BOARD_SPINE).read_text(encoding="utf-8"))
    assert d["nominal_oz_mm"] == pb.SPINE
    assert pb.L_SPINE_IN == pytest.approx(d["roles_mm"]["in"] * 1e-3)
    assert pb.L_SPINE_LINK == pytest.approx(d["roles_mm"]["link"] * 1e-3)
