import pathlib
import re
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import power_output as po  # noqa: E402
from calc import DATASHEETS, Param  # noqa: E402

REQ = pathlib.Path(__file__).resolve().parents[3] / "docs" / "requirements"


@pytest.mark.parametrize("check", po.checks(), ids=lambda c: f"{c.req} {c.name}")
def test_check(check):
    assert check.ok, check.line()


def test_every_input_has_a_source():
    for p in Param.registry:
        assert re.match(r"(DS|DECISION|ASSUMPTION) \S", p.src), (float(p), p.src)


def test_datasheets_are_in_the_repo():
    """SCH-CAL-03: every datasheet a number cites is stored under hw/datasheets."""
    for p in Param.registry:
        if p.src.startswith("DS "):
            name = p.src[3:].split(":", 1)[0]
            assert (DATASHEETS / name).is_file(), name


def test_check_ids_exist_in_the_contract():
    text = (REQ / "REQ-PO-power-output.md").read_text(encoding="utf-8")
    for c in po.checks():
        assert f"| {c.req} |" in text, c.req


def test_design_parts_are_approved():
    for ref, (lcsc, _) in po.DESIGN.items():
        part = po.PARTS[lcsc]
        if part["class"] != "basic":
            assert part.get("alternative") in po.PARTS, f"{ref} {lcsc} needs a listed alternative"
