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


@pytest.mark.outputs
def test_short_interruptions(connect, port, usb_serial):  # FN-08
    """The eFuse takes the supply from a turning fan. A dropout of 12 V itself needs somebody at the supply."""
    simulated = usb_serial is None
    with connect() as b:
        b.do(":52,fan.fitted,1#")
        for gap in (0.05,) if simulated else (0.005, 0.05, 0.3, 1, 2):
            end = time.monotonic() + 25
            while (fan(b)[2] or 0) < 2400:
                assert time.monotonic() < end, "not at full speed"
                time.sleep(0.1)
            b.do(":52,fan.fitted,0#")
            time.sleep(gap)
            b.do(":52,fan.fitted,1#")
            start = time.monotonic()
            turns = None
            while (after := time.monotonic() - start) < 10.5:
                time.sleep(0.05)
                state, _, rpm = fan(b)
                assert state == 2, f"state {state} {after:.1f} s after a gap of {gap} s"
                if turns is None and rpm and after > 3 and rpm >= 300:
                    turns = after
            assert turns is not None, f"stands still after a gap of {gap} s"
            print(f"gap {gap} s: 300 rpm after {turns:.1f} s")
