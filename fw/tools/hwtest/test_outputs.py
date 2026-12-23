# SPDX-License-Identifier: GPL-3.0-or-later
"""Issues #319, #322 and #326, Power Outputs. Tests marked `outputs` switch outputs 2 and 3, on a real box only with --switch-outputs.

No test switches the Host Output off.
"""
import time

import pytest

POWER, SAFE_MODE = 1 << 0, 1 << 5


def states(box):
    fields = box.do(":60#").split(",")
    assert fields[:2] == ["P", "3"]
    return [int(s) for s in fields[2::2]]


# One Host at a time, so these fixtures close their connection before the test opens one.
@pytest.fixture(scope="session")
def powered(connect):
    with connect() as b:
        time.sleep(0.3)  # the box reads its supply every 100 ms
        flags = int(b.do(":33#").split(",")[3], 16)
    if flags & SAFE_MODE:
        pytest.skip("safe mode: the box does not know whether 12 V is on")
    return bool(flags & POWER)


@pytest.fixture
def with_12_v(powered):
    if not powered:
        pytest.skip("needs 12 V")


@pytest.fixture
def both_off_again(connect, with_12_v):
    yield
    with connect() as b:
        time.sleep(0.3)
        for n in (2, 3):
            b.do(f":61,{n},0,F#")


def test_without_12_v(box, powered):  # FW-08
    if powered:
        pytest.skip("needs 12 V off")
    assert states(box) == [4, 4, 4]
    for command in (":61,1,1#", ":61,2,1#", ":61,3,1#"):
        assert box.ask(command) == "ERR,19"


@pytest.mark.outputs
def test_switching_off_without_12_v(box, powered):  # FW-08
    if powered:
        pytest.skip("needs 12 V off")
    for n in (2, 3):
        assert box.ask(f":61,{n},0,F#") == "OK"
        assert box.ask(f":61,{n},1#") == "ERR,19"


def test_currents(box, with_12_v):  # an output that is off has 0, one that is on has a value
    fields = box.do(":60#").split(",")[2:]
    for state, ma in zip(fields[::2], fields[1::2]):
        assert state in "01"
        assert ma == "0" if state == "0" else 0 <= int(ma) < 10000


def test_bad_commands(box):
    for command in (":61#", ":61,2#", ":61,2,2#", ":61,2,1,f#", ":61,0,1#", ":61,5,1#", ":60,1#"):
        assert box.ask(command) == "ERR,7"
    assert box.ask(":61,4,1#") == "ERR,19"  # no Extension Module
    for command in (":62#", ":62,0#", ":62,5#", ":62,2,1#"):
        assert box.ask(command) == "ERR,7"
    assert box.ask(":62,4#") == "ERR,19"


def test_protected_host_output(box, with_12_v):  # FW-02
    assert states(box)[0] == 1
    if box.do(":51,po.1.protect#") != "1":
        pytest.skip("the Host Output is not protected")
    assert box.ask(":61,1,0#") == "ERR,18"
    assert states(box)[0] == 1


def test_clear_without_a_fault_switches_nothing(box, with_12_v):  # FW-12
    if int(box.do(":33#").split(",")[4], 16) & 7:
        pytest.skip("an output is latched off")
    before = states(box)
    for n in (1, 2, 3):
        box.do(f":62,{n}#")
    time.sleep(0.2)
    assert states(box) == before


@pytest.mark.outputs
def test_switch(connect, both_off_again):
    with connect() as b:
        for two, three in ((0, 0), (1, 0), (1, 1), (0, 1), (0, 0)):
            b.do(f":61,2,{two},F#")
            b.do(f":61,3,{three},F#")
            assert states(b) == [1, two, three]


@pytest.mark.outputs
def test_last_state_after_a_reboot(connect, both_off_again):  # FW-03
    for two, three in ((1, 0), (0, 1)):
        with connect() as b:
            b.do(f":61,2,{two},F#")
            b.do(f":61,3,{three},F#")
            assert b.ask(":22#") == "OK"
        time.sleep(1.0)
        with connect() as b:
            time.sleep(0.3)
            assert states(b) == [1, two, three]
