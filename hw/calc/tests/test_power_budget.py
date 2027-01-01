import math
import pathlib
import random
import re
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


# ---- the rule of ST-14 (#351): the checks above must fail when it is too weak

def heat_max_for_rest(minutes):
    """The limit that lets the same 3-minute move start again after so long."""
    t = pb.T_MOVE + pb.T_MARGIN
    return pb.heat_after(0.0, pb.st.I_RUN_MAX, t) / (1 - math.exp(-(t + minutes * 60) / pb.TAU_HEAT))


def test_19_minutes_of_rest_are_too_short():
    air, _, wait = pb.repeated_moves("3 min moves", heat_max=heat_max_for_rest(19))
    assert wait / 60 == pytest.approx(19, abs=0.1)
    assert air > pb.TA_ACCEPT + 0.1


def test_the_rule_rests_as_long_as_the_box_needs():
    _, _, wait = pb.repeated_moves("3 min moves")
    assert pb.move_rest_min() <= wait <= pb.move_rest_min() + 120


def test_the_limit_has_no_slack_to_give_away():
    assert pb.repeated_moves("3 min moves", heat_max=200)[0] > pb.TA_ACCEPT


def test_the_current_after_the_last_step_must_count():
    assert pb.repeated_moves("one-step moves", counted=0.0)[0] > pb.TA_ACCEPT + 1


@pytest.mark.parametrize("seed", range(8))
def test_every_random_load_finds_a_missing_tail_of_the_other_motor(seed):
    """The first rule of #551 judged a move without what the sum still gets for the other motor."""
    def air(**rule):
        return pb.simulate_moves(pb.random_moves(seed), 24, 0.0, **rule)[0]
    assert air() <= pb.TA_ACCEPT
    assert air(other_tail=False) > pb.TA_ACCEPT


@pytest.mark.parametrize("heat, load", [
    (0.0, lambda: pb.listed_moves((1, 62.65, 0.0), (1, 62.65, 0.0), (2, 60.0, 0.0), (1, 60.0, 0.0))),
    (pb.HEAT_START, pb.step_then_long_move)], ids=["four moves after a rest", "one step, then 3 min"])
def test_the_loads_of_the_review_of_551(heat, load):
    assert pb.simulate_moves(load(), 4, heat)[0] <= pb.TA_ACCEPT
    assert pb.simulate_moves(load(), 4, heat, other_tail=False)[0] == pytest.approx(50.5012, abs=5e-5)


def test_a_restart_is_no_way_around_the_rule():
    def air(restart):
        return pb.simulate_moves(pb.equal_moves(pb.T_MOVE), 2, pb.HEAT_START, restart=restart)[0]
    assert air(pb.HEAT_START) <= pb.TA_ACCEPT
    assert air(0.0) > pb.TA_ACCEPT + 0.5


def test_a_smaller_box_would_need_another_rule():
    """The checks rest on the assumed heat capacity: they fail at the low end of its estimate."""
    assert pb.repeated_moves("3 min moves", c_box=150)[0] > pb.TA_ACCEPT


def low_and_high_moves(seed):
    """A move at 539 mA or less of one motor and at the cap of the other, in turn, each as soon and as long as it may be."""
    r = random.Random(seed).random
    while True:
        yield 1, pb.st.I_RUN_MAX, None, r() * pb.T_TAIL_COUNTED
        yield 2, 0.3 + 0.239 * r(), 0.001 + 60 * r(), r() * pb.T_TAIL_COUNTED


@pytest.mark.parametrize("seed", range(4))
def test_low_currents_that_never_wait_keep_the_limit(seed):
    """MartinLaza, 2027-01-01, #351: such a move is refused only by the limit for a single move, but adds to the sum."""
    assert pb.simulate_moves(low_and_high_moves(seed), 12, pb.HEAT_START)[0] <= pb.TA_ACCEPT


def test_if_every_start_took_3_seconds():
    """Then the sum passes its limit, as MartinLaza was told: 50.515 °C."""
    air = max(pb.simulate_moves(load(seed), 12, pb.HEAT_START, before=3.0)[0]
              for load in (low_and_high_moves, pb.random_moves) for seed in range(4))
    assert pb.TA_ACCEPT < air < pb.TA_ACCEPT + 0.016


def test_the_firmware_has_the_same_numbers():
    header = (REQ.parents[1] / "fw/lib/upbox_control/src/upbox/move_heat.h").read_text(encoding="utf-8")

    def number(name):
        return int(re.search(rf"\b{name} = (\d+)[;,]", header)[1])
    assert number("kTailMs") == pb.T_TAIL_COUNTED * 1000
    assert number("kMarginMs") == pb.T_MARGIN * 1000
    assert number("kTauS") == pb.TAU_HEAT
    assert number("kMost") == pb.HEAT_MAX * 1e6 == pb.HEAT_START * 1e6
    assert f"* 1100 * {pb.T_MOVE * 1000:.0f};" in header and pb.st.I_RUN_MAX == 1.1


@pytest.mark.parametrize("i_run", [0.3, 0.4, 0.539])
def test_a_low_current_never_waits(i_run):
    for seconds in (1, 60, 600, 86400):
        assert pb.heat_after(pb.HEAT_MAX, i_run, seconds) <= pb.HEAT_MAX
