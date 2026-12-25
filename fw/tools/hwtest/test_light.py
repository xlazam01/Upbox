# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #357, the Light Output. Not its accuracy: that needs a current meter (test plan 8.8, 8.9). The test marked
`outputs` lights the panel with 1 mA to 5 mA."""
import time

import pytest


def light(box):
    """[set, actual, state]"""
    fields = box.do(":80#").split(",")
    assert fields[0] == "C" and len(fields) == 8
    return [int(v) for v in fields[3:6]]


@pytest.fixture
def port(connect):
    """The Flat Panel Port in use. Its settings change only as running values, and a restart in the test ends them."""
    with connect() as b:
        time.sleep(0.3)  # the box reads its supply every 100 ms
        if b.do(":60#").split(",")[2] == "4":
            pytest.skip("needs 12 V")
        b.do(":52,fp.light_max,100#")
        b.do(":52,fp.fitted,1#")
    yield
    with connect() as b:
        b.do(":83,0#")
        b.do(":22#")  # back to the stored settings
    time.sleep(1.0)


def test_bad_light_commands(box):
    for command in (":83#", ":83,-1#", ":83,1501#", ":83,x#", ":83,0,0#", ":80,1#", ":86,1#"):
        assert box.ask(command) == "ERR,7"
    if box.do(":51,fp.fitted#") == "0":
        assert box.ask(":83,1#") == "ERR,19"


@pytest.mark.outputs
def test_the_light(connect, port):  # FW-42
    with connect() as b:
        b.do(":83,10#")
        assert light(b)[0] == 10
        time.sleep(0.6)
        assert light(b) == [10, 10, 1]
        b.do(":83,50#")
        time.sleep(0.1)
        assert light(b) == [50, 50, 1]
        assert b.ask(":83,101#") == "ERR,7"
        b.do(":52,fp.light_max,20#")
        time.sleep(0.1)
        assert light(b) == [50, 20, 2]
        b.do(":83,0#")
        assert light(b) == [0, 0, 0]
        b.do(":83,10#")
        time.sleep(0.6)
        assert light(b)[2] == 1
        assert b.ask(":22#") == "OK"
    time.sleep(1.0)
    with connect() as b:
        assert light(b) == [0, 0, 0]
