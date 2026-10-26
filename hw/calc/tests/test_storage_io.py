import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import storage_io as io  # noqa: E402

REQ = pathlib.Path(__file__).resolve().parents[3] / "docs" / "requirements"


@pytest.mark.parametrize("check", io.checks(), ids=lambda c: f"{c.req} {c.name}")
def test_check(check):
    assert check.ok, check.line()


def test_check_ids_exist_in_the_contract():
    text = (REQ / "REQ-IO-storage-io.md").read_text(encoding="utf-8")
    for c in io.checks():
        assert f"| {c.req} |" in text, c.req


def test_design_parts_are_approved():
    for ref, (lcsc, _) in [*io.EEPROM.items(), *io.EXPANDER.items(), *io.EXT.items()]:
        part = io.PARTS[lcsc]
        if part["class"] != "basic":
            assert part.get("alternative") in io.PARTS, f"{ref} {lcsc} needs a listed alternative"


def test_design_parts_match_the_pin_map():
    """The expander parts named in board_pins.toml are the ones this block designs in."""
    exp = io.BOARD["expander"]
    assert io.PARTS[io.EXPANDER["U1"][0]]["mpn"] == exp["base"]["part"]
    assert io.PARTS[io.EXT["U1"][0]]["mpn"] == exp["ext"]["part"]
    assert exp["base"]["address"] == int(io.ADDR["TCA6416A"])
    assert exp["ext"]["address"] == int(io.ADDR["TLA2528 (Extension Module)"])


def test_bus_load_counts_the_is_sequence():
    """3 IS channels at 1 kHz alone take about 16 % of the bus (#39)."""
    tla = io.IS_RATE * (9 + 3 * 18) / io.F_I2C_INT + io.IS_RATE * 3 * io.T_STRETCH
    assert 0.15 < tla < 0.17
