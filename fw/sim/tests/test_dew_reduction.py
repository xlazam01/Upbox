# SPDX-License-Identifier: GPL-3.0-or-later
"""The dew heating gives way before the input latches (FW-14), over the protocol and in the time of the box."""
from contextlib import contextmanager

import pytest

from upbox import UpBox

WARNING, REDUCED, SAFE_MODE = 1 << 1, 1 << 2, 1 << 5


@contextmanager
def connected(sim):
    with UpBox(sim.address) as box:
        yield box


def flags(box):
    return int(box.do(":33#").split(",")[3], 16)


def faults(box):
    return int(box.do(":33#").split(",")[4], 16)


def duties(box):
    """Applied now, of both channels."""
    fields = box.do(":65#").split(",")
    return int(fields[4]), int(fields[9])


def levels(box):
    fields = box.do(":65#").split(",")
    assert len(fields) == 14
    return int(fields[12]), int(fields[13])


def start_reduced(sim, box, others=9800):
    """Both straps of 1.5 A at 80 and 60 %, and then a load that leaves room for a part of them."""
    sim.act("dewload 1 1500", "dewload 2 1500", "load 1 1500", "load 2 0", "load 3 0")
    for command in (":61,2,1#", ":61,3,1#", ":66,1,1,80#", ":66,2,1,60#"):
        box.do(command)
    sim.wait(3)
    assert duties(box) == (80, 60) and not flags(box) & REDUCED
    load(sim, others)
    sim.wait(3)
    now = duties(box)
    assert 2 < sum(now) < 100 and now[0] > now[1]
    assert flags(box) & (WARNING | REDUCED) == REDUCED
    assert levels(box) == (80, 60) and faults(box) == 0
    return now


def load(sim, ma):
    """On the three outputs, each below its own trip level."""
    first = min(ma, 5000)
    second = min(ma - first, 3200)
    sim.act(f"load 1 {first}", f"load 2 {second}", f"load 3 {ma - first - second}")


def store(sim, box, command):
    """A save needs time of the box, which stands still while it is held."""
    sim.act("hold off")
    box.do(command)
    sim.act("hold")


def follow(sim, box, most, seconds, step=0.05):
    """The heating never goes above `most`; returns where it is at the end."""
    for _ in range(round(seconds / step)):
        now = duties(box)
        assert now[0] <= most[0] and now[1] <= most[1], (now, most)
        sim.wait(step)
    return duties(box)


def test_the_heating_gives_way_and_comes_back(start):
    sim = start().hold()
    with connected(sim) as box:
        low = start_reduced(sim, box)
        ma = int(box.do(":63#").split(",")[3])
        assert 10700 <= ma <= 11000
        load(sim, 3000)
        follow(sim, box, (low[0] + 1, low[1] + 1), 7)
        wait = (140 - sum(low)) + 12
        sim.wait(wait)
        assert duties(box) == (80, 60) and not flags(box) & REDUCED


def test_other_loads_alone_still_latch(start):
    sim = start().hold()
    with connected(sim) as box:
        start_reduced(sim, box)
        sim.act("load 1 5400", "load 2 3200", "load 3 3200")
        assert 2.0 <= sim.until(lambda: faults(box) == 1 << 13) <= 2.5
        assert duties(box) == (0, 0) and levels(box) == (80, 60)
        assert flags(box) & REDUCED
        load(sim, 3000)
        sim.wait(5)
        box.do(":64#")
        follow(sim, box, (2, 2), 3)  # down to 1 % before the latch
        sim.wait(160)
        assert duties(box) == (80, 60)


def test_a_restart_keeps_the_level_and_the_reduction(start):
    sim = start().hold()
    with connected(sim) as box:
        low = start_reduced(sim, box)
        box.do(":22#")
    with connected(sim) as box:
        assert levels(box) == (80, 60)
        assert follow(sim, box, low, 5) == low
        assert flags(box) & (WARNING | REDUCED | SAFE_MODE) == REDUCED
        load(sim, 3000)
        sim.wait(160)
        assert duties(box) == (80, 60)


def test_an_update_keeps_the_reduction(start):
    sim = start().hold()
    with connected(sim) as box:
        low = start_reduced(sim, box)
        box.do(":31#")
    with connected(sim) as box:
        assert levels(box) == (80, 60) and flags(box) & REDUCED
        assert follow(sim, box, low, 5) == low


@pytest.mark.parametrize("others", [3000, 9800])
def test_an_update_with_a_latched_input(start, others):
    """The latch stays, in a form that older firmware reads too; the reduction goes, and comes again if it is needed."""
    sim = start().hold()
    with connected(sim) as box:
        start_reduced(sim, box)
        sim.act("load 1 5400", "load 2 3200", "load 3 3200")
        sim.until(lambda: faults(box) == 1 << 13)
        load(sim, others)
        assert flags(box) & REDUCED
        box.do(":31#")
    with connected(sim) as box:
        sim.wait(5)
        assert box.do(":63#").startswith("I,2,") and duties(box) == (0, 0)
        assert levels(box) == (80, 60) and not flags(box) & REDUCED
        box.do(":64#")
        sim.wait(5)
        assert faults(box) == 0
        if others == 3000:
            assert duties(box) == (80, 60) and not flags(box) & REDUCED
        else:
            assert sum(duties(box)) < 100 and flags(box) & REDUCED


def test_safe_mode_stays_at_the_reduced_level(start):
    sim = start().hold()
    with connected(sim) as box:
        low = start_reduced(sim, box)
    sim.act("watchdog")
    with connected(sim) as box:
        assert flags(box) & (REDUCED | SAFE_MODE) == REDUCED | SAFE_MODE
        load(sim, 3000)  # the box does not measure it
        assert follow(sim, box, low, 60, 0.5) == low
        assert box.do(":63#") == "I,,,,"
        box.do(":66,1,1,100#")
        box.do(":66,2,1,100#")
        assert follow(sim, box, low, 5) <= low
        box.do(":66,1,0#")
        follow(sim, box, (0, low[1]), 5)
        assert box.ask(":64#") == "ERR,19"
    sim.act("watchdog")
    with connected(sim) as box:
        follow(sim, box, (0, low[1]), 5)
        box.do(":66,1,1,80#")
        box.do(":66,2,1,60#")
        sim.wait(1)
        assert sum(duties(box)) <= sum(low)
        box.do(":22#")
    with connected(sim) as box:
        assert sum(follow(sim, box, (80, 60), 5)) <= sum(low)
        sim.wait(180)
        assert duties(box) == (80, 60) and flags(box) & (REDUCED | SAFE_MODE) == 0


def test_safe_mode_with_one_heater_off_at_the_reset(start):
    """What one heater leaves free does not go to the other one, in every order."""
    sim = start().hold()
    with connected(sim) as box:
        start_reduced(sim, box)
        box.do(":66,2,0#")
        sim.wait(1)
        alone = duties(box)
        assert 20 < alone[0] < 80 and alone[1] == 0 and flags(box) & REDUCED
    sim.act("watchdog")
    with connected(sim) as box:
        sim.wait(1)
        assert flags(box) & SAFE_MODE and duties(box) == alone
        box.do(":66,2,1#")
        both = duties(box)
        assert sum(both) == alone[0] and both[1] > 0
        box.do(":66,1,0#")
        assert follow(sim, box, (0, both[1]), 2) == (0, both[1])
        box.do(":66,1,1#")
        assert duties(box) == both
        box.do(":66,2,0#")
        assert follow(sim, box, (both[0], 0), 2) == (both[0], 0)
        box.do(":66,1,1#")
        assert duties(box) == alone


def test_a_power_on_starts_without_a_reduction(start):
    sim = start().hold()
    with connected(sim) as box:
        start_reduced(sim, box)
    sim.act("powercut")
    with connected(sim) as box:
        sim.wait(1)
        assert levels(box) == (0, 0) and not flags(box) & REDUCED
        load(sim, 3000)
        box.do(":66,1,1,90#")
        sim.wait(2)
        assert duties(box) == (90, 0)


@pytest.mark.parametrize("ms", [1, 5, 20, 100, 199, 200, 420, 1000, 2000, 10000])
def test_a_loss_of_12_v_keeps_the_reduction(start, ms):
    sim = start().hold()
    with connected(sim) as box:
        low = start_reduced(sim, box)
        most = low[0] + 1, low[1] + 1
        for _ in range(4):
            sim.act("12v 0", f"wait {ms}", "12v 12000")
            follow(sim, box, most, 1.7, 0.02)
        assert min(duties(box)) > 0 and flags(box) & REDUCED
        assert faults(box) == 0 and levels(box) == (80, 60)


def test_commands_during_a_reduction(start):
    sim = start().hold()
    with connected(sim) as box:
        low = sum(start_reduced(sim, box))
        for command, level in ((":66,1,1,100#", (100, 60)), (":66,2,1,10#", (100, 10)), (":66,2,1,60#", (100, 60)),
                               (":66,1,2,70#", (70, 60)), (":66,1,1#", (70, 60))):
            box.do(command)
            for _ in range(20):
                assert sum(duties(box)) <= low + 1, command
                sim.wait(0.02)
            assert levels(box) == level
        box.do(":66,1,0#")  # the other one may have the whole limit
        sim.wait(0.3)
        assert duties(box) == (0, pytest.approx(min(low, 60), abs=1))
        box.do(":67,1#")  # nothing is latched: nothing changes
        assert duties(box)[0] == 0


def test_a_fault_and_its_clear(start):
    sim = start().hold()
    with connected(sim) as box:
        low = sum(start_reduced(sim, box))
        sim.act("dewshort 1")
        sim.until(lambda: faults(box) == 1 << 4)
        sim.act("dewload 1 1500")
        box.do(":67,1#")
        sim.wait(2)
        assert faults(box) == 0
        now = duties(box)
        assert now[0] == 0 and now[1] <= low + 1
        box.do(":66,1,1#")
        sim.wait(1)
        assert min(duties(box)) > 0 and sum(duties(box)) <= low + 2


def test_a_profile_load_during_a_reduction(start):
    """New levels act at once, the reduction stays, and the set level is kept."""
    sim = start().hold()
    with connected(sim) as box:
        low = start_reduced(sim, box)
        box.do(":52,in.warn_ma,10500#")
        sim.wait(3)
        now = duties(box)
        assert sum(now) < sum(low) and not flags(box) & WARNING
        crc = box.do(":57#").split(",")[3]
        box.do(":54,Rig,1#")
        box.do(":52,in.warn_ma,10500#")
        store(sim, box, f":55,{crc}#")
        assert box.do(":51,in.warn_ma#") == "10500"
        assert follow(sim, box, (now[0] + 1, now[1] + 1), 3)
        assert levels(box) == (80, 60) and flags(box) & REDUCED


def test_a_save_during_a_reduction(start):
    sim = start().hold()
    with connected(sim) as box:
        low = start_reduced(sim, box)
        for _ in range(5):
            store(sim, box, ":23#")
            follow(sim, box, (low[0] + 1, low[1] + 1), 0.5)
        assert faults(box) == 0 and flags(box) & (WARNING | REDUCED) == REDUCED


@pytest.mark.parametrize("hz", [1, 2, 5, 10, 33, 100])
def test_no_latch_at_any_frequency(start, hz):
    sim = start().hold()
    with connected(sim) as box:
        box.do(f":52,dew.pwm_hz,{hz}#")
        sim.act("dewload 1 1500", "dewload 2 1500")
        for command in (":61,2,1#", ":61,3,1#", ":66,1,1,100#", ":66,2,1,100#"):
            box.do(command)
        for phase in range(0, 1000, 143):
            load(sim, 3000)
            sim.wait(230)
            assert duties(box) == (100, 100)
            sim.wait(phase / 1000)
            load(sim, 11200)
            sim.wait(6)
            assert faults(box) == 0
            assert sum(duties(box)) == 2 and flags(box) & REDUCED
