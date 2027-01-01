# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #346, the supply of the motors and both drivers. No coil gets current: there is no move yet."""
import time

import pytest

FITTED = ("mot.1.fitted", "mot.2.fitted")
POWER, SAFE_MODE = 1 << 0, 1 << 5
MOTOR_FAULTS = 1 << 8 | 1 << 14 | 1 << 15


def status(box):
    _, _, _, flags, faults = box.do(":33#").split(",")
    return int(flags, 16), int(faults, 16)


def drivers(box):
    return box.do(":40#").split(",")[9:11]


@pytest.fixture
def both(box):
    """Both channels fitted, and afterwards as before."""
    flags, faults = status(box)
    if not flags & POWER or flags & SAFE_MODE:
        pytest.skip("needs 12 V and no safe mode")
    if faults & MOTOR_FAULTS:
        pytest.skip("a motor fault is set already")
    before = {key: box.do(f":51,{key}#") for key in FITTED}
    try:
        for key in FITTED:
            box.do(f":52,{key},1#")
        time.sleep(2.5)  # the supply stays off for 1 s first
        yield box
    finally:
        for key, value in before.items():
            box.do(f":52,{key},{value}#")


def test_both_drivers_answer(both):  # ST-13
    until = time.monotonic() + 5
    while time.monotonic() < until:
        assert status(both)[1] & MOTOR_FAULTS == 0
        assert all(d in ("0", "120") for d in drivers(both))
        time.sleep(0.1)


def test_the_clear_command(both):  # FW-38
    assert both.ask(":76,2#") == "ERR,19"
    assert both.ask(":76#") == both.ask(":76,0#") == "ERR,7"
    both.do(":76,1#")
    assert int(both.do(":40#").split(",")[6], 16) & 1 << 2 == 0


def test_the_supply_goes_off_and_comes_back(both):
    for key in FITTED:
        both.do(f":52,{key},0#")
    time.sleep(0.1)
    assert drivers(both) == ["", ""]
    both.do(":52,mot.1.fitted,1#")
    time.sleep(2.5)
    first, second = drivers(both)
    assert first in ("0", "120") and second == ""
    assert status(both)[1] & MOTOR_FAULTS == 0
