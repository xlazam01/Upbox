# SPDX-License-Identifier: GPL-3.0-or-later
"""Issues #341, #343 and #344, Dew Probes and Dew Channels. Of the probes only plausible values: the accuracy needs known
temperatures (test plan 9.4). Tests marked `outputs` heat the straps, on a real box only with --switch-outputs."""
import time

import pytest


def channels(box):
    """[state, mode, duty, mA] of each channel."""
    fields = box.do(":65#").split(",")[2:]
    return [fields[0:4], fields[5:9]]


@pytest.fixture
def dew(connect):
    with connect() as b:
        time.sleep(0.3)  # the box reads its supply every 100 ms
        if channels(b)[0][0] == "4":
            pytest.skip("needs 12 V")
        if int(b.do(":33#").split(",")[4], 16) & 0x30:
            pytest.skip("a Dew Channel is latched off")
        before = channels(b)
    yield before
    with connect() as b:
        time.sleep(0.3)
        for n in (1, 2):
            b.do(f":66,{n},0#")


def test_dew_probes(box):
    tag, count, *fields = box.do(":65#").split(",")
    assert (tag, count) == ("D", "2") and len(fields) == 12  # after both channels, the manual level of each
    for probe in fields[4:10:5]:
        assert probe == "" or -400 <= int(probe) <= 1250
    assert box.ask(":65,1#") == "ERR,7"


def test_bad_dew_commands(box):
    for command in (":66#", ":66,1#", ":66,1,3#", ":66,0,0#", ":66,5,0#", ":66,1,1,101#", ":67#", ":67,0#", ":67,5#"):
        assert box.ask(command) == "ERR,7"
    for command in (":66,3,0#", ":67,4#"):  # no Extension Module
        assert box.ask(command) == "ERR,19"


@pytest.mark.outputs
def test_dew_mode_and_duty(connect, dew):  # FW-20, and FW-03 after a reboot
    with connect() as b:
        b.do(":66,1,1,10#")
        b.do(":66,2,1,1#")
        time.sleep(1)
        now = channels(b)
        assert [c[:3] for c in now] == [["1", "1", "10"], ["1", "1", "1"]]
        assert all(0 <= int(c[3]) < 1650 for c in now)
        assert b.ask(":22#") == "OK"
    time.sleep(1.0)
    with connect() as b:
        time.sleep(1.5)  # they wait until 12 V was there for 1 s
        assert [c[:3] for c in channels(b)] == [["1", "1", "10"], ["1", "1", "1"]]
        b.do(":66,1,0#")
        assert channels(b)[0] == ["0", "0", "0", "0"]


@pytest.mark.outputs
def test_dew_automatic(connect, dew):  # FW-21 to FW-23, and FW-03 after a reboot
    with connect() as b:
        b.do(":66,1,1,15#")
        b.do(":66,1,2#")
        for _ in range(8):
            state, mode, duty, _ = channels(b)[0]
            assert (state, mode) == ("1", "2") and 0 <= int(duty) <= 100
            time.sleep(1)
        assert b.ask(":22#") == "OK"
    time.sleep(1.0)
    with connect() as b:
        time.sleep(1.5)
        assert channels(b)[0][:2] == ["1", "2"]
        b.do(":66,1,1#")
        assert channels(b)[0][1] == "1"
        b.do(":66,1,0#")
        assert channels(b)[0] == ["0", "0", "0", "0"]
