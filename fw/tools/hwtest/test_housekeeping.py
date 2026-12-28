# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #342, inside air and MCU. Only plausible values: the comparison needs a reference thermometer."""
import time

import pytest

SAFE_MODE, TEMPERATURE = 1 << 5, 1 << 8
INSIDE_AIR_HOT = 1 << 4


def housekeeping(box):
    fields = box.do(":40#").split(",")
    assert fields[0] == "H" and len(fields) == 12
    return fields


def test_housekeeping(box):
    until = time.monotonic() + 3  # after a start, the inside air takes 0.3 s and the MCU temperature 1.7 s
    fields = housekeeping(box)
    while (fields[1] == "" or fields[7] == "") and time.monotonic() < until:
        time.sleep(0.1)
        fields = housekeeping(box)
    assert -100 <= int(fields[1]) <= 850
    assert 3200 <= int(fields[2]) <= 3440  # +3V3 is 3.22 to 3.42 V (REQ-LP)
    assert fields[3:5] == ["", ""] and fields[11] == ""
    assert {fields[5], *fields[9:11]} <= {"", "0", "120", "143", "150", "157"}  # empty: not fitted, or no 12 V
    if not int(box.do(":33#").split(",")[3], 16) & SAFE_MODE:
        assert -100 <= int(fields[7]) <= 700 and 0 <= int(fields[8]) <= 1000
    assert box.ask(":40,1#") == "ERR,7"


def test_the_warning_follows_its_setting(box):
    air = housekeeping(box)[7]
    if air == "" or not 310 <= int(air) <= 690:
        pytest.skip("the limit goes from 30 to 70 °C, and the air inside is not within that")
    before = box.do(":51,box.warn_temp#")
    try:
        for limit, hot in ((int(air) - 10, True), (int(air) + 10, False)):
            box.do(f":52,box.warn_temp,{limit}#")
            assert bool(int(housekeeping(box)[6], 16) & INSIDE_AIR_HOT) == hot
            assert bool(int(box.do(":33#").split(",")[3], 16) & TEMPERATURE) == hot
    finally:
        box.do(f":52,box.warn_temp,{before}#")


def test_housekeeping_is_fast(box):  # FW-61
    slowest = 0.0
    for _ in range(300):  # over two readings of the inside air
        start = time.perf_counter()
        box.do(":40#")
        slowest = max(slowest, time.perf_counter() - start)
        time.sleep(0.02)
    print(f"slowest answer {slowest * 1000:.1f} ms")
    assert slowest < 0.02
