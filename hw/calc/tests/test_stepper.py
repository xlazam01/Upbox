import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import stepper as st  # noqa: E402

REQ = pathlib.Path(__file__).resolve().parents[3] / "docs" / "requirements"


@pytest.mark.parametrize("check", st.checks(), ids=lambda c: f"{c.req} {c.name}")
def test_check(check):
    assert check.ok, check.line()


def test_check_ids_exist_in_the_contract():
    text = (REQ / "REQ-ST-stepper.md").read_text(encoding="utf-8")
    for c in st.checks():
        assert f"| {c.req} |" in text, c.req


def test_design_parts_are_approved():
    for ref, (lcsc, _) in [*st.CHANNEL.items(), *st.SUPPLY.items(), ("RILM ext", st.ILIM_EXT_R)]:
        part = st.PARTS[lcsc]
        if part["class"] != "basic":
            assert part.get("alternative") in st.PARTS, f"{ref} {lcsc} needs a listed alternative"


def test_ilim_pairs_hit_the_datasheet_rows():
    """The eFuse limits are taken straight from the SLVSFC9C table, so the RILM pairs must equal its 750 Ω and 1.65 kΩ rows."""
    assert st.r_ilm("Base") == 750 and st.r_ilm("Ext") == 1650


def test_current_setting_never_exceeds_the_request_nominally():
    for i in (0.3, 0.8, 1.2, 1.5):
        nominal = (st.cs_for(i) + 1) / 32 * st.VFS / (st.cval("RSA") + st.R_BRXY) / 2 ** 0.5
        assert nominal <= i
