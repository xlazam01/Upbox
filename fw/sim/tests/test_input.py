# SPDX-License-Identifier: GPL-3.0-or-later
"""The latch and the voltage window of the 12 V input (FW-13, FW-16), in the time of the box.

UPBOX_PHASE=<ms> starts each test at that millisecond of the 100 between two measurements of the input."""
import os
from contextlib import contextmanager

import pytest

from upbox import UpBox

PHASE = int(os.environ.get("UPBOX_PHASE", "0"))
FAULT_INPUT = 1 << 13
NO_12_V, ON, LATCHED, HELD_OFF = range(4)


@contextmanager
def ready(start, *args):
    """A box with 12 V for some seconds, and its simulator."""
    sim = start(*args).hold()
    ms = sim.act()
    sim.wait((PHASE - ms) % 100 / 1000)
    with UpBox(sim.address) as box:
        sim.wait(3)
        yield sim, box


def reading(box):
    tag, *fields = box.do(":63#").split(",")
    assert tag == "I"
    return [int(f) if f else None for f in fields]


def state(box):
    return reading(box)[0]


def flags_and_faults(box):
    return [int(f, 16) for f in box.do(":33#").split(",")[3:]]


def test_warning_and_latch(start, tmp_path):
    memory = "--eeprom", tmp_path / "box.bin"
    with ready(start, *memory) as (sim, box):
        assert reading(box) == [ON, 12000, pytest.approx(1515, abs=1), None]
        box.do(":61,2,1#")
        sim.act("load 1 4900", "load 2 2900")
        box.do(":52,in.warn_ma,7000#")
        box.do(":52,in.trip_ma,8000#")
        assert sim.until(lambda: flags_and_faults(box) == [0x43, 0]) <= 0.25  # 7.8 A: the warning
        sim.wait(30)
        assert state(box) == ON
        sim.act("load 1 5200", "leds")  # 8.1 A
        assert 2.0 <= sim.until(lambda: state(box) == LATCHED) <= 2.35
        assert flags_and_faults(box) == [0x40, FAULT_INPUT]
        assert reading(box)[1:] == [12000, 0, pytest.approx(8115, abs=60)]
        assert box.do(":60#") == "P,3,4,,4,,4,"
        sim.wait(0.1)
        assert sim.leds[-1][1:] == (0, 1)  # red
        sim.wait(600)
        assert state(box) == LATCHED  # it stays off

        sim.act("load 1 1500")
        box.do(":64#")
        assert state(box) == ON  # at once, not "no 12 V"
        assert sim.until(lambda: flags_and_faults(box) == [0x41, 0]) <= 0.02
        assert box.do(":60#").startswith("P,3,1,1500,1,")  # as before the latch
        sim.act("load 1 5200")
        sim.until(lambda: state(box) == LATCHED)
        box.do(":22#")  # a reset keeps the latch
    with UpBox(sim.address) as box:
        assert state(box) == LATCHED
        assert flags_and_faults(box)[1] == FAULT_INPUT
        trip = reading(box)[3]
        assert trip == pytest.approx(8115, abs=60)
    sim.kill()
    with ready(start, *memory) as (sim, box):  # a power-on releases it, and the current is still there
        assert reading(box) == [ON, 12000, pytest.approx(1515, abs=1), trip]


@pytest.mark.parametrize("ms", [5, 10, 20])
def test_a_power_cut_right_after_the_latch(start, tmp_path, ms):
    """The value is stored within 15 ms. A power cut before that leaves none, not a wrong one."""
    memory = "--eeprom", tmp_path / "box.bin"
    with ready(start, *memory) as (sim, box):
        box.do(":52,in.warn_ma,4000#")
        box.do(":52,in.trip_ma,4000#")
        sim.act("load 1 5000", "wait 2000")
        for _ in range(400):  # to the millisecond
            if state(box) == LATCHED:
                break
            sim.act()
        assert state(box) == LATCHED
        sim.wait(ms / 1000)
    sim.kill()
    with ready(start, *memory) as (sim, box):
        assert reading(box)[3] in ([pytest.approx(5015, abs=60)] if ms >= 15 else [None, pytest.approx(5015, abs=60)])


def test_a_pulsed_strap_near_the_level(start):
    """The Dew Channels switch in the rhythm of the measurements. A mean of 7.9 A with peaks of 9.5 A stays on. Above the
    level the heating gives way (FW-14), and the input latches only if the other loads alone are above it."""
    with ready(start) as (sim, box):
        box.do(":52,in.warn_ma,8000#")
        box.do(":52,in.trip_ma,8000#")
        sim.act("load 1 4900", "load 2 2000", "dewload 1 1400", "dewload 2 1400")
        box.do(":61,2,1#")
        for channel in 1, 2:
            box.do(f":66,{channel},1,30#")
        sim.wait(60)
        assert state(box) == ON
        assert flags_and_faults(box) == [0x41, 0]
        sim.act("load 2 2500")  # a mean of 8.3 A
        sim.wait(60)
        assert flags_and_faults(box) == [0x45, 0]
        sim.act("load 1 5200", "load 2 3000")  # 8.2 A without the heating
        assert 2.0 <= sim.until(lambda: state(box) == LATCHED) <= 3


def test_a_start_under_load_and_motors(start):
    with ready(start) as (sim, box):
        box.do(":52,in.warn_ma,3000#")
        box.do(":52,in.trip_ma,4000#")
        for _ in range(5):
            sim.act("12v 0", "wait 300", "12v 12000", "load 1 5400", "wait 1800", "load 1 3900", "wait 2500")
            assert state(box) == ON
        assert flags_and_faults(box)[1] == 0


@pytest.mark.parametrize("ms", [1, 5, 50, 100, 420, 1000, 2000])
def test_dropouts_do_not_latch(start, ms):
    with ready(start) as (sim, box):
        box.do(":52,in.warn_ma,4000#")
        box.do(":52,in.trip_ma,4000#")
        sim.act("load 1 3950", "wait 3000")
        for _ in range(20):
            sim.act("12v 0", f"wait {ms}", "12v 12000", "wait 400")
        assert state(box) == ON
        assert flags_and_faults(box)[1] == 0


def test_a_short_that_takes_12_v_down_latches_only_its_output(start):  # FW-10
    with ready(start) as (sim, box):
        box.do(":61,2,1#")
        sim.act("wait 1500", "load 2 15000", *["12v 0", "12v 12000"] * 5, "load 2 800")
        sim.wait(5)
        assert state(box) == ON
        assert flags_and_faults(box)[1] == 1 << 1


def test_usb_alone(start):
    with ready(start) as (sim, box):
        sim.act("12v 0")
        sim.wait(60)
        assert reading(box) == [NO_12_V, 0, 0, None]
        assert flags_and_faults(box) == [0, 0]
        assert box.ask(":64#") == "ERR,7"


@pytest.mark.parametrize("outside, back", [(9900, 10800), (15550, 15000)])
def test_the_voltage_window(start, outside, back):
    with ready(start) as (sim, box):
        sim.act(f"12v {outside}", "leds")
        assert 1.9 <= sim.until(lambda: state(box) == HELD_OFF) <= 2.2
        assert reading(box) == [HELD_OFF, outside, 0, None]
        assert flags_and_faults(box) == [0, 0]
        assert box.do(":60#") == "P,3,4,,4,,4,"
        assert box.ask(":64#") == "ERR,7"
        sim.leds.clear()
        sim.wait(10)
        assert {(green, red) for _, green, red in sim.leds} == {(0, 0), (0, 1)}  # as without 12 V
        sim.act(f"12v {10700 if back < 12000 else 15100}")
        sim.wait(20)
        assert state(box) == HELD_OFF
        sim.act(f"12v {back}")
        assert 4.9 <= sim.until(lambda: state(box) == ON) <= 5.4
        assert box.do(":60#").startswith("P,3,1,1500,")


@pytest.mark.parametrize("mv", [9900, 15550])
def test_a_dip_does_not_hold_off(start, mv):
    with ready(start) as (sim, box):
        for _ in range(5):
            sim.act(f"12v {mv}", "wait 1850", "12v 12000", "wait 150")
            assert state(box) == ON
        sim.wait(3)
        assert state(box) == ON


def test_far_above_the_window_the_box_sees_no_12_v(start):
    """The over-voltage cut-off of the input is before the measurement."""
    with ready(start) as (sim, box):
        sim.act("12v 18000")
        sim.wait(0.2)
        assert reading(box) == [NO_12_V, 0, 0, None]
        sim.act("12v 12000")
        assert sim.until(lambda: state(box) == ON) <= 0.2


def test_unplugging_releases_the_latch(start):
    with ready(start) as (sim, box):
        box.do(":52,in.warn_ma,4000#")
        box.do(":52,in.trip_ma,4000#")
        sim.act("load 1 5000")
        sim.until(lambda: state(box) == LATCHED)
        sim.act("load 1 1500", "12v 0", "wait 1500", "12v 12000", "wait 1000")
        assert state(box) == LATCHED
        sim.act("12v 0", "wait 2300", "12v 12000", "wait 200")
        assert state(box) == ON
        assert reading(box)[3] == pytest.approx(5015, abs=60)


def test_the_default_limits(start):  # as README.md says
    with ready(start) as (sim, box):
        box.do(":61,2,1#")
        box.do(":61,3,1#")
        sim.act("load 1 5400", "load 2 3000", "load 3 3000")  # 11.4 A: only the warning
        sim.wait(60)
        assert reading(box)[0] == ON
        assert flags_and_faults(box) == [0x03, 0]
        sim.act("load 2 3200", "load 3 3200")
        assert 2.0 <= sim.until(lambda: state(box) == LATCHED) <= 2.35
        assert flags_and_faults(box)[1] == FAULT_INPUT
