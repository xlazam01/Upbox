"""Checks on the v1 connector list (#30): every connector carries its fields, cited datasheets are in the repo,
and each contact carries its required current at no more than 80 % of its rating (CONN-01), unless the connector
records an accepted risk (`accepted_risk` in connectors.toml)."""
import pathlib
import tomllib

import pytest

HERE = pathlib.Path(__file__).resolve().parent
DATASHEETS = HERE.parent / "datasheets"
DERATE = 0.8
FIELDS = ("function", "board", "panel", "qty", "board_part", "board_lcsc", "cable_part", "class", "stock",
          "rated_a", "rated_src", "required_a", "required_src")
# connectors that fail CONN-01 on purpose until their open point in CONN-connector-list.md is decided
OPEN = {
    "PO6_BASE": "open point 1: camera output on a 2-circuit Micro-Fit at 20 AWG",
}

with open(HERE / "connectors.toml", "rb") as f:
    CONNECTORS = tomllib.load(f)


def _params():
    return [pytest.param(name, marks=[pytest.mark.xfail(strict=True, reason=OPEN[name])] if name in OPEN else [],
                         id=name) for name in CONNECTORS]


@pytest.mark.parametrize("name", list(CONNECTORS))
def test_fields(name):
    c = CONNECTORS[name]
    assert all(k in c for k in FIELDS), [k for k in FIELDS if k not in c]
    assert c["board"] in ("base", "ext") and c["panel"] in ("back", "front", "ext", "internal")


@pytest.mark.parametrize("name", _params())
def test_current_derating(name):
    c = CONNECTORS[name]
    if "accepted_risk" in c:
        pytest.skip(f"accepted risk: {c['accepted_risk']}")
    assert c["required_a"] <= DERATE * c["rated_a"], f"{c['required_a']} A > {DERATE} x {c['rated_a']} A"


def test_cited_datasheets_are_in_the_repo():
    for c in CONNECTORS.values():
        if c["rated_src"].startswith("DS "):
            assert (DATASHEETS / c["rated_src"][3:].split(":", 1)[0]).is_file(), c["rated_src"]


def test_open_entries_exist():
    assert set(OPEN) <= set(CONNECTORS)


def test_accepted_risks_name_their_decision():
    for name, c in CONNECTORS.items():
        if "accepted_risk" in c:
            assert "decision" in c["accepted_risk"] and name not in OPEN, name
