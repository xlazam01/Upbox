# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #358, the Fan Output. The test marked `outputs` needs a fan on it, and runs it at full speed."""
import time

import pytest


def fan(box):
    """[state, duty, rpm]; rpm is None while it is not known."""
    tag, *values = box.do(":88#").split(",")
    assert tag == "A" and len(values) == 3
    return [int(v) if v else None for v in values]


@pytest.fixture
def port(connect):
    """Full speed at any temperature above 20.1 °C. Only running values: a restart in the end drops them."""
    with connect() as b:
        time.sleep(0.3)  # the box reads its supply every 100 ms
        if b.do(":60#").split(",")[2] == "4":
            pytest.skip("needs 12 V")
        b.do(":52,fan.fitted,0#")
        b.do(":52,fan.start,200#")
        b.do(":52,fan.full,201#")
    yield
    with connect() as b:
        b.do(":22#")
    time.sleep(1.0)


def test_bad_fan_commands(box):
    assert box.ask(":88,1#") == "ERR,7"
    assert box.ask(":89,1#") == "ERR,7"


@pytest.mark.outputs
def test_cold_starts(connect, port, usb_serial):  # FN-02, test plan 7.3
    simulated = usb_serial is None
    with connect() as b:
        for i in range(1 if simulated else 10):
            assert fan(b) == [0, 0, 0]
            time.sleep(0.1 if simulated else 10)
            b.do(":52,fan.fitted,1#")
            time.sleep(4)
            state, duty, rpm = fan(b)
            print(f"start {i + 1}: {rpm} rpm after 4 s")
            assert (state, duty) == (2, 100) and rpm > 300
            assert int(b.do(":33#").split(",")[4], 16) & 1 << 12 == 0
            b.do(":52,fan.fitted,0#")
